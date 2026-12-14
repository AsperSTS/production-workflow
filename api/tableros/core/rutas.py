"""
Nombres de los flujos de la bitácora y origen de cada captura.

En el MVP este módulo resolvía rutas de archivos dentro de la biblioteca de
SharePoint, con una regla que sostenía todo: CADA ARCHIVO SE LLAMA COMO EL DATO
QUE CONTIENE. En la versión web no hay archivos, pero la regla se conserva:
cada FLUJO de la bitácora se llama como el dato que contiene.

    mes/<tablero>/<año>-<mes>          journal mensual (asistencia, matriz,
                                       metas, rutina, 5S...)
    anual/<entidad>/<tablero>/<año>    contramedidas y avisos de cambio
    plantilla/<tablero>                altas, bajas, letras, puestos, ciclos
    turnos/<número>                    horarios de turno de la planta

Los registros de configuración (usuarios, tableros, pines, purgas, semillas)
van a la tabla `registros` con la misma llave que tenían sus archivos.

Las funciones conservan el nombre y la forma de las del MVP —`bitacora()`,
`plantillas_de()`, `anuales_de()`…— para que el dominio no tuviera que cambiar:
donde antes devolvían una ruta, ahora devuelven el nombre del flujo.
"""
from __future__ import annotations

import contextvars
import re

# Registros de configuración. Cada uno se parte por la identidad del dato:
#   usuarios y pines -> número de control     tableros -> tablero
#   purgas           -> marca de tiempo       semillas -> huella del archivo
REGISTROS = ("usuarios", "tableros", "pines", "purgas", "semillas")

PREFIJO_TURNOS = "turnos/"

# Lo que puede ir en el nombre de un flujo o en el origen de una captura.
_RE_INVALIDO = re.compile(r"[^A-Za-z0-9_.-]")


# --------------------------------------------------------------- origen

_origen: contextvars.ContextVar[str] = contextvars.ContextVar(
    "tableros_origen", default="SERVIDOR")


def nombre_pc() -> str:
    """
    Desde dónde se capturó. Va DENTRO de cada evento, como en el MVP.

    En el escritorio era el nombre de la computadora. En la web es el origen
    de la petición —la terminal registrada o la IP— y lo fija la unidad de
    trabajo al empezar.
    """
    return _RE_INVALIDO.sub("-", _origen.get() or "SERVIDOR")[:40]


def fijar_origen(origen: str) -> contextvars.Token:
    return _origen.set(origen or "SERVIDOR")


def restaurar_origen(token: contextvars.Token) -> None:
    _origen.reset(token)


def llave(valor) -> str:
    """Convierte una identidad en un nombre de flujo seguro."""
    v = _RE_INVALIDO.sub("-", str(valor).strip())[:60]
    return v or "sin-llave"


# ---------------------------------------------------------------- flujos

def bitacora(tablero: str, anio: int, mes: int) -> str:
    """Un journal por tablero y mes."""
    return f"mes/{llave(tablero)}/{anio}-{mes:02d}"


def bitacoras_del_mes(tablero: str, anio: int, mes: int) -> list[str]:
    return [bitacora(tablero, anio, mes)]


def plantilla(tablero: str) -> str:
    """La plantilla de un tablero: altas, bajas, puestos y ciclos."""
    return f"plantilla/{llave(tablero)}"


def plantillas_de(tablero: str) -> list[str]:
    return [plantilla(tablero)]


def archivo_anual(entidad: str, tablero: str, anio: int) -> str:
    """
    Lo que no vive dentro de un mes: una contramedida abierta en julio se
    cierra en septiembre y su numeración corre todo el año.
    """
    return f"anual/{llave(entidad)}/{llave(tablero)}/{anio}"


def anuales_de(entidad: str, tablero: str, anio: int) -> list[str]:
    return [archivo_anual(entidad, tablero, anio)]


def turno(numero) -> str:
    """El horario de UN turno: cambiar el 1 y el 2 no compite."""
    return f"{PREFIJO_TURNOS}{llave(numero)}"
