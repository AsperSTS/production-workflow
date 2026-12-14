"""
Acceso web: sesiones, bloqueo por intentos y permisos de corrección.

Es lo que el escritorio no necesitaba —la computadora del grupo estaba en la
línea y el PIN solo servía para saber quién capturaba— y la web sí: cualquiera
en la intranet puede abrir la página.

  · Sesión: un token aleatorio en una cookie HttpOnly. En la base solo se
    guarda su hash, así que una copia de la base no da acceso a nadie.
  · Bloqueo: tras varios PIN fallidos de un mismo número de control, o muchos
    desde un mismo origen, se deja de aceptar durante unos minutos. Vale igual
    para entrar que para autorizar una corrección: la autorización también
    recibe un PIN, y sin bloqueo serviría para adivinar el de un supervisor.
  · Permiso de corrección: el MVP lo recordaba por día mientras la pantalla
    estaba abierta. Aquí se recuerda en el servidor, por sesión, tablero y
    día, y caduca solo. El PIN del supervisor no se guarda en ningún lado.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import math
import secrets

import sqlalchemy as sa
from argon2 import PasswordHasher
from sqlalchemy.dialects.postgresql import insert as pg_insert

from . import bd, esquema
from .ajustes import ajustes
from .core import auth

COOKIE = "tableros_sesion"

# Fallos desde un mismo origen (IP) antes de bloquearlo, sumando todos los
# números de control: frena a quien prueba un PIN común contra muchas cuentas.
FALLOS_POR_ORIGEN = 30

# Cuánto dura un permiso de corrección: una sesión de revisión con el
# supervisor al lado, no el turno entero.
HORAS_PERMISO = 2

# Para que un número de control inexistente tarde lo mismo que uno real.
_HASH_DE_RELLENO = PasswordHasher().hash(secrets.token_hex(8))


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _ahora() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def ultimos_accesos() -> dict[str, dt.datetime]:
    """
    El último inicio de sesión web de cada número de control.

    Sale de `sesiones_web`, que la aplicación no puede borrar (su rol no tiene
    DELETE sobre esa tabla): el dato no se pierde al caducar una sesión. Es lo
    que pide una revisión de accesos —las cuentas que nadie usa son las que
    hay que dar de baja—, no un rastreo de la gente.
    """
    t = esquema.sesiones_web
    filas = bd.conexion().execute(
        sa.select(t.c.nc, sa.func.max(t.c.creada_en)).group_by(t.c.nc)).all()
    return {str(nc): cuando for nc, cuando in filas}


# ------------------------------------------------------------------ intentos

def minutos_de_bloqueo(nc: str, origen: str) -> int:
    """Minutos que faltan para volver a intentar, o 0 si no hay bloqueo."""
    a = ajustes()
    ventana = dt.timedelta(minutes=a.bloqueo_minutos)
    ahora = _ahora()
    t = esquema.intentos_acceso
    con = bd.conexion()

    ultimo_exito = con.execute(
        sa.select(sa.func.max(t.c.ts)).where(t.c.nc == nc, t.c.exito)).scalar_one()
    desde = max(ahora - ventana, ultimo_exito) if ultimo_exito else ahora - ventana

    fallos_nc = con.execute(
        sa.select(sa.func.count(), sa.func.min(t.c.ts))
        .where(t.c.nc == nc, sa.not_(t.c.exito), t.c.ts > desde)).one()
    fallos_origen = con.execute(
        sa.select(sa.func.count(), sa.func.min(t.c.ts))
        .where(t.c.origen == origen, sa.not_(t.c.exito), t.c.ts > ahora - ventana)).one()

    bloqueos = [primero for n, primero, limite in (
        (fallos_nc[0], fallos_nc[1], a.intentos_maximos),
        (fallos_origen[0], fallos_origen[1], FALLOS_POR_ORIGEN),
    ) if n >= limite and primero is not None]
    if not bloqueos:
        return 0
    libera = max(p + ventana for p in bloqueos)
    return max(1, math.ceil((libera - ahora).total_seconds() / 60))


def registrar_intento(nc: str, origen: str, exito: bool) -> None:
    bd.conexion().execute(sa.insert(esquema.intentos_acceso).values(
        nc=nc, origen=origen, exito=exito))


def autenticar(nc: str, pin: str) -> auth.Usuario | None:
    """`auth.autenticar`, sin delatar por el tiempo si la cuenta existe."""
    usuario = auth.autenticar(nc, pin)
    if usuario is None and auth._ficha(nc) is None:
        auth.verificar_pin(pin, nc, _HASH_DE_RELLENO)
    return usuario


# ------------------------------------------------------------------- sesiones

def iniciar_sesion(usuario: auth.Usuario, origen: str) -> str:
    token = secrets.token_urlsafe(32)
    bd.conexion().execute(sa.insert(esquema.sesiones_web).values(
        token_hash=_hash(token), nc=usuario.nc, origen=origen,
        expira_en=_ahora() + dt.timedelta(hours=ajustes().sesion_horas)))
    return token


def usuario_de_token(token: str | None) -> auth.Usuario | None:
    """
    La cuenta de una sesión vigente. Se vuelve a leer en cada petición: si le
    dieron de baja o le cambiaron el alcance, la sesión lo refleja al instante.
    """
    if not token:
        return None
    t = esquema.sesiones_web
    nc = bd.conexion().execute(
        sa.select(t.c.nc).where(t.c.token_hash == _hash(token),
                                t.c.cerrada_en.is_(None),
                                t.c.expira_en > _ahora())).scalar_one_or_none()
    return auth.usuario_por_nc(nc) if nc else None


def cerrar_sesion(token: str | None) -> None:
    if not token:
        return
    h = _hash(token)
    con = bd.conexion()
    t = esquema.sesiones_web
    con.execute(sa.update(t).where(t.c.token_hash == h, t.c.cerrada_en.is_(None))
                .values(cerrada_en=_ahora()))
    p = esquema.permisos_correccion
    con.execute(sa.delete(p).where(p.c.token_hash == h))


# ------------------------------------------------------ permisos de corrección

def conceder_permiso(token: str, tablero_id: str, fecha: dt.date,
                     autorizador: auth.Usuario, firma: str) -> None:
    p = esquema.permisos_correccion
    valores = {"token_hash": _hash(token), "tablero_id": tablero_id, "fecha": fecha,
               "firma": firma, "autorizado_nc": autorizador.nc,
               "expira_en": _ahora() + dt.timedelta(hours=HORAS_PERMISO)}
    stmt = pg_insert(p).values(**valores)
    bd.conexion().execute(stmt.on_conflict_do_update(
        index_elements=[p.c.token_hash, p.c.tablero_id, p.c.fecha],
        set_={k: stmt.excluded[k] for k in ("firma", "autorizado_nc", "expira_en")}))


def permiso_vigente(token: str | None, tablero_id: str, fecha: dt.date) -> str:
    """La firma de quien autorizó corregir ese día en esta sesión, o ''."""
    if not token:
        return ""
    p = esquema.permisos_correccion
    return bd.conexion().execute(
        sa.select(p.c.firma).where(p.c.token_hash == _hash(token),
                                   p.c.tablero_id == tablero_id, p.c.fecha == fecha,
                                   p.c.expira_en > _ahora())).scalar_one_or_none() or ""
