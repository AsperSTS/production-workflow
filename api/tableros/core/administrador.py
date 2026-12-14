"""
Operaciones exclusivas del administrador.

El purgado del histórico existe para la fase de pruebas: se arranca con las
cuentas, puestos y demás datos semilla, pero sin historial real encima.

Tres reglas que este módulo hace cumplir:

  · La semilla NUNCA sobrescribe datos reales. Purgar borra el historial
    capturado y deja intactas la semilla y la configuración.

  · Purgar también deja rastro. El propio borrado se registra en el registro
    `purgas`, que el purgado no toca: si el borrado se pudiera borrar no
    habría auditoría que valga.

  · En la web el rol de la aplicación NO puede borrar la bitácora: la base se
    lo impide. Purgar solo funciona con la unidad de trabajo de administración
    (`bd.unidad_de_trabajo(admin=True)`), que usa la herramienta de línea de
    comandos, y además hay que autorizarlo dentro de la propia transacción.
"""
from __future__ import annotations

from dataclasses import dataclass

import sqlalchemy as sa

from .. import bd, esquema
from . import almacen, rutas

# Qué flujos se borran al purgar. La configuración (cuentas, tableros,
# horarios de turno) NO está aquí: eso es catálogo, no historial.
PREFIJOS_HISTORICO = ("mes/", "anual/", "plantilla/")


@dataclass
class Inventario:
    """Qué hay antes de purgar, para poder mostrarlo y confirmar."""

    bitacoras: int = 0
    csv_publicados: int = 0
    plantillas: int = 0
    bytes_total: int = 0

    @property
    def archivos(self) -> int:
        """Eventos de historial. Se conserva el nombre del MVP."""
        return self.bitacoras + self.csv_publicados + self.plantillas

    @property
    def tamano_legible(self) -> str:
        mb = self.bytes_total / (1024 * 1024)
        return f"{mb:.1f} MB" if mb >= 1 else f"{self.bytes_total / 1024:.0f} KB"


def _es_historico():
    t = esquema.eventos
    return sa.or_(*(t.c.flujo.startswith(p, autoescape=True)
                    for p in PREFIJOS_HISTORICO))


def inventario() -> Inventario:
    t = esquema.eventos
    es_plantilla = t.c.flujo.startswith("plantilla/", autoescape=True)
    fila = bd.conexion().execute(
        sa.select(
            sa.func.count().filter(sa.not_(es_plantilla)),
            sa.func.count().filter(es_plantilla),
            sa.func.coalesce(sa.func.sum(
                sa.func.octet_length(t.c.valor)
                + sa.func.octet_length(t.c.anterior)
                + sa.func.octet_length(t.c.clave)), 0),
        ).where(_es_historico())
    ).one()
    return Inventario(bitacoras=fila[0], plantillas=fila[1],
                      bytes_total=int(fila[2]))


def historial_purgas() -> list[dict]:
    return sorted(almacen.leer_registro("purgas"),
                  key=lambda d: d.get("ts", ""), reverse=True)


def purgar_historico(usuario, motivo: str) -> tuple[bool, str]:
    """
    Borra TODO el historial capturado y deja solo la semilla.

    Solo el administrador. Devuelve (hecho, mensaje).
    """
    if not getattr(usuario, "es_admin", False):
        return False, (
            "Solo el administrador puede borrar el histórico. "
            "Esta operación existe para la fase de pruebas."
        )
    if len(motivo.strip()) < 8:
        return False, "Escribe un motivo claro: el borrado también queda registrado."

    inv = inventario()
    con = bd.conexion()
    # Se registra ANTES de borrar: si algo falla, queda el intento.
    _registrar_purga(usuario, motivo, inv, estado="iniciada")
    try:
        # Punto de guardado: si la base rechaza el borrado, la transacción
        # sigue viva para poder registrar el rechazo.
        with con.begin_nested():
            # La autorización vive solo dentro de esta transacción: en cuanto
            # termina, los triggers vuelven a impedir cualquier borrado.
            con.execute(sa.text("SET LOCAL tableros.purga = 'autorizada'"))
            borrados = con.execute(
                sa.delete(esquema.eventos).where(_es_historico())).rowcount
            con.execute(sa.text("SET LOCAL tableros.purga = ''"))
    except sa.exc.DBAPIError as e:
        causa = type(e.orig).__name__ if e.orig is not None else type(e).__name__
        _registrar_purga(usuario, motivo, inv, estado="rechazada", detalle=causa)
        return False, (
            "La base rechazó el borrado. Purgar solo es posible desde la "
            "herramienta de administración, no desde la aplicación web.\n\n"
            f"{causa}"
        )
    _registrar_purga(usuario, motivo, inv, estado="completada",
                     detalle=f"{borrados} eventos")
    return True, (
        f"Histórico borrado: {borrados} evento(s), {inv.tamano_legible}.\n\n"
        f"Las cuentas, tableros, puestos de la semilla y horarios se conservan: "
        f"son la semilla, no historial."
    )


def _registrar_purga(usuario, motivo: str, inv: Inventario,
                     estado: str, detalle: str = "") -> None:
    sello = almacen.ahora_iso()
    almacen.anexar_registro("purgas", f"{sello}-{estado}".replace(":", "-"), {
        "ts": sello, "estado": estado,
        "usuario_nc": usuario.nc, "usuario_nombre": usuario.nombre,
        "rol": usuario.rol, "pc": rutas.nombre_pc(),
        "motivo": motivo.strip(),
        "archivos": inv.archivos, "bytes": inv.bytes_total,
        "detalle": detalle,
    })


# ------------------------------------------------------- proteccion semilla

def semilla_intacta() -> tuple[bool, str]:
    """
    En el MVP comprobaba que nadie hubiera tocado catalogos.xlsx.

    En la web la semilla vive en la base, solo la cambia la herramienta de
    importación y cada importación queda en el registro `semillas`. No hay
    archivo que vigilar.
    """
    return True, ""
