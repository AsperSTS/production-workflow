"""
La API de punta a punta: sesión, bloqueo, presencia y captura del día.

Las fechas salen del reloj real (el candado decide con `date.today()`), así
que las pruebas funcionan el día que se corran.
"""
from __future__ import annotations

import datetime as dt

import pytest
from fastapi.testclient import TestClient
from soporte import PINES_ADMIN, TABLERO, base_temporal

from tableros import bd
from tableros.ajustes import aplicar_zona_horaria
from tableros.core import almacen, auth, catalogo, registro
from tableros.core.asistencia import Asistencia
from tableros.core.dominio import Marca, Tipo

CABECERA = {"X-Tableros": "1"}
GS = "403069"          # portavoz de la semilla, PIN inicial 3069
GL = "990010"          # se da de alta en `datos`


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
    """Un GL del grupo y una matriz mínima para el tablero de la semilla."""
    with bd.unidad_de_trabajo(origen="PRUEBAS"):
        ok, msg = registro.crear_cuenta(registro.SolicitudCuenta(
            nc=GL, nombre="LIDER DE GRUPO PRUEBA", rol="GL", alcance=["2110"]), "246810")
        assert ok, msg
        hoy = dt.date.today()
        gs = auth.Usuario(GS, "COLABORADOR DEMO 01", "GS", [TABLERO])
        a = Asistencia(TABLERO, hoy.year, hoy.month, catalogo.cargar(),
                       almacen.Journal(TABLERO, hoy.year, hoy.month, gs))
        a.fijar_flex("410000", 5, 3)     # letra A: puede capacitar en el 5
        a.fijar_flex("410001", 5, 2)     # letra B: titular del 5
        a.fijar_flex("410002", 5, 1)     # letra C: aprendiz


def cliente(app) -> TestClient:
    return TestClient(app)


def entrar(c: TestClient, nc: str, pin: str) -> dict:
    r = c.post("/api/sesion", json={"nc": nc, "pin": pin}, headers=CABECERA)
    assert r.status_code == 200, r.text
    return r.json()


def entrar_gs(app) -> TestClient:
    """El portavoz, ya con su PIN cambiado (lo cambia la primera prueba)."""
    c = cliente(app)
    entrar(c, GS, "7788")
    return c


def test_salud(app):
    r = cliente(app).get("/api/salud")
    assert r.status_code == 200 and "TABLEROS MA" in r.json()["mensaje"]


def test_sin_sesion_no_hay_nada(app):
    c = cliente(app)
    assert c.get("/api/tableros").status_code == 401
    assert c.get(f"/api/tableros/{TABLERO}/asistencia/2026-07-01").status_code == 401
    assert c.get("/api/grupos").status_code == 401
    r = c.get("/api/sesion")
    assert r.status_code == 401 and r.json()["detail"]["codigo"] == "sin_sesion", \
        "el frontend distingue la sesión vencida de un PIN equivocado"
    r = c.post("/api/sesion", json={"nc": "999999", "pin": "1234"}, headers=CABECERA)
    assert r.status_code == 401 and isinstance(r.json()["detail"], str)


def test_cabeceras_de_seguridad(app):
    r = cliente(app).get("/api/leyenda")
    assert r.status_code == 200
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert "frame-ancestors 'none'" in r.headers["Content-Security-Policy"]
    assert r.headers["Cache-Control"] == "no-store"


def test_un_error_de_validacion_no_devuelve_lo_tecleado(app):
    """
    Un 422 dice qué campo está mal, nunca lo que la persona escribió.

    FastAPI incluye por defecto un `input` con el valor recibido. Con un PIN
    mal tecleado eso es el PIN en claro en el cuerpo de la respuesta, y de ahí
    pasa al registro del proxy y a las herramientas del navegador.
    """
    secreto = "mi-pin-en-claro"
    r = cliente(app).post("/api/sesion", json={"nc": GS, "pin": secreto},
                          headers=CABECERA)
    assert r.status_code == 422
    assert secreto not in r.text, "el valor recibido no vuelve nunca"

    error = r.json()["detail"][0]
    assert error["loc"] == ["body", "pin"], "sí se dice qué campo está mal"
    assert "input" not in error and "ctx" not in error


def test_una_ruta_de_api_inexistente_es_404_en_json(app):
    c = cliente(app)
    for metodo in ("get", "post", "delete"):
        r = c.request(metodo, "/api/no-existe", headers={"Accept": "text/html"})
        assert r.status_code == 404 and r.headers["content-type"] == "application/json", \
            "una ruta de la API nunca contesta con el index.html del frontend"


def test_escribir_sin_la_cabecera_propia_se_rechaza(app):
    r = cliente(app).post("/api/sesion", json={"nc": GS, "pin": "3069"})
    assert r.status_code == 403, "sin X-Tableros, una página ajena no puede usar la sesión"


