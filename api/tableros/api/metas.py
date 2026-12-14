"""
Formato de metas del grupo (M/G-4M42).

Cuatro metas con seguimiento diario por semana, seguridad diaria y los dos
seguimientos semanales. Toda la hoja usa la misma señalética: cumplida, no
cumplida y no laborable.

Una meta no cumplida abre contramedida: en el papel se marca el rojo y ahí
queda, y eso es justo lo que la auditoría no acepta.
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Request, status

from ..core import almacen, auth, catalogo, contramedidas, dominio
from ..core.catalogo import Tablero
from ..core.metas import NUM_METAS, SEGUIMIENTOS, Estado, Metas, parse_estado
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

router = APIRouter(prefix="/api/tableros/{tablero_id}/metas", tags=["metas"],
                   dependencies=[Depends(exigir_cabecera)])

Numero = Annotated[int, Path(ge=1, le=NUM_METAS)]
Semana = Annotated[int, Path(ge=1, le=53)]

TITULO_SEGURIDAD = (
    "Visita al servicio médico por causa del proceso (se cuenta con reporte de "
    "atención médica, incidente o accidente, por parte del servicio médico)")


def _semanas(m: Metas, leer) -> list[modelos.SemanaMetas]:
    return [modelos.SemanaMetas(semana=kw, dias=[
        modelos.DiaSemana(
            fecha=d, dia=d.day, dia_semana=dominio.DIAS_CORTOS[d.weekday()],
            del_mes=m.del_mes(d), estado=leer(d).value if m.del_mes(d) else "")
        for d in dias])
        for kw, dias in m.semanas]


def _bloque_meta(m: Metas, numero: int) -> modelos.BloqueDiario:
    meta = m.meta(numero)
    cumplidos, no_cumplidos, no_laborables = m.resumen_meta(numero)
    return modelos.BloqueDiario(
        clave=f"meta|{numero}", titulo=f"Meta {numero}", descripcion=meta.descripcion,
        semanas=_semanas(m, lambda d: m.dia_meta(numero, d)),
        cumplidos=cumplidos, no_cumplidos=no_cumplidos, no_laborables=no_laborables,
        cumplimiento=m.cumplimiento(numero))


def _formato(t: Tablero, m: Metas, u: auth.Usuario) -> modelos.FormatoMetas:
    motivo, solo_lectura = por_que_no_se_edita(t, m.anio, m.mes, u)
    sin_evento, con_evento, no_laborables = m.resumen_seguridad()
    return modelos.FormatoMetas(
        tablero=a_tablero(t),
        mes=modelos.Mes(anio=m.anio, mes=m.mes, nombre=dominio.nombre_mes(m.mes)),
        hoy=dt.date.today(),
        editable=not motivo, motivo_no_editable=motivo, solo_lectura=solo_lectura,
        metas=[_bloque_meta(m, i) for i in range(1, NUM_METAS + 1)],
        seguridad=modelos.BloqueDiario(
            clave="seguridad", titulo="Seguridad", descripcion=TITULO_SEGURIDAD,
            semanas=_semanas(m, m.dia_seguridad),
            cumplidos=sin_evento, no_cumplidos=con_evento, no_laborables=no_laborables,
            cumplimiento=None),
        semanales=[modelos.BloqueSemanal(
            clave=clave, titulo=titulo,
            semanas=[modelos.SemanaSeguimiento(semana=kw, estado=m.semanal(clave, kw).value)
                     for kw, _ in m.semanas])
            for clave, titulo in SEGUIMIENTOS.items()],
        dias_sin_registrar=m.dias_sin_registrar(),
    )


@contextmanager
def _abrir(request: Request, tablero_id: str, mes: str,
           escribir: bool) -> Iterator[tuple[Tablero, Metas, auth.Usuario]]:
    with sesion_activa(request) as u:
        t = tablero_visible(u, tablero_id)
        anio, numero = a_mes(mes)
        if escribir:
            exigir_captura(t, anio, numero, u)
        yield t, Metas(t.tablero_id, anio, numero, catalogo.cargar(),
                       almacen.Journal(t.tablero_id, anio, numero, u)), u


def _estado_del_bloque(m: Metas, bloque: str, fecha: dt.date) -> Estado:
    """«Meta 3» o «Seguridad» → lo que está marcado ese día."""
    if bloque == "Seguridad":
        return m.dia_seguridad(fecha)
    numero = bloque.removeprefix("Meta ").strip()
    if numero.isdigit() and 1 <= int(numero) <= NUM_METAS:
        return m.dia_meta(int(numero), fecha)
    raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                        "Ese bloque no existe en el formato de metas.")


def _dia_del_mes(m: Metas, fecha: dt.date) -> None:
    if not m.del_mes(fecha):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "Ese día no pertenece al mes que se está capturando.")


@router.get("/{mes}")
def ver_metas(tablero_id: str, mes: str, request: Request) -> modelos.FormatoMetas:
    with _abrir(request, tablero_id, mes, escribir=False) as (t, m, u):
        return _formato(t, m, u)


@router.put("/{mes}/meta/{numero}")
def definir(tablero_id: str, mes: str, numero: Numero, datos: modelos.DefinicionMeta,
            request: Request) -> modelos.FormatoMetas:
    """La descripción de la meta. La frecuencia es siempre diaria."""
    with _abrir(request, tablero_id, mes, escribir=True) as (t, m, u):
        m.definir_meta(numero, datos.descripcion, "Diaria", datos.motivo)
        m.journal.flush()
        return _formato(t, m, u)


@router.put("/{mes}/meta/{numero}/{fecha}")
def marcar_dia(tablero_id: str, mes: str, numero: Numero, fecha: dt.date,
               datos: modelos.CapturaEstado, request: Request) -> modelos.FormatoMetas:
    with _abrir(request, tablero_id, mes, escribir=True) as (t, m, u):
        _dia_del_mes(m, fecha)
        m.fijar_dia_meta(numero, fecha, parse_estado(datos.estado), datos.motivo)
        m.journal.flush()
        return _formato(t, m, u)


@router.put("/{mes}/seguridad/{fecha}")
def marcar_seguridad(tablero_id: str, mes: str, fecha: dt.date,
                     datos: modelos.CapturaEstado, request: Request) -> modelos.FormatoMetas:
    with _abrir(request, tablero_id, mes, escribir=True) as (t, m, u):
        _dia_del_mes(m, fecha)
        m.fijar_dia_seguridad(fecha, parse_estado(datos.estado), datos.motivo)
        m.journal.flush()
        return _formato(t, m, u)


@router.put("/{mes}/semanal/{clave}/{semana}")
def marcar_semana(tablero_id: str, mes: str, clave: str, semana: Semana,
                  datos: modelos.CapturaEstado, request: Request) -> modelos.FormatoMetas:
    with _abrir(request, tablero_id, mes, escribir=True) as (t, m, u):
        if clave not in SEGUIMIENTOS:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Ese seguimiento no existe.")
        if semana not in {kw for kw, _ in m.semanas}:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                                "Esa semana no toca este mes.")
        m.fijar_semanal(clave, semana, parse_estado(datos.estado), datos.motivo)
        m.journal.flush()
        return _formato(t, m, u)


@router.post("/{mes}/contramedida", status_code=status.HTTP_201_CREATED)
def abrir_contramedida(tablero_id: str, mes: str, datos: modelos.DesdeMeta,
                       request: Request) -> modelos.Contramedida:
    """
    Abre la contramedida de una meta no cumplida, numerada en la lista anual
    del formato de metas y ligada a ese día.
    """
    from .contramedidas import a_contramedida

    with _abrir(request, tablero_id, mes, escribir=True) as (t, m, u):
        _dia_del_mes(m, datos.fecha)
        if _estado_del_bloque(m, datos.bloque, datos.fecha) is not Estado.NO_CUMPLIDA:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "Ese día no está marcado como no cumplido: la contramedida sale de "
                "un incumplimiento, no al revés.")
        lista = contramedidas.Lista(t.tablero_id, datos.fecha.year, catalogo.cargar(),
                                    m.journal, formato=contramedidas.FORMATO_METAS)
        c = lista.abrir_desde_metas(datos.fecha, datos.bloque, datos.descripcion,
                                    u.nombre.title())
        m.journal.flush()
        return a_contramedida(c)
