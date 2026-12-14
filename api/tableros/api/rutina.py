"""
Evaluación de rutina (hoja de operación estándar), formato M/G-4M42.

Cada día el portavoz evalúa a un colaborador en un puesto contra ocho puntos de
revisión. Dos cosas que el papel no puede garantizar y aquí sí:

  · El total de puntos conformes se calcula. En el impreso se suma a mano y se
    equivoca; aquí no hay dónde escribirlo mal.
  · Un punto no conforme sin contramedida queda listado como pendiente hasta
    que se abre. Es el hallazgo de auditoría más repetido del formato.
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
from ..core.rutina import CIERRAN_DIA, NUM_PUNTOS, PUNTOS, Estado, Rutina, parse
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

router = APIRouter(prefix="/api/tableros/{tablero_id}/rutina", tags=["rutina"],
                   dependencies=[Depends(exigir_cabecera)])

Punto = Annotated[int, Path(ge=1, le=NUM_PUNTOS)]
Semana = Annotated[int, Path(ge=1, le=53)]


def _punto(numero: int) -> modelos.PuntoRutina:
    titulo, ok, nok = PUNTOS[numero]
    return modelos.PuntoRutina(numero=numero, titulo=titulo, conforme=ok, no_conforme=nok)


def _dia(h: Rutina, a: Asistencia, fecha: dt.date) -> modelos.DiaRutina:
    ev = h.evaluacion(fecha)
    persona = next((c for c in a.plantilla(fecha) if c.nc == ev.colaborador_nc), None)
    return modelos.DiaRutina(
        fecha=fecha, dia=fecha.day, dia_semana=dominio.DIAS_CORTOS[fecha.weekday()],
        semana=dominio.kw(fecha), es_domingo=dominio.es_domingo(fecha),
        colaborador_nc=ev.colaborador_nc,
        colaborador=persona.nombre.title() if persona else "",
        puesto=ev.puesto,
        puesto_descripcion=(a.catalogo.puesto_desc(h.tablero_id, ev.puesto, fecha)
                            if ev.puesto else ""),
        evaluado=ev.evaluado, cerrado=ev.cerrado,
        conformes=ev.conformes if ev.evaluado and not ev.cerrado else None,
        total_texto=ev.total_texto)


def _formato(t: Tablero, h: Rutina, a: Asistencia, u: auth.Usuario) -> modelos.FormatoRutina:
    motivo, solo_lectura = por_que_no_se_edita(t, h.anio, h.mes, u)
    return modelos.FormatoRutina(
        tablero=a_tablero(t),
        mes=modelos.Mes(anio=h.anio, mes=h.mes, nombre=dominio.nombre_mes(h.mes)),
        hoy=dt.date.today(),
        editable=not motivo, motivo_no_editable=motivo, solo_lectura=solo_lectura,
        dias=[_dia(h, a, d) for d in h.dias],
        filas=[modelos.FilaRutina(punto=_punto(n), celdas=[
            modelos.CeldaRutina(fecha=d, estado=h.punto(d, n).value,
                             contramedida=h.contramedida_de(d, n))
            for d in h.dias])
            for n in range(1, NUM_PUNTOS + 1)],
        semanas=[modelos.SemanaRevision(semana=kw, revisado_por=h.revisado_por_gl(kw))
                 for kw, _ in h.semanas],
        plantilla=[modelos.OpcionEvaluado(nc=c.nc, letra=c.letra,
                                          nombre=c.nombre.title())
                   for c in a.plantilla()],
        puestos=[modelos.Puesto(num=p.num, descripcion=p.descripcion)
                 for p in a.puestos()],
        dias_evaluados=len(h.dias_evaluados()),
        promedio=h.promedio(),
        sin_contramedida=[
            modelos.PuntoSinContramedida(fecha=f, dia=f.day, punto=p,
                                         titulo=PUNTOS[p][0])
            for f, p in h.sin_contramedida()],
    )


@contextmanager
def _abrir(request: Request, tablero_id: str, mes: str, escribir: bool
           ) -> Iterator[tuple[Tablero, Rutina, Asistencia, auth.Usuario]]:
    """La evaluación de ese mes. Si `escribir`, exige poder capturar."""
    with sesion_activa(request) as u:
        t = tablero_visible(u, tablero_id)
        anio, numero = a_mes(mes)
        if escribir:
            exigir_captura(t, anio, numero, u)
        cat = catalogo.cargar()
        journal = almacen.Journal(t.tablero_id, anio, numero, u)
        # La plantilla y los puestos salen de la misma vista del mes que usa la
        # captura del día: quien no está en el tablero no se puede evaluar.
        yield (t, Rutina(t.tablero_id, anio, numero, cat, journal),
               Asistencia(t.tablero_id, anio, numero, cat, journal), u)


def _del_mes(h: Rutina, fecha: dt.date) -> None:
    if fecha not in h.dias:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "Ese día no pertenece al mes que se está capturando.")


def _estado(valor: str) -> Estado:
    estado = parse(valor)
    if estado is Estado.VACIO and valor:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "Ese resultado no existe en la lista de revisión.")
    return estado


@router.get("/{mes}")
def ver_rutina(tablero_id: str, mes: str, request: Request) -> modelos.FormatoRutina:
    with _abrir(request, tablero_id, mes, escribir=False) as (t, h, a, u):
        return _formato(t, h, a, u)


@router.put("/{mes}/{fecha}/evaluado")
def fijar_evaluado(tablero_id: str, mes: str, fecha: dt.date,
                   datos: modelos.CapturaEvaluado,
                   request: Request) -> modelos.FormatoRutina:
    """A quién se evaluó ese día y en qué puesto."""
    with _abrir(request, tablero_id, mes, escribir=True) as (t, h, a, u):
        _del_mes(h, fecha)
        if datos.nc and datos.nc not in {c.nc for c in a.plantilla(fecha)}:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                                "Esa persona no estaba en la plantilla ese día.")
        if datos.puesto and datos.puesto not in {p.num for p in a.puestos(fecha)}:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                                "Ese puesto no existe en el tablero.")
        h.fijar_evaluado(fecha, datos.nc, datos.puesto, datos.motivo)
        h.journal.flush()
        return _formato(t, h, a, u)


@router.put("/{mes}/{fecha}/punto/{numero}")
def marcar_punto(tablero_id: str, mes: str, fecha: dt.date, numero: Punto,
                 datos: modelos.CapturaPunto,
                 request: Request) -> modelos.FormatoRutina:
    """
    El resultado de un punto. «No laborable» y «sin portavoz» cierran el día
    entero: en el formato no se evalúa medio día.
    """
    with _abrir(request, tablero_id, mes, escribir=True) as (t, h, a, u):
        _del_mes(h, fecha)
        estado = _estado(datos.estado)
        if estado in CIERRAN_DIA:
            h.cerrar_dia(fecha, estado, datos.motivo)
        else:
            h.fijar_punto(fecha, numero, estado, datos.motivo)
        h.journal.flush()
        return _formato(t, h, a, u)


@router.put("/{mes}/{fecha}/cerrar")
def cerrar_dia(tablero_id: str, mes: str, fecha: dt.date,
               datos: modelos.CapturaPunto,
               request: Request) -> modelos.FormatoRutina:
    """Los ocho puntos de una vez: día sin producción, portavoz ausente o borrar."""
    with _abrir(request, tablero_id, mes, escribir=True) as (t, h, a, u):
        _del_mes(h, fecha)
        estado = _estado(datos.estado)
        if estado not in (*CIERRAN_DIA, Estado.VACIO):
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "Un día se cierra como no laborable o sin portavoz; los demás "
                "resultados se marcan punto por punto.")
        h.cerrar_dia(fecha, estado, datos.motivo)
        h.journal.flush()
        return _formato(t, h, a, u)


@router.put("/{mes}/revision/{semana}")
def firmar_revision(tablero_id: str, mes: str, semana: Semana,
                    datos: modelos.CapturaRevision,
                    request: Request) -> modelos.FormatoRutina:
    """La revisión semanal del líder de grupo, que en el papel es una firma."""
    with _abrir(request, tablero_id, mes, escribir=True) as (t, h, a, u):
        if semana not in {kw for kw, _ in h.semanas}:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                                "Esa semana no toca este mes.")
        h.fijar_revision_gl(semana, datos.revisado_por.strip(), datos.motivo)
        h.journal.flush()
        return _formato(t, h, a, u)


@router.post("/{mes}/{fecha}/punto/{numero}/contramedida",
             status_code=status.HTTP_201_CREATED)
def abrir_contramedida(tablero_id: str, mes: str, fecha: dt.date, numero: Punto,
                       datos: modelos.DesdeRutina,
                       request: Request) -> modelos.Contramedida:
    """
    Abre la contramedida de un punto no conforme y escribe su número en la
    celda, que es el gesto que el portavoz hace con el lápiz sobre el impreso.
    """
    from .contramedidas import a_contramedida

    with _abrir(request, tablero_id, mes, escribir=True) as (t, h, _a, u):
        _del_mes(h, fecha)
        if h.punto(fecha, numero) is not Estado.NO_CONFORME:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "Ese punto no está marcado como no conforme: la contramedida "
                "sale del hallazgo, no al revés.")
        ya = h.contramedida_de(fecha, numero)
        if ya is not None:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                f"Ese punto ya tiene la contramedida {ya}. Ábrela en la lista "
                f"para seguirle el rastro.")
        titulo = PUNTOS[numero][0]
        descripcion = datos.descripcion.strip() or (
            f"{titulo} — no conforme en la evaluación del {fecha.day} de "
            f"{dominio.nombre_mes(fecha.month)}")
        lista = contramedidas.Lista(t.tablero_id, fecha.year, catalogo.cargar(),
                                    h.journal, formato=contramedidas.FORMATO_RUTINA)
        c = lista.abrir_desde_rutina(fecha, numero, descripcion, u.nombre.title())
        h.fijar_contramedida(fecha, numero, c.numero)
        h.journal.flush()
        return a_contramedida(c)
