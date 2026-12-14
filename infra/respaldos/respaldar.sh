#!/bin/sh
# Respaldo de la base de Production Workflow.
#
#   sh infra/respaldos/respaldar.sh            desde la raíz del repo, con la pila levantada
#
# Se guarda comprimido y con la fecha en el nombre, dentro del propio volumen
# del contenedor (`/respaldos`), que en el servidor es esta carpeta. Copiarlo
# fuera de la máquina es parte del procedimiento de planta, no de este script:
# un respaldo que vive en el mismo disco que la base no es un respaldo.
#
# La bitácora es de solo anexar, así que un `pg_dump` consistente basta: no
# hay actualizaciones en vuelo que puedan quedar a medias.
set -eu

COMPOSE="${COMPOSE:-docker compose -f compose.produccion.yaml}"
FECHA="$(date +%Y%m%d-%H%M)"
ARCHIVO="tableros-${FECHA}.sql.gz"

$COMPOSE exec -T postgres sh -c \
  "pg_dump -U tableros_owner -d tableros --format=plain | gzip -9 > /respaldos/${ARCHIVO}"

echo "Respaldo escrito: infra/respaldos/${ARCHIVO}"
echo "Cópialo fuera de este servidor: en el mismo disco que la base no es un respaldo."
