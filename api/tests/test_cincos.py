"""
Evaluación 5S por la API.

Lo que se comprueba es lo que distingue a 5S de rutina: los dos sabores de «no
cumple», el porcentaje que se calcula (y que deja hueco, no cero, cuando el día
no se revisó) y el número de contramedida escrito en la casilla.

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
from tableros.core.cinco_s import NUM_PUNTOS

CABECERA = {"X-Tableros": "1"}
GS = "403069"
GL = "990014"
HOY = dt.date.today()
MES = f"{HOY:%Y-%m}"
BASE = f"/api/tableros/{TABLERO}/cincos/{MES}"
CONTRA = f"/api/tableros/{TABLERO}/contramedidas/{HOY.year}"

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
            nc=GL, nombre="LIDER 5S PRUEBA", rol="GL", alcance=["2110"]), "112233")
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


def celda(formato, orden: int, fecha: dt.date):
    fila = next(f for f in formato["filas"] if f["punto"]["orden"] == orden)
    return next(c for c in fila["celdas"] if c["fecha"] == fecha.isoformat())


def test_hoja_vacia(app):
    c = entrar_gs(app)
    f = c.get(BASE).json()
    assert f["editable"] and len(f["filas"]) == NUM_PUNTOS == 29
    assert [fila["punto"]["orden"] for fila in f["filas"]] == list(range(1, 30))
    # Las ocho categorías del impreso, cada punto con la suya.
    assert len({fila["punto"]["categoria"] for fila in f["filas"]}) == 8
    primera = f["filas"][0]["punto"]
    assert primera["categoria_nombre"] == "Herramientas y equipos"
    assert primera["texto"] == "¿Existe solamente lo necesario?"
    assert f["promedio"] is None and f["dias_revisados"] == 0
    assert all(d["porcentaje"] is None for d in f["dias"])
    assert f["semanas"] and all(s["promedio"] is None for s in f["semanas"])


def test_el_porcentaje_se_calcula(app):
    c = entrar_gs(app)
    for orden in range(1, 26):
        r = c.put(f"{BASE}/{DIA_1}/punto/{punto(orden)[0]}/{punto(orden)[1]}",
                  headers=CABECERA, json={"estado": "ok"})
        assert r.status_code == 200, r.text
    # Uno resuelto en el momento y tres que no aplican: el denominador cambia.
    f = c.put(f"{BASE}/{DIA_1}/punto/{punto(26)[0]}/{punto(26)[1]}",
              headers=CABECERA, json={"estado": "resuelto"}).json()
    for orden in (27, 28, 29):
        f = c.put(f"{BASE}/{DIA_1}/punto/{punto(orden)[0]}/{punto(orden)[1]}",
                  headers=CABECERA, json={"estado": "no_aplica"}).json()

    dia = next(d for d in f["dias"] if d["fecha"] == DIA_1.isoformat())
    assert dia["ok"] == 25 and dia["aplicables"] == 26
    assert dia["porcentaje"] == 96.2, "25 de 26, no 25 de 29"
    assert dia["revisado"] and not dia["cerrado"]
    assert f["dias_revisados"] == 1 and f["promedio"] == 96.2
    otros = [d for d in f["dias"] if d["fecha"] != DIA_1.isoformat()]
    assert all(d["porcentaje"] is None for d in otros), \
        "un día sin revisar es un hueco, no un 0 %"


def test_los_dos_sabores_de_no_cumple(app):
    c = entrar_gs(app)
    # Resuelto en el momento: no deja pendiente.
    f = c.put(f"{BASE}/{DIA_2}/punto/1/1", headers=CABECERA,
              json={"estado": "resuelto"}).json()
    assert f["sin_contramedida"] == []
    assert celda(f, 1, DIA_2)["estado"] == "resuelto"

    # Pendiente: queda señalado hasta que se le abre la medida.
    f = c.put(f"{BASE}/{DIA_2}/punto/2/1", headers=CABECERA,
              json={"estado": "contramedida"}).json()
    pendiente = f["sin_contramedida"]
    assert len(pendiente) == 1
    assert (pendiente[0]["categoria"], pendiente[0]["numero"]) == (2, 1)
    assert pendiente[0]["dia"] == 2
    cel = celda(f, 5, DIA_2)
    assert cel["estado"] == "contramedida" and cel["contramedida"] is None

    r = c.post(f"{BASE}/{DIA_2}/punto/2/1/contramedida", headers=CABECERA, json={})
    assert r.status_code == 201, r.text
    cm = r.json()
    assert cm["numero"] == 1 and cm["estatus"] == 1
    assert cm["origen"] == f"5S · categoría 2, punto 1 del {DIA_2.isoformat()}"

    f = c.get(BASE).json()
    assert f["sin_contramedida"] == []
    assert celda(f, 5, DIA_2)["contramedida"] == 1, "el número va en la casilla"

    assert c.post(f"{BASE}/{DIA_2}/punto/2/1/contramedida",
                  headers=CABECERA, json={}).status_code == 409
    assert c.post(f"{BASE}/{DIA_2}/punto/1/1/contramedida",
                  headers=CABECERA, json={}).status_code == 422, \
        "resuelto en el momento no abre medida"

    lista = c.get(CONTRA, params={"formato": "cincos"}).json()
    assert lista["titulo"] == "Contramedidas de la evaluación 5S"
    assert [x["numero"] for x in lista["contramedidas"]] == [1]
    assert c.get(CONTRA, params={"formato": "rutina"}).json()["contramedidas"] == []


def test_cerrar_el_dia_marca_los_29(app):
    c = entrar_gs(app)
    dia_3 = HOY.replace(day=3)
    r = c.put(f"{BASE}/{dia_3}/cerrar", headers=CABECERA,
              json={"estado": "no_laborable", "motivo": "Domingo"})
    assert r.status_code == 200, r.text
    f = r.json()
    assert all(celda(f, o, dia_3)["estado"] == "no_laborable" for o in range(1, 30))
    dia = next(d for d in f["dias"] if d["fecha"] == dia_3.isoformat())
    assert dia["cerrado"] and dia["porcentaje"] is None and dia["total_texto"] == "/"

    # Un punto cerrado cierra el día entero: no hay medio día revisado.
    dia_4 = HOY.replace(day=4)
    f = c.put(f"{BASE}/{dia_4}/punto/3/1", headers=CABECERA,
              json={"estado": "sin_portavoz"}).json()
    assert all(celda(f, o, dia_4)["estado"] == "sin_portavoz" for o in range(1, 30))

    f = c.put(f"{BASE}/{dia_4}/cerrar", headers=CABECERA, json={"estado": ""}).json()
    assert all(celda(f, o, dia_4)["estado"] == "" for o in range(1, 30))

    assert c.put(f"{BASE}/{dia_3}/cerrar", headers=CABECERA,
                 json={"estado": "ok"}).status_code == 422
    # La categoría 2 tiene tres puntos: el quinto no existe en la hoja.
    assert c.put(f"{BASE}/{DIA_1}/punto/2/5", headers=CABECERA,
                 json={"estado": "ok"}).status_code == 404
    assert c.put(f"{BASE}/{DIA_1}/punto/1/9", headers=CABECERA,
                 json={"estado": "ok"}).status_code == 422
    assert c.put(f"{BASE}/{DIA_1}/punto/1/1", headers=CABECERA,
                 json={"estado": "regular"}).status_code == 422


def test_quien_revisa_y_la_firma_semanal(app):
    c = entrar_gs(app)
    f = c.get(BASE).json()
    persona, puesto_ = f["plantilla"][0], f["puestos"][0]
    r = c.put(f"{BASE}/{DIA_1}/evaluado", headers=CABECERA,
              json={"nc": persona["nc"], "puesto": puesto_["num"]})
    assert r.status_code == 200, r.text
    dia = next(d for d in r.json()["dias"] if d["fecha"] == DIA_1.isoformat())
    assert dia["colaborador"] == persona["nombre"] and dia["puesto_descripcion"]

    assert c.put(f"{BASE}/{DIA_1}/evaluado", headers=CABECERA,
                 json={"nc": "999999"}).status_code == 422

    kw = f["semanas"][0]["semana"]
    r = c.put(f"{BASE}/revision/{kw}", headers=CABECERA,
              json={"revisado_por": "Lider 5S Prueba"})
    assert r.status_code == 200, r.text
    semana = r.json()["semanas"][0]
    assert semana["revisado_por"] == "Lider 5S Prueba"
    assert semana["promedio"] is not None, "la semana con el día 1 ya tiene número"

    otra = 52 if kw != 52 else 51
    assert c.put(f"{BASE}/revision/{otra}", headers=CABECERA,
                 json={"revisado_por": "x"}).status_code == 422


def test_con_el_gs_dentro_el_gl_solo_consulta(app):
    gs = entrar_gs(app)
    assert gs.post(f"/api/tableros/{TABLERO}/presencia",
                   headers=CABECERA).status_code == 200

    gl = TestClient(app)
    assert gl.post("/api/sesion", json={"nc": GL, "pin": "112233"},
                   headers=CABECERA).status_code == 200
    f = gl.get(BASE).json()
    assert f["solo_lectura"] and not f["editable"]
    assert gl.put(f"{BASE}/{DIA_1}/punto/1/2", headers=CABECERA,
                  json={"estado": "ok"}).status_code == 409


def punto(orden: int) -> tuple[int, int]:
    """El (categoría, número) que ocupa ese lugar entre los 29."""
    from tableros.core.cinco_s import PUNTOS
    return PUNTOS[orden - 1]
