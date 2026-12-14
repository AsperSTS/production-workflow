"""
Historial del mes: cada día dibujado como un cubo de cuatro cuadrantes.

Así el mes cabe en 31 columnas en vez de 124, y cada día se lee como una
unidad. Es la vista de revisión; las correcciones se hacen con la misma ruta de
captura del día, con su candado y su autorización.
"""
from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, Request

from ..core import almacen, catalogo, configuracion, dominio
from ..core.asistencia import Asistencia, Nivel
from ..core.catalogo import Tablero
from ..core.dominio import CUADRANTES
from . import modelos
from .base import (
    a_mes,
    a_tablero,
    exigir_cabecera,
    por_que_no_se_edita,
    sesion_activa,
    tablero_visible,
)
from .tableros import a_turno

router = APIRouter(prefix="/api/tableros/{tablero_id}/mes", tags=["mes"],
                   dependencies=[Depends(exigir_cabecera)])


def _bloqueos(a: Asistencia, capturados: dict[dt.date, bool]) -> dict[tuple[str, dt.date], list[int]]:
    """Qué celdas exactas tienen un hallazgo grave, para marcarlas en rojo."""
    out: dict[tuple[str, dt.date], list[int]] = {}
    for d in a.dias:
        if not capturados[d]:
            continue
        for al in a.validar_dia(d):
            if al.nivel is Nivel.BLOQUEO and al.nc and al.cuadrante:
                out.setdefault((al.nc, d), []).append(al.cuadrante)
    return out


@router.get("/{mes}")
def ver_mes(tablero_id: str, mes: str, request: Request) -> modelos.MesAsistencia:
    with sesion_activa(request) as u:
        t: Tablero = tablero_visible(u, tablero_id)
        anio, numero = a_mes(mes)
        a = Asistencia(t.tablero_id, anio, numero, catalogo.cargar(),
                       almacen.Journal(t.tablero_id, anio, numero, u))
        motivo, solo_lectura = por_que_no_se_edita(t, anio, numero, u)

        dias = a.dias
        capturados = {d: a.dia_capturado(d) for d in dias}
        bloqueos = _bloqueos(a, capturados)

        filas = [modelos.FilaMes(
            nc=c.nc, letra=c.letra, nombre=c.nombre,
            es_gs=c.es_gs or c.letra == "PV", es_apoyo=c.es_apoyo,
            origen=c.origen_texto,
            celdas=[modelos.CeldaMes(
                fecha=d,
                marcas=[str(a.marca(d, c.nc, q)) for q in CUADRANTES],
                bloqueos=bloqueos.get((c.nc, d), []))
                for d in dias])
            for c in a.plantilla()]

        return modelos.MesAsistencia(
            tablero=a_tablero(t),
            mes=modelos.Mes(anio=anio, mes=numero, nombre=dominio.nombre_mes(numero)),
            hoy=dt.date.today(),
            turno=a_turno(configuracion.turno_de(a.turno)),
            editable=not motivo, motivo_no_editable=motivo, solo_lectura=solo_lectura,
            dias=[modelos.DiaDelMes(
                fecha=d, dia=d.day, dia_semana=dominio.DIAS_CORTOS[d.weekday()],
                es_domingo=dominio.es_domingo(d), semana=dominio.kw(d),
                capturado=capturados[d])
                for d in dias],
            semanas=[k for k, _ in dominio.semanas_del_mes(anio, numero)],
            filas=filas,
            dias_capturados=sum(capturados.values()),
            dias_con_bloqueo=sorted({d for _nc, d in bloqueos}),
        )
