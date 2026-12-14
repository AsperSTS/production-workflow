"""
Ajustes del tablero: la plantilla del grupo y los puestos de trabajo.

Dos ideas que atraviesan todo el módulo y que vienen del núcleo:

  · **Nada se borra.** Dar de baja cierra la vigencia; lo capturado hasta esa
    fecha se queda intacto, porque el histórico guarda el nombre resuelto y no
    una referencia a la plantilla de hoy.
  · **Corregir no es cambiar.** Un nombre mal tecleado nunca fue el nombre
    bueno, así que la corrección aplica también al pasado y no abre versión.
    Un cambio real —una letra nueva, un puesto que se renombra— sí abre
    versión desde su fecha, y los meses anteriores siguen viéndose como eran.

El alta vive en `plantilla.py`, que es la misma venga de donde venga.
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Request, status

from ..core import administracion, almacen, auth, catalogo, ciclos
from ..core.asistencia import Asistencia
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
from .plantilla import a_colaborador

router = APIRouter(prefix="/api/tableros/{tablero_id}/ajustes", tags=["ajustes"],
                   dependencies=[Depends(exigir_cabecera)])

Nc = Annotated[str, Path(pattern=r"^\d{4,6}$")]
NumPuesto = Annotated[int, Path(ge=1, le=99)]


@contextmanager
def _abrir(request: Request, tablero_id: str, escribir: bool
           ) -> Iterator[tuple[Tablero, Asistencia, auth.Usuario]]:
    with sesion_activa(request) as u:
        t = tablero_visible(u, tablero_id)
        hoy = dt.date.today()
        if escribir:
            exigir_captura(t, hoy.year, hoy.month, u)
        yield t, Asistencia(t.tablero_id, hoy.year, hoy.month, catalogo.cargar(),
                            almacen.Journal(t.tablero_id, hoy.year, hoy.month, u)), u


def _antiguedad(c) -> str:
    """Desde cuándo está, en el formato que se lee en la tabla."""
    return c.vigente_desde or ""


def _plantilla(t: Tablero, a: Asistencia, u: auth.Usuario) -> modelos.PlantillaAjustes:
    hoy = dt.date.today()
    motivo, _ = por_que_no_se_edita(t, hoy.year, hoy.month, u)
    vigentes = {c.nc for c in a.plantilla(hoy)}
    # Quién tiene algo capturado este mes: una baja no le borra las marcas, y
    # saberlo antes evita la pregunta «¿y lo que ya registré?».
    con_marcas = {c.nc for d in a.dias for c in a.plantilla(d)
                  for q in (1, 2, 3, 4) if not a.marca(d, c.nc, q).vacia}

    # `plantilla_historica` trae TODAS las versiones de cada persona; en una
    # lista se leerían como gente repetida. Se queda la última, que es como
    # está hoy, y la baja se ve porque deja de estar vigente.
    ultima: dict[str, object] = {}
    for c in catalogo.cargar().plantilla_historica(t.tablero_id):
        ultima[c.nc] = c

    filas = []
    for c in ultima.values():
        base = a_colaborador(c)
        filas.append(modelos.ColaboradorAjustes(
            **base.model_dump(), vigente=c.nc in vigentes,
            antiguedad=_antiguedad(c), con_capturas=c.nc in con_marcas))

    filas.sort(key=lambda x: (not x.vigente, x.letra or "zzz", x.nombre))
    return modelos.PlantillaAjustes(
        tablero=a_tablero(t), hoy=hoy, editable=not motivo, motivo_no_editable=motivo,
        colaboradores=filas, vigentes=len(vigentes),
        letras_libres=administracion.letras_libres(t.tablero_id, incluir_pv=True))


def _puestos(t: Tablero, a: Asistencia, u: auth.Usuario) -> modelos.PuestosAjustes:
    hoy = dt.date.today()
    motivo, _ = por_que_no_se_edita(t, hoy.year, hoy.month, u)
    cat = catalogo.cargar()
    vigentes = {p.num for p in cat.puestos(t.tablero_id, hoy)}
    d = ciclos.Distribucion(t.tablero_id, cat)
    por_puesto = {p.puesto: p.ciclo_id for p in d.posiciones(hoy)}
    nombres = {x.id: x.nombre for x in d.ciclos(hoy)}

    # Igual que con la plantilla: una fila por puesto, con su versión vigente.
    ultima: dict[int, object] = {}
    for p in cat.puestos_historicos(t.tablero_id):
        ultima[p.num] = p

    filas = [modelos.PuestoAjustes(
        num=p.num, descripcion=p.descripcion, vigente=p.num in vigentes,
        vigente_desde=p.vigente_desde, vigente_hasta=p.vigente_hasta,
        ciclo=nombres.get(por_puesto.get(p.num, ""), ""))
        for p in ultima.values()]
    filas.sort(key=lambda x: (not x.vigente, x.num))

    return modelos.PuestosAjustes(
        tablero=a_tablero(t), hoy=hoy, editable=not motivo, motivo_no_editable=motivo,
        puestos=filas, vigentes=len(vigentes),
        siguiente_numero=administracion.siguiente_num_puesto(t.tablero_id))


def _existe(t: Tablero, nc: str) -> None:
    if not any(c.nc == nc for c in catalogo.cargar().plantilla_historica(t.tablero_id)):
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            "Esa persona no está en la plantilla de este tablero.")


# ------------------------------------------------------------------ plantilla

@router.get("/plantilla")
def ver_plantilla(tablero_id: str, request: Request) -> modelos.PlantillaAjustes:
    with _abrir(request, tablero_id, escribir=False) as (t, a, u):
        return _plantilla(t, a, u)


@router.put("/plantilla/{nc}/baja")
def baja(tablero_id: str, nc: Nc, datos: modelos.BajaColaborador,
         request: Request) -> modelos.PlantillaAjustes:
    """Quita a alguien de la captura. Lo ya registrado se conserva."""
    with _abrir(request, tablero_id, escribir=True) as (t, a, u):
        _existe(t, nc)
        administracion.baja_colaborador(u, t.tablero_id, nc, datos.hasta, datos.motivo)
        catalogo.recargar()
        return _plantilla(t, a, u)


@router.put("/plantilla/{nc}/alta")
def reactivar(tablero_id: str, nc: Nc, datos: modelos.ReactivarColaborador,
              request: Request) -> modelos.PlantillaAjustes:
    """
    Vuelve a la plantilla desde esa fecha.

    El hueco entre la baja y la reactivación se conserva: quien estuvo tres
    meses fuera sigue apareciendo fuera en los reportes de esos meses.
    """
    with _abrir(request, tablero_id, escribir=True) as (t, a, u):
        _existe(t, nc)
        administracion.reactivar_colaborador(u, t.tablero_id, nc, datos.desde,
                                             datos.motivo)
        catalogo.recargar()
        return _plantilla(t, a, u)


@router.put("/plantilla/{nc}")
def corregir(tablero_id: str, nc: Nc, datos: modelos.CorreccionColaborador,
             request: Request) -> modelos.PlantillaAjustes:
    """El nombre o la antigüedad mal capturados. Aplica también al pasado."""
    with _abrir(request, tablero_id, escribir=True) as (t, a, u):
        _existe(t, nc)
        nombre = datos.nombre.strip() or None
        if nombre is None and datos.desde is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                                "No hay nada que corregir: escribe el nombre o la fecha.")
        administracion.corregir_colaborador(u, t.tablero_id, nc, nombre,
                                            datos.desde, datos.motivo)
        catalogo.recargar()
        return _plantilla(t, a, u)


@router.put("/plantilla/{nc}/letra")
def cambiar_letra(tablero_id: str, nc: Nc, datos: modelos.CambioLetra,
                  request: Request) -> modelos.PlantillaAjustes:
    with _abrir(request, tablero_id, escribir=True) as (t, a, u):
        _existe(t, nc)
        letra = datos.letra.strip().upper()
        ocupada = next((c for c in a.plantilla(datos.desde)
                        if c.letra == letra and c.nc != nc), None)
        if ocupada is not None:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                f"La letra {letra} ya es de {ocupada.nombre.title()} en esa fecha.")
        administracion.cambiar_letra(u, t.tablero_id, nc, letra, datos.desde,
                                     datos.motivo)
        catalogo.recargar()
        return _plantilla(t, a, u)


# -------------------------------------------------------------------- puestos

@router.get("/puestos")
def ver_puestos(tablero_id: str, request: Request) -> modelos.PuestosAjustes:
    with _abrir(request, tablero_id, escribir=False) as (t, a, u):
        return _puestos(t, a, u)


@router.post("/puestos", status_code=status.HTTP_201_CREATED)
def alta_puesto(tablero_id: str, datos: modelos.AltaPuesto,
                request: Request) -> modelos.PuestosAjustes:
    """
    Un puesto nuevo, con el hueco libre más bajo.

    Los puestos activos van del 1 al N sin saltos porque así se leen en la
    línea y así se dictan en voz alta; el número lo decide el servidor.
    """
    with _abrir(request, tablero_id, escribir=True) as (t, a, u):
        num = administracion.siguiente_num_puesto(t.tablero_id)
        administracion.alta_puesto(u, t.tablero_id, num, datos.descripcion,
                                   datos.desde, datos.motivo or "Puesto nuevo")
        catalogo.recargar()
        return _puestos(t, a, u)


@router.put("/puestos/{num}")
def cambiar_puesto(tablero_id: str, num: NumPuesto, datos: modelos.CambioPuesto,
                   request: Request) -> modelos.PuestosAjustes:
    """Con fecha, versión nueva; sin fecha, corrección que aplica al pasado."""
    with _abrir(request, tablero_id, escribir=True) as (t, a, u):
        if not any(p.num == num for p in catalogo.cargar().puestos_historicos(t.tablero_id)):
            raise HTTPException(status.HTTP_404_NOT_FOUND,
                                f"No existe el puesto {num} en este tablero.")
        if datos.desde:
            administracion.renombrar_puesto(u, t.tablero_id, num, datos.descripcion,
                                            datos.desde, datos.motivo)
        else:
            administracion.corregir_puesto(u, t.tablero_id, num, datos.descripcion,
                                           datos.motivo)
        catalogo.recargar()
        return _puestos(t, a, u)


@router.put("/puestos/{num}/retiro")
def retirar_puesto(tablero_id: str, num: NumPuesto, datos: modelos.RetiroPuesto,
                   request: Request) -> modelos.PuestosAjustes:
    with _abrir(request, tablero_id, escribir=True) as (t, a, u):
        if num not in {p.num for p in catalogo.cargar().puestos(t.tablero_id)}:
            raise HTTPException(status.HTTP_404_NOT_FOUND,
                                f"El puesto {num} no está en servicio.")
        administracion.retirar_puesto(u, t.tablero_id, num, datos.hasta, datos.motivo)
        catalogo.recargar()
        return _puestos(t, a, u)


@router.put("/puestos/{num}/reactivar")
def reactivar_puesto(tablero_id: str, num: NumPuesto,
                     datos: modelos.ReactivarColaborador,
                     request: Request) -> modelos.PuestosAjustes:
    """
    Vuelve al servicio con un número NUEVO, al final de la lista.

    No recupera el suyo: si el hueco ya lo ocupa otro puesto, devolvérselo
    pondría dos puestos distintos con el mismo número a la vez y
    `asistencia[puesto] = 3` dejaría de significar una sola cosa.
    """
    with _abrir(request, tablero_id, escribir=True) as (t, a, u):
        destino = administracion.reactivar_puesto(u, t.tablero_id, num, datos.desde,
                                                  datos.motivo)
        if not destino:
            raise HTTPException(status.HTTP_404_NOT_FOUND,
                                f"No hay ningún puesto {num} retirado que reactivar.")
        catalogo.recargar()
        return _puestos(t, a, u)