def test_pin_inicial_obliga_a_cambiarlo(app):
    c = cliente(app)
    yo = entrar(c, GS, "3069")
    assert yo["pin_temporal"] and yo["rol"] == "GS"
    assert "tableros_sesion" in c.cookies

    r = c.get("/api/tableros")
    assert r.status_code == 403 and r.json()["detail"]["codigo"] == "pin_temporal"

    r = c.post("/api/sesion/pin", json={"pin_actual": "3069", "pin_nuevo": "3069"},
               headers=CABECERA)
    assert r.status_code == 422, "no deja poner otra vez los últimos 4 del número de control"

    r = c.post("/api/sesion/pin", json={"pin_actual": "3069", "pin_nuevo": "7788"},
               headers=CABECERA)
    assert r.status_code == 200 and not r.json()["pin_temporal"]
    tableros = c.get("/api/tableros").json()
    assert [t["tablero_id"] for t in tableros] == [TABLERO]


def test_pin_equivocado_y_bloqueo(app):
    c = cliente(app)
    for _ in range(5):
        r = c.post("/api/sesion", json={"nc": "400001", "pin": "9999"}, headers=CABECERA)
        assert r.status_code == 401
    r = c.post("/api/sesion", json={"nc": "400001", "pin": "0001"}, headers=CABECERA)
    assert r.status_code == 429, "bloqueado aunque ahora el PIN sea el bueno"
    r = c.post("/api/sesion", json={"nc": "999999", "pin": "1234"}, headers=CABECERA)
    assert r.status_code == 401, "un número inexistente responde igual que un PIN malo"


def test_no_se_ven_tableros_ajenos(app):
    c = cliente(app)
    entrar(c, "000001", PINES_ADMIN["000001"])
    assert c.get(f"/api/tableros/{TABLERO}").status_code == 200, "el admin ve todo"
    gs = entrar_gs(app)
    assert gs.get("/api/tableros/4020_RG2_3T").status_code == 404
    assert gs.get("/api/tableros/4020_RG2_3T/asistencia/2026-07-01").status_code == 404


def test_captura_del_dia(app):
    c = entrar_gs(app)
    hoy = dt.date.today().isoformat()
    base = f"/api/tableros/{TABLERO}/asistencia/{hoy}"

    r = c.post(f"/api/tableros/{TABLERO}/presencia", headers=CABECERA)
    assert r.status_code == 200 and not r.json()["solo_lectura"]

    dia = c.get(base).json()
    assert dia["editable"] and dia["hay_matriz"]
    assert dia["hoy"] == hoy and not dia["candado"]["bloqueado"]
    assert [p["letra"] for p in dia["colaboradores"]][:3] == ["PV", "A", "B"]
    assert dia["capturados"] == 0 and dia["total"] == len(dia["colaboradores"]) * 4
    grupos = c.get("/api/grupos").json()
    assert grupos == sorted(grupos) and all(g.isdigit() for g in grupos) and grupos
    assert c.get(f"/api/tableros/{TABLERO}").json()["hoy"] == hoy

    r = c.put(f"{base}/410002/1", json={"codigo": "5"}, headers=CABECERA)
    assert r.status_code == 422 and "nivel" in r.json()["detail"], \
        "sin nivel 2 no hay titular, como en la paleta"
    r = c.put(f"{base}/410001/1", json={"codigo": "XYZ"}, headers=CABECERA)
    assert r.status_code == 422
    r = c.put(f"{base}/410001/1", json={"codigo": "P"}, headers=CABECERA)
    assert r.status_code == 422, "un préstamo tiene que decir a qué grupo"
    r = c.put(f"{base}/410001/1", json={"codigo": "P2110"}, headers=CABECERA)
    assert r.status_code == 422, "prestarse al propio grupo no es préstamo"

    r = c.put(f"{base}/410001/1", json={"codigo": "5", "turno": "1"}, headers=CABECERA)
    assert r.status_code == 200, r.text
    dia = r.json()
    b = next(p for p in dia["colaboradores"] if p["nc"] == "410001")
    assert b["marcas"][0]["codigo"] == "5" and b["marcas"][0]["capturado_por"]
    assert dia["turno"]["numero"] == 1

    r = c.put(f"{base}/410000/1", json={"codigo": "5"}, headers=CABECERA)
    assert r.status_code == 422 and "ya lo ocupa" in r.json()["detail"], \
        "dos del grupo en el mismo puesto y cuadrante"

    r = c.put(f"{base}/410002/1", json={"codigo": "E5"}, headers=CABECERA)
    assert r.status_code == 200
    titulos = [x["titulo"] for x in r.json()["alertas"]]
    assert "El tutor no puede capacitar" in titulos, "las validaciones del núcleo siguen ahí"

    r = c.put(f"{base}/410000/1", json={"codigo": "CAP", "todo_el_dia": True},
              headers=CABECERA)
    a = next(p for p in r.json()["colaboradores"] if p["nc"] == "410000")
    assert [m["codigo"] for m in a["marcas"]] == ["CAP"] * 4


