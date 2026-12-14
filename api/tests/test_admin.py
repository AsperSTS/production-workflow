"""
Administración por la API: cuentas, tableros y portavoces.

Es la superficie más delicada, así que lo que se comprueba aquí es sobre todo
lo que NO debe pasar: que un portavoz no entre, que nadie administre hacia
arriba ni a sí mismo, que las cuentas del servidor no se puedan tocar, y que
ningún PIN —ni el que se manda, ni el que se reinicia, ni el de un error de
validación— vuelva en una respuesta.
"""
from __future__ import annotations

import csv
import io

import pytest
from fastapi.testclient import TestClient
from soporte import TABLERO, base_temporal

from tableros import bd
from tableros.ajustes import aplicar_zona_horaria
from tableros.core import registro

CABECERA = {"X-Tableros": "1"}
GS = "403069"
GL = "990021"
FAL = "990022"
NUEVO = "412732"
PIN_PROVISIONAL = "246813"


@pytest.fixture(scope="module", autouse=True)
def base():
    aplicar_zona_horaria()
    with base_temporal() as nombre:
        yield nombre


@pytest.fixture(scope="module")
def app(base):
    from tableros.api.app import crear_app
    return crear_app()


@pytest.fixture(scope="module", autouse=True)
def datos(base):
    with bd.unidad_de_trabajo(origen="PRUEBAS"):
        for nc, nombre, rol, alcance, pin in (
            (GL, "LIDER ADMIN PRUEBA", "GL", ["2110"], "112244"),
            (FAL, "GERENTE ADMIN PRUEBA", "FAL", ["1120"], "112255"),
        ):
            ok, msg = registro.crear_cuenta(registro.SolicitudCuenta(
                nc=nc, nombre=nombre, rol=rol, alcance=alcance), pin)
            assert ok, msg


@pytest.fixture(scope="module", autouse=True)
def pin_del_portavoz(app):
    c = TestClient(app)
    assert c.post("/api/sesion", json={"nc": GS, "pin": "3069"},
                  headers=CABECERA).status_code == 200
    assert c.post("/api/sesion/pin", json={"pin_actual": "3069", "pin_nuevo": "7788"},
                  headers=CABECERA).status_code == 200


def entrar(app, nc: str, pin: str) -> TestClient:
    c = TestClient(app)
    assert c.post("/api/sesion", json={"nc": nc, "pin": pin},
                  headers=CABECERA).status_code == 200
    return c


def cuenta(datos, nc: str):
    return next(x for x in datos["cuentas"] if x["nc"] == nc)


def test_el_portavoz_no_entra_al_panel(app):
    c = entrar(app, GS, "7788")
    for ruta in ("/api/admin/cuentas", "/api/admin/tableros", "/api/admin/grupos"):
        r = c.get(ruta)
        assert r.status_code == 403, ruta
        assert "líder de grupo" in r.json()["detail"]

    assert c.post("/api/admin/cuentas", headers=CABECERA, json={
        "nc": NUEVO, "nombre": "ALGUIEN NUEVO PRUEBA", "rol": "GS",
        "alcance": [TABLERO], "pin": PIN_PROVISIONAL}).status_code == 403
    assert c.put(f"/api/admin/cuentas/{GL}/pin", headers=CABECERA,
                 json={"pin": "999999"}).status_code == 403


def test_ninguna_respuesta_lleva_el_pin(app):
    c = entrar(app, GL, "112244")
    r = c.post("/api/admin/cuentas", headers=CABECERA, json={
        "nc": NUEVO, "nombre": "PORTAVOZ NUEVO PRUEBA", "rol": "GS",
        "alcance": [TABLERO], "pin": PIN_PROVISIONAL})
    assert r.status_code == 201, r.text
    assert PIN_PROVISIONAL not in r.text, "el PIN no vuelve en el alta"
    assert "pin_hash" not in r.text and "argon2" not in r.text.lower(), \
        "ni el PIN ni su hash: esta lista se enseña y se exporta"

    nueva = cuenta(r.json(), NUEVO)
    assert nueva["nombre"] == "Portavoz Nuevo Prueba" and nueva["activo"]
    assert nueva["rol_texto"] and nueva["alcance"] == [TABLERO]

    # El reinicio contesta 204, sin cuerpo donde quepa nada.
    otro = "998877"
    r = c.put(f"/api/admin/cuentas/{NUEVO}/pin", headers=CABECERA, json={"pin": otro})
    assert r.status_code == 204 and not r.content

    # Y un PIN mal formado tampoco se devuelve en el error de validación.
    secreto = "no-es-un-pin"
    r = c.put(f"/api/admin/cuentas/{NUEVO}/pin", headers=CABECERA, json={"pin": secreto})
    assert r.status_code == 422 and secreto not in r.text


