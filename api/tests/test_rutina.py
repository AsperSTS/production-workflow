"""
Evaluación de rutina por la API.

Lo que se comprueba aquí es lo que el papel no puede garantizar: que el total
sale de la suma y no de la mano, que cerrar el día marca los ocho puntos, y que
un punto no conforme queda señalado hasta que se le abre la contramedida.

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
GL = "990013"
HOY = dt.date.today()
MES = f"{HOY:%Y-%m}"
BASE = f"/api/tableros/{TABLERO}/rutina/{MES}"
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
            nc=GL, nombre="LIDER RUTINA PRUEBA", rol="GL", alcance=["2110"]), "135791")
        assert ok, msg


@pytest.fixture(scope="module", autouse=True)
def pin_del_portavoz(app):
    """Un solo cambio de PIN para todo el módulo: entrar mal deja bloqueo."""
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
    assert f["editable"] and len(f["filas"]) == 8
    assert [fila["punto"]["numero"] for fila in f["filas"]] == list(range(1, 9))
    assert f["filas"][0]["punto"]["titulo"].startswith("El colaborador está calificado")
    assert f["filas"][0]["punto"]["conforme"] and f["filas"][0]["punto"]["no_conforme"]
    assert len(f["dias"]) == len(f["filas"][0]["celdas"])
    assert all(cel["estado"] == "" for cel in f["filas"][0]["celdas"])
    assert f["promedio"] is None and f["dias_evaluados"] == 0
    assert f["plantilla"] and f["puestos"], "se evalúa a quien está en el tablero"
    assert f["semanas"] and all(s["revisado_por"] == "" for s in f["semanas"])


def test_el_total_se_calcula(app):
    c = entrar_gs(app)
    for n in range(1, 8):
        r = c.put(f"{BASE}/{DIA_1}/punto/{n}", headers=CABECERA,
                  json={"estado": "conforme"})
        assert r.status_code == 200, r.text
    f = c.put(f"{BASE}/{DIA_1}/punto/8", headers=CABECERA,
              json={"estado": "no_aplica"}).json()

    dia = next(d for d in f["dias"] if d["fecha"] == DIA_1.isoformat())
    assert dia["conformes"] == 7 and dia["total_texto"] == "7"
    assert dia["evaluado"] and not dia["cerrado"]
    assert f["dias_evaluados"] == 1 and f["promedio"] == 7.0


def test_quien_se_evalua_sale_de_la_plantilla(app):
    c = entrar_gs(app)
    f = c.get(BASE).json()
    persona = f["plantilla"][0]
    puesto = f["puestos"][0]

    r = c.put(f"{BASE}/{DIA_1}/evaluado", headers=CABECERA,
              json={"nc": persona["nc"], "puesto": puesto["num"]})
    assert r.status_code == 200, r.text
    dia = next(d for d in r.json()["dias"] if d["fecha"] == DIA_1.isoformat())
    assert dia["colaborador_nc"] == persona["nc"]
    assert dia["colaborador"] == persona["nombre"]
    assert dia["puesto"] == puesto["num"] and dia["puesto_descripcion"]

    assert c.put(f"{BASE}/{DIA_1}/evaluado", headers=CABECERA,
                 json={"nc": "999999"}).status_code == 422
    assert c.put(f"{BASE}/{DIA_1}/evaluado", headers=CABECERA,
                 json={"puesto": 98}).status_code == 422
    fuera = (DIA_1 - dt.timedelta(days=1)).isoformat()
    assert c.put(f"{BASE}/{fuera}/evaluado", headers=CABECERA,
                 json={"nc": persona["nc"]}).status_code == 422


def test_cerrar_el_dia_marca_los_ocho_puntos(app):
    c = entrar_gs(app)
    dia_3 = HOY.replace(day=3)
    r = c.put(f"{BASE}/{dia_3}/cerrar", headers=CABECERA,
              json={"estado": "no_laborable", "motivo": "Paro técnico"})
    assert r.status_code == 200, r.text
    f = r.json()
    assert all(fila["celdas"][2]["estado"] == "no_laborable" for fila in f["filas"])
    dia = next(d for d in f["dias"] if d["fecha"] == dia_3.isoformat())
    assert dia["cerrado"] and dia["conformes"] is None and dia["total_texto"] == "╱"
    assert f["promedio"] == 7.0, "un día cerrado no entra en el promedio"

    # Marcar un punto como no laborable cierra el día entero: no hay medio día.
    dia_4 = HOY.replace(day=4)
    f = c.put(f"{BASE}/{dia_4}/punto/3", headers=CABECERA,
              json={"estado": "sin_portavoz"}).json()
    assert all(fila["celdas"][3]["estado"] == "sin_portavoz" for fila in f["filas"])

    f = c.put(f"{BASE}/{dia_4}/cerrar", headers=CABECERA, json={"estado": ""}).json()
    assert all(fila["celdas"][3]["estado"] == "" for fila in f["filas"])

    assert c.put(f"{BASE}/{dia_3}/cerrar", headers=CABECERA,
                 json={"estado": "conforme"}).status_code == 422
    assert c.put(f"{BASE}/{DIA_1}/punto/9", headers=CABECERA,
                 json={"estado": "conforme"}).status_code == 422
    assert c.put(f"{BASE}/{DIA_1}/punto/1", headers=CABECERA,
                 json={"estado": "mas_o_menos"}).status_code == 422


def test_un_punto_no_conforme_exige_contramedida(app):
    c = entrar_gs(app)
    f = c.put(f"{BASE}/{DIA_2}/punto/5", headers=CABECERA,
              json={"estado": "no_conforme"}).json()
    pendiente = f["sin_contramedida"]
    assert len(pendiente) == 1
    assert pendiente[0]["dia"] == 2 and pendiente[0]["punto"] == 5
    assert pendiente[0]["titulo"].startswith("El colaborador conoce el contenido")

    r = c.post(f"{BASE}/{DIA_2}/punto/5/contramedida", headers=CABECERA, json={})
    assert r.status_code == 201, r.text
    cm = r.json()
    assert cm["numero"] == 1 and cm["estatus"] == 1
    assert str(DIA_2.day) in cm["descripcion"]
    assert cm["hallado_por"] == "COLABORADOR DEMO 01"

    f = c.get(BASE).json()
    assert f["sin_contramedida"] == []
    celda = next(cel for cel in f["filas"][4]["celdas"]
                 if cel["fecha"] == DIA_2.isoformat())
    assert celda["contramedida"] == 1, "el número va en la celda, como en el papel"

    # Ya tiene número: abrir otra dejaría dos medidas para el mismo hallazgo.
    assert c.post(f"{BASE}/{DIA_2}/punto/5/contramedida",
                  headers=CABECERA, json={}).status_code == 409
    # Y sin hallazgo no hay medida.
    assert c.post(f"{BASE}/{DIA_1}/punto/1/contramedida",
                  headers=CABECERA, json={}).status_code == 422

    lista = c.get(CONTRA, params={"formato": "rutina"}).json()
    assert lista["titulo"] == "Contramedidas de la evaluación de rutina"
    assert [x["numero"] for x in lista["contramedidas"]] == [1]
    assert lista["contramedidas"][0]["origen"] == (
        f"Evaluación de rutina del {DIA_2.isoformat()}, punto 5")
    assert c.get(CONTRA, params={"formato": "metas"}).json()["contramedidas"] == [], \
        "cada formato lleva su lista y su numeración"


def test_corregir_el_punto_borra_su_numero(app):
    c = entrar_gs(app)
    f = c.put(f"{BASE}/{DIA_2}/punto/5", headers=CABECERA,
              json={"estado": "conforme", "motivo": "Se revisó con el GL"}).json()
    celda = next(cel for cel in f["filas"][4]["celdas"]
                 if cel["fecha"] == DIA_2.isoformat())
    assert celda["estado"] == "conforme" and celda["contramedida"] is None
    # La contramedida no se borra: cancelarla es un estatus, eso pide auditoría.
    lista = c.get(CONTRA, params={"formato": "rutina"}).json()
    assert len(lista["contramedidas"]) == 1


def test_revision_semanal_del_lider(app):
    c = entrar_gs(app)
    kw = c.get(BASE).json()["semanas"][0]["semana"]
    r = c.put(f"{BASE}/revision/{kw}", headers=CABECERA,
              json={"revisado_por": "Lider Rutina Prueba"})
    assert r.status_code == 200, r.text
    assert r.json()["semanas"][0]["revisado_por"] == "Lider Rutina Prueba"

    otra = 52 if kw != 52 else 51
    assert c.put(f"{BASE}/revision/{otra}", headers=CABECERA,
                 json={"revisado_por": "x"}).status_code == 422


def test_con_el_gs_dentro_el_gl_solo_consulta(app):
    gs = entrar_gs(app)
    assert gs.post(f"/api/tableros/{TABLERO}/presencia",
                   headers=CABECERA).status_code == 200

    gl = TestClient(app)
    assert gl.post("/api/sesion", json={"nc": GL, "pin": "135791"},
                   headers=CABECERA).status_code == 200
    f = gl.get(BASE).json()
    assert f["solo_lectura"] and not f["editable"]
    assert gl.put(f"{BASE}/{DIA_1}/punto/2", headers=CABECERA,
                  json={"estado": "conforme"}).status_code == 409
    assert gl.post(f"{BASE}/{DIA_2}/punto/5/contramedida",
                   headers=CABECERA, json={}).status_code == 409
