"""
Configuración del servidor, leída del entorno (en desarrollo, de `.env`).

Nada sensible vive en el código. En el MVP las tres cuentas de administración
estaban escritas en `auth.py` junto con su PIN; aquí solo existen si el
servidor las recibe por entorno, y con el PIN ya cifrado con Argon2id
(`python -m tableros.herramientas.hash_pin`).

Los valores por defecto son los SEGUROS: sin URL de base no arranca, y fuera
de desarrollo la cookie de sesión siempre es `Secure`.
"""
from __future__ import annotations

import os
import time
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

RAIZ_WEB = Path(__file__).resolve().parents[2]


class CuentaAdmin(BaseModel):
    nc: str
    nombre: str
    pin_hash: str

    @field_validator("pin_hash")
    @classmethod
    def _solo_argon2(cls, v: str) -> str:
        if not v.startswith("$argon2id$"):
            raise ValueError(
                "El PIN de administración debe venir cifrado con Argon2id "
                "(python -m tableros.herramientas.hash_pin), nunca en claro.")
        return v


class Ajustes(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="TABLEROS_",
        env_file=RAIZ_WEB / ".env",
        extra="ignore",
    )

    # Dos conexiones a la misma base, con dos roles distintos:
    #   · la aplicación, que solo puede leer e insertar en la bitácora;
    #   · las migraciones y la importación, con el rol dueño de las tablas.
    base_datos_url: str
    base_datos_url_admin: str
    rol_app: str = "tableros_app"
    pool_conexiones: int = 5
    # Ninguna consulta de la aplicación debería tardar más que esto.
    limite_consulta_ms: int = 30_000

    # La planta vive en hora del centro de México, y el núcleo decide con
    # `date.today()` qué día está abierto. Un servidor en UTC cerraría el día
    # seis horas antes.
    zona_horaria: str = "America/Mexico_City"
    entorno: Literal["desarrollo", "pruebas", "produccion"] = "produccion"

    # JSON: [{"nc": "000001", "nombre": "...", "pin_hash": "$argon2id$..."}]
    admins: list[CuentaAdmin] = []

    sesion_horas: int = 12

    # Intentos fallidos de PIN antes de bloquear, y por cuánto tiempo.
    intentos_maximos: int = 5
    bloqueo_minutos: int = 15

    @property
    def es_produccion(self) -> bool:
        return self.entorno == "produccion"

    @property
    def cookie_segura(self) -> bool:
        """En producción va detrás de HTTPS: la cookie nunca viaja en claro."""
        return self.entorno == "produccion"


@lru_cache(maxsize=1)
def ajustes() -> Ajustes:
    return Ajustes()


def recargar() -> Ajustes:
    ajustes.cache_clear()
    return ajustes()


def aplicar_zona_horaria() -> None:
    """Fija la zona del proceso para que `date.today()` sea el día de la planta."""
    os.environ["TZ"] = ajustes().zona_horaria
    if hasattr(time, "tzset"):
        time.tzset()
