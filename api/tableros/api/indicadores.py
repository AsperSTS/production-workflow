"""
Lo que se cuenta igual en todas las pantallas.

El tablero de control y el inicio del tablero contestan preguntas distintas,
pero cuando los dos dicen «días sin capturar» tienen que decir el mismo
número. Antes el control contaba los domingos y el inicio no, y un mismo
grupo salía con 21 en una pantalla y 20 en la otra: una cifra que cambia
según dónde se mire deja de creerse en las dos.
"""
from __future__ import annotations

import datetime as dt

from ..core import dominio
from ..core.asistencia import Asistencia


def dias_habiles(a: Asistencia, hasta: dt.date) -> list[dt.date]:
    """
    Los días que cuentan para «¿se capturó?»: los ya pasados, sin domingos.

    Un domingo sin capturar no es un olvido —el día no laborable se marca
    aparte, y no siempre—, pero un domingo que se trabajó y se capturó sí
    cuenta: se trabajó. Un día en que el tablero todavía no tenía plantilla
    tampoco cuenta: no había a quién capturar.
    """
    return [d for d in a.dias
            if d <= hasta and a.plantilla(d)
            and (not dominio.es_domingo(d) or a.dia_capturado(d))]


def huecos(a: Asistencia, hasta: dt.date) -> tuple[list[dt.date], list[tuple[dt.date, int]]]:
    """
    Días hábiles sin nada capturado, y días capturados a medias.

    Se ven igual de lejos y no son lo mismo: el día en blanco es un olvido
    entero; el capturado a medias suele ser un cuadrante que se quedó sin
    marcar al final del turno, y ese es el que nadie encuentra solo.
    """
    vacios: list[dt.date] = []
    incompletos: list[tuple[dt.date, int]] = []
    for d in dias_habiles(a, hasta):
        if not a.dia_capturado(d):
            vacios.append(d)
            continue
        faltan = sum(1 for c in a.plantilla(d) for q in dominio.CUADRANTES
                     if a.marca(d, c.nc, q).vacia)
        if faltan:
            incompletos.append((d, faltan))
    return vacios, incompletos
