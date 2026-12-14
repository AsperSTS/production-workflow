"""
Matriz de habilidades, historial del mes y altas en la plantilla.

Todo pasa por la API, como lo haría el navegador: si una regla del escritorio
se perdió al migrar, aquí se ve.
"""
from __future__ import annotations

import datetime as dt

import pytest
from fastapi.testclient import TestClient
from soporte import TABLERO, base_temporal

from tableros import bd
from tableros.ajustes import aplicar_zona_horaria
from tableros.core import almacen, auth, catalogo, registro
from tableros.core.asistencia import Asistencia

CABECERA = {"X-Tableros": "1"}
GS = "403069"
GL = "990011"
HOY = dt.date.today()
MES = f"{HOY:%Y-%m}"
BASE = f"/api/tableros/{TABLERO}/matriz/{MES}"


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
            nc=GL, nombre="LIDER MATRIZ PRUEBA", rol="GL", alcance=["2110"]), "246810")
        assert ok, msg


@pytest.fixture(scope="module", autouse=True)
def pin_del_portavoz(app):
    """El PIN inicial obliga a cambiarlo: se hace una vez para todo el módulo."""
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


def test_matriz_vacia_y_cobertura(app):
    c = entrar_gs(app)
    m = c.get(BASE).json()
    assert m["editable"] and m["mes"]["anio"] == HOY.year
    assert [p["num"] for p in m["puestos"]] == list(range(1, 11))
    assert [f["letra"] for f in m["equipo"]][:3] == ["PV", "A", "B"]
    assert all(f["niveles"] == [] for f in m["equipo"])
    assert m["cobertura"]["sin_titular"] == list(range(1, 11)), "sin matriz, nadie califica"
    assert m["externos"] == [] and m["grupos_cobertura"] == []
    assert m["anterior"] is None


def test_calificar_y_quitar(app):
    c = entrar_gs(app)
    r = c.put(f"{BASE}/410000/5", json={"nivel": 3}, headers=CABECERA)
    assert r.status_code == 200, r.text
    a = next(f for f in r.json()["equipo"] if f["nc"] == "410000")
    assert a["niveles"] == [{"puesto": 5, "nivel": 3}]

    m = c.put(f"{BASE}/410001/5", json={"nivel": 2}, headers=CABECERA).json()
    assert 5 not in m["cobertura"]["sin_titular"] and 5 not in m["cobertura"]["un_solo"]
    assert 5 not in m["cobertura"]["sin_tutor"], "el nivel 3 puede capacitar"

    m = c.put(f"{BASE}/410001/5", json={"nivel": None}, headers=CABECERA).json()
    b = next(f for f in m["equipo"] if f["nc"] == "410001")
    assert b["niveles"] == [] and m["cobertura"]["un_solo"] == [5]

    assert c.put(f"{BASE}/999999/5", json={"nivel": 2}, headers=CABECERA).status_code == 404
    assert c.put(f"{BASE}/410000/99", json={"nivel": 2}, headers=CABECERA).status_code == 404
    assert c.put(f"{BASE}/410000/5", json={"nivel": 9}, headers=CABECERA).status_code == 422


def test_la_captura_del_dia_ve_la_matriz(app):
    """La matriz es lo que autoriza a alguien como titular en la asistencia."""
    c = entrar_gs(app)
    url = f"/api/tableros/{TABLERO}/asistencia/{HOY.isoformat()}"
    assert c.put(f"{url}/410000/1", json={"codigo": "5", "turno": "1"},
                 headers=CABECERA).status_code == 200
    r = c.put(f"{url}/410002/2", json={"codigo": "5"}, headers=CABECERA)
    assert r.status_code == 422 and "nivel" in r.json()["detail"]


