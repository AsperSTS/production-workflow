"""
Sesiones simultáneas sobre un mismo tablero.

En un tablero pueden coincidir hasta tres personas: el GS que captura, su GL y
el gerente. Uno de cada rol, nunca dos del mismo. Y el GS manda: es quien está
escribiendo constantemente durante el turno, así que si un GL o un gerente
entran mientras él captura, entran a CONSULTAR.

Cómo se resuelve, igual que en el MVP pero en la base:

  · Cada sesión es un renglón `(tablero, rol)` con un latido. La llave es el
    rol, no la persona ni el equipo: el renglón ES el candado "el GS de este
    tablero está ocupado", y quién lo tiene va dentro.

  · Una sesión se considera viva mientras su latido sea reciente. Si el
    navegador se cierra de golpe o se va la luz, caduca sola y nadie queda
    bloqueado para siempre.

  · Tomar el candado es una sola sentencia: se escribe solo si está libre, si
    ya era de esa persona o si caducó. Dos portavoces que entran en el mismo
    instante no pueden quedarse los dos; en el MVP, con archivos, sí podía
    pasar.

  · Nada de esto protege los datos: de eso se encarga la bitácora de solo
    anexar. Esto evita el estorbo humano —dos personas capturando el mismo
    turno— antes de que ocurra.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from zoneinfo import ZoneInfo

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert as pg_insert

from .. import bd, esquema
from ..ajustes import ajustes
from . import rutas

# Cada cuánto late una sesión y cuánto tarda en darse por muerta. El margen es
# amplio a propósito: más vale esperar dos minutos que echar a alguien que
# sigue capturando.
LATIDO_S = 30
CADUCIDAD_S = 150

_T = esquema.sesiones_tablero


def _ahora() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _ahora_local() -> dt.datetime:
    """Hora de la planta, sin zona: la misma forma que `desde` y `latido`."""
    return dt.datetime.now(ZoneInfo(ajustes().zona_horaria)).replace(tzinfo=None)


def _local(instante: dt.datetime) -> str:
    zona = ZoneInfo(ajustes().zona_horaria)
    return instante.astimezone(zona).replace(tzinfo=None).isoformat(
        timespec="seconds")


@dataclass
class Sesion:
    tablero_id: str
    rol: str
    nc: str
    nombre: str
    pc: str
    desde: str
    latido: str

    @property
    def viva(self) -> bool:
        try:
            ultimo = dt.datetime.fromisoformat(self.latido)
        except ValueError:
            return False
        return (_ahora_local() - ultimo).total_seconds() < CADUCIDAD_S

    @property
    def antiguedad(self) -> str:
        try:
            desde = dt.datetime.fromisoformat(self.desde)
        except ValueError:
            return ""
        mins = int((_ahora_local() - desde).total_seconds() // 60)
        if mins < 1:
            return "recién entró"
        if mins < 60:
            return f"desde hace {mins} min"
        return f"desde hace {mins // 60} h {mins % 60:02d} min"


def activas(tablero_id: str) -> list[Sesion]:
    """Sesiones vivas del tablero. Las caducadas se retiran de paso."""
    limite = _ahora() - dt.timedelta(seconds=CADUCIDAD_S)
    con = bd.conexion()
    con.execute(sa.delete(_T).where(_T.c.tablero_id == tablero_id,
                                    _T.c.latido < limite))
    filas = con.execute(sa.select(_T).where(_T.c.tablero_id == tablero_id)
                        .order_by(_T.c.rol)).mappings()
    out = []
    for f in filas:
        s = Sesion(tablero_id=f["tablero_id"], rol=f["rol"], nc=f["nc"],
                   nombre=f["nombre"], pc=f["pc"], desde=_local(f["desde"]),
                   latido=_local(f["latido"]))
        if s.viva:
            out.append(s)
    return out


def ocupada_por(tablero_id: str, rol: str, nc: str) -> Sesion | None:
    """La sesión viva de ese rol, si es de otra persona."""
    for s in activas(tablero_id):
        if s.rol == rol and s.nc != nc:
            return s
    return None


def abrir(tablero_id: str, usuario) -> tuple[bool, str, bool]:
    """
    Registra la sesión. Devuelve (permitido, mensaje, solo_lectura).

    Reglas:
      · Dos personas del mismo rol en el mismo tablero: la segunda no entra.
      · Un GL o gerente con el GS dentro: entra, pero a consultar. El GS tiene
        prioridad porque es quien está capturando el turno.
    """
    otro = ocupada_por(tablero_id, usuario.rol, usuario.nc)
    if otro is None and not _tomar(tablero_id, usuario):
        # Alguien la tomó entre la consulta y la escritura.
        otro = ocupada_por(tablero_id, usuario.rol, usuario.nc)
    if otro is not None:
        return False, (
            f"{otro.nombre.title()} ya tiene abierto este tablero como "
            f"{otro.rol} ({otro.antiguedad}).\n\n"
            f"Solo una persona por rol a la vez. Espera a que cierre o pídele "
            f"que salga."
        ), False

    solo_lectura = False
    aviso = ""
    if usuario.rol != "GS":
        gs = next((s for s in activas(tablero_id) if s.rol == "GS"), None)
        if gs is not None:
            solo_lectura = True
            aviso = (
                f"{gs.nombre.title()} está capturando este tablero ahora mismo "
                f"({gs.antiguedad}).\n\n"
                f"Entras en modo consulta: puedes ver todo, pero la captura la "
                f"lleva el portavoz. Es lo correcto durante el turno."
            )
    return True, aviso, solo_lectura


def latir(tablero_id: str, usuario) -> bool:
    """Renueva el latido. Devuelve False si la sesión ya es de otra persona."""
    return _tomar(tablero_id, usuario)


def cerrar(tablero_id: str, usuario) -> None:
    bd.conexion().execute(sa.delete(_T).where(
        _T.c.tablero_id == tablero_id, _T.c.rol == usuario.rol,
        _T.c.nc == usuario.nc))


def _tomar(tablero_id: str, usuario) -> bool:
    """
    Escribe el candado si está libre, si ya era de esta persona o si caducó.

    Conserva `desde` cuando la misma persona renueva: el aviso «desde hace
    40 min» tiene que contar desde que entró, no desde el último latido.
    """
    ahora = _ahora()
    limite = ahora - dt.timedelta(seconds=CADUCIDAD_S)
    stmt = pg_insert(_T).values(
        tablero_id=tablero_id, rol=usuario.rol, nc=usuario.nc,
        nombre=usuario.nombre, pc=rutas.nombre_pc(), desde=ahora, latido=ahora,
    )
    excluido = stmt.excluded
    stmt = stmt.on_conflict_do_update(
        index_elements=[_T.c.tablero_id, _T.c.rol],
        set_={
            "nc": excluido.nc, "nombre": excluido.nombre, "pc": excluido.pc,
            "latido": excluido.latido,
            "desde": sa.case((_T.c.nc == excluido.nc, _T.c.desde),
                             else_=excluido.desde),
        },
        where=sa.or_(_T.c.nc == excluido.nc, _T.c.latido < limite),
    )
    return bd.conexion().execute(stmt).rowcount == 1


def resumen(tablero_id: str, excepto_nc: str = "") -> str:
    """Quién más está dentro, para mostrarlo en la barra de estado."""
    otros = [s for s in activas(tablero_id) if s.nc != excepto_nc]
    if not otros:
        return ""
    return "También dentro: " + ", ".join(
        f"{s.nombre.title()} ({s.rol})" for s in otros
    )
