"""
Asistencia actual: la línea por ciclos, del formato M/G-4M42.

Esto NO es un formato de captura, y esa es la decisión de fondo del módulo.
Quién está en qué puesto ya lo dice la asistencia diaria; tener dos sitios
donde escribir lo mismo es la forma más rápida de acabar con dos verdades. Lo
único que se guarda aquí es el MAPA —ciclo → puesto de trabajo—, que es
estructura de la línea y vive en la bitácora permanente del tablero.

Las letras se jalan de la asistencia del día y cuadrante que se estén viendo.
Para corregir a una persona se va a la asistencia diaria, que es donde vive.
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from ..core import almacen, auth, catalogo, configuracion, dominio, ciclos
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

router = APIRouter(prefix="/api/tableros/{tablero_id}/linea", tags=["linea"],
                   dependencies=[Depends(exigir_cabecera)])

Cuadrante = Annotated[int, Query(ge=1, le=len(dominio.CUADRANTES))]


def _casillas(datos: dict) -> list[modelos.CasillaLinea]:
    out = []
    for (fila, lado), c in sorted(datos.get("casillas", {}).items()):
        marca = c.marca
        out.append(modelos.CasillaLinea(
            fila=fila, lado=lado, lado_nombre=ciclos.NOMBRE_LADO.get(lado, ""),
            puesto=c.puesto or 0, puesto_descripcion=c.puesto_desc,
            nc=c.nc, letra=c.letra, nombre=c.nombre.title() if c.nombre else "",
            codigo=str(marca) if marca else "",
            tipo=marca.tipo.value if marca else "vacio",
            cubierto=c.cubierto, es_entrenamiento=c.es_entrenamiento))
    return out


def _respuesta(t: Tablero, d: ciclos.Distribucion, a: Asistencia, fecha: dt.date,
               cuadrante: int, u: auth.Usuario) -> modelos.Linea:
    rejilla = ciclos.rejilla_del_dia(d, a, fecha, cuadrante)
    r = ciclos.resumen_rejilla(rejilla)
    motivo, _ = por_que_no_se_edita(t, fecha.year, fecha.month, u)
    turno = configuracion.turno_de(a.turno_de(fecha))
    return modelos.Linea(
        tablero=a_tablero(t), fecha=fecha, hoy=dt.date.today(),
        cuadrante=cuadrante,
        cuadrantes=[modelos.CuadranteTurno(
            cuadrante=q, rango=turno.rango_cuadrante(q) if turno else "")
            for q in dominio.CUADRANTES],
        editable=not motivo, motivo_no_editable=motivo,
        columnas=[modelos.ColumnaLinea(
            orden=orden,
            ciclo_arriba=datos["arriba"].nombre if datos["arriba"] else "",
            ciclo_abajo=datos["abajo"].nombre if datos["abajo"] else "",
            ciclo_arriba_id=datos["arriba"].id if datos["arriba"] else "",
            ciclo_abajo_id=datos["abajo"].id if datos["abajo"] else "",
            casillas=_casillas(datos),
            libres=[modelos.HuecoLinea(fila=fila, lado=lado,
                                       lado_nombre=ciclos.NOMBRE_LADO.get(lado, ""))
                    for fila, lado in d.casillas_libres(orden, fecha)])
            for orden, datos in sorted(rejilla.items())],
        resumen=modelos.ResumenLinea(**r),
        sin_ubicar=d.puestos_sin_ubicar(fecha),
        columnas_por_bloque=ciclos.COLUMNAS_POR_BLOQUE,
    )


@contextmanager
def _abrir(request: Request, tablero_id: str, fecha: dt.date, escribir: bool
           ) -> Iterator[tuple[Tablero, ciclos.Distribucion, Asistencia, auth.Usuario]]:
    with sesion_activa(request) as u:
        t = tablero_visible(u, tablero_id)
        if not dominio.mes_capturable(fecha.year, fecha.month):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                                "Ese día queda fuera del calendario de la aplicación.")
        if escribir:
            exigir_captura(t, fecha.year, fecha.month, u)
        cat = catalogo.cargar()
        journal = almacen.Journal(t.tablero_id, fecha.year, fecha.month, u)
        yield (t, ciclos.Distribucion(t.tablero_id, cat, journal),
               Asistencia(t.tablero_id, fecha.year, fecha.month, cat, journal), u)


@router.get("/{fecha}")
def ver_linea(tablero_id: str, fecha: dt.date, request: Request,
              cuadrante: Cuadrante = 1) -> modelos.Linea:
    with _abrir(request, tablero_id, fecha, escribir=False) as (t, d, a, u):
        return _respuesta(t, d, a, fecha, cuadrante, u)


@router.post("/{fecha}/sembrar", status_code=status.HTTP_201_CREATED)
def sembrar(tablero_id: str, fecha: dt.date, datos: modelos.SembrarLinea,
            request: Request, cuadrante: Cuadrante = 1) -> modelos.Linea:
    """
    Deja la línea puesta a partir de los puestos del tablero.

    La primera vez el formato está vacío, y pedirle a un portavoz que dé de
    alta veinte ciclos a mano antes de ver algo es la forma segura de que no lo
    use nunca. Esto crea una columna por cada dos puestos, ya colocados; los
    nombres reales se ajustan después.
    """
    with _abrir(request, tablero_id, fecha, escribir=True) as (t, d, a, u):
        if not d.puestos_sin_ubicar(fecha):
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Todos los puestos del tablero ya tienen su sitio en la línea.")
        creadas = d.sembrar_desde_puestos(datos.base,
                                          datos.motivo or "Línea sembrada desde los puestos")
        if not creadas:
            raise HTTPException(status.HTTP_409_CONFLICT,
                                "No se pudo sembrar la línea: revisa los puestos del tablero.")
        d.recargar()
        return _respuesta(t, d, a, fecha, cuadrante, u)


@router.post("/{fecha}/columnas", status_code=status.HTTP_201_CREATED)
def agregar_columna(tablero_id: str, fecha: dt.date, datos: modelos.SembrarLinea,
                    request: Request, cuadrante: Cuadrante = 1) -> modelos.Linea:
    """Una columna más al final, con sus dos ciclos ya numerados."""
    with _abrir(request, tablero_id, fecha, escribir=True) as (t, d, a, u):
        ok, mensaje = d.agregar_columna(datos.motivo or "Columna nueva en la línea")
        if not ok:
            raise HTTPException(status.HTTP_409_CONFLICT, mensaje)
        d.recargar()
        return _respuesta(t, d, a, fecha, cuadrante, u)


@router.put("/{fecha}/columnas/{orden}/retiro")
def retirar_columna(tablero_id: str, fecha: dt.date, orden: int,
                    datos: modelos.RetiroLinea, request: Request,
                    cuadrante: Cuadrante = 1) -> modelos.Linea:
    """
    Retira la columna entera: sus dos ciclos y los puestos que tuviera.

    Es la unidad con la que se piensa la línea —un coche entra o no entra, no
    medio coche—, y no borra nada: la cierra con fecha. Los puestos que
    estaban ahí quedan sin sitio, listos para colocarse donde toque.
    """
    with _abrir(request, tablero_id, fecha, escribir=True) as (t, d, a, u):
        ok, mensaje = d.quitar_columna(orden, datos.motivo, datos.desde or fecha)
        if not ok:
            raise HTTPException(status.HTTP_409_CONFLICT, mensaje)
        d.recargar()
        return _respuesta(t, d, a, fecha, cuadrante, u)


@router.put("/{fecha}/ciclos/{ciclo_id}")
def renombrar_ciclo(tablero_id: str, fecha: dt.date, ciclo_id: str,
                    datos: modelos.NombreCiclo, request: Request,
                    cuadrante: Cuadrante = 1) -> modelos.Linea:
    """Con fecha nace una versión; sin fecha es corregir lo mal escrito."""
    with _abrir(request, tablero_id, fecha, escribir=True) as (t, d, a, u):
        if ciclo_id not in {x.id for x in d.ciclos(fecha)}:
            raise HTTPException(status.HTTP_404_NOT_FOUND,
                                "Ese ciclo no está en la línea de ese día.")
        ok, mensaje = d.renombrar_ciclo(ciclo_id, datos.nombre, datos.desde,
                                        datos.motivo)
        if not ok:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, mensaje)
        d.recargar()
        return _respuesta(t, d, a, fecha, cuadrante, u)


@router.put("/{fecha}/puestos/{num}")
def colocar_puesto(tablero_id: str, fecha: dt.date, num: int,
                   datos: modelos.ColocarPuesto, request: Request,
                   cuadrante: Cuadrante = 1) -> modelos.Linea:
    """Coloca un puesto en una casilla concreta de la línea."""
    with _abrir(request, tablero_id, fecha, escribir=True) as (t, d, a, u):
        if num not in {p.num for p in a.puestos(fecha)}:
            raise HTTPException(status.HTTP_404_NOT_FOUND,
                                f"El puesto {num} no está en servicio en este tablero.")
        if datos.ciclo_id not in {x.id for x in d.ciclos(fecha)}:
            raise HTTPException(status.HTTP_404_NOT_FOUND,
                                "Ese ciclo no está en la línea de ese día.")
        ok, mensaje = d.fijar_posicion(num, datos.ciclo_id, datos.desde,
                                       datos.motivo, datos.fila, datos.lado)
        if not ok:
            raise HTTPException(status.HTTP_409_CONFLICT, mensaje)
        d.recargar()
        return _respuesta(t, d, a, fecha, cuadrante, u)


@router.put("/{fecha}/puestos/{num}/quitar")
def quitar_puesto(tablero_id: str, fecha: dt.date, num: int,
                  datos: modelos.RetiroLinea, request: Request,
                  cuadrante: Cuadrante = 1) -> modelos.Linea:
    """El puesto sale del mapa de la línea. Sigue existiendo en el tablero."""
    with _abrir(request, tablero_id, fecha, escribir=True) as (t, d, a, u):
        if num not in {p.puesto for p in d.posiciones(fecha)}:
            raise HTTPException(status.HTTP_404_NOT_FOUND,
                                f"El puesto {num} no tiene sitio en la línea.")
        d.quitar_posicion(num, datos.desde, datos.motivo)
        d.recargar()
        return _respuesta(t, d, a, fecha, cuadrante, u)
