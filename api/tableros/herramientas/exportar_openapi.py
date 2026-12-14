"""
Escribe el contrato de la API en `api/openapi.json`.

    python -m tableros.herramientas.exportar_openapi

El frontend saca de ese archivo sus tipos de TypeScript (`pnpm api:tipos`).
Vive en el repositorio para que un cambio de contrato se vea en la revisión, y
`tests/test_contrato.py` falla si la API cambia sin volver a exportarlo.
"""
from __future__ import annotations

import json
from pathlib import Path

DESTINO = Path(__file__).resolve().parents[2] / "openapi.json"


def contrato() -> str:
    from ..api.app import crear_app

    return json.dumps(crear_app().openapi(), ensure_ascii=False, indent=2) + "\n"


def main() -> int:
    DESTINO.write_text(contrato(), encoding="utf-8")
    print(f"Contrato escrito en {DESTINO}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
