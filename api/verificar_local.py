"""Run backend tests against a disposable, synthetic Docker database.

Use the tableros-web Python environment. Credentials exist only in the child
process environment; the randomly named Compose project is removed afterward.
No development/production databases or reference files are modified.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import secrets
import subprocess
import sys
from pathlib import Path

from argon2 import PasswordHasher

API = Path(__file__).resolve().parent
WEB = API.parent
EVIDENCE = WEB.parent / "docs" / "evidence"


def ejecutar(puerto: int, pruebas: list[str]) -> int:
    proyecto = f"tableros-verificacion-{secrets.token_hex(4)}"
    clave_owner = secrets.token_hex(24)
    clave_app = secrets.token_hex(24)
    entorno = dict(os.environ)
    entorno.update({
        "TABLEROS_PG_OWNER_PASSWORD": clave_owner,
        "TABLEROS_PG_APP_PASSWORD": clave_app,
        "TABLEROS_PRUEBAS_PUERTO": str(puerto),
        "TABLEROS_BASE_DATOS_URL": (
            f"postgresql+psycopg://tableros_app:{clave_app}@127.0.0.1:{puerto}/tableros"),
        "TABLEROS_BASE_DATOS_URL_ADMIN": (
            f"postgresql+psycopg://tableros_owner:{clave_owner}@127.0.0.1:{puerto}/tableros"),
        "TABLEROS_ENTORNO": "pruebas",
        "TZ": "America/Mexico_City",
    })
    ph = PasswordHasher()
    entorno["TABLEROS_ADMINS"] = json.dumps([
        {"nc": nc, "nombre": f"ADMIN{i} - PRUEBAS", "pin_hash": ph.hash(pin)}
        for i, (nc, pin) in enumerate(
            (("000001", "111222"), ("000002", "333444"), ("000003", "555666")), 1)
    ])
    compose = ["docker", "compose", "--project-name", proyecto,
               "--file", str(WEB / "compose.verificacion.yaml")]
    registro: dict = {
        "date": dt.datetime.now(dt.UTC).isoformat(),
        "task": "P2.1", "project": proyecto, "status": "RUNNING",
        "synthetic_only": True, "steps": [],
    }
    EVIDENCE.mkdir(exist_ok=True)

    def correr(args: list[str], timeout: int) -> subprocess.CompletedProcess:
        resultado = subprocess.run(  # noqa: S603 — fixed tools, arguments, no shell
            args, cwd=API, env=entorno, capture_output=True, text=True, timeout=timeout)
        texto = resultado.stdout + resultado.stderr
        for clave in (clave_owner, clave_app):
            texto = texto.replace(clave, "[REDACTED]")
        registro["steps"].append({
            "command": args, "exit_code": resultado.returncode, "output": texto,
        })
        print(texto[-4000:], flush=True)
        return resultado

    salida = 1
    try:
        inicio = correr(compose + ["up", "--detach", "--wait", "--wait-timeout", "90"], 120)
        if inicio.returncode:
            registro["status"] = "BLOCKED"
        else:
            registro["database_ready"] = True
            resultado = correr([sys.executable, "-m", "pytest", "-q", "--tb=short", *pruebas], 300)
            salida = resultado.returncode
            registro["status"] = "OK" if salida == 0 else "NOK"
    except (OSError, subprocess.TimeoutExpired) as exc:
        registro["status"] = "BLOCKED"
        registro["error_type"] = type(exc).__name__
        print(f"Verification blocked: {type(exc).__name__}", flush=True)
    finally:
        try:
            limpieza = correr(compose + ["down", "--volumes", "--remove-orphans"], 60)
            registro["cleanup_ok"] = limpieza.returncode == 0
            if not registro["cleanup_ok"]:
                registro["status"] = "NOK"
                salida = 1
        except (OSError, subprocess.TimeoutExpired) as exc:
            registro["cleanup_ok"] = False
            registro["cleanup_error_type"] = type(exc).__name__
            registro["status"] = "NOK"
            salida = 1
        (EVIDENCE / "backend-latest.json").write_text(
            json.dumps(registro, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return salida


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--puerto", type=int, default=55432)
    parser.add_argument("pruebas", nargs="*", help="Optional pytest test node paths")
    args = parser.parse_args()
    if not 1024 <= args.puerto <= 65535:
        parser.error("Use a port between 1024 and 65535")
    return ejecutar(args.puerto, args.pruebas)


if __name__ == "__main__":
    raise SystemExit(main())