def test_alta_de_apoyo_desde_el_dia(app):
    c = entrar_gs(app)
    ruta = f"/api/tableros/{TABLERO}/plantilla"
    opciones = c.get(f"{ruta}/opciones", params={"procedencia": "otro_grupo"}).json()
    assert opciones["letra_sugerida"] == "OE01"
    assert "2110" not in opciones["grupos"], "el propio grupo no es un origen"

    r = c.post(ruta, headers=CABECERA, json={
        "nc": "500001", "nombre": "APOYO PRUEBA UNO", "procedencia": "otro_grupo",
        "grupo_origen": "1120", "desde": HOY.isoformat(),
        "hasta": (HOY + dt.timedelta(days=2)).isoformat()})
    assert r.status_code == 201, r.text
    nuevo = r.json()
    assert nuevo["letra"] == "OE01" and nuevo["es_apoyo"] and nuevo["origen"] == "Del grupo 1120"

    assert any(p["nc"] == "500001" for p in c.get(ruta).json())
    dia = c.get(f"/api/tableros/{TABLERO}/asistencia/{HOY.isoformat()}").json()
    assert any(p["nc"] == "500001" for p in dia["colaboradores"]), "entra en la captura del día"

    r = c.post(ruta, headers=CABECERA, json={
        "nc": "500001", "nombre": "APOYO PRUEBA UNO", "procedencia": "otro_grupo",
        "grupo_origen": "1120", "desde": HOY.isoformat()})
    assert r.status_code == 409, "el mismo número de control no entra dos veces"

    r = c.post(ruta, headers=CABECERA, json={
        "nc": "500002", "nombre": "APOYO SIN GRUPO", "procedencia": "otro_grupo",
        "desde": HOY.isoformat()})
    assert r.status_code == 422, "un apoyo de otro grupo tiene que decir de cuál"


def test_alta_desde_la_matriz_entra_en_las_dos_listas(app):
    c = entrar_gs(app)
    r = c.post(f"{BASE}/colaboradores", headers=CABECERA, json={
        "nc": "500010", "nombre": "EXTERNO MATRIZ PRUEBA", "procedencia": "otro_grupo",
        "grupo_origen": "1130", "desde": HOY.isoformat()})
    assert r.status_code == 201, r.text

    m = c.get(BASE).json()
    assert [e["nc"] for e in m["externos"]] == ["500010"]
    assert any(f["nc"] == "500010" for f in m["equipo"]), "también está en la plantilla"

    m = c.put(f"{BASE}/500010/3", json={"nivel": 4}, headers=CABECERA).json()
    assert next(e for e in m["externos"] if e["nc"] == "500010")["niveles"] == \
        [{"puesto": 3, "nivel": 4}]

    r = c.post(f"{BASE}/colaboradores", headers=CABECERA, json={
        "nc": "500011", "nombre": "GENTE DEL GRUPO", "procedencia": "grupo",
        "desde": HOY.isoformat()})
    assert r.status_code == 422, "la gente del grupo no se da de alta en esta lista"

    m = c.delete(f"{BASE}/externos/500010", headers=CABECERA).json()
    assert m["externos"] == []
    assert next(f for f in m["equipo"] if f["nc"] == "500010")["niveles"], \
        "sale de la lista de apoyos, pero sus niveles siguen ahí"


def test_cobertura_fuera_del_equipo(app):
    c = entrar_gs(app)
    m = c.put(f"{BASE}/cobertura", headers=CABECERA,
              json={"grupos": ["2210", "  ", "Actividades de soporte"]}).json()
    assert m["grupos_cobertura"] == ["2210", "Actividades de soporte"]

    m = c.put(f"{BASE}/cobertura/410000/2210", headers=CABECERA, json={"puede": True}).json()
    assert next(f for f in m["equipo"] if f["nc"] == "410000")["cubre"] == ["2210"]

    m = c.put(f"{BASE}/cobertura/410000/2210", headers=CABECERA, json={"puede": False}).json()
    assert next(f for f in m["equipo"] if f["nc"] == "410000")["cubre"] == []

    assert c.put(f"{BASE}/cobertura/410000/9999", headers=CABECERA,
                 json={"puede": True}).status_code == 404


