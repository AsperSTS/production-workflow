"""
Configuración de planta por la API: horarios de turno.

Lo que se comprueba es quién puede tocarlos y qué pasa con los cuadrantes: un
portavoz consulta pero no cambia, porque el horario del turno 1 es el mismo en
los 154 tableros; y si no se mandan los cuatro cuadrantes, se reparten solos.
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from soporte import base_temporal

from tableros import bd
from tableros.ajustes import aplicar_zona_horaria
from tableros.core import registro

CABECERA = {"X-Tableros": "1"}
GS = "403069"
GL = "990019"
BASE = "/api/planta"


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
            nc=GL, nombre="LIDER PLANTA PRUEBA", rol="GL", alcance=["2110"]), "334455")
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


def test_los_tres_turnos_con_sus_cuadrantes(app):
    c = entrar(app, GS, "7788")
    datos = c.get(BASE).json()
    assert len(datos["turnos"]) == 3
    assert datos["ksu"], "la versión del estándar sale del binario"

    uno = datos["turnos"][0]
    assert uno["numero"] == 1 and uno["horario"] and uno["horario_comida"]
    assert len(uno["cuadrantes"]) == 4
    assert [q["cuadrante"] for q in uno["cuadrantes"]] == [1, 2, 3, 4]
    assert uno["trabajo_minutos"] > 0
    assert any(t["cruza_medianoche"] for t in datos["turnos"]), "el nocturno cruza"


def test_el_portavoz_consulta_pero_no_cambia(app):
    c = entrar(app, GS, "7788")
    assert c.get(BASE).json()["puede_editar"] is False

    r = c.put(f"{BASE}/turnos/1", headers=CABECERA, json={
        "inicio": "06:00", "fin": "14:00",
        "comida_inicio": "10:00", "comida_fin": "10:30"})
    assert r.status_code == 403
    assert "todos los grupos" in r.json()["detail"]


def test_el_supervisor_cambia_y_los_cuadrantes_se_reparten(app):
    c = entrar(app, GL, "334455")
    assert c.get(BASE).json()["puede_editar"] is True

    r = c.put(f"{BASE}/turnos/1", headers=CABECERA, json={
        "inicio": "06:00", "fin": "14:00",
        "comida_inicio": "10:00", "comida_fin": "10:30",
        "motivo": "Ajuste del calendario"})
    assert r.status_code == 200, r.text
    uno = next(t for t in r.json()["turnos"] if t["numero"] == 1)
    assert uno["horario"] == "06:00 a 14:00"
    assert uno["horario_comida"] == "10:00 a 10:30"
    assert len(uno["cuadrantes"]) == 4
    assert uno["cuadrantes"][0]["inicio"] == "06:00"
    assert uno["cuadrantes"][-1]["fin"] == "14:00", "el último absorbe lo que sobra"
    assert uno["incoherencias"] == [], "los cuadrantes repartidos solos cuadran"

    # Y con cuadrantes a mano, se respetan tal cual.
    r = c.put(f"{BASE}/turnos/1", headers=CABECERA, json={
        "inicio": "06:00", "fin": "14:00",
        "comida_inicio": "10:00", "comida_fin": "10:30",
        "cuadrantes": [
            {"inicio": "06:00", "fin": "08:00"},
            {"inicio": "08:00", "fin": "10:00"},
            {"inicio": "10:30", "fin": "12:00"},
            {"inicio": "12:00", "fin": "14:00"},
        ],
        "motivo": "Reparto acordado con el área"})
    assert r.status_code == 200, r.text
    uno = next(t for t in r.json()["turnos"] if t["numero"] == 1)
    assert uno["cuadrantes"][2]["inicio"] == "10:30"

    # Tres cuadrantes no son un reparto: o los cuatro, o ninguno.
    r = c.put(f"{BASE}/turnos/1", headers=CABECERA, json={
        "inicio": "06:00", "fin": "14:00",
        "comida_inicio": "10:00", "comida_fin": "10:30",
        "cuadrantes": [{"inicio": "06:00", "fin": "08:00"}] * 3})
    assert r.status_code == 422

    assert c.put(f"{BASE}/turnos/9", headers=CABECERA, json={
        "inicio": "06:00", "fin": "14:00",
        "comida_inicio": "10:00", "comida_fin": "10:30"}).status_code == 422


def test_un_reparto_que_no_cuadra_se_avisa_pero_se_guarda(app):
    c = entrar(app, GL, "334455")
    r = c.put(f"{BASE}/turnos/2", headers=CABECERA, json={
        "inicio": "14:00", "fin": "22:00",
        "comida_inicio": "18:00", "comida_fin": "18:30",
        "cuadrantes": [
            {"inicio": "14:00", "fin": "15:00"},
            {"inicio": "15:00", "fin": "16:00"},
            {"inicio": "16:00", "fin": "17:00"},
            {"inicio": "17:00", "fin": "18:00"},
        ],
        "motivo": "Reparto provisional"})
    assert r.status_code == 200, r.text
    dos = next(t for t in r.json()["turnos"] if t["numero"] == 2)
    assert dos["incoherencias"], "cuatro horas no son las siete y media del turno"
    assert "cuadrantes suman" in dos["incoherencias"][0]


def test_el_cambio_queda_en_la_auditoria(app):
    c = entrar(app, GL, "334455")
    hoy = c.get(BASE).json()
    assert hoy["turnos"][0]["horario"] == "06:00 a 14:00", "lo guardado se relee"

    from soporte import TABLERO
    anio = __import__("datetime").date.today().year
    movs = c.get(f"/api/tableros/{TABLERO}/auditoria/{anio}",
                 params={"entidad": "turno"}).json()
    assert movs["encontrados"] >= 1, "la configuración de planta también se audita"
    assert movs["movimientos"][0]["usuario"] == "Lider Planta Prueba"
