"""
Listas de contramedidas del grupo.

Hay una por formato —metas, evaluación de rutina y 5S—, con su propia numeración,
igual que las hojas del tablero de papel: el número escrito en una celda de rutina
apunta a la lista de rutina.

Son ANUALES: una contramedida abierta en julio se cierra en septiembre, así que
la numeración corre todo el año. Y nada se borra: cancelar es un estatus, que
es lo que pide auditoría.
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, status

from ..core import almacen, auth, catalogo, contramedidas as nucleo, dominio
from ..core.catalogo import Tablero
from . import modelos
from .base import (
    a_tablero,
    exigir_cabecera,
    exigir_captura,
    por_que_no_se_edita,
    sesion_activa,
    tablero_visible,
)

router = APIRouter(prefix="/api/tableros/{tablero_id}/contramedidas",
                   tags=["contramedidas"], dependencies=[Depends(exigir_cabecera)])

Anio = Annotated[int, Path(ge=dominio.ANIO_INICIO, le=dominio.ANIO_FIN)]
Formato = Annotated[str, Query(pattern=r"^(metas|rutina|cincos)$")]
Numero = Annotated[int, Path(ge=1, le=9999)]


def a_contramedida(c: nucleo.Contramedida) -> modelos.Contramedida:
    return modelos.Contramedida(
        numero=c.numero, fecha=c.fecha, descripcion=c.descripcion,
        hallado_por=c.hallado_por, accion_correctiva=c.accion_correctiva,
        responsable=c.responsable, fecha_meta=c.fecha_meta, estatus=c.estatus,
        estatus_texto=c.estatus_texto, abierta=c.abierta, vencida=c.vencida,
        origen=c.origen, falta=c.completa())


def _lista(t: Tablero, anio: int, formato: str, u: auth.Usuario) -> nucleo.Lista:
    # El journal es de este mes: la lista escribe en su propio archivo anual y
    # solo lo usa para saber quién firma.
    hoy = dt.date.today()
    journal = almacen.Journal(t.tablero_id, hoy.year, hoy.month, u)
    return nucleo.Lista(t.tablero_id, anio, catalogo.cargar(), journal, formato=formato)


def _respuesta(t: Tablero, lista: nucleo.Lista, u: auth.Usuario) -> modelos.ListaContramedidas:
    hoy = dt.date.today()
    motivo, _ = por_que_no_se_edita(t, hoy.year, hoy.month, u)
    return modelos.ListaContramedidas(
        tablero=a_tablero(t), anio=lista.anio, formato=lista.formato,
        titulo=lista.titulo, editable=not motivo, motivo_no_editable=motivo,
        contramedidas=[a_contramedida(c) for c in lista.todas()],
        abiertas=len(lista.abiertas()), vencidas=len(lista.vencidas()),
        estatus=[modelos.EstatusContramedida(numero=e, texto=nucleo.ESTATUS[e])
                 for e in nucleo.ORDEN_ESTATUS])


@contextmanager
def _abrir(request: Request, tablero_id: str, anio: int, formato: str,
           escribir: bool) -> Iterator[tuple[Tablero, nucleo.Lista, auth.Usuario]]:
    with sesion_activa(request) as u:
        t = tablero_visible(u, tablero_id)
        if escribir:
            hoy = dt.date.today()
            exigir_captura(t, hoy.year, hoy.month, u)
        yield t, _lista(t, anio, formato, u), u


@router.get("/{anio}")
def ver_lista(tablero_id: str, anio: Anio, request: Request,
              formato: Formato = "metas") -> modelos.ListaContramedidas:
    with _abrir(request, tablero_id, anio, formato, escribir=False) as (t, lista, u):
        return _respuesta(t, lista, u)


@router.post("/{anio}", status_code=status.HTTP_201_CREATED)
def abrir(tablero_id: str, anio: Anio, datos: modelos.DatosContramedida,
          request: Request, formato: Formato = "metas") -> modelos.ListaContramedidas:
    """Una contramedida a mano, sin hallazgo previo de un formato."""
    with _abrir(request, tablero_id, anio, formato, escribir=True) as (t, lista, u):
        c = nucleo.Contramedida(numero=lista.siguiente_numero(),
                                hallado_por=u.nombre.title())
        _aplicar(c, datos)
        lista.guardar(c, datos.motivo or "Registro manual")
        return _respuesta(t, lista, u)


@router.put("/{anio}/{numero}")
def actualizar(tablero_id: str, anio: Anio, numero: Numero,
               datos: modelos.DatosContramedida, request: Request,
               formato: Formato = "metas") -> modelos.ListaContramedidas:
    with _abrir(request, tablero_id, anio, formato, escribir=True) as (t, lista, u):
        c = lista.get(numero)
        if c is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND,
                                f"No existe la contramedida {numero} de {anio}.")
        _aplicar(c, datos)
        lista.guardar(c, datos.motivo)
        return _respuesta(t, lista, u)


def _aplicar(c: nucleo.Contramedida, datos: modelos.DatosContramedida) -> None:
    c.fecha = datos.fecha.isoformat()
    c.descripcion = datos.descripcion.strip()
    c.hallado_por = datos.hallado_por.strip() or c.hallado_por
    c.accion_correctiva = datos.accion_correctiva.strip()
    c.responsable = datos.responsable.strip()
    c.fecha_meta = datos.fecha_meta.isoformat() if datos.fecha_meta else ""
    c.estatus = datos.estatus
