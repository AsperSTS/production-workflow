"""
Formato de metas y listas de contramedidas, por la API.

Las fechas salen del reloj real: el mes que se captura es el de hoy.
"""
from __future__ import annotations

import datetime as dt

import pytest
from fastapi.testclient import TestClient
from soporte import TABLERO, base_temporal

from tableros import bd
from tableros.ajustes import aplicar_zona_horaria
from tableros.core import registro

CABECERA = {"X-Tableros": "1"}
GS = "403069"
GL = "990012"
HOY = dt.date.today()
MES = f"{HOY:%Y-%m}"
BASE = f"/api/tableros/{TABLERO}/metas/{MES}"
CONTRA = f"/api/tableros/{TABLERO}/contramedidas/{HOY.year}"

# Un día del mes que no sea hoy, para no depender del día en que se corra.
DIA_1 = HOY.replace(day=1)
DIA_2 = HOY.replace(day=2)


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
        ok, msg = registro.crear_cuenta(registro.SolicitudCuenta(
            nc=GL, nombre="LIDER METAS PRUEBA", rol="GL", alcance=["2110"]), "246810")
        assert ok, msg


@pytest.fixture(scope="module", autouse=True)
def pin_del_portavoz(app):
    c = TestClient(app)
    assert c.post("/api/sesion", json={"nc": GS, "pin": "3069"},
                  headers=CABECERA).status_code == 200
    assert c.post("/api/sesion/pin", json={"pin_actual": "3069", "pin_nuevo": "7788"},
                  headers=CABECERA).status_code == 200


def entrar_gs(app) -> TestClient:
    c = TestClient(app)
    assert c.post("/api/sesion", json={"nc": GS, "pin": "7788"},
                  headers=CABECERA).status_code == 200
    return c


def test_formato_vacio(app):
    c = entrar_gs(app)
    f = c.get(BASE).json()
    assert f["editable"] and len(f["metas"]) == 4
    assert [m["titulo"] for m in f["metas"]] == [f"Meta {n}" for n in (1, 2, 3, 4)]
    assert all(m["descripcion"] == "" and m["cumplimiento"] is None for m in f["metas"])
    # Las semanas ISO desbordan el mes: esos días se ven pero no se capturan.
    dias = [d for s in f["metas"][0]["semanas"] for d in s["dias"]]
    assert len(dias) == len(f["metas"][0]["semanas"]) * 7
    assert any(not d["del_mes"] for d in dias) or DIA_1.weekday() == 0
    assert [s["clave"] for s in f["semanales"]] == ["revision_gl", "reunion_equipo"]
    assert f["seguridad"]["titulo"] == "Seguridad"


def test_definir_y_marcar(app):
    c = entrar_gs(app)
    r = c.put(f"{BASE}/meta/1", headers=CABECERA,
              json={"descripcion": "Calidad — máximo 1 falla a la semana"})
    assert r.status_code == 200, r.text
    assert r.json()["metas"][0]["descripcion"] == "Calidad — máximo 1 falla a la semana"

    r = c.put(f"{BASE}/meta/1/{DIA_1}", headers=CABECERA, json={"estado": "cumplida"})
    assert r.status_code == 200, r.text
    f = c.put(f"{BASE}/meta/1/{DIA_2}", headers=CABECERA,
              json={"estado": "no_cumplida"}).json()
    meta = f["metas"][0]
    assert meta["cumplidos"] == 1 and meta["no_cumplidos"] == 1
    assert meta["cumplimiento"] == 50.0
    dias = {d["fecha"]: d["estado"] for s in meta["semanas"] for d in s["dias"]}
    assert dias[DIA_1.isoformat()] == "cumplida"
    assert dias[DIA_2.isoformat()] == "no_cumplida"

    f = c.put(f"{BASE}/meta/1/{DIA_1}", headers=CABECERA, json={"estado": ""}).json()
    assert f["metas"][0]["cumplidos"] == 0 and f["metas"][0]["cumplimiento"] == 0.0

    f = c.put(f"{BASE}/seguridad/{DIA_1}", headers=CABECERA,
              json={"estado": "no_laborable"}).json()
    assert f["seguridad"]["no_laborables"] == 1

    fuera = (DIA_1 - dt.timedelta(days=1)).isoformat()
    assert c.put(f"{BASE}/meta/1/{fuera}", headers=CABECERA,
                 json={"estado": "cumplida"}).status_code == 422
    assert c.put(f"{BASE}/meta/9/{DIA_1}", headers=CABECERA,
                 json={"estado": "cumplida"}).status_code == 422
    assert c.put(f"{BASE}/meta/1/{DIA_1}", headers=CABECERA,
                 json={"estado": "quizas"}).status_code == 422


