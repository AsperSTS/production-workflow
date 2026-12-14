"""Disposable local HTTPS rehearsal using an already reviewed application image.

Run with the tableros-web Python environment. No images are downloaded, no
existing Compose projects are changed, and all credentials/certificates/backups
live in a temporary directory. This prepares Phase 5; it cannot waive Phase 4.
The standard-library proxy is a test fixture, not a production proxy.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import hashlib
import http.client
import http.server
import json
import os
import secrets
import ssl
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

from argon2 import PasswordHasher

WEB = Path(__file__).resolve().parents[1]
EVIDENCE = WEB.parent / "docs/evidence/deployment-precheck.json"
PG = "postgres:17.11-alpine@sha256:18cfe3ef5e6815560c98237d6216d1e5119702fb0f3894c8785dd58b8bbe5d73"
TABLERO = "2110_RG3_3T"

# Trusted local fixture code, executed only inside the disposable image.
SEED = '''
import sys,json,os
sys.path.insert(0,"/app/api/tests")
from soporte import semilla
from escenario_paridad import capturar
from tableros import bd
from tableros.core import registro
from tableros.herramientas.importar_mvp import cargar_semilla
datos=semilla()
if os.environ.get("ENSAYO_CARGA") == "1":
    plantilla=datos["Tableros"][0]
    for i in range(20):
        grupo=str(5000+i)
        tid=f"{grupo}_RG3_3T"
        datos["Tableros"].append({**plantilla,"tablero_id":tid,"grupo":grupo,
            "gs_nc":f"890{i:03d}","gs":f"GS SINTETICO {i}","gl":f"GL SINTETICO {i}"})
        for letra,nc in (("PV",f"890{i:03d}"),("A",f"910{i:03d}")):
            datos["Colaboradores"].append({"tablero_id":tid,"letra":letra,"nc":nc,
                "nombre":f"PERSONA SINTETICA {nc}","funcion":"Produccion",
                "es_gs":"1" if letra=="PV" else "0","vigente_desde":"","vigente_hasta":""})
        datos["Puestos"].append({"tablero_id":tid,"num":"1","descripcion":"PUESTO SINTETICO",
            "vigente_desde":"","vigente_hasta":""})
for hoja,filas in datos.items():
    for i,fila in enumerate(filas):
        for campo in ("nombre","gl","gs"):
            if campo in fila: fila[campo]=f"SINTETICO {hoja} {i}"
with bd.unidad_de_trabajo(origen="ENSAYO-SINTETICO",admin=True):
    cargar_semilla(datos,"ensayo sintetico")
with bd.unidad_de_trabajo(origen="ENSAYO-SINTETICO"):
    capturar("tableros.core")
    for i in range(20):
        ok,msg=registro.crear_cuenta(registro.SolicitudCuenta(
            nc=f"880{i:03d}",nombre=f"LIDER SINTETICO {i}",rol="GL",
            alcance=["2110",str(5000+i)] if os.environ.get("ENSAYO_CARGA")=="1" else ["2110"]),
            os.environ["ENSAYO_PIN"])
        assert ok,msg
        if os.environ.get("ENSAYO_CARGA")=="1":
            ok,msg=registro.crear_cuenta(registro.SolicitudCuenta(
                nc=f"890{i:03d}",nombre=f"PORTAVOZ SINTETICO {i}",rol="GS",
                alcance=[f"{5000+i}_RG3_3T"]),os.environ["ENSAYO_PIN"])
            assert ok,msg
print("Synthetic five-format fixture and 20 GL users created")
'''


def validar_rollback(actual: dict, anterior: dict) -> dict:
    """Allow UI-only rollback; never infer backward database compatibility."""
    for clave in ("backend_sha256", "dependencies_sha256"):
        if not actual.get(clave) or actual[clave] != anterior.get(clave):
            raise ValueError(f"Rollback rejected: {clave} differs or is missing")
    return {"status": "OK", "policy": "IDENTICAL_BACKEND_AND_DEPENDENCIES",
            "backend_sha256": actual["backend_sha256"],
            "dependencies_sha256": actual["dependencies_sha256"],
            "frontend_changed": actual["frontend_sha256"] != anterior["frontend_sha256"],
            "schema_downgrade_permitted": False}


def ejecutar(imagen: str, rollback: str) -> int:
    proyecto = f"tableros-ensayo-{secrets.token_hex(4)}"
    owner, app, pin = (secrets.token_hex(24), secrets.token_hex(24),
                       str(secrets.randbelow(90000000) + 10000000))
    env = dict(os.environ)
    env.update({"ENSAYO_OWNER": owner, "ENSAYO_APP": app, "ENSAYO_PIN": pin,
                "ENSAYO_IMAGEN": imagen,
                "ENSAYO_ADMINS": json.dumps([{"nc": "000001", "nombre": "ADMIN SINTETICO",
                                             "pin_hash": PasswordHasher().hash(pin)}])})
    registro: dict = {"date": dt.datetime.now(dt.UTC).isoformat(),
                      "tasks": ["P5.1", "P5.2", "P5.3"], "status": "RUNNING",
                      "phase_gate": "WAITING_FOR_PHASE4", "synthetic_only": True,
                      "project": proyecto, "image": imagen, "checks": {},
                      "limitations": ["Local test proxy; not a production proxy",
                                       "Load covers GL reads and GS attendance writes; other formats remain untested under load",
                                       "Alert sink and health monitor are local test fixtures, not external monitoring",
                                       "Rollback requires identical backend/schema sources and dependencies; schema downgrade is prohibited",
                                       "Browser and human acceptance remain pending"]}
    server = None
    monitor = None
    detener_monitor = threading.Event()
    salida = 1
    with tempfile.TemporaryDirectory(prefix="ma-ensayo-") as temporal:
        temp = Path(temporal)
        cert, key = temp / "cert.pem", temp / "key.pem"
        compose_file = temp / "compose.json"
        comunes = {"TABLEROS_BASE_DATOS_URL": "postgresql+psycopg://tableros_app:${ENSAYO_APP}@postgres/tableros",
                   "TABLEROS_BASE_DATOS_URL_ADMIN": "postgresql+psycopg://tableros_owner:${ENSAYO_OWNER}@postgres/tableros",
                   "TABLEROS_ADMINS": "${ENSAYO_ADMINS}", "TABLEROS_ENTORNO": "produccion",
                   "ENSAYO_PIN": "${ENSAYO_PIN}", "ENSAYO_CARGA": "1", "TZ": "America/Mexico_City"}
        compose_file.write_text(json.dumps({"services": {
            "postgres": {"image": PG, "pull_policy": "never", "environment": {
                "POSTGRES_DB": "tableros", "POSTGRES_USER": "tableros_owner",
                "POSTGRES_PASSWORD": "${ENSAYO_OWNER}", "TABLEROS_PG_APP_PASSWORD": "${ENSAYO_APP}"},
                "volumes": ["ensayo-pg:/var/lib/postgresql/data",
                            f"{WEB / 'infra/postgres/init'}:/docker-entrypoint-initdb.d:ro"],
                "healthcheck": {"test": ["CMD-SHELL", "pg_isready -U tableros_owner -d tableros"],
                                "interval": "2s", "timeout": "3s", "retries": 30}},
            "api": {"image": "${ENSAYO_IMAGEN}", "pull_policy": "never",
                    "environment": comunes, "ports": ["127.0.0.1::8000"],
                    "read_only": True, "tmpfs": ["/tmp"],
                    "security_opt": ["no-new-privileges:true"],
                    "depends_on": {"postgres": {"condition": "service_healthy"}}}},
            "volumes": {"ensayo-pg": {}}}))
        compose = ["docker", "compose", "--project-name", proyecto, "--file", str(compose_file)]
        restaurado = ["docker", "compose", "--project-name", f"{proyecto}-restaurado", "--file", str(compose_file)]

        def correr(args: list[str], *, data: bytes | None = None, timeout: int = 120) -> bytes:
            resultado = subprocess.run(args, env=env, input=data, capture_output=True,
                                       timeout=timeout, check=False)
            if resultado.returncode:
                # Keep credentials and server bodies out of evidence and tool output.
                raise RuntimeError(f"Command failed ({resultado.returncode}): {args[:2]}")
            return resultado.stdout

        def sql(texto: str, base: str = "tableros", stack: list[str] | None = None) -> bytes:
            return correr((compose if stack is None else stack) + ["exec", "-T", "postgres", "psql", "-U", "tableros_owner",
                                      "-d", base, "-At", "-v", "ON_ERROR_STOP=1", "-c", texto])

        def snapshot(base: str = "tableros", stack: list[str] | None = None) -> dict:
            result = {}
            # Fixed table identifiers, never derived from network input.
            for tabla in ("eventos", "registros", "semilla", "sesiones_tablero",
                          "sesiones_web", "intentos_acceso", "alembic_version"):
                datos = sql(f"SELECT row_to_json(t)::text FROM {tabla} t ORDER BY row_to_json(t)::text", base, stack)
                result[tabla] = {"count": len(datos.splitlines()),
                                "sha256": hashlib.sha256(datos).hexdigest()}
            return result

        try:
            for image in (imagen, rollback, PG):
                correr(["docker", "image", "inspect", image])
            metadata = '''import hashlib,importlib.metadata,json
from pathlib import Path
def digest(base):
    files={str(p.relative_to(base)):hashlib.sha256(p.read_bytes()).hexdigest()
           for p in sorted(base.rglob('*')) if p.is_file()
           and '__pycache__' not in p.parts and p.suffix!='.pyc'}
    return hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest()
packages=sorted((d.metadata['Name'].lower(),d.version) for d in importlib.metadata.distributions())
print(json.dumps({'backend_sha256':digest(Path('/app/api')),
    'frontend_sha256':digest(Path('/app/frontend/dist')),
    'dependencies_sha256':hashlib.sha256(json.dumps(packages).encode()).hexdigest()}))
'''
            fingerprints = [json.loads(correr(["docker", "run", "--rm", "--network", "none",
                "--read-only", "--entrypoint", "python", image, "-c", metadata]))
                for image in (imagen, rollback)]
            registro["checks"]["rollback_policy"] = validar_rollback(*fingerprints)
            registro["checks"]["rollback_policy"]["previous_image"] = rollback
            correr(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                    "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost,IP:127.0.0.1",
                    "-keyout", str(key), "-out", str(cert)])
            key.chmod(0o600)
            correr(compose + ["up", "-d", "--wait", "postgres"])
            correr(compose + ["run", "--rm", "--no-deps", "--workdir", "/app/api",
                              "--entrypoint", "alembic", "api", "upgrade", "head"])
            correr(compose + ["run", "--rm", "--no-deps", "--workdir", "/app/api",
                              "--entrypoint", "python", "api", "-c", SEED])
            correr(compose + ["up", "-d", "--wait", "--wait-timeout", "90", "api"])
            puerto = int(correr(compose + ["port", "api", "8000"]).decode().strip().rsplit(":", 1)[1])

            class Proxy(http.server.BaseHTTPRequestHandler):
                protocol_version = "HTTP/1.1"

                def log_message(self, *_args) -> None:
                    pass

                def enviar(self) -> None:
                    conexion = http.client.HTTPConnection("127.0.0.1", puerto, timeout=10)
                    body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
                    headers = {k: v for k, v in self.headers.items()
                               if k.lower() not in {"connection", "host", "x-forwarded-for", "x-forwarded-proto"}}
                    headers.update({"Host": self.headers["Host"], "X-Forwarded-Proto": "https",
                                    "X-Forwarded-For": "127.0.0.1"})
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

            server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Proxy)
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(cert, key)
            server.socket = context.wrap_socket(server.socket, server_side=True)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            url = f"https://localhost:{server.server_port}"
            trusted = ssl.create_default_context(cafile=str(cert))

            def request(path: str, cookie: str = "", datos: dict | None = None,
                        metodo: str | None = None) -> tuple[int, dict, bytes]:
                headers = {"X-Tableros": "1", "Cookie": cookie,
                           "Accept": "application/json" if path.startswith("/api/") else "text/html"}
                body = None if datos is None else json.dumps(datos).encode()
                if body is not None:
                    headers["Content-Type"] = "application/json"
                req = urllib.request.Request(url + path, data=body, headers=headers, method=metodo)
                try:
                    response = urllib.request.urlopen(req, context=trusted, timeout=15)
                except urllib.error.HTTPError as error:
                    response = error
                with response:
                    return response.status, dict(response.headers.items()), response.read()

            for ruta, esperado in (("/api/salud", 200), ("/tableros/sintetico/asistencia", 200),
                                    ("/api/no-existe", 404), ("/api/docs", 404)):
                estado, _, _ = request(ruta)
                registro["checks"][ruta] = {"expected": esperado, "actual": estado}
                assert estado == esperado, ruta
            status, headers, _ = request("/api/sesion", datos={"nc": "000001", "pin": pin})
            assert status == 200
            cookie = headers["set-cookie"] if "set-cookie" in headers else headers["Set-Cookie"]
            assert all(v in cookie.lower() for v in ("secure", "httponly", "samesite=strict"))
            cookie = cookie.split(";", 1)[0]
            assert request("/api/sesion", cookie)[0] == 200
            assert request(f"/api/tableros/{TABLERO}/auditoria/2026/csv", cookie)[0] == 200
            registro["checks"]["https"] = {"status": "OK", "certificate_verified": True,
                "secure_cookie": True, "proxy_forwarded_https": True,
                "static_deep_link": True, "production_docs_disabled": True, "csv_export": True}
            print("HTTPS, secure cookie, static routes and CSV: OK", flush=True)

            rutas = ["/api/tableros", f"/api/tableros/{TABLERO}/asistencia/2026-07-15",
                     f"/api/tableros/{TABLERO}/inicio", f"/api/tableros/{TABLERO}/auditoria/2026"]

            def usuario(i: int) -> list[tuple[float, int]]:
                status, h, _ = request("/api/sesion", datos={"nc": f"880{i:03d}", "pin": pin})
                assert status == 200
                token = (h.get("set-cookie") or h["Set-Cookie"]).split(";", 1)[0]
                medidas = []
                for _ in range(5):
                    for ruta in rutas:
                        inicio = time.perf_counter()
                        estado, _, _ = request(ruta, token)
                        medidas.append((time.perf_counter() - inicio, estado))
                return medidas

            with concurrent.futures.ThreadPoolExecutor(max_workers=20) as pool:
                muestras = [item for lote in pool.map(usuario, range(20)) for item in lote]
            latencias = sorted(t for t, _ in muestras)
            p95 = latencias[int(len(latencias) * .95) - 1]
            errores = sum(s != 200 for _, s in muestras) / len(muestras)
            registro["checks"]["load"] = {"status": "OK" if p95 <= 2 and errores < .01 else "NOK",
                "users": 20, "role": "GL", "requests": len(muestras),
                "p95_seconds": round(p95, 4), "error_rate": errores, "routes": rutas,
                "login_latency_excluded": True}
            print(f"Load: {len(muestras)} requests, p95={p95:.3f}s, errors={errores:.1%}", flush=True)
            assert p95 <= 2 and errores < .01

            # Twenty independent GS boards avoid violating the one-capturer rule.
            fecha_carga = (dt.datetime.now(ZoneInfo("America/Mexico_City")).date()
                           - dt.timedelta(days=8)).isoformat()
            barrera = threading.Barrier(20, timeout=30)

            def portavoz(i: int) -> tuple[list[tuple[float, int]], str]:
                tid, nc = f"{5000+i}_RG3_3T", f"910{i:03d}"
                estado, h, _ = request("/api/sesion", datos={"nc": f"890{i:03d}", "pin": pin})
                assert estado == 200, "GS login"
                token = (h.get("set-cookie") or h["Set-Cookie"]).split(";", 1)[0]
                ruta = f"/api/tableros/{tid}/asistencia/{fecha_carga}"
                cuerpo = {"codigo": "CAP", "todo_el_dia": False, "turno": "1",
                          "motivo": "Ensayo sintetico de concurrencia"}
                assert request(f"{ruta}/{nc}/1", token, cuerpo, "PUT")[0] == 403, "Closed-day capture guard"
                assert request(f"{ruta}/autorizacion", token,
                               {"nc": f"880{i:03d}", "pin": pin})[0] == 200, "Scoped GL authorization"
                barrera.wait()
                medidas = []
                for codigo in ("CAP", "KVP", "CAP"):
                    for q in (1, 2, 3, 4):
                        inicio = time.perf_counter()
                        estado, _, _ = request(f"{ruta}/{nc}/{q}", token,
                                               {**cuerpo, "codigo": codigo}, "PUT")
                        medidas.append((time.perf_counter()-inicio, estado))
                        inicio = time.perf_counter()
                        estado, _, _ = request(ruta, token)
                        medidas.append((time.perf_counter()-inicio, estado))
                estado, _, datos = request(ruta, token)
                assert estado == 200
                persona = next(c for c in json.loads(datos)["colaboradores"] if c["nc"] == nc)
                assert [m["codigo"] for m in persona["marcas"]] == ["CAP"]*4, "Persisted final quadrants"
                audit = f"/api/tableros/{tid}/auditoria/{fecha_carga[:4]}"
                estado, _, previo = request(audit, token)
                assert estado == 200
                cambios = [m for m in json.loads(previo)["movimientos"] if f"colaborador {nc}" in m["que"]]
                assert len(cambios) == 12 and all(m["autorizado_por"] for m in cambios), "Audited write count and signatures"
                inicio = time.perf_counter()
                estado, _, _ = request(f"{ruta}/{nc}/1", token, cuerpo, "PUT")
                medidas.append((time.perf_counter()-inicio, estado))
                assert request(audit, token)[2] == previo, "Idempotent retry duplicated an event"
                return medidas, hashlib.sha256(datos).hexdigest()

            with concurrent.futures.ThreadPoolExecutor(max_workers=20) as pool:
                lotes = list(pool.map(portavoz, range(20)))
            muestras_mixtas = [m for lote, _ in lotes for m in lote]
            latencias = sorted(t for t, _ in muestras_mixtas)
            p95_mixto = latencias[int(len(latencias)*.95)-1]
            errores_mixtos = sum(s != 200 for _, s in muestras_mixtas)/len(muestras_mixtas)
            registro["checks"]["mixed_load"] = {
                "status": "OK" if p95_mixto <= 2 and errores_mixtos < .01 else "NOK",
                "users": 20, "roles": ["GS", "GL authorization"], "boards": 20,
                "requests": len(muestras_mixtas), "write_requests": 260, "read_requests": 240,
                "p95_seconds": round(p95_mixto, 4), "error_rate": errores_mixtos,
                "closed_day_denials": 20, "scoped_authorizations": 20,
                "audited_changes": 240, "idempotent_retries": 20,
                "final_quadrant_codes": ["CAP"]*4, "date": fecha_carga,
                "login_authorization_validation_latency_excluded": True,
                "attendance_sha256": [digest for _, digest in lotes]}
            print(f"GS mixed load: {len(muestras_mixtas)} requests, p95={p95_mixto:.3f}s, errors={errores_mixtos:.1%}", flush=True)
            assert p95_mixto <= 2 and errores_mixtos < .01

            antes = snapshot()
            backup = correr(compose + ["exec", "-T", "postgres", "pg_dump", "-U", "tableros_owner",
                                      "-d", "tableros", "--format=custom"])
            correr(restaurado + ["up", "-d", "--wait", "postgres"])
            correr(restaurado + ["exec", "-T", "postgres", "pg_restore", "-U", "tableros_owner",
                                 "-d", "tableros", "--exit-on-error"], data=backup)
            despues = snapshot(stack=restaurado)
            assert antes == despues
            # Exercise restored reads with the restored session, without modifying data.
            originales = {ruta: request(ruta, cookie) for ruta in rutas +
                          [f"/api/tableros/{TABLERO}/auditoria/2026/csv"]}
            correr(restaurado + ["up", "-d", "--wait", "--wait-timeout", "90", "api"])
            puerto_original = puerto
            puerto = int(correr(restaurado + ["port", "api", "8000"]).decode().strip().rsplit(":", 1)[1])
            lecturas = {}
            try:
                assert request("/api/salud")[0] == 200
                for ruta, (esperado, _, cuerpo) in originales.items():
                    estado, _, nuevo = request(ruta, cookie)
                    assert estado == esperado == 200 and nuevo == cuerpo, ruta
                    lecturas[ruta] = {"status": "OK", "sha256": hashlib.sha256(nuevo).hexdigest()}
            finally:
                puerto = puerto_original
            registro["checks"]["restore"] = {"status": "OK", "tables": antes,
                "backup_sha256": hashlib.sha256(backup).hexdigest(), "bytes": len(backup),
                "separate_database": True, "separate_deployment": True,
                "project": f"{proyecto}-restaurado", "workflow_reads": lecturas,
                "restored_session_valid": True, "separate_volume_and_network": True}
            print("Separate deployment restore: counts, digests, API reads and CSV match", flush=True)

            aviso_caida, aviso_recuperacion = threading.Event(), threading.Event()
            alertas = temp / "alertas.jsonl"

            def vigilar_salud() -> None:
                fallos = 0
                en_alerta = False
                while not detener_monitor.is_set():
                    try:
                        sano = request("/api/salud")[0] == 200
                    except (OSError, urllib.error.URLError, http.client.HTTPException):
                        sano = False
                    fallos = 0 if sano else fallos + 1
                    evento = None
                    if fallos >= 3 and not en_alerta:
                        en_alerta, evento = True, "OUTAGE"
                    elif sano and en_alerta:
                        en_alerta, evento = False, "RECOVERY"
                    if evento:
                        with alertas.open("a", encoding="utf-8") as destino:
                            destino.write(json.dumps({"event": evento, "time": time.time()}) + "\n")
                        (aviso_caida if evento == "OUTAGE" else aviso_recuperacion).set()
                    detener_monitor.wait(.5)

            monitor = threading.Thread(target=vigilar_salud, daemon=True)
            monitor.start()
            correr(compose + ["stop", "postgres"])
            assert request("/api/salud")[0] == 500
            assert aviso_caida.wait(15), "Local outage alert not delivered"
            correr(compose + ["up", "-d", "--wait", "postgres"])
            assert request("/api/salud")[0] == 200
            assert aviso_recuperacion.wait(15), "Local recovery alert not delivered"
            detener_monitor.set()
            monitor.join(timeout=20)
            assert not monitor.is_alive(), "Local health monitor did not stop"
            eventos_alerta = [json.loads(line)["event"] for line in alertas.read_text().splitlines()]
            assert eventos_alerta == ["OUTAGE", "RECOVERY"]
            assert snapshot() == antes
            correr(compose + ["restart", "api"])
            correr(compose + ["up", "-d", "--wait", "--wait-timeout", "90", "api"])
            # Compose may recreate the random host port when switching images.
            puerto = int(correr(compose + ["port", "api", "8000"]).decode().strip().rsplit(":", 1)[1])
            assert request("/api/salud")[0] == 200
            assert snapshot() == antes
            env["ENSAYO_IMAGEN"] = rollback
            correr(compose + ["up", "-d", "--wait", "--wait-timeout", "90", "api"])
            puerto = int(correr(compose + ["port", "api", "8000"]).decode().strip().rsplit(":", 1)[1])
            assert request("/api/salud")[0] == 200 and snapshot() == antes
            registro["checks"]["resilience"] = {"status": "PARTIAL", "database_outage_detected": True,
                "restart_no_data_loss": True, "same_backend_image_rollback": True,
                "previous_frontend_release_rollback": registro["checks"]["rollback_policy"]["frontend_changed"],
                "alert_delivery": "LOCAL_EMULATED_OK", "alert_events": eventos_alerta,
                "health_poll_seconds": .5, "outage_threshold": 3,
                "external_monitoring": "NOT_TESTED", "schema_downgrade": "PROHIBITED_BY_PREFLIGHT"}
            registro["status"] = "PRECHECK_OK"
            salida = 0
            print("Outage, restart and same-backend image rollback: OK; full gates remain pending", flush=True)
        except (AssertionError, RuntimeError, OSError, ValueError, KeyError,
                subprocess.TimeoutExpired) as exc:
            registro["status"] = "NOK"
            registro["error_type"] = type(exc).__name__
            if isinstance(exc, AssertionError):
                registro["failed_check"] = str(exc)[:200]
            print(f"Rehearsal NOK: {type(exc).__name__}", flush=True)
        finally:
            detener_monitor.set()
            if monitor is not None:
                monitor.join(timeout=20)
            if server is not None:
                server.shutdown()
                server.server_close()
            registro["cleanup_ok"] = True
            for stack in (restaurado, compose):
                try:
                    correr(stack + ["down", "--volumes", "--remove-orphans"], timeout=60)
                except (RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
                    registro["cleanup_ok"] = False
                    registro["cleanup_error_type"] = type(exc).__name__
                    registro["status"] = "NOK"
                    salida = 1
            EVIDENCE.write_text(json.dumps(registro, indent=2) + "\n")
    return salida


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", default="tableros-ma-concept:verification-4")
    parser.add_argument("--rollback-image", default="tableros-ma-concept:verification-3")
    args = parser.parse_args()
    raise SystemExit(ejecutar(args.image, args.rollback_image))