def test_traer_la_matriz_del_mes_anterior(app):
    """No es migración silenciosa: se copia firmado y lo capturado aquí manda."""
    anterior = HOY.replace(day=1) - dt.timedelta(days=1)
    with bd.unidad_de_trabajo(origen="PRUEBAS"):
        gs = auth.Usuario(GS, "COLABORADOR DEMO 01", "GS", [TABLERO])
        a = Asistencia(TABLERO, anterior.year, anterior.month, catalogo.cargar(),
                       almacen.Journal(TABLERO, anterior.year, anterior.month, gs))
        a.fijar_flex("410000", 1, 4)     # este ya existe distinto en el mes actual
        a.fijar_flex("410003", 7, 2)
        a.fijar_flex("410000", 5, 1)
        a.journal.flush()

    c = entrar_gs(app)
    m = c.get(BASE).json()
    assert m["anterior"] == {
        "anio": anterior.year, "mes": anterior.month,
        "nombre": m["anterior"]["nombre"], "calificaciones": 3, "personas": 2,
        "puestos": 3, "externos": 0}

    r = c.post(f"{BASE}/traer", headers=CABECERA,
               json={"anio": anterior.year, "mes": anterior.month})
    assert r.status_code == 200, r.text
    traida = r.json()
    assert traida["copiadas"] == 2, "lo que ya estaba capturado no se pisa"
    equipo = {f["nc"]: f["niveles"] for f in traida["matriz"]["equipo"]}
    assert {"puesto": 5, "nivel": 3} in equipo["410000"], "el nivel de este mes manda"
    assert {"puesto": 1, "nivel": 4} in equipo["410000"]
    assert equipo["410003"] == [{"puesto": 7, "nivel": 2}]

    assert c.post(f"{BASE}/traer", headers=CABECERA,
                  json={"anio": HOY.year, "mes": HOY.month}).status_code == 422


def test_historial_del_mes(app):
    c = entrar_gs(app)
    r = c.get(f"/api/tableros/{TABLERO}/mes/{MES}")
    assert r.status_code == 200, r.text
    m = r.json()
    ultimo = (HOY.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1)
    assert [d["dia"] for d in m["dias"]] == list(range(1, ultimo.day + 1))
    assert m["dias"][0]["semana"] > 0 and m["turno"] is not None
    assert m["dias_capturados"] == 1, "solo el día que capturó test_la_captura_del_dia_ve_la_matriz"
    fila = next(f for f in m["filas"] if f["nc"] == "410000")
    celda = next(x for x in fila["celdas"] if x["fecha"] == HOY.isoformat())
    assert celda["marcas"] == ["5", "", "", ""]
    assert any(d["es_domingo"] for d in m["dias"])
    assert c.get(f"/api/tableros/{TABLERO}/mes/2026-13").status_code == 404
    assert c.get(f"/api/tableros/{TABLERO}/mes/septiembre").status_code == 422


def test_con_el_gs_dentro_el_gl_no_califica(app):
    gs = entrar_gs(app)
    assert gs.post(f"/api/tableros/{TABLERO}/presencia", headers=CABECERA).status_code == 200

    gl = TestClient(app)
    assert gl.post("/api/sesion", json={"nc": GL, "pin": "246810"},
                   headers=CABECERA).status_code == 200
    m = gl.get(BASE).json()
    assert m["solo_lectura"] and not m["editable"]
    r = gl.put(f"{BASE}/410000/2", json={"nivel": 2}, headers=CABECERA)
    assert r.status_code == 409

    assert gs.delete(f"/api/tableros/{TABLERO}/presencia", headers=CABECERA).status_code == 204
    assert gl.put(f"{BASE}/410000/2", json={"nivel": 2},
                  headers=CABECERA).status_code == 200
    gl.delete(f"/api/tableros/{TABLERO}/presencia", headers=CABECERA)
