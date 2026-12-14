"""
Conexión a PostgreSQL y unidad de trabajo.

El núcleo del MVP no sabe de peticiones HTTP: llama a funciones como
`almacen.reconstruir(tablero, anio, mes)` y espera que funcionen. En vez de
pasar una conexión por decenas de firmas, la unidad de trabajo la deja en una
variable de contexto mientras dura:

    with bd.unidad_de_trabajo(origen="WEB-10.0.0.7"):
        a = Asistencia(...)          # lee de la base
        a.fijar(...)                 # escribe en la bitácora
    # al salir: se vuelcan los journals pendientes y se confirma todo junto,
    # o no se confirma nada si hubo un error.

Una unidad de trabajo = una transacción. Lo que se capturó en una petición
entra entero o no entra.
"""
from __future__ import annotations

import contextvars
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field

import sqlalchemy as sa

from .ajustes import ajustes

_motor: sa.Engine | None = None
_motor_admin: sa.Engine | None = None


def _crear(url: str) -> sa.Engine:
    a = ajustes()
    return sa.create_engine(
        url,
        pool_pre_ping=True,
        pool_size=a.pool_conexiones,
        connect_args={"options": f"-c statement_timeout={a.limite_consulta_ms}"},
    )


def motor() -> sa.Engine:
    """El de la aplicación: solo lee e inserta en la bitácora."""
    global _motor
    if _motor is None:
        _motor = _crear(ajustes().base_datos_url)
    return _motor


def motor_admin() -> sa.Engine:
    """El dueño de las tablas: migraciones, importación y purgado."""
    global _motor_admin
    if _motor_admin is None:
        _motor_admin = _crear(ajustes().base_datos_url_admin)
    return _motor_admin


def reiniciar_motor() -> None:
    """Descarta los pools. Lo usan las pruebas al cambiar de base."""
    global _motor, _motor_admin
    for m in (_motor, _motor_admin):
        if m is not None:
            m.dispose()
    _motor = _motor_admin = None


@dataclass
class Contexto:
    conexion: sa.Connection
    # Lecturas repetidas dentro de la misma petición: el núcleo pregunta por
    # la plantilla decenas de veces al validar un día.
    cache: dict = field(default_factory=dict)
    journals: list = field(default_factory=list)


_actual: contextvars.ContextVar[Contexto | None] = contextvars.ContextVar(
    "tableros_unidad_de_trabajo", default=None)


@contextmanager
def unidad_de_trabajo(origen: str = "SERVIDOR",
                      admin: bool = False) -> Iterator[Contexto]:
    """
    `admin=True` usa el rol dueño. Solo para herramientas de línea de comandos
    (importar, purgar), nunca para peticiones web.
    """
    previo = _actual.get()
    if previo is not None:
        # Reentrante: una operación que abre otra comparte la transacción.
        yield previo
        return

    from .core import rutas

    with (motor_admin() if admin else motor()).begin() as conexion:
        ctx = Contexto(conexion)
        token = _actual.set(ctx)
        token_origen = rutas.fijar_origen(origen)
        try:
            yield ctx
            # Nada capturado se queda en un búfer: en el escritorio lo volcaba
            # un temporizador cada 5 s; aquí se vuelca antes de confirmar.
            for journal in ctx.journals:
                journal.flush()
        finally:
            rutas.restaurar_origen(token_origen)
            _actual.reset(token)


def contexto() -> Contexto | None:
    return _actual.get()


def conexion() -> sa.Connection:
    ctx = _actual.get()
    if ctx is None:
        raise RuntimeError(
            "Acceso a datos fuera de una unidad de trabajo. "
            "Envuelve la operación en `bd.unidad_de_trabajo()`."
        )
    return ctx.conexion