def test_el_pin_reiniciado_entra_y_obliga_a_cambiarlo(app):
    """Un PIN puesto por otra persona es provisional, nunca definitivo."""
    c = entrar(app, GL, "112244")
    assert c.put(f"/api/admin/cuentas/{NUEVO}/pin", headers=CABECERA,
                 json={"pin": PIN_PROVISIONAL}).status_code == 204

    quien = TestClient(app)
    r = quien.post("/api/sesion", json={"nc": NUEVO, "pin": PIN_PROVISIONAL},
                   headers=CABECERA)
    assert r.status_code == 200, r.text
    assert r.json()["pin_temporal"] is True, \
        "quien entra con un PIN que le pusieron tiene que cambiarlo"


def test_solo_se_administra_hacia_abajo(app):
    gl = entrar(app, GL, "112244")
    datos = gl.get("/api/admin/cuentas").json()

    # A sí mismo, no.
    assert cuenta(datos, GL)["administrable"] is False
    r = gl.put(f"/api/admin/cuentas/{GL}/baja", headers=CABECERA,
               json={"motivo": "Prueba de autoservicio"})
    assert r.status_code == 409
    assert "tu propia cuenta" in r.json()["detail"]

    # Hacia arriba, tampoco: un GL no toca a un gerente.
    assert cuenta(datos, FAL)["administrable"] is False
    r = gl.put(f"/api/admin/cuentas/{FAL}/baja", headers=CABECERA,
               json={"motivo": "Prueba de jerarquía"})
    assert r.status_code == 409

    # Y un líder no crea gerentes.
    r = gl.post("/api/admin/cuentas", headers=CABECERA, json={
        "nc": "990099", "nombre": "OTRO GERENTE PRUEBA", "rol": "FAL",
        "alcance": ["1120"], "pin": "445566"})
    assert r.status_code == 403
    assert "gerente o administración" in r.json()["detail"]


def test_la_baja_no_borra(app):
    c = entrar(app, GL, "112244")
    antes = c.get("/api/admin/cuentas").json()

    r = c.put(f"/api/admin/cuentas/{NUEVO}/baja", headers=CABECERA,
              json={"motivo": "Cambió de planta"})
    assert r.status_code == 200, r.text
    despues = r.json()
    assert len(despues["cuentas"]) == len(antes["cuentas"]), \
        "el renglón sigue: un auditor pregunta por quien ya no está"
    baja = cuenta(despues, NUEVO)
    assert not baja["activo"] and baja["motivo_baja"] == "Cambió de planta"
    assert despues["activas"] == antes["activas"] - 1

    # El motivo es obligatorio.
    assert c.put(f"/api/admin/cuentas/{NUEVO}/baja", headers=CABECERA,
                 json={"motivo": "x"}).status_code == 422

    r = c.put(f"/api/admin/cuentas/{NUEVO}/alta", headers=CABECERA,
              json={"motivo": "Regresa al grupo"})
    assert r.status_code == 200, r.text
    assert cuenta(r.json(), NUEVO)["activo"]


def test_las_cuentas_del_servidor_no_se_tocan(app):
    c = entrar(app, GL, "112244")
    incrustadas = [x for x in c.get("/api/admin/cuentas").json()["cuentas"]
                   if x["origen"] == "incrustada"]
    for x in incrustadas:
        assert x["administrable"] is False, \
            "vienen del entorno del servidor, no de la base"


