"""Permisos de corrección de un día, ligados a la sesión web.

Revisión: 0002
Anterior: 0001
Fecha: 2026-09-15
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _rol_app() -> str:
    from tableros.ajustes import ajustes
    rol = op.get_context().config.attributes.get("rol_app") or ajustes().rol_app
    if not rol.replace("_", "").isalnum():
        raise ValueError(f"Nombre de rol no válido: {rol!r}")
    return rol


def upgrade() -> None:
    op.create_table(
        "permisos_correccion",
        sa.Column("token_hash", sa.CHAR(length=64), nullable=False),
        sa.Column("tablero_id", sa.Text(collation="C"), nullable=False),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("firma", sa.Text(), nullable=False),
        sa.Column("autorizado_nc", sa.Text(collation="C"), nullable=False),
        sa.Column("expira_en", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("token_hash", "tablero_id", "fecha",
                                name=op.f("pk_permisos_correccion")),
    )
    rol = _rol_app()
    op.execute(f"""
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{rol}') THEN
        GRANT SELECT, INSERT, UPDATE, DELETE ON permisos_correccion TO {rol};
    END IF;
END $$;
""")


def downgrade() -> None:
    op.drop_table("permisos_correccion")
