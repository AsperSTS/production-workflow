"""
Evaluación 5S: hoja de verificación y hoja de resultados (M/G-4M42).

Prima hermana de rutina, con tres diferencias que se notan en la API:

  · Son 29 puntos en 8 categorías, no 8 sueltos.
  · «No cumple» tiene dos sabores. Si se resolvió en el momento ahí muere; si
    no, lleva el número de su contramedida, y ese número es lo que se escribe
    en la casilla. Mientras no lo tenga, queda listado como pendiente.
  · La hoja de resultados es un porcentaje por día —OK ÷ aplicables— que se
    calcula. Un día sin revisar no es un 0 %: es un hueco, y pintarlo como cero
    falsearía la gráfica del mes.
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Request, status

from ..core import almacen, auth, catalogo, contramedidas, dominio
from ..core.asistencia import Asistencia
from ..core.catalogo import Tablero
from ..core.cinco_s import (
    CATEGORIAS,
    CIERRAN_DIA,
    PUNTOS,
    CincoS,
    Estado,
    nombre_categoria,
    nombre_punto,
)
from . import modelos
from .base import (
    a_mes,
    a_tablero,
    exigir_cabecera,
    exigir_captura,
    por_que_no_se_edita,
    sesion_activa,
    tablero_visible,
)

router = APIRouter(prefix="/api/tableros/{tablero_id}/cincos", tags=["cincos"],
                   dependencies=[Depends(exigir_cabecera)])

Categoria = Annotated[int, Path(ge=1, le=max(CATEGORIAS))]
Item = Annotated[int, Path(ge=1, le=max(len(p) for _n, p in CATEGORIAS.values()))]
Semana = Annotated[int, Path(ge=1, le=53)]

# Los 29 puntos numerados como en el impreso: (orden, categoría, punto).
NUMERADOS = [(n, c, i) for n, (c, i) in enumerate(PUNTOS, start=1)]


def _punto(orden: int, cat: int, item: int) -> modelos.PuntoCincoS:
    return modelos.PuntoCincoS(
        categoria=cat, categoria_nombre=nombre_categoria(cat), numero=item,
        orden=orden, texto=nombre_punto(cat, item))


def _dia(c5: CincoS, a: Asistencia, fecha: dt.date) -> modelos.DiaCincoS:
    ev = c5.evaluacion(fecha)
    persona = next((c for c in a.plantilla(fecha) if c.nc == ev.colaborador_nc), None)
    return modelos.DiaCincoS(
        fecha=fecha, dia=fecha.day, dia_semana=dominio.DIAS_CORTOS[fecha.weekday()],
        semana=dominio.kw(fecha), es_domingo=dominio.es_domingo(fecha),
        colaborador_nc=ev.colaborador_nc,
        colaborador=persona.nombre.title() if persona else "",
        puesto=ev.puesto,
        puesto_descripcion=(a.catalogo.puesto_desc(c5.tablero_id, ev.puesto, fecha)
                            if ev.puesto else ""),
        revisado=ev.revisado, cerrado=ev.cerrado,
        ok=ev.ok, aplicables=ev.aplicables, porcentaje=ev.porcentaje,
        total_texto=ev.total_texto)


def _formato(t: Tablero, c5: CincoS, a: Asistencia,
             u: auth.Usuario) -> modelos.FormatoCincoS:
    motivo, solo_lectura = por_que_no_se_edita(t, c5.anio, c5.mes, u)
    return modelos.FormatoCincoS(
        tablero=a_tablero(t),
        mes=modelos.Mes(anio=c5.anio, mes=c5.mes, nombre=dominio.nombre_mes(c5.mes)),
        hoy=dt.date.today(),
        editable=not motivo, motivo_no_editable=motivo, solo_lectura=solo_lectura,
        dias=[_dia(c5, a, d) for d in c5.dias],
        filas=[modelos.FilaCincoS(punto=_punto(orden, cat, item), celdas=[
            _celda(c5, d, cat, item) for d in c5.dias])
            for orden, cat, item in NUMERADOS],
        semanas=[modelos.SemanaCincoS(semana=kw, revisado_por=c5.revisado_por_gl(kw),
                                      promedio=c5.promedio_semana(kw))
                 for kw, _dias in c5.semanas],
        plantilla=[modelos.OpcionEvaluado(nc=c.nc, letra=c.letra,
                                          nombre=c.nombre.title())
                   for c in a.plantilla()],
        puestos=[modelos.Puesto(num=p.num, descripcion=p.descripcion)
                 for p in a.puestos()],
        dias_revisados=len(c5.dias_revisados()),
        promedio=c5.promedio(),
        sin_contramedida=[
            modelos.PuntoPendiente(fecha=f, dia=f.day, categoria=cat, numero=item,
                                   texto=nombre_punto(cat, item))
            for f, cat, item in c5.pendientes_sin_contramedida()],
    )


def _celda(c5: CincoS, fecha: dt.date, cat: int, item: int) -> modelos.CeldaCincoS:
    estado, numero = c5.punto(fecha, cat, item)
    return modelos.CeldaCincoS(fecha=fecha, estado=estado.value, contramedida=numero)


@contextmanager
def _abrir(request: Request, tablero_id: str, mes: str, escribir: bool
           ) -> Iterator[tuple[Tablero, CincoS, Asistencia, auth.Usuario]]:
    with sesion_activa(request) as u:
        t = tablero_visible(u, tablero_id)
        anio, numero = a_mes(mes)
        if escribir:
            exigir_captura(t, anio, numero, u)
        cat = catalogo.cargar()
        journal = almacen.Journal(t.tablero_id, anio, numero, u)
        yield (t, CincoS(t.tablero_id, anio, numero, cat, journal),
               Asistencia(t.tablero_id, anio, numero, cat, journal), u)


def _del_mes(c5: CincoS, fecha: dt.date) -> None:
    if fecha not in c5.dias:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "Ese día no pertenece al mes que se está capturando.")


def _existe(cat: int, item: int) -> None:
    if (cat, item) not in PUNTOS:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            "Ese punto no existe en la hoja de verificación.")


def _estado(valor: str) -> Estado:
    try:
        return Estado(valor)
    except ValueError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "Ese resultado no existe en la hoja de 5S.") from None


@router.get("/{mes}")
def ver_cincos(tablero_id: str, mes: str, request: Request) -> modelos.FormatoCincoS:
    with _abrir(request, tablero_id, mes, escribir=False) as (t, c5, a, u):
        return _formato(t, c5, a, u)


@router.put("/{mes}/{fecha}/evaluado")
def fijar_evaluado(tablero_id: str, mes: str, fecha: dt.date,
                   datos: modelos.CapturaEvaluado,
                   request: Request) -> modelos.FormatoCincoS:
    """Qué puesto se revisó y con quién."""
    with _abrir(request, tablero_id, mes, escribir=True) as (t, c5, a, u):
        _del_mes(c5, fecha)
        if datos.nc and datos.nc not in {c.nc for c in a.plantilla(fecha)}:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                                "Esa persona no estaba en la plantilla ese día.")
        if datos.puesto and datos.puesto not in {p.num for p in a.puestos(fecha)}:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                                "Ese puesto no existe en el tablero.")
        c5.fijar_evaluado(fecha, datos.nc, datos.puesto, datos.motivo)
        c5.journal.flush()
        return _formato(t, c5, a, u)


@router.put("/{mes}/{fecha}/punto/{categoria}/{numero}")
def marcar_punto(tablero_id: str, mes: str, fecha: dt.date, categoria: Categoria,
                 numero: Item, datos: modelos.CapturaPuntoCincoS,
                 request: Request) -> modelos.FormatoCincoS:
    """
    El resultado de un punto. «No laborable» y «sin portavoz» cierran los 29:
    marcarlos uno a uno son 29 toques para decir lo mismo, y a mitad de camino
    el día contaría como revisado a medias en el porcentaje del mes.
    """
    with _abrir(request, tablero_id, mes, escribir=True) as (t, c5, a, u):
        _del_mes(c5, fecha)
        _existe(categoria, numero)
        estado = _estado(datos.estado)
        if estado in CIERRAN_DIA:
            c5.cerrar_dia(fecha, estado, datos.motivo)
        else:
            c5.fijar_punto(fecha, categoria, numero, estado, datos.numero, datos.motivo)
        c5.journal.flush()
        return _formato(t, c5, a, u)


@router.put("/{mes}/{fecha}/cerrar")
def cerrar_dia(tablero_id: str, mes: str, fecha: dt.date,
               datos: modelos.CapturaPuntoCincoS,
               request: Request) -> modelos.FormatoCincoS:
    """Los 29 puntos de una vez: día sin producción, portavoz ausente o borrar."""
    with _abrir(request, tablero_id, mes, escribir=True) as (t, c5, a, u):
        _del_mes(c5, fecha)
        estado = _estado(datos.estado)
        if estado is Estado.VACIO:
            c5.limpiar_dia(fecha, datos.motivo)
        elif estado in CIERRAN_DIA:
            c5.cerrar_dia(fecha, estado, datos.motivo)
        else:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "Un día se cierra como no laborable o sin portavoz; los demás "
                "resultados se marcan punto por punto.")
        c5.journal.flush()
        return _formato(t, c5, a, u)


@router.put("/{mes}/revision/{semana}")
def firmar_revision(tablero_id: str, mes: str, semana: Semana,
                    datos: modelos.CapturaRevision,
                    request: Request) -> modelos.FormatoCincoS:
    with _abrir(request, tablero_id, mes, escribir=True) as (t, c5, a, u):
        if semana not in {kw for kw, _ in c5.semanas}:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                                "Esa semana no toca este mes.")
        c5.fijar_revision_gl(semana, datos.revisado_por.strip(), datos.motivo)
        c5.journal.flush()
        return _formato(t, c5, a, u)


@router.post("/{mes}/{fecha}/punto/{categoria}/{numero}/contramedida",
             status_code=status.HTTP_201_CREATED)
def abrir_contramedida(tablero_id: str, mes: str, fecha: dt.date,
                       categoria: Categoria, numero: Item,
                       datos: modelos.DesdeCincoS,
                       request: Request) -> modelos.Contramedida:
    """
    Abre la contramedida del punto y escribe su número en la casilla.

    En la hoja impresa ese número ES el de esta lista: abrirla aquí y anotarlo
    allá son el mismo gesto, pero sin el paso que se olvida.
    """
    from .contramedidas import a_contramedida

    with _abrir(request, tablero_id, mes, escribir=True) as (t, c5, _a, u):
        _del_mes(c5, fecha)
        _existe(categoria, numero)
        estado, ya = c5.punto(fecha, categoria, numero)
        if estado is not Estado.CONTRAMEDIDA:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "Ese punto no está marcado como pendiente de contramedida: la "
                "medida sale del hallazgo, no al revés.")
        if ya is not None:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                f"Ese punto ya tiene la contramedida {ya}. Ábrela en la lista "
                f"para seguirle el rastro.")
        texto = nombre_punto(categoria, numero)
        descripcion = datos.descripcion.strip() or (
            f"5S · {nombre_categoria(categoria)}: {texto} — no cumple el "
            f"{fecha.day} de {dominio.nombre_mes(fecha.month)}")
        lista = contramedidas.Lista(t.tablero_id, fecha.year, catalogo.cargar(),
                                    c5.journal, formato=contramedidas.FORMATO_5S)
        c = lista.abrir_desde_5s(fecha, categoria, numero, descripcion,
                                 u.nombre.title())
        c5.fijar_punto(fecha, categoria, numero, Estado.CONTRAMEDIDA, c.numero)
        c5.journal.flush()
        return a_contramedida(c)