def test_seguimientos_semanales(app):
    c = entrar_gs(app)
    f = c.get(BASE).json()
    kw = f["semanales"][0]["semanas"][0]["semana"]
    r = c.put(f"{BASE}/semanal/revision_gl/{kw}", headers=CABECERA,
              json={"estado": "cumplida"})
    assert r.status_code == 200, r.text
    assert r.json()["semanales"][0]["semanas"][0]["estado"] == "cumplida"

    assert c.put(f"{BASE}/semanal/inventado/{kw}", headers=CABECERA,
                 json={"estado": "cumplida"}).status_code == 404
    otra = 52 if kw != 52 else 51
    assert c.put(f"{BASE}/semanal/revision_gl/{otra}", headers=CABECERA,
                 json={"estado": "cumplida"}).status_code == 422


def test_una_meta_no_cumplida_abre_contramedida(app):
    c = entrar_gs(app)
    cuerpo = {"fecha": DIA_2.isoformat(), "bloque": "Meta 1",
              "descripcion": "Meta 1: calidad — no cumplida el 2"}
    r = c.post(f"{BASE}/contramedida", headers=CABECERA, json=cuerpo)
    assert r.status_code == 201, r.text
    cm = r.json()
    assert cm["numero"] == 1 and cm["estatus"] == 1
    assert cm["origen"] == f"Metas: Meta 1, {DIA_2.isoformat()}"
    assert "la acción correctiva" not in cm["falta"], "en estatus 1 todavía no hace falta"

    # Sin incumplimiento no hay contramedida: sale del rojo, no al revés.
    r = c.post(f"{BASE}/contramedida", headers=CABECERA,
               json={**cuerpo, "fecha": DIA_1.isoformat()})
    assert r.status_code == 422
    r = c.post(f"{BASE}/contramedida", headers=CABECERA,
               json={**cuerpo, "bloque": "Meta 9"})
    assert r.status_code == 422


def test_lista_de_contramedidas(app):
    c = entrar_gs(app)
    lista = c.get(CONTRA, params={"formato": "metas"}).json()
    assert lista["titulo"] == "Contramedidas del formato de metas"
    assert len(lista["contramedidas"]) == 1 and lista["abiertas"] == 1
    assert [e["numero"] for e in lista["estatus"]] == [1, 2, 3, 4, 0]
    assert c.get(CONTRA, params={"formato": "rutina"}).json()["contramedidas"] == [], \
        "cada formato lleva su propia lista y su propia numeración"

    r = c.post(CONTRA, params={"formato": "metas"}, headers=CABECERA, json={
        "fecha": DIA_1.isoformat(), "descripcion": "Falta de material en la línea",
        "estatus": 1})
    assert r.status_code == 201, r.text
    lista = r.json()
    assert [x["numero"] for x in lista["contramedidas"]] == [1, 2]
    manual = lista["contramedidas"][1]
    assert manual["origen"] == "Registro manual"
    assert manual["hallado_por"] == "COLABORADOR DEMO 01"

    vencida = (HOY - dt.timedelta(days=3)).isoformat()
    r = c.put(f"{CONTRA}/2", params={"formato": "metas"}, headers=CABECERA, json={
        "fecha": DIA_1.isoformat(), "descripcion": "Falta de material en la línea",
        "accion_correctiva": "Revisar el surtido con logística cada mañana",
        "responsable": "LIDER METAS PRUEBA", "fecha_meta": vencida, "estatus": 2,
        "motivo": "Se definió la medida"})
    assert r.status_code == 200, r.text
    cm = next(x for x in r.json()["contramedidas"] if x["numero"] == 2)
    assert cm["estatus_texto"] == "Medida definida" and cm["vencida"]
    assert cm["falta"] == [], "con acción, responsable y fecha meta ya sirve"
    assert r.json()["vencidas"] == 1

    assert c.put(f"{CONTRA}/99", params={"formato": "metas"}, headers=CABECERA, json={
        "fecha": DIA_1.isoformat(), "estatus": 1}).status_code == 404


def test_con_el_gs_dentro_el_gl_solo_consulta(app):
    gs = entrar_gs(app)
    assert gs.post(f"/api/tableros/{TABLERO}/presencia", headers=CABECERA).status_code == 200

    gl = TestClient(app)
    assert gl.post("/api/sesion", json={"nc": GL, "pin": "246810"},
                   headers=CABECERA).status_code == 200
    f = gl.get(BASE).json()
    assert f["solo_lectura"] and not f["editable"]
    assert gl.put(f"{BASE}/meta/2/{DIA_1}", headers=CABECERA,
                  json={"estado": "cumplida"}).status_code == 409
    assert gl.post(CONTRA, params={"formato": "metas"}, headers=CABECERA, json={
        "fecha": DIA_1.isoformat(), "descripcion": "x"}).status_code == 409

    assert gs.delete(f"/api/tableros/{TABLERO}/presencia", headers=CABECERA).status_code == 204
    assert gl.put(f"{BASE}/meta/2/{DIA_1}", headers=CABECERA,
                  json={"estado": "cumplida"}).status_code == 200
    gl.delete(f"/api/tableros/{TABLERO}/presencia", headers=CABECERA)
