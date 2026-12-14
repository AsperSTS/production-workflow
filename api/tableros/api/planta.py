"""
Configuración de planta: horarios de turno y versión del estándar.

Vive fuera del tablero y no dentro, por las mismas dos razones que en el
escritorio. Es GLOBAL —si el turno 1 come de 10 a 11, come de 10 a 11 en los
154 tableros—, así que no tiene por qué estar en la pantalla de un grupo. Y se
toca dos veces al año: como pestaña permanente tendría un peso que no le
corresponde.

Cambiar un horario cambia cómo se leen los cuadrantes de todo el mundo, así que
no es cosa de un portavoz: un GS lo consulta, un supervisor lo cambia.

El formato es el mínimo: entrada, salida y comida. Los cuatro cuadrantes se
reparten solos, y solo si alguien quiere cambiarlos manda el detalle.
"""
from __future__ import annotations

import datetime as dt
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Request, status

from ..core import configuracion
from ..core.configuracion import NUM_CUADRANTES, Turno, repartir_cuadrantes
from . import modelos
from .base import exigir_cabecera, sesion_activa

router = APIRouter(prefix="/api/planta", tags=["planta"],
                   dependencies=[Depends(exigir_cabecera)])

Numero = Annotated[int, Path(ge=1, le=3)]


def _hora(texto: str) -> dt.time:
    h, m = texto.split(":")
    return dt.time(int(h), int(m))


def _a_turno(t: Turno) -> modelos.TurnoPlanta:
    return modelos.TurnoPlanta(
        numero=t.numero, nombre=t.nombre,
        inicio=f"{t.inicio:%H:%M}", fin=f"{t.fin:%H:%M}",
        comida_inicio=f"{t.comida_inicio:%H:%M}", comida_fin=f"{t.comida_fin:%H:%M}",
        horario=t.horario, horario_comida=t.horario_comida,
        cruza_medianoche=t.cruza_medianoche, trabajo_minutos=t.trabajo_minutos,
        cuadrantes=[modelos.CuadranteHorario(cuadrante=i + 1, inicio=f"{a:%H:%M}",
                                             fin=f"{b:%H:%M}")
                    for i, (a, b) in enumerate(t.cuadrantes)],
        incoherencias=t.incoherencias())


def _respuesta(puede_editar: bool) -> modelos.Planta:
    turnos = configuracion.cargar_turnos()
    return modelos.Planta(
        puede_editar=puede_editar, ksu=configuracion.ksu(),
        turnos=[_a_turno(turnos[n]) for n in sorted(turnos)])


@router.get("")
def ver_planta(request: Request) -> modelos.Planta:
    with sesion_activa(request) as u:
        return _respuesta(u.es_supervisor)


@router.put("/turnos/{numero}")
def cambiar_turno(numero: Numero, datos: modelos.CambioTurno,
                  request: Request) -> modelos.Planta:
    """
    Los horarios de un turno. Si no vienen los cuadrantes, se reparten solos.

    No se reescribe nada: el cambio se anexa y queda el historial de horarios,
    que es lo que permite leer un mes viejo con el horario que tenía entonces.
    """
    with sesion_activa(request) as u:
        if not u.es_supervisor:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                "Cambiar el horario afecta a todos los grupos de ese turno: lo "
                "hace un líder de grupo, un gerente o administración.")
        turnos = configuracion.cargar_turnos()
        actual = turnos.get(numero)
        if actual is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"No existe el turno {numero}.")

        inicio, fin = _hora(datos.inicio), _hora(datos.fin)
        comida_inicio, comida_fin = _hora(datos.comida_inicio), _hora(datos.comida_fin)
        if datos.cuadrantes and len(datos.cuadrantes) != NUM_CUADRANTES:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                f"Son {NUM_CUADRANTES} cuadrantes, o ninguno para repartirlos solos.")
        cuadrantes = ([(_hora(c.inicio), _hora(c.fin)) for c in datos.cuadrantes]
                      if datos.cuadrantes
                      else repartir_cuadrantes(inicio, fin, comida_inicio, comida_fin))

        nuevo = Turno(
            numero=numero, nombre=datos.nombre.strip() or actual.nombre,
            inicio=inicio, fin=fin,
            comida_inicio=comida_inicio, comida_fin=comida_fin,
            cuadrantes=cuadrantes)
        configuracion.guardar_turno(nuevo, u, datos.motivo or "Cambio de horario")
        return _respuesta(True)
