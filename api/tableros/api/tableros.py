"""Tableros visibles, presencia (quién está dentro) y catálogos de la planta."""
from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException, Request, status

from .. import bd
from ..core import auth, candado, catalogo, catalogos_fijos, configuracion, dominio, sesiones
from ..core.dominio import CODIGOS, ETIQUETAS, EXPLICACIONES, NIVEL_CORTO, NIVELES, Tipo
from . import modelos
from .base import (
    a_tablero,
    exigir_cabecera,
    meses,
    origen_de,
    sesion_activa,
    tablero_visible,
)

router = APIRouter(prefix="/api", tags=["tableros"], dependencies=[Depends(exigir_cabecera)])


def a_turno(t: configuracion.Turno | None) -> modelos.Turno | None:
    if t is None:
        return None
    return modelos.Turno(
        numero=t.numero, nombre=t.nombre, horario=t.horario, comida=t.horario_comida,
        cruza_medianoche=t.cruza_medianoche,
        cuadrantes=[modelos.CuadranteTurno(cuadrante=q, rango=t.rango_cuadrante(q))
                    for q in dominio.CUADRANTES])


@router.get("/salud", tags=["servidor"])
def salud(request: Request) -> modelos.Mensaje:
    """Para el monitoreo: la API responde y llega a la base."""
    import sqlalchemy as sa
    with bd.unidad_de_trabajo(origen=origen_de(request)):
        bd.conexion().execute(sa.text("select 1"))
    return modelos.Mensaje(mensaje=f"{configuracion.APP_NOMBRE} {configuracion.APP_VERSION}")


@router.get("/tableros")
def mis_tableros(request: Request) -> list[modelos.Tablero]:
    with sesion_activa(request) as u:
        return [a_tablero(t) for t in auth.tableros_visibles(u, catalogo.cargar())]


@router.get("/tableros/{tablero_id}")
def tablero(tablero_id: str, request: Request) -> modelos.TableroDetalle:
    with sesion_activa(request) as u:
        t = tablero_visible(u, tablero_id)
        return modelos.TableroDetalle(**a_tablero(t).model_dump(),
                                      gerente=auth.gerente_de(t), meses=meses(),
                                      hoy=dt.date.today())


@router.post("/tableros/{tablero_id}/presencia")
def entrar_al_tablero(tablero_id: str, request: Request) -> modelos.Presencia:
    """
    Abre o renueva la presencia en el tablero. El frontend la llama al entrar y
    cada 30 s: si deja de llamarla, a los 150 s el tablero queda libre.
    """
    error: HTTPException | None = None
    with sesion_activa(request) as u:
        t = tablero_visible(u, tablero_id)
        permitido, aviso, solo_lectura = sesiones.abrir(t.tablero_id, u)
        if not permitido:
            error = HTTPException(status.HTTP_409_CONFLICT, aviso)
        dentro = [modelos.PersonaDentro(nc=s.nc, nombre=s.nombre, rol=s.rol,
                                        antiguedad=s.antiguedad)
                  for s in sesiones.activas(t.tablero_id) if s.nc != u.nc]
    if error is not None:
        raise error
    return modelos.Presencia(solo_lectura=solo_lectura, aviso=aviso, tambien_dentro=dentro)


@router.delete("/tableros/{tablero_id}/presencia", status_code=status.HTTP_204_NO_CONTENT)
def salir_del_tablero(tablero_id: str, request: Request) -> None:
    with sesion_activa(request) as u:
        t = tablero_visible(u, tablero_id)
        sesiones.cerrar(t.tablero_id, u)


@router.get("/tableros/{tablero_id}/autorizadores")
def autorizadores(tablero_id: str, request: Request) -> list[modelos.Persona]:
    """A quién se le puede pedir que autorice una corrección en este tablero."""
    with sesion_activa(request) as u:
        t = tablero_visible(u, tablero_id)
        return [modelos.Persona(**p) for p in candado.autorizadores(t)]


@router.get("/turnos")
def turnos(request: Request) -> list[modelos.Turno]:
    with sesion_activa(request):
        return [a_turno(t) for _n, t in sorted(configuracion.cargar_turnos().items())]


@router.get("/grupos")
def grupos(request: Request) -> list[str]:
    """
    Los grupos conocidos, para sugerir a dónde se prestó a alguien.

    Es una sugerencia y no una lista cerrada: los grupos nacen y se fusionan
    más rápido de lo que se actualiza cualquier catálogo.
    """
    with sesion_activa(request):
        return catalogos_fijos.grupos()


@router.get("/leyenda")
def leyenda() -> modelos.Leyenda:
    """Los códigos del formato M/G-4M42 y los niveles de la matriz, tal cual el papel."""
    marcas = [
        modelos.CodigoMarca(codigo="#", tipo=Tipo.PUESTO.value, nombre="Titular del puesto",
                            explicacion=EXPLICACIONES[Tipo.PUESTO]),
        modelos.CodigoMarca(codigo="E#", tipo=Tipo.ENTRENAMIENTO.value,
                            nombre="Entrenamiento en el puesto",
                            explicacion=EXPLICACIONES[Tipo.ENTRENAMIENTO]),
    ] + [
        modelos.CodigoMarca(codigo=codigo, tipo=tipo.value, nombre=ETIQUETAS[tipo],
                            explicacion=EXPLICACIONES.get(tipo, ""))
        for codigo, tipo in CODIGOS.items()
    ]
    return modelos.Leyenda(
        marcas=marcas,
        niveles=[modelos.NivelHabilidad(nivel=n, corto=NIVEL_CORTO[n], largo=NIVELES[n])
                 for n in sorted(NIVELES)],
        nivel_minimo_titular=dominio.NIVEL_MINIMO_TITULAR,
        nivel_tutor=dominio.NIVEL_TUTOR,
    )
