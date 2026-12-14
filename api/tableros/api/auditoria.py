"""
Auditoría: quién tocó qué, cuándo y desde qué equipo.

Solo lectura. El núcleo recorre todas las bitácoras del tablero —la mensual, la
plantilla, las listas anuales y la configuración de planta— y las traduce: un
renglón crudo como `asistencia · 2026-07-18|404719|2 · "" -> "E9"` se lee aquí
como «cuadrante 2 del 18/07: (vacío) → Entrenamiento en el puesto 9».

El CSV es el mismo contenido para llevárselo a una revisión. Sale con BOM y
separado por punto y coma para que Excel lo abra sin asistente de importación
en las computadoras de la planta.
"""
from __future__ import annotations

import datetime as dt
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request
from fastapi.responses import StreamingResponse

from ..core import auditoria as nucleo, dominio
from ..core.auditoria import Movimiento
from . import modelos
from .base import a_tablero, exigir_cabecera, sesion_activa, tablero_visible
from .hoja import csv_para_excel, respuesta_csv

router = APIRouter(prefix="/api/tableros/{tablero_id}/auditoria", tags=["auditoria"],
                   dependencies=[Depends(exigir_cabecera)])

Anio = Annotated[int, Path(ge=dominio.ANIO_INICIO, le=dominio.ANIO_FIN)]
Mes = Annotated[int | None, Query(ge=1, le=12)]
Texto = Annotated[str, Query(max_length=80)]
Clave = Annotated[str, Query(max_length=40)]

# Una página. Un año de tablero son miles de movimientos y nadie los lee de un
# golpe: se filtra, se mira un tramo, y para llevárselo entero está el CSV.
LIMITE = 100


def _a_movimiento(m: Movimiento) -> modelos.MovimientoAuditoria:
    return modelos.MovimientoAuditoria(
        fecha=m.fecha, hora=m.hora, usuario_nc=m.usuario_nc,
        usuario=m.usuario_texto, rol=m.rol, pc=m.pc,
        entidad=m.entidad, entidad_nombre=m.entidad_nombre, accion=m.accion,
        que=m.que, antes=m.antes, despues=m.despues, motivo=m.motivo,
        autorizado_por=m.autorizado_por, origen=m.origen)


def _del_mes(movs: list[Movimiento], mes: int | None) -> list[Movimiento]:
    if not mes:
        return movs
    out = []
    for m in movs:
        try:
            if dt.date.fromisoformat(m.fecha).month == mes:
                out.append(m)
        except ValueError:
            continue
    return out


def _conteos(movs: list[Movimiento], clave, texto) -> list[modelos.ConteoAuditoria]:
    """Las opciones del filtro salen de lo que hay, no de una lista fija."""
    cuenta: dict[tuple[str, str], int] = {}
    for m in movs:
        k = (clave(m), texto(m))
        if not k[0]:
            continue
        cuenta[k] = cuenta.get(k, 0) + 1
    return [modelos.ConteoAuditoria(clave=c, texto=t, cantidad=n)
            for (c, t), n in sorted(cuenta.items(), key=lambda kv: (-kv[1], kv[0][1]))]


@router.get("/{anio}")
def ver_auditoria(tablero_id: str, anio: Anio, request: Request,
                  mes: Mes = None, entidad: Clave = "", usuario: Clave = "",
                  texto: Texto = "", desde: int = Query(default=0, ge=0),
                  ) -> modelos.Auditoria:
    with sesion_activa(request) as u:
        t = tablero_visible(u, tablero_id)
        todos = _del_mes(nucleo.movimientos(t.tablero_id, anio), mes)
        filtrados = nucleo.filtrar(todos, texto=texto, entidad=entidad,
                                   usuario=usuario)
        pagina = filtrados[desde:desde + LIMITE]
        r = nucleo.resumen(filtrados)
        return modelos.Auditoria(
            tablero=a_tablero(t), anio=anio, mes=mes,
            resumen=modelos.ResumenAuditoria(
                total=r["total"], usuarios=r["usuarios"], equipos=r["equipos"],
                primero=r["primero"], ultimo=r["ultimo"],
                con_motivo=r["con_motivo"],
                por_entidad=[modelos.ConteoAuditoria(clave=k, texto=k, cantidad=v)
                             for k, v in r["por_entidad"].items()]),
            movimientos=[_a_movimiento(m) for m in pagina],
            encontrados=len(filtrados), desde=desde, limite=LIMITE,
            # Las opciones salen del año entero, no de lo ya filtrado: si no,
            # elegir una entidad borraría las demás de la lista.
            entidades=_conteos(todos, lambda m: m.entidad, lambda m: m.entidad_nombre),
            usuarios=_conteos(todos, lambda m: m.usuario_nc,
                              lambda m: m.usuario_nombre.title()),
        )


@router.get("/{anio}/csv", response_class=StreamingResponse,
            responses={200: {"content": {"text/csv": {"schema": {"type": "string"}}}}})
def exportar_csv(tablero_id: str, anio: Anio, request: Request,
                 mes: Mes = None) -> StreamingResponse:
    """El año entero (o un mes) en una hoja, ya traducido."""
    with sesion_activa(request) as u:
        t = tablero_visible(u, tablero_id)
        filas = nucleo.filas(t.tablero_id, anio, mes=mes)

    # BOM, punto y coma y ninguna celda que Excel tome por fórmula: el motivo
    # es texto libre y esta hoja la abre un auditor (ver `hoja.py`).
    contenido = csv_para_excel(
        nucleo.COLUMNAS, ([f.get(c, "") for c in nucleo.COLUMNAS] for f in filas))
    sufijo = f"-{mes:02d}" if mes else ""
    return respuesta_csv(contenido, f"auditoria-{t.tablero_id}-{anio}{sufijo}.csv")
