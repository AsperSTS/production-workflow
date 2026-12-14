"""
Piezas compartidas por las rutas: identificar la petición, abrir la unidad de
trabajo con el usuario de la sesión y proteger las operaciones que escriben.

Por qué la unidad de trabajo se abre DENTRO de cada ruta y no en una
dependencia: el núcleo encuentra la conexión en una variable de contexto, y
FastAPI ejecuta dependencias y rutas síncronas en hilos distintos. Abriéndola
en la ruta, todo lo que hace una petición ocurre en el mismo hilo y en la misma
transacción.
"""
from __future__ import annotations

import datetime as dt
import re
from collections.abc import Iterator
from contextlib import contextmanager

from fastapi import HTTPException, Request, status

from .. import acceso, bd
from ..core import auth, catalogo, dominio, sesiones
from ..core.catalogo import Tablero
from . import modelos

_RE_ORIGEN = re.compile(r"[^A-Za-z0-9_.-]")


def origen_de(request: Request) -> str:
    """Desde dónde llega la petición. Va dentro de cada evento, como `pc` en el MVP."""
    host = request.client.host if request.client else "desconocido"
    return "web-" + _RE_ORIGEN.sub("-", host)[:34]


def token_de(request: Request) -> str | None:
    return request.cookies.get(acceso.COOKIE)


@contextmanager
def sesion_activa(request: Request, *, permitir_pin_temporal: bool = False
                  ) -> Iterator[auth.Usuario]:
    """
    Una transacción con el usuario de la sesión, o 401/403.

    El 401 lleva `codigo`: así el frontend distingue «la sesión se acabó» (y
    manda a entrar de nuevo) de «el PIN que tecleaste no es correcto».
    """
    with bd.unidad_de_trabajo(origen=origen_de(request)):
        usuario = acceso.usuario_de_token(token_de(request))
        if usuario is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, {
                "codigo": "sin_sesion",
                "mensaje": "Tu sesión terminó. Vuelve a entrar con tu PIN.",
            })
        if usuario.pin_temporal and not permitir_pin_temporal:
            raise HTTPException(status.HTTP_403_FORBIDDEN, {
                "codigo": "pin_temporal",
                "mensaje": "Antes de seguir, cambia tu PIN inicial.",
            })
        yield usuario


def exigir_cabecera(request: Request) -> None:
    """
    Toda operación que escribe tiene que traer `X-Tableros: 1`.

    Un formulario de otro sitio no puede añadir cabeceras propias sin pasar por
    CORS, que no está habilitado: con esto y la cookie SameSite=Strict, otra
    página no puede capturar en nombre de quien tiene la sesión abierta.
    """
    if request.method not in ("GET", "HEAD", "OPTIONS") \
            and request.headers.get("x-tableros") != "1":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Petición rechazada.")


def tablero_visible(usuario: auth.Usuario, tablero_id: str) -> Tablero:
    """El tablero, si existe y cae en el alcance del usuario. Si no, 404 (no 403)."""
    t = catalogo.cargar().tableros.get(tablero_id)
    if t is None or not usuario.puede_ver(t):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ese tablero no existe o no es tuyo.")
    return t


def a_tablero(t: Tablero) -> modelos.Tablero:
    return modelos.Tablero(
        tablero_id=t.tablero_id, etiqueta=t.etiqueta, grupo=t.grupo, regla=t.regla,
        cc=t.cc, uo=t.uo, banda=t.banda, gl=t.gl, gs=t.gs, activo=t.activo)


def a_usuario(u: auth.Usuario) -> modelos.Usuario:
    return modelos.Usuario(nc=u.nc, nombre=u.nombre, rol=u.rol, alcance=u.alcance,
                           pin_temporal=u.pin_temporal)


def meses(hoy: dt.date | None = None) -> list[modelos.Mes]:
    return [modelos.Mes(anio=a, mes=m, nombre=dominio.nombre_mes(m))
            for a, m in dominio.meses_capturables(hoy)]


_RE_MES = re.compile(r"^(\d{4})-(\d{2})$")


def a_mes(mes: str) -> tuple[int, int]:
    """«2026-09» → (2026, 9). Es la llave de un mes en la URL."""
    m = _RE_MES.match(mes)
    if not m:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "El mes se escribe como 2026-09.")
    anio, numero = int(m.group(1)), int(m.group(2))
    if not 1 <= numero <= 12 or not dominio.ANIO_INICIO <= anio <= dominio.ANIO_FIN:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            "Ese mes queda fuera del calendario de la aplicación.")
    return anio, numero


def por_que_no_se_edita(t: Tablero, anio: int, mes: int,
                        u: auth.Usuario) -> tuple[str, bool]:
    """
    (motivo, es_solo_lectura). Motivo vacío = se puede capturar.

    Es la misma regla para el día, el mes y la matriz: el mes tiene que estar
    abierto, el usuario poder editarlo, y el portavoz manda mientras captura.
    """
    if not dominio.mes_capturable(anio, mes):
        return "Ese mes no se puede capturar: todavía no empieza o queda fuera del " \
               "calendario de la aplicación.", False
    ok, explicacion = u.puede_editar(anio, mes)
    if not ok:
        return explicacion, False
    for s in sesiones.activas(t.tablero_id):
        if s.nc == u.nc:
            continue
        if s.rol == u.rol:
            return f"{s.nombre.title()} tiene abierto este tablero como {s.rol}.", True
        if s.rol == "GS" and u.rol != "GS":
            return f"{s.nombre.title()} está capturando ahora mismo: entras en " \
                   f"modo consulta.", True
    return "", False


def exigir_captura(t: Tablero, anio: int, mes: int, u: auth.Usuario) -> None:
    """Deja escribir, o explica por qué no. Renueva la presencia de paso."""
    motivo, _ = por_que_no_se_edita(t, anio, mes, u)
    if motivo:
        raise HTTPException(status.HTTP_409_CONFLICT, motivo)
    permitido, aviso, solo_lectura = sesiones.abrir(t.tablero_id, u)
    if not permitido or solo_lectura:
        raise HTTPException(status.HTTP_409_CONFLICT, aviso)
