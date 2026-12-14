"""
Entorno de Alembic.

Corre con el rol dueño de las tablas (`TABLEROS_BASE_DATOS_URL_ADMIN`). Las
pruebas le pasan su propia base y rol en `config.attributes`:

    config.attributes["url"]       base de datos destino
    config.attributes["rol_app"]   rol al que la migración inicial da permisos
"""
from __future__ import annotations

from logging.config import fileConfig

import sqlalchemy as sa
from alembic import context

from tableros import esquema
from tableros.ajustes import ajustes

config = context.config
if config.config_file_name is not None and not config.attributes.get("sin_logs"):
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = esquema.metadata


def _url() -> str:
    return config.attributes.get("url") or ajustes().base_datos_url_admin


def run_migrations_offline() -> None:
    context.configure(url=_url(), target_metadata=target_metadata,
                      literal_binds=True, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    motor = sa.create_engine(_url(), poolclass=sa.pool.NullPool)
    with motor.connect() as conexion:
        context.configure(connection=conexion, target_metadata=target_metadata,
                          compare_type=True)
        with context.begin_transaction():
            context.run_migrations()
    motor.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
