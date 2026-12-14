"""
Soporte de pruebas: bases de datos desechables y semilla sintética.

Cada módulo de pruebas trabaja sobre su propia base PostgreSQL, creada en el
servidor de desarrollo (`docker compose up -d`) con un nombre aleatorio,
migrada, sembrada y borrada al terminar. Nunca se toca la base `tableros`.

La semilla es la de `app/tests/semilla_prueba.py` del MVP: inventada, con la
forma exacta de la real y datos que no son de nadie.
"""
from __future__ import annotations

import hashlib
import json
import os
import secrets
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from argon2 import PasswordHasher

from tableros import ajustes as modulo_ajustes
from tableros import bd
from tableros.herramientas import importar_mvp

API = Path(__file__).resolve().parents[1]

TABLERO = "2110_RG3_3T"

# PINs de las cuentas de administración DE PRUEBA. No son los de ninguna
# instalación real.
PINES_ADMIN = {"000001": "111222", "000002": "333444", "000003": "555666"}

_LETRAS = ["A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K", "L", "M"]


def _hash_legado(pin: str, nc: str) -> str:
    """El SHA-256 del MVP: la semilla real viene así."""
    return hashlib.sha256(f"{nc}:{pin}".encode()).hexdigest()


def semilla() -> dict[str, list[dict]]:
    tableros = [
        ("2110_RG3_3T", "2110", "RG3_3T", "6332600", "M/G-MA1.2", "BA 1",
         "COLABORADOR DEMO 02", "COLABORADOR DEMO 01", "403069", "1"),
        ("1110_RG1_3T", "1110", "RG1_3T", "6332600", "M/G-MA1.2", "BA 1",
         "COLABORADOR DEMO 02", "PORTAVOZ UNO PRUEBA", "400001", "1"),
        # Otro centro de costos: el alcance de un gerente NO alcanza esto.
        ("4020_RG2_3T", "4020", "RG2_3T", "6332620", "M/G-MA2", "BA 2",
         "LIDER DOS PRUEBA", "PORTAVOZ DOS PRUEBA", "400002", "1"),
        # Basura típica de la carga de RH: no es un grupo y no debe entrar.
        ("TBD_RG1_3T", "TBD", "RG1_3T", "6332600", "M/G-MA1.2", "BA 1",
         "", "", "", "1"),
    ]
    colaboradores = [(TABLERO, "PV", "403069", "COLABORADOR DEMO 01", "Portavoz", "1")]
    colaboradores += [(TABLERO, letra, f"41{i:04d}", f"COLABORADOR PRUEBA {letra}",
                       "Producción", "0") for i, letra in enumerate(_LETRAS)]
    colaboradores += [(tid, "PV", nc, f"PORTAVOZ DE {tid}", "Portavoz", "1")
                      for tid, nc in (("1110_RG1_3T", "400001"),
                                      ("4020_RG2_3T", "400002"))]
    usuarios = [
        ("403069", "COLABORADOR DEMO 01", "GS", TABLERO, "M/G-MA1.2",
         _hash_legado("3069", "403069"), "1", "1"),
        ("400001", "PORTAVOZ UNO PRUEBA", "GS", "1110_RG1_3T", "M/G-MA1.2",
         _hash_legado("0001", "400001"), "1", "1"),
        # Gerente sin capturar, igual que en la semilla real: inactivo.
        ("", "<CAPTURAR FAL>", "FAL", "M/G-MA1.2", "M/G-MA1.2", "", "1", "0"),
    ]
    col_t = ["tablero_id", "grupo", "regla", "cc", "uo", "banda", "gl", "gs",
             "gs_nc", "activo"]
    col_c = ["tablero_id", "letra", "nc", "nombre", "funcion", "es_gs"]
    col_u = ["nc", "nombre", "rol", "alcance", "uo", "pin_hash", "pin_temporal",
             "activo"]
    return {
        "Tableros": [dict(zip(col_t, f, strict=True)) for f in tableros],
        "Colaboradores": [{**dict(zip(col_c, f, strict=True)),
                           "vigente_desde": "", "vigente_hasta": ""}
                          for f in colaboradores],
        "Puestos": [{"tablero_id": tid, "num": str(n),
                     "descripcion": f"PUESTO DE PRUEBA {n}",
                     "vigente_desde": "", "vigente_hasta": ""}
                    for tid in (TABLERO, "1110_RG1_3T", "4020_RG2_3T")
                    for n in range(1, 11)],
        "Usuarios": [dict(zip(col_u, f, strict=True)) for f in usuarios],
    }


def _admins_json() -> str:
    ph = PasswordHasher()
    nombres = ["ADMIN1 - PRUEBAS", "ADMIN2 - PRUEBAS", "ADMIN3 - PRUEBAS"]
    return json.dumps([{"nc": nc, "nombre": nombre, "pin_hash": ph.hash(pin)}
                       for (nc, pin), nombre in zip(PINES_ADMIN.items(), nombres,
                                                    strict=True)])


_VARIABLES = ("TABLEROS_BASE_DATOS_URL", "TABLEROS_BASE_DATOS_URL_ADMIN",
              "TABLEROS_ADMINS", "TABLEROS_ENTORNO")


@contextmanager
def base_temporal(con_semilla: bool = True) -> Iterator[str]:
    """
    Crea una base desechable, apunta la configuración a ella y la borra al salir.

    Se puede anidar: al salir restaura la configuración que hubiera antes.
    """
    base = modulo_ajustes.recargar()
    url_app = sa.engine.make_url(base.base_datos_url)
    url_admin = sa.engine.make_url(base.base_datos_url_admin)
    nombre = f"tableros_prueba_{secrets.token_hex(4)}"

    mantenimiento = sa.create_engine(url_admin, isolation_level="AUTOCOMMIT",
                                     poolclass=sa.pool.NullPool)
    with mantenimiento.connect() as con:
        con.execute(sa.text(f'CREATE DATABASE "{nombre}" OWNER "{url_admin.username}"'))
        con.execute(sa.text(f'REVOKE ALL ON DATABASE "{nombre}" FROM PUBLIC'))
        con.execute(sa.text(
            f'GRANT CONNECT ON DATABASE "{nombre}" TO "{url_app.username}"'))

    previas = {k: os.environ.get(k) for k in _VARIABLES}
    try:
        os.environ["TABLEROS_BASE_DATOS_URL"] = url_app.set(database=nombre) \
            .render_as_string(hide_password=False)
        os.environ["TABLEROS_BASE_DATOS_URL_ADMIN"] = url_admin.set(database=nombre) \
            .render_as_string(hide_password=False)
        os.environ["TABLEROS_ADMINS"] = previas["TABLEROS_ADMINS"] or _admins_json()
        os.environ["TABLEROS_ENTORNO"] = "pruebas"
        modulo_ajustes.recargar()
        bd.reiniciar_motor()

        cfg = Config(str(API / "alembic.ini"))
        cfg.attributes["url"] = os.environ["TABLEROS_BASE_DATOS_URL_ADMIN"]
        cfg.attributes["rol_app"] = url_app.username
        cfg.attributes["sin_logs"] = True
        command.upgrade(cfg, "head")

        if con_semilla:
            with bd.unidad_de_trabajo(origen="PRUEBAS", admin=True):
                importar_mvp.cargar_semilla(semilla(), "semilla de prueba")
        yield nombre
    finally:
        bd.reiniciar_motor()
        for k, v in previas.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        modulo_ajustes.recargar()
        with mantenimiento.connect() as con:
            con.execute(sa.text(f'DROP DATABASE IF EXISTS "{nombre}" WITH (FORCE)'))
        mantenimiento.dispose()