def test_tableros_y_portavoz(app):
    c = entrar(app, FAL, "112255")
    datos = c.get("/api/admin/tableros").json()
    assert datos["activos"] >= 1
    assert TABLERO in [t["tablero_id"] for t in datos["tableros"]]
    assert datos["reglas"] and datos["centros_de_costo"]

    r = c.post("/api/admin/tableros", headers=CABECERA, json={
        "grupo": "2199", "regla": "RG1_3T", "cc": "1120",
        "banda": "Banda de prueba"})
    assert r.status_code == 201, r.text
    nuevo = next(t for t in r.json()["tableros"] if t["tablero_id"] == "2199_RG1_3T")
    assert nuevo["activo"] and nuevo["gs_nc"] == ""
    assert "2199_RG1_3T" in r.json()["huerfanos"], \
        "un tablero sin portavoz no lo captura nadie, y eso se ve"

    # Asignar portavoz mete a la persona en el alcance Y en la plantilla.
    r = c.put("/api/admin/tableros/2199_RG1_3T/portavoz", headers=CABECERA,
              json={"nc": NUEVO, "motivo": "Arranque del grupo"})
    assert r.status_code == 200, r.text
    asignado = next(t for t in r.json()["tableros"] if t["tablero_id"] == "2199_RG1_3T")
    assert asignado["gs_nc"] == NUEVO
    assert "2199_RG1_3T" not in r.json()["huerfanos"]

    # El PIN se lo puso su líder, así que antes de trabajar lo cambia: es la
    # regla que se acaba de comprobar arriba, y aquí se ve de punta a punta.
    quien = entrar(app, NUEVO, PIN_PROVISIONAL)
    r = quien.post("/api/sesion/pin", headers=CABECERA,
                   json={"pin_actual": PIN_PROVISIONAL, "pin_nuevo": "314159"})
    assert r.status_code == 200, r.text
    assert quien.get("/api/sesion").json()["pin_temporal"] is False

    suyos = [t["tablero_id"] for t in quien.get("/api/tableros").json()]
    assert "2199_RG1_3T" in suyos, "el portavoz ve su propio tablero al entrar"
    plantilla = quien.get("/api/tableros/2199_RG1_3T/plantilla").json()
    assert any(p["nc"] == NUEVO and p["letra"] == "PV" for p in plantilla), \
        "y aparece en su plantilla: el portavoz es parte del grupo"


def test_el_relevo_cambia_el_papel_no_la_persona(app):
    """
    Llega otro portavoz al tablero que ya tenía uno.

    Lo que se comprueba es lo que el escritorio hacía mal: el anterior NO
    desaparece. Deja la letra PV —dos PV en un formato no significan nada—,
    pasa a la A si se pidió, y sigue en la plantilla del grupo.
    """
    c = entrar(app, FAL, "112255")
    relevado = NUEVO

    r = c.post("/api/admin/cuentas", headers=CABECERA, json={
        "nc": "412733", "nombre": "PORTAVOZ RELEVO PRUEBA", "rol": "GS",
        "alcance": ["2199_RG1_3T"], "pin": "135791"})
    assert r.status_code == 201, r.text

    r = c.put("/api/admin/tableros/2199_RG1_3T/portavoz", headers=CABECERA,
              json={"nc": "412733", "motivo": "Cambio de portavoz",
                    "anterior_a_comodin": True})
    assert r.status_code == 200, r.text
    fila = next(t for t in r.json()["tableros"]
                if t["tablero_id"] == "2199_RG1_3T")
    assert fila["gs_nc"] == "412733"
    assert fila["comodin_nc"] == relevado, \
        "quien deja de ser portavoz se queda con la letra A si así se pidió"

    plantilla = c.get("/api/tableros/2199_RG1_3T/plantilla").json()
    letras = {p["nc"]: p["letra"] for p in plantilla}
    assert letras.get("412733") == "PV"
    assert letras.get(relevado) == "A", "sigue en el grupo, con otra letra"


def test_inventario_de_accesos(app):
    """
    La revisión periódica de accesos: quién entra, a qué, y desde cuándo no.

    Sin PIN ni hash, solo para supervisores, y con lo que un auditor pregunta
    primero: el último acceso y si la cuenta sigue con un PIN que le puso otro.
    """
    assert entrar(app, GS, "7788").get("/api/admin/inventario.csv").status_code == 403

    c = entrar(app, FAL, "112255")
    datos = c.get("/api/admin/cuentas").json()
    yo = cuenta(datos, FAL)
    assert yo["ultimo_acceso"] and yo["dias_sin_entrar"] == 0, "acaba de entrar"
    nunca = [x for x in datos["cuentas"] if x["ultimo_acceso"] is None]
    assert all(x["dias_sin_entrar"] is None for x in nunca)
    assert yo["tableros_visibles"] >= 0 and yo["pin_provisional"] is False

    r = c.get("/api/admin/inventario.csv")
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("text/csv")
    assert "inventario-de-accesos-" in r.headers["content-disposition"]
    assert r.content.startswith(b"\xef\xbb\xbf")
    texto = r.content.decode("utf-8-sig")
    assert "pin_hash" not in texto and "argon2" not in texto.lower()
    for pin in ("112255", "112244", "7788", PIN_PROVISIONAL, "314159"):
        assert pin not in texto, "ningún PIN, ni siquiera por accidente"

    filas = list(csv.reader(io.StringIO(texto), delimiter=";"))
    assert filas[0][0] == "Número de control" and "Último acceso" in filas[0]
    por_nc = {f[0]: dict(zip(filas[0], f, strict=True)) for f in filas[1:]}
    assert por_nc[FAL]["Estado"] == "Activa"
    assert por_nc[FAL]["Último acceso"] != "Nunca"
