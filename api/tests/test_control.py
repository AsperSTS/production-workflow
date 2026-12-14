"""
Tablero de control por la API.

Lo que se comprueba es que el renglón conteste a la pregunta con la que
empieza el día —qué tablero hay que mirar— y no a «qué se puede medir»: las
señales salen solo cuando hay algo que hacer, ordenadas por urgencia, y cada
persona ve los tableros de su alcance y ninguno más.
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
GL = "990020"
HOY = dt.date.today()
MES = f"{HOY:%Y-%m}"
BASE = f"/api/control/{MES}"
NC_A = "410000"


def habiles(con_hoy_capturado: bool = False) -> int:
    """
    Días hábiles ya pasados del mes: sin domingos, salvo uno que se capturó
    (se trabajó). Es la regla de `api/indicadores.py`, la misma del inicio.
    """
    n = sum(1 for d in range(1, HOY.day + 1) if HOY.replace(day=d).weekday() != 6)
    return n + (1 if con_hoy_capturado and HOY.weekday() == 6 else 0)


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
            nc=GL, nombre="LIDER CONTROL PRUEBA", rol="GL", alcance=["2110"]), "556677")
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


def fila_de(datos, tablero_id: str):
    return next(f for f in datos["filas"] if f["tablero_id"] == tablero_id)


def senal(fila, clave: str):
    return next((s for s in fila["senales"] if s["clave"] == clave), None)


def test_un_mes_sin_capturar_avisa_de_los_dias(app):
    c = entrar(app, GS, "7788")
    datos = c.get(BASE).json()
    assert datos["tableros"] >= 1
    assert datos["mes"]["nombre"] and datos["hoy"] == HOY.isoformat()

    fila = fila_de(datos, TABLERO)
    assert fila["grupo"] and fila["dias_del_mes"] == habiles(), \
        "solo los días hábiles que ya pasaron: un mes en curso no se compara con 31"
    assert fila["dias_capturados"] == 0
    assert fila["presencia"] is None, "sin marcas no hay porcentaje, hay hueco"

    dias = senal(fila, "dias")
    assert dias and dias["valor"] == habiles(), \
        "un domingo sin capturar no es un olvido: el inicio cuenta igual"
    assert dias["tono"] in ("atencion", "urgente")
    assert dias["detalle"], "cada señal dice por qué importa"


def test_las_senales_salen_solo_cuando_hay_algo_que_hacer(app):
    c = entrar(app, GS, "7788")
    # Se captura un día entero: presencia y un día menos sin capturar.
    r = c.put(f"/api/tableros/{TABLERO}/asistencia/{HOY}/{NC_A}/1", headers=CABECERA,
              json={"codigo": "A", "todo_el_dia": True, "turno": "1"})
    assert r.status_code == 200, r.text

    fila = fila_de(c.get(BASE).json(), TABLERO)
    assert fila["dias_capturados"] == 1
    assert fila["ausencias"] == 4, "las cuatro marcas del día son ausencia"
    assert fila["presencia"] == 0.0

    claves = {s["clave"] for s in fila["senales"]}
    assert "avisos" not in claves, "sin avisos a medias, esa señal no aparece"
    assert "vencidas" not in claves, "sin contramedidas vencidas, tampoco"


def test_un_hallazgo_sin_contramedida_sube_a_urgente(app):
    c = entrar(app, GS, "7788")
    r = c.put(f"/api/tableros/{TABLERO}/rutina/{MES}/{HOY}/punto/5", headers=CABECERA,
              json={"estado": "no_conforme"})
    assert r.status_code == 200, r.text

    fila = fila_de(c.get(BASE).json(), TABLERO)
    assert fila["hallazgos_sin_contramedida"] == 1
    s = senal(fila, "sin_medida")
    assert s and s["tono"] == "urgente"
    assert fila["senales"][0]["tono"] == "urgente", "lo urgente va primero"

    # Al abrir la medida, la señal desaparece y queda la contramedida abierta.
    r = c.post(f"/api/tableros/{TABLERO}/rutina/{MES}/{HOY}/punto/5/contramedida",
               headers=CABECERA, json={})
    assert r.status_code == 201, r.text
    fila = fila_de(c.get(BASE).json(), TABLERO)
    assert fila["hallazgos_sin_contramedida"] == 0
    assert senal(fila, "sin_medida") is None
    assert fila["contramedidas_abiertas"] == 1


def test_cada_quien_ve_su_alcance(app):
    gl = entrar(app, GL, "556677")
    suyos = gl.get(BASE).json()
    assert suyos["tableros"] >= 1
    assert all(f["grupo"] == "2110" for f in suyos["filas"]), \
        "el alcance del GL es su grupo"
    # Lo que relaciona todo viaja en cada renglón.
    assert all("cc" in f and "regla" in f for f in suyos["filas"])
    assert "grupo" in suyos["alcance"], "la pantalla dice qué se está mirando"

    gs_solo = entrar(app, GS, "7788").get(BASE).json()
    assert gs_solo["alcance"] == "Tu tablero."

    gs = entrar(app, GS, "7788")
    del_gs = gs.get(BASE).json()
    assert {f["tablero_id"] for f in del_gs["filas"]} <= {f["tablero_id"] for f in suyos["filas"]}

    # Un mes con forma válida pero fuera del calendario es 404; uno con otra
    # forma, 422. Es la misma regla que en el resto de la API (`base.a_mes`).
    assert gs.get("/api/control/2026-99").status_code == 404
    assert gs.get("/api/control/sin-sentido").status_code == 422


def test_los_totales_suman_lo_visible(app):
    c = entrar(app, GS, "7788")
    datos = c.get(BASE).json()
    assert datos["dias_capturados"] == sum(f["dias_capturados"] for f in datos["filas"])
    assert datos["dias_esperados"] == sum(f["dias_del_mes"] for f in datos["filas"])
    assert datos["urgentes"] == sum(
        1 for f in datos["filas"] if any(s["tono"] == "urgente" for s in f["senales"]))


def test_filtros_de_planta(app):
    """Centro de costos, grupo y regla: lo que relaciona un tablero con otro."""
    c = entrar(app, GS, "7788")
    datos = c.get(BASE).json()
    assert datos["grupos"] and datos["reglas"], "las opciones salen de lo visible"
    grupo = datos["grupos"][0]["clave"]

    filtrado = c.get(BASE, params={"grupo": grupo}).json()
    assert all(f["grupo"] == grupo for f in filtrado["filas"])
    assert len(filtrado["grupos"]) == len(datos["grupos"]), \
        "las opciones no se encogen al usar el filtro"

    vacio = c.get(BASE, params={"grupo": "9999"}).json()
    assert vacio["filas"] == [] and vacio["tableros"] == 0
    assert vacio["grupos"], "y siguen estando para poder volver"


def test_la_tendencia_deja_huecos(app):
    """
    Un mes sin capturar entra con hueco, no con cero: una línea que cae a cero
    porque nadie capturó cuenta una historia que no pasó.
    """
    c = entrar(app, GS, "7788")
    tendencia = c.get(BASE).json()["tendencia"]
    assert tendencia, "la serie llega hasta el mes que se está viendo"
    assert tendencia[-1]["mes"] == MES
    assert [p["mes"] for p in tendencia] == sorted(p["mes"] for p in tendencia), \
        "del más antiguo al más reciente"

    previos = [p for p in tendencia if p["mes"] != MES]
    assert all(p["presencia"] is None for p in previos), \
        "en la prueba solo se capturó el mes en curso"
    assert tendencia[-1]["dias_esperados"] == habiles(con_hoy_capturado=True)
