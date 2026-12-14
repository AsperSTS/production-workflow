"""El contrato que usa el frontend tiene que ser el de la API actual."""
from __future__ import annotations

from tableros.herramientas import exportar_openapi, exportar_validacion


def test_el_contrato_exportado_esta_al_dia():
    assert exportar_openapi.DESTINO.read_text(encoding="utf-8") == exportar_openapi.contrato(), (
        "La API cambió y el frontend compilaría contra el contrato viejo. Ejecuta "
        "`python -m tableros.herramientas.exportar_openapi` y luego `pnpm api:tipos` "
        "en frontend.")


def test_la_validacion_runtime_esta_al_dia():
    assert exportar_validacion.DESTINO.read_text(encoding="utf-8") == exportar_validacion.contenido()
