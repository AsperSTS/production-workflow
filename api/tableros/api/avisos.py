"""
Avisos de cambio: qué se modificó en la línea, cuándo y a quién preguntarle.

Lista anual con numeración corrida, como las contramedidas. Dos reglas que no
son de formulario sino del taller:

  · Eliminar NO borra. El aviso queda con estado Eliminado, su motivo y quién
    lo retiró. Un cambio que se anunció y luego se deshizo es historia de la
    línea, no basura.
  · Pasados dos días, el aviso se congela. Se anunció y la gente actuó en
    consecuencia; reescribirlo después cambiaría lo anunciado sin que se note.
    El administrador sigue pudiendo, que para eso está.
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Request, status

from ..core import almacen, auth, avisos as nucleo, catalogo, dominio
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

router = APIRouter(prefix="/api/tableros/{tablero_id}/avisos", tags=["avisos"],
                   dependencies=[Depends(exigir_cabecera)])

Anio = Annotated[int, Path(ge=dominio.ANIO_INICIO, le=dominio.ANIO_FIN)]
Numero = Annotated[int, Path(ge=1, le=9999)]

# Cuánto tiempo sigue abierto un aviso para quien no es administrador.
DIAS_ABIERTO = 2


def _abierto(a: nucleo.Aviso, u: auth.Usuario) -> bool:
    if u.rol == "ADMIN":
        return True
    try:
        anunciado = dt.date.fromisoformat(a.fecha)
    except (ValueError, TypeError):
        return True
    return (dt.date.today() - anunciado).days <= DIAS_ABIERTO


def a_aviso(a: nucleo.Aviso, u: auth.Usuario) -> modelos.AvisoCambio:
    return modelos.AvisoCambio(
        numero=a.numero, fecha=a.fecha, puesto=a.puesto, descripcion=a.descripcion,
        informacion=a.informacion, contacto=a.contacto, estado=a.estado,
        estado_texto=a.estado_texto, vigente=a.vigente, motivo_baja=a.motivo_baja,
        falta=a.faltantes(), abierto=_abierto(a, u))


def _lista(t: Tablero, anio: int, u: auth.Usuario) -> nucleo.ListaAvisos:
    # El journal es del mes en curso: la lista escribe en su propio archivo
    # anual y solo lo usa para saber quién firma.
    hoy = dt.date.today()
    journal = almacen.Journal(t.tablero_id, hoy.year, hoy.month, u)
    return nucleo.ListaAvisos(t.tablero_id, anio, catalogo.cargar(), journal)


def _respuesta(t: Tablero, lista: nucleo.ListaAvisos,
               u: auth.Usuario) -> modelos.ListaAvisosCambio:
    hoy = dt.date.today()
    motivo, _ = por_que_no_se_edita(t, hoy.year, hoy.month, u)
    return modelos.ListaAvisosCambio(
        tablero=a_tablero(t), anio=lista.anio,
        editable=not motivo, motivo_no_editable=motivo,
        dias_abierto=DIAS_ABIERTO,
        avisos=[a_aviso(a, u) for a in lista.todos()],
        vigentes=len(lista.vigentes()), incompletos=len(lista.incompletos()))


@contextmanager
def _abrir(request: Request, tablero_id: str, anio: int, escribir: bool
           ) -> Iterator[tuple[Tablero, nucleo.ListaAvisos, auth.Usuario]]:
    with sesion_activa(request) as u:
        t = tablero_visible(u, tablero_id)
        if escribir:
            hoy = dt.date.today()
            exigir_captura(t, hoy.year, hoy.month, u)
        yield t, _lista(t, anio, u), u


def _aplicar(a: nucleo.Aviso, datos: modelos.DatosAviso) -> None:
    a.fecha = datos.fecha.isoformat()
    a.puesto = datos.puesto.strip()
    a.descripcion = datos.descripcion.strip()
    a.informacion = datos.informacion.strip()
    a.contacto = datos.contacto.strip()


@router.get("/{anio}")
def ver_lista(tablero_id: str, anio: Anio,
              request: Request) -> modelos.ListaAvisosCambio:
    with _abrir(request, tablero_id, anio, escribir=False) as (t, lista, u):
        return _respuesta(t, lista, u)


@router.post("/{anio}", status_code=status.HTTP_201_CREATED)
def anunciar(tablero_id: str, anio: Anio, datos: modelos.DatosAviso,
             request: Request) -> modelos.ListaAvisosCambio:
    with _abrir(request, tablero_id, anio, escribir=True) as (t, lista, u):
        if datos.fecha.year != anio:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                                f"Esa fecha no es de {anio}: cada año lleva su lista.")
        a = lista.nuevo(datos.fecha)
        _aplicar(a, datos)
        lista.guardar(a, datos.motivo or "Aviso de cambio nuevo")
        return _respuesta(t, lista, u)


@router.put("/{anio}/{numero}")
def corregir(tablero_id: str, anio: Anio, numero: Numero,
             datos: modelos.DatosAviso,
             request: Request) -> modelos.ListaAvisosCambio:
    with _abrir(request, tablero_id, anio, escribir=True) as (t, lista, u):
        a = lista.get(numero)
        if a is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND,
                                f"No existe el aviso {numero} de {anio}.")
        if not _abierto(a, u):
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                f"El aviso {numero} es del {a.fecha} y ya pasaron más de "
                f"{DIAS_ABIERTO} días. Un aviso de cambio se anuncia y la gente "
                f"actúa en consecuencia; cambiarlo ahora modificaría lo anunciado "
                f"sin que se note. Para corregirlo hace falta administración.")
        if datos.fecha.year != anio:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                                f"Esa fecha no es de {anio}: cada año lleva su lista.")
        _aplicar(a, datos)
        lista.guardar(a, datos.motivo)
        return _respuesta(t, lista, u)


@router.put("/{anio}/{numero}/estado")
def cambiar_estado(tablero_id: str, anio: Anio, numero: Numero,
                   datos: modelos.EstadoAviso,
                   request: Request) -> modelos.ListaAvisosCambio:
    """Retira el aviso de la lista de trabajo, o lo devuelve. Nunca borra."""
    with _abrir(request, tablero_id, anio, escribir=True) as (t, lista, u):
        if lista.get(numero) is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND,
                                f"No existe el aviso {numero} de {anio}.")
        if datos.estado == nucleo.ELIMINADO:
            ok, mensaje = lista.eliminar(numero, datos.motivo)
        else:
            ok, mensaje = lista.restaurar(numero, datos.motivo)
        if not ok:
            raise HTTPException(status.HTTP_409_CONFLICT, mensaje)
        return _respuesta(t, lista, u)
