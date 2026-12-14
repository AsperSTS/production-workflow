"""Loopback-only browser fixture backed by disposable PostgreSQL and local images.

Synthetic sessions are created by the fixture through the normal login API,
never by typing PINs in browser automation. The controls exist only in this
test proxy; production application routes and authentication are unchanged.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import http.client
import http.server
import json
import os
import secrets
import signal
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from zoneinfo import ZoneInfo

from argon2 import PasswordHasher
from ensayar_despliegue import PG, SEED, TABLERO, WEB

PREPARAR = SEED + '''
import datetime as dt
from tableros.core import auth,almacen,catalogo
from tableros.core.asistencia import Asistencia
with bd.unidad_de_trabajo(origen="NAVEGADOR-SINTETICO"):
    ok,msg=auth.cambiar_pin("403069","3069",os.environ["ENSAYO_PIN"])
    assert ok,msg
    hoy=dt.date.today()
    usuario=auth.Usuario("403069","GS SINTETICO","GS",["2110_RG3_3T"])
    a=Asistencia("2110_RG3_3T",hoy.year,hoy.month,catalogo.cargar(),
        almacen.Journal("2110_RG3_3T",hoy.year,hoy.month,usuario))
    a.fijar_turno("3")
    for nc in ("410000","410001","410002"): a.fijar_flex(nc,5,3)
    ok,msg=registro.crear_cuenta(registro.SolicitudCuenta(
        nc="870000",nombre="GERENTE SINTETICO",rol="FAL",alcance=["6332600"]),
        os.environ["ENSAYO_PIN"])
    assert ok,msg
print("Browser fixture ready")
'''


def ejecutar(imagen: str, minutos: int, plantilla_grande: bool = False, demora_inicial: bool = False,
             fallo_demorado: bool = False, objetivo_fallo: str = 'asistencia') -> int:
    proyecto = f"tableros-navegador-{secrets.token_hex(4)}"
    owner, app = secrets.token_hex(24), secrets.token_hex(24)
    pin = str(secrets.randbelow(90000000) + 10000000)
    env = dict(os.environ)
    env.update({"ENSAYO_OWNER": owner, "ENSAYO_APP": app, "ENSAYO_PIN": pin,
                "ENSAYO_ADMINS": json.dumps([{"nc": "000001", "nombre": "ADMIN SINTETICO",
                                             "pin_hash": PasswordHasher().hash(pin)}])})
    evidencia: dict = {"date": dt.datetime.now(dt.UTC).isoformat(), "task": "P4.1/P4.3",
                        "synthetic_only": True, "project": proyecto, "image": imagen,
                        "test_controls_in_production": False, "network_faults": [],
                        "status": "RUNNING"}
    evidencia["large_roster"] = plantilla_grande
    evidencia["fault_target"] = objetivo_fallo
    preparar = PREPARAR
    if plantilla_grande:
        # Test-only historical roster; production code receives normal records.
        preparar = preparar.replace("datos=semilla()", '''datos=semilla()
for i in range(70):
    datos["Colaboradores"].append({"tablero_id":"2110_RG3_3T",
        "letra":f"Z{i:02d}","nc":str(930000+i),"nombre":f"PERSONA SINTETICA {i}",
        "funcion":"Produccion","es_gs":"0","vigente_desde":"","vigente_hasta":""})''')
    stop = threading.Event()
    server = None
    signal.signal(signal.SIGTERM, lambda *_args: stop.set())
    signal.signal(signal.SIGINT, lambda *_args: stop.set())
    with tempfile.TemporaryDirectory(prefix="ma-navegador-") as temporal:
        compose_file = Path(temporal) / "compose.json"
        compose_file.write_text(json.dumps({"services": {
            "postgres": {"image": PG, "pull_policy": "never", "environment": {
                "POSTGRES_DB": "tableros", "POSTGRES_USER": "tableros_owner",
                "POSTGRES_PASSWORD": "${ENSAYO_OWNER}", "TABLEROS_PG_APP_PASSWORD": "${ENSAYO_APP}"},
                "volumes": ["navegador-pg:/var/lib/postgresql/data",
                            f"{WEB / 'infra/postgres/init'}:/docker-entrypoint-initdb.d:ro"],
                "healthcheck": {"test": ["CMD-SHELL", "pg_isready -U tableros_owner -d tableros"],
                                "interval": "2s", "timeout": "3s", "retries": 30}},
            "api": {"image": imagen, "pull_policy": "never", "ports": ["127.0.0.1::8000"],
                    "read_only": True, "tmpfs": ["/tmp"], "security_opt": ["no-new-privileges:true"],
                    "volumes": [f"{WEB / 'frontend/dist'}:/app/frontend/dist:ro"],
                    "environment": {
                        "TABLEROS_BASE_DATOS_URL": "postgresql+psycopg://tableros_app:${ENSAYO_APP}@postgres/tableros",
                        "TABLEROS_BASE_DATOS_URL_ADMIN": "postgresql+psycopg://tableros_owner:${ENSAYO_OWNER}@postgres/tableros",
                        "TABLEROS_ADMINS": "${ENSAYO_ADMINS}", "TABLEROS_ENTORNO": "pruebas",
                        "ENSAYO_PIN": "${ENSAYO_PIN}", "TZ": "America/Mexico_City"},
                    "depends_on": {"postgres": {"condition": "service_healthy"}}}},
            "volumes": {"navegador-pg": {}}}))
        compose = ["docker", "compose", "--project-name", proyecto, "--file", str(compose_file)]

        def correr(args: list[str], timeout: int = 120) -> bytes:
            result = subprocess.run(args, env=env, capture_output=True, timeout=timeout, check=False)
            if result.returncode:
                raise RuntimeError(f"Fixture command failed: {args[:2]}")
            return result.stdout

        def inventario() -> dict:
            result = {}
            for tabla in ("eventos", "registros", "semilla"):
                rows = correr(compose + ["exec", "-T", "postgres", "psql", "-U", "tableros_owner",
                    "-d", "tableros", "-At", "-v", "ON_ERROR_STOP=1", "-c",
                    f"SELECT row_to_json(t)::text FROM {tabla} t ORDER BY id"])
                result[tabla] = {"count": len(rows.splitlines()), "sha256": hashlib.sha256(rows).hexdigest()}
            return result

        try:
            correr(["docker", "image", "inspect", imagen])
            correr(compose + ["up", "-d", "--wait", "postgres"])
            correr(compose + ["run", "--rm", "--no-deps", "--workdir", "/app/api",
                              "--entrypoint", "alembic", "api", "upgrade", "head"])
            correr(compose + ["run", "--rm", "--no-deps", "--workdir", "/app/api",
                              "--entrypoint", "python", "api", "-c", preparar])
            correr(compose + ["up", "-d", "--wait", "--wait-timeout", "90", "api"])
            puerto = int(correr(compose + ["port", "api", "8000"]).decode().strip().rsplit(":", 1)[1])
            evidencia["before"] = inventario()
            fallo = {"mode": "interrumpida_lenta" if fallo_demorado else "lenta" if demora_inicial else "normal"}
            lock = threading.Lock()
            roles = {"gs": "403069", "gl": "880000", "fal": "870000", "admin": "000001"}
            hoy = dt.datetime.now(ZoneInfo("America/Mexico_City")).date()
            destino = f"/t/{TABLERO}/asistencia/{hoy.isoformat()}"

            class Proxy(http.server.BaseHTTPRequestHandler):
                protocol_version = "HTTP/1.1"

                def log_message(self, *_args) -> None:
                    pass

                def enviar(self) -> None:
                    if self.path.startswith("/__ensayo/iniciar/"):
                        rol = self.path.removeprefix("/__ensayo/iniciar/")
                        if rol not in roles:
                            self.send_error(404)
                            return
                        conexion = http.client.HTTPConnection("127.0.0.1", puerto, timeout=10)
                        try:
                            conexion.request("POST", "/api/sesion", json.dumps({"nc": roles[rol], "pin": pin}),
                                             {"Content-Type": "application/json", "X-Tableros": "1"})
                            respuesta = conexion.getresponse()
                            respuesta.read()
                            if respuesta.status != 200:
                                self.send_error(502, "Synthetic login failed")
                                return
                            self.send_response(303)
                            self.send_header("Set-Cookie", respuesta.getheader("Set-Cookie"))
                            self.send_header("Location", destino)
                            self.send_header("Cache-Control", "no-store")
                            self.send_header("Content-Length", "0")
                            self.end_headers()
                        finally:
                            conexion.close()
                        return
                    if self.path == "/__ensayo/autorizar/cerrado":
                        # Fixed synthetic board/date and normal authorization API.
                        # The PIN never enters browser automation or evidence.
                        fecha = (hoy - dt.timedelta(days=8)).isoformat()
                        conexion = http.client.HTTPConnection("127.0.0.1", puerto, timeout=10)
                        try:
                            conexion.request("POST", f"/api/tableros/{TABLERO}/asistencia/{fecha}/autorizacion",
                                json.dumps({"nc": roles["gl"], "pin": pin}),
                                {"Content-Type": "application/json", "X-Tableros": "1",
                                 "Cookie": self.headers.get("Cookie", "")})
                            respuesta = conexion.getresponse()
                            respuesta.read()
                            evidencia["closed_day_authorization"] = {"status": respuesta.status,
                                "date": fecha, "board": TABLERO, "normal_api": True}
                            if respuesta.status != 200:
                                self.send_error(502, "Synthetic authorization failed")
                                return
                            self.send_response(303)
                            self.send_header("Location", f"/t/{TABLERO}/asistencia/{fecha}")
                            self.send_header("Cache-Control", "no-store")
                            self.send_header("Content-Length", "0")
                            self.end_headers()
                        finally:
                            conexion.close()
                        return
                    if self.path in {"/__ensayo/red/lenta", "/__ensayo/red/interrumpida", "/__ensayo/red/normal"}:
                        with lock:
                            fallo["mode"] = self.path.rsplit("/", 1)[1]
                        content = b"Synthetic next-write network mode configured."
                        self.send_response(200)
                        self.send_header("Content-Type", "text/plain")
                        self.send_header("Cache-Control", "no-store")
                        self.send_header("Content-Length", str(len(content)))
                        self.end_headers()
                        self.wfile.write(content)
                        return
                    body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
                    mode = "normal"
                    if self.command in {"POST", "PUT", "PATCH", "DELETE"} and f"/{objetivo_fallo}/" in self.path:
                        with lock:
                            mode, fallo["mode"] = fallo["mode"], "normal"
                            if mode != "normal":
                                evidencia["network_faults"].append({"mode": mode, "method": self.command,
                                                                    "path": self.path})
                    if mode == "interrumpida_lenta":
                        time.sleep(4)
                    if mode in {"interrumpida", "interrumpida_lenta"}:
                        # A complete gateway failure prevents browser transport
                        # retries from hiding the interrupted upstream request.
                        content = b'{"detail":"Red de ensayo interrumpida. Reintenta la captura."}'
                        self.send_response(503)
                        self.send_header("Content-Type", "application/json")
                        self.send_header("Content-Length", str(len(content)))
                        self.end_headers()
                        self.wfile.write(content)
                        return
                    if mode == "lenta":
                        time.sleep(2)
                    conexion = http.client.HTTPConnection("127.0.0.1", puerto, timeout=15)
                    headers = {k: v for k, v in self.headers.items()
                               if k.lower() not in {"connection", "host", "x-forwarded-for", "x-forwarded-proto"}}
                    headers.update({"Host": self.headers["Host"], "X-Forwarded-For": "127.0.0.1"})
                    try:
                        conexion.request(self.command, self.path, body=body, headers=headers)
                        respuesta = conexion.getresponse()
                        content = respuesta.read()
                        self.send_response(respuesta.status)
                        for k, v in respuesta.getheaders():
                            if k.lower() not in {"transfer-encoding", "content-length", "connection", "server", "date"}:
                                self.send_header(k, v)
                        self.send_header("Content-Length", str(len(content)))
                        self.end_headers()
                        self.wfile.write(content)
                    finally:
                        conexion.close()

                do_GET = enviar
                do_POST = enviar
                do_PUT = enviar
                do_PATCH = enviar
                do_DELETE = enviar

            server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Proxy)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            evidencia["origin"] = f"http://127.0.0.1:{server.server_port}"
            print(json.dumps({"origin": evidencia["origin"], "gs": "/__ensayo/iniciar/gs",
                              "gl": "/__ensayo/iniciar/gl", "fal": "/__ensayo/iniciar/fal",
                              "admin": "/__ensayo/iniciar/admin",
                              "authorize_closed_day": "/__ensayo/autorizar/cerrado",
                              "slow": "/__ensayo/red/lenta", "interrupted": "/__ensayo/red/interrumpida",
                              "duration_minutes": minutos}), flush=True)
            stop.wait(minutos * 60)
            evidencia["after"] = inventario()
            evidencia["status"] = "FIXTURE_COMPLETED"
        except (RuntimeError, OSError, ValueError, subprocess.TimeoutExpired) as exc:
            evidencia["status"] = "NOK"
            evidencia["error_type"] = type(exc).__name__
            print(f"Browser fixture NOK: {type(exc).__name__}", flush=True)
        finally:
            if server is not None:
                server.shutdown()
                server.server_close()
            try:
                correr(compose + ["down", "--volumes", "--remove-orphans"], timeout=60)
                evidencia["cleanup_ok"] = True
            except (RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
                evidencia["cleanup_ok"] = False
                evidencia["cleanup_error_type"] = type(exc).__name__
            (WEB.parent / "docs/evidence/browser-fixture.json").write_text(json.dumps(evidencia, indent=2) + "\n")
    return 0 if evidencia["status"] == "FIXTURE_COMPLETED" and evidencia.get("cleanup_ok") else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", default="tableros-ma-concept:verification-4")
    parser.add_argument("--minutes", type=int, default=30)
    parser.add_argument("--large-roster", action="store_true", help="Add 70 disposable synthetic roster rows")
    red = parser.add_mutually_exclusive_group()
    red.add_argument("--slow-first-write", action="store_true", help="Delay the first synthetic attendance write")
    red.add_argument("--delayed-failure-first-write", action="store_true",
                     help="Reject the first synthetic attendance write after four seconds")
    parser.add_argument("--fault-target", choices=("asistencia", "contramedidas", "avisos", "ajustes", "metas", "rutina", "cincos"),
                        default="asistencia", help="Synthetic API scope for the first-write fault")
    args = parser.parse_args()
    if not 1 <= args.minutes <= 60:
        parser.error("Fixture duration must be between 1 and 60 minutes")
    raise SystemExit(ejecutar(args.image, args.minutes, args.large_roster, args.slow_first_write,
                             args.delayed_failure_first_write, args.fault_target))