def test_con_el_gs_dentro_el_gl_solo_consulta(app):
    gs = entrar_gs(app)
    assert gs.post(f"/api/tableros/{TABLERO}/presencia", headers=CABECERA).status_code == 200

    gl = cliente(app)
    yo = entrar(gl, GL, "246810")
    assert not yo["pin_temporal"]
    r = gl.post(f"/api/tableros/{TABLERO}/presencia", headers=CABECERA)
    assert r.status_code == 200 and r.json()["solo_lectura"]
    assert any(p["rol"] == "GS" for p in r.json()["tambien_dentro"])

    hoy = dt.date.today().isoformat()
    dia = gl.get(f"/api/tableros/{TABLERO}/asistencia/{hoy}").json()
    assert dia["solo_lectura"] and not dia["editable"]
    r = gl.put(f"/api/tableros/{TABLERO}/asistencia/{hoy}/410003/2", json={"codigo": "A"},
               headers=CABECERA)
    assert r.status_code == 409

    assert gs.delete(f"/api/tableros/{TABLERO}/presencia", headers=CABECERA).status_code == 204
    r = gl.put(f"/api/tableros/{TABLERO}/asistencia/{hoy}/410003/2", json={"codigo": "A"},
               headers=CABECERA)
    assert r.status_code == 200, "sin el GS dentro, el GL sí captura"
    gl.delete(f"/api/tableros/{TABLERO}/presencia", headers=CABECERA)


def test_corregir_ayer_necesita_autorizacion(app):
    ayer = dt.date.today() - dt.timedelta(days=1)
    if (ayer.year, ayer.month) != (dt.date.today().year, dt.date.today().month):
        pytest.skip("hoy es día 1: ayer cae en otro mes y la matriz es de este mes")
    with bd.unidad_de_trabajo(origen="PRUEBAS"):
        gs = auth.Usuario(GS, "COLABORADOR DEMO 01", "GS", [TABLERO])
        a = Asistencia(TABLERO, ayer.year, ayer.month, catalogo.cargar(),
                       almacen.Journal(TABLERO, ayer.year, ayer.month, gs))
        a.fijar(ayer, "410004", 3, Marca(Tipo.AUSENTE))

    c = entrar_gs(app)
    url = f"/api/tableros/{TABLERO}/asistencia/{ayer.isoformat()}"
    dia = c.get(url).json()
    assert dia["candado"] == {"bloqueado": True, "dias": 1, "dias_gracia": 7}
    e = next(p for p in dia["colaboradores"] if p["nc"] == "410004")
    assert e["marcas"][2]["requiere_autorizacion"]
    assert not e["marcas"][1]["requiere_autorizacion"], "un hueco de ayer se llena sin permiso"

    r = c.put(f"{url}/410004/3", json={"codigo": "AJ"}, headers=CABECERA)
    assert r.status_code == 403 and r.json()["detail"]["codigo"] == "requiere_autorizacion"

    quienes = c.get(f"/api/tableros/{TABLERO}/autorizadores").json()
    assert any(p["nc"] == GL for p in quienes)

    r = c.post(f"{url}/autorizacion", json={"nc": GL, "pin": "000000"}, headers=CABECERA)
    assert r.status_code == 403
    r = c.post(f"{url}/autorizacion", json={"nc": GS, "pin": "7788"}, headers=CABECERA)
    assert r.status_code == 403, "un portavoz no autoriza"
    r = c.post(f"{url}/autorizacion", json={"nc": GL, "pin": "246810"}, headers=CABECERA)
    assert r.status_code == 200 and "(GL)" in r.json()["firma"]

    r = c.put(f"{url}/410004/3", json={"codigo": "AJ"}, headers=CABECERA)
    assert r.status_code == 200, r.text
    e = next(p for p in r.json()["colaboradores"] if p["nc"] == "410004")
    assert e["marcas"][2]["codigo"] == "AJ"
    assert e["marcas"][2]["autorizado_por"] == "Lider De Grupo Prueba (GL)"
    assert e["marcas"][2]["capturado_por"] == "COLABORADOR DEMO 01", \
        "lo firma quien tecleó; el supervisor queda como respaldo"


def test_salir_cierra_la_sesion(app):
    c = entrar_gs(app)
    assert c.get("/api/sesion").status_code == 200
    assert c.delete("/api/sesion", headers=CABECERA).status_code == 204
    c.cookies.clear()
    assert c.get("/api/sesion").status_code == 401
