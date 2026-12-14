"""
Esquema de la base de datos.

La regla del MVP se conserva tal cual: **nada se reescribe**. Lo que antes eran
archivos NDJSON de solo anexar ahora son dos tablas de solo anexar, y la base
lo hace cumplir por dos vías:

  · triggers: un UPDATE, DELETE o TRUNCATE sobre la bitácora falla aunque lo
    intente el dueño de las tablas;
  · permisos: el rol con el que corre la aplicación solo puede leer e insertar
    en la bitácora. Ni siquiera tiene permiso de borrar.

El purgado del histórico (fase de pruebas) no pasa por la aplicación web: se
corre con la herramienta de administración, con el rol dueño, y autorizándolo
dentro de su propia transacción. Queda registrado aparte.

Los triggers y los permisos se instalan en `migraciones/versions/0001_*.py`.

    eventos           la bitácora: journal mensual, plantilla, listas anuales
                      y horarios de turno. Un renglón por evento del núcleo.
    registros         alta de cuentas, tableros, cambios de PIN, purgas e
                      importaciones de semilla. Un renglón por línea NDJSON.
    semilla           catalogos.xlsx importado. No es historial: se reemplaza.
    sesiones_tablero  quién tiene abierto un tablero (latido).
    sesiones_web      sesiones de acceso a la API.
    intentos_acceso   intentos de PIN, para bloquear a quien prueba a ciegas.
"""
from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

metadata = sa.MetaData(naming_convention={
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "pk": "pk_%(table_name)s",
})

# Identificadores (flujos, claves, tableros): se comparan byte a byte. Con la
# collation "C" un índice normal sirve también para buscar por prefijo
# (`flujo LIKE 'mes/2110_RG3_3T/%'`) sea cual sea la collation de la base.
IDENT = sa.Text(collation="C")


def _id() -> sa.Column:
    return sa.Column("id", sa.BigInteger, sa.Identity(always=True),
                     primary_key=True)


def _registrado_en() -> sa.Column:
    return sa.Column("registrado_en", sa.DateTime(timezone=True),
                     nullable=False, server_default=sa.func.now())


eventos = sa.Table(
    "eventos", metadata,
    _id(),
    # El "archivo" al que pertenece el evento. Ver core/rutas.py.
    sa.Column("flujo", IDENT, nullable=False),
    # Instante de la captura. El núcleo lo maneja como hora local de la
    # planta; almacen.py convierte en los dos sentidos.
    sa.Column("ts", sa.DateTime(timezone=True), nullable=False),
    sa.Column("usuario_nc", IDENT, nullable=False),
    sa.Column("usuario_nombre", sa.Text, nullable=False),
    sa.Column("rol", IDENT, nullable=False),
    sa.Column("pc", sa.Text, nullable=False),
    sa.Column("seq", sa.Integer, nullable=False),
    sa.Column("entidad", IDENT, nullable=False),
    sa.Column("tablero", IDENT, nullable=False),
    sa.Column("clave", IDENT, nullable=False),
    sa.Column("valor", sa.Text, nullable=False),
    sa.Column("anterior", sa.Text, nullable=False, server_default=""),
    sa.Column("motivo", sa.Text, nullable=False, server_default=""),
    sa.Column("autorizado_por", sa.Text, nullable=False, server_default=""),
    # SHA-256 de la firma del evento: importar dos veces lo mismo no duplica.
    sa.Column("firma", sa.CHAR(64), nullable=False),
    _registrado_en(),
    sa.UniqueConstraint("flujo", "firma"),
    sa.Index(None, "flujo", "id"),
    sa.Index(None, "tablero", "entidad", "ts"),
)

registros = sa.Table(
    "registros", metadata,
    _id(),
    sa.Column("registro", IDENT, nullable=False),
    sa.Column("llave", IDENT, nullable=False),
    # El `ts` de la línea original, como texto ISO: se ordena igual que en el
    # MVP. El instante en que entró a la base está en `registrado_en`.
    sa.Column("ts", IDENT, nullable=False),
    sa.Column("datos", JSONB, nullable=False),
    sa.Column("firma", sa.CHAR(64), nullable=False),
    _registrado_en(),
    sa.UniqueConstraint("registro", "llave", "firma"),
    sa.Index(None, "registro", "ts", "id"),
)

semilla = sa.Table(
    "semilla", metadata,
    _id(),
    sa.Column("hoja", IDENT, nullable=False),
    sa.Column("fila", sa.Integer, nullable=False),
    sa.Column("datos", JSONB, nullable=False),
    sa.Column("lote", sa.CHAR(64), nullable=False),
    _registrado_en(),
    sa.UniqueConstraint("hoja", "fila"),
)

sesiones_tablero = sa.Table(
    "sesiones_tablero", metadata,
    sa.Column("tablero_id", IDENT, primary_key=True),
    sa.Column("rol", IDENT, primary_key=True),
    sa.Column("nc", IDENT, nullable=False),
    sa.Column("nombre", sa.Text, nullable=False),
    sa.Column("pc", sa.Text, nullable=False),
    sa.Column("desde", sa.DateTime(timezone=True), nullable=False),
    sa.Column("latido", sa.DateTime(timezone=True), nullable=False),
)

sesiones_web = sa.Table(
    "sesiones_web", metadata,
    # Solo el hash del token: una copia de la base no da acceso a nadie.
    sa.Column("token_hash", sa.CHAR(64), primary_key=True),
    sa.Column("nc", IDENT, nullable=False),
    sa.Column("origen", sa.Text, nullable=False, server_default=""),
    sa.Column("creada_en", sa.DateTime(timezone=True), nullable=False,
              server_default=sa.func.now()),
    sa.Column("expira_en", sa.DateTime(timezone=True), nullable=False),
    sa.Column("cerrada_en", sa.DateTime(timezone=True)),
    sa.Index(None, "nc"),
)

permisos_correccion = sa.Table(
    "permisos_correccion", metadata,
    # El permiso que un GL, gerente o administrador dio con su PIN para
    # corregir UN día de UN tablero, dentro de UNA sesión web. En el MVP vivía
    # en memoria mientras la pantalla estaba abierta; aquí caduca solo. No es
    # historial: lo que queda para siempre es `autorizado_por` en cada evento.
    sa.Column("token_hash", sa.CHAR(64), primary_key=True),
    sa.Column("tablero_id", IDENT, primary_key=True),
    sa.Column("fecha", sa.Date, primary_key=True),
    sa.Column("firma", sa.Text, nullable=False),
    sa.Column("autorizado_nc", IDENT, nullable=False),
    sa.Column("expira_en", sa.DateTime(timezone=True), nullable=False),
)

intentos_acceso = sa.Table(
    "intentos_acceso", metadata,
    _id(),
    sa.Column("nc", IDENT, nullable=False),
    sa.Column("origen", sa.Text, nullable=False),
    sa.Column("exito", sa.Boolean, nullable=False),
    sa.Column("ts", sa.DateTime(timezone=True), nullable=False,
              server_default=sa.func.now()),
    sa.Index(None, "nc", "ts"),
    sa.Index(None, "origen", "ts"),
)
