#!/bin/sh
# Se ejecuta UNA vez, al crear el volumen de la base.
#
#   tableros_owner  dueño de las tablas (lo crea la imagen con POSTGRES_USER)
#   tableros_app    con el que corre la aplicación: los permisos concretos se
#                   otorgan en la migración inicial (solo leer e insertar en la
#                   bitácora)
#
# Crea también la base de pruebas, para que `pytest` nunca toque la de trabajo.
set -eu

psql -v ON_ERROR_STOP=1 \
     -v app_password="$TABLEROS_PG_APP_PASSWORD" \
     --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'EOSQL'
CREATE ROLE tableros_app LOGIN PASSWORD :'app_password';
REVOKE ALL ON DATABASE tableros FROM PUBLIC;
GRANT CONNECT ON DATABASE tableros TO tableros_app;

CREATE DATABASE tableros_pruebas OWNER tableros_owner;
REVOKE ALL ON DATABASE tableros_pruebas FROM PUBLIC;
GRANT CONNECT ON DATABASE tableros_pruebas TO tableros_app;
EOSQL
