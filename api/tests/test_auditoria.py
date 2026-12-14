"""
Auditoría por la API.

Lo que importa aquí no es que haya renglones, sino que se lean: un movimiento
tiene que decir qué se tocó y de qué a qué en español, y el que se hizo con
autorización tiene que nombrar a los dos, al que capturó y al que respaldó.
"""
from __future__ import annotations

import csv
import datetime as dt
import io

import pytest
from fastapi.testclient import TestClient
from soporte import TABLERO, base_temporal

from tableros import bd
from tableros.ajustes import aplicar_zona_horaria
from tableros.core import registro

CABECERA = {"X-Tableros": "1"}
GS = "403069"
GL = "990016"
HOY = dt.date.today()
MES = f"{HOY:%Y-%m}"
BASE = f"/api/tableros/{TABLERO}/auditoria/{HOY.year}"
NC_A = "410000"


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
            nc=GL, nombre="LIDER AUDITORIA PRUEBA", rol="GL", alcance=["2110"]),
            "778899")
        assert ok, msg


@pytest.fixture(scope="module", autouse=True)
def capturas(app):
    """Deja rastro de varias cosas distintas: asistencia, metas y un aviso."""
    c = TestClient(app)
    assert c.post("/api/sesion", json={"nc": GS, "pin": "3069"},
                  headers=CABECERA).status_code == 200
    assert c.post("/api/sesion/pin", json={"pin_actual": "3069", "pin_nuevo": "7788"},
                  headers=CABECERA).status_code == 200

    r = c.put(f"/api/tableros/{TABLERO}/asistencia/{HOY}/{NC_A}/1", headers=CABECERA,
              json={"codigo": "E9", "todo_el_dia": False, "turno": "1"})
    assert r.status_code == 200, r.text
    r = c.put(f"/api/tableros/{TABLERO}/metas/{MES}/meta/1", headers=CABECERA,
              json={"descripcion": "Calidad — máximo 1 falla a la semana"})
    assert r.status_code == 200, r.text
    r = c.post(f"/api/tableros/{TABLERO}/avisos/{HOY.year}", headers=CABECERA, json={
        "fecha": HOY.isoformat(), "puesto": "Puesto 3",
        "descripcion": "Cambia el par de apriete de 22 a 25 Nm",
        "informacion": "", "contacto": "Ingeniería de proceso"})
    assert r.status_code == 201, r.text


def entrar_gs(app) -> TestClient:
    c = TestClient(app)
    assert c.post("/api/sesion", json={"nc": GS, "pin": "7788"},
                  headers=CABECERA).status_code == 200
    return c


def test_metadatos_5s_en_auditoria_y_csv(app):
    c = entrar_gs(app)
    r = c.put(f"/api/tableros/{TABLERO}/cincos/{MES}/{HOY}/evaluado",
              headers=CABECERA, json={"nc": NC_A, "puesto": 1})
    assert r.status_code == 200, r.text
    movimientos = c.get(BASE, params={"entidad": "cincos"}).json()["movimientos"]
    for campo, esperado in (("colaborador", NC_A), ("puesto", "1")):
        movimiento = next(m for m in movimientos
                          if m["que"] == f"{HOY:%d/%m} · {campo} revisado")
        assert movimiento["despues"] == esperado
        assert "contramedida" not in movimiento["antes"]
    respuesta = c.get(f"{BASE}/csv")
    assert respuesta.status_code == 200
    filas = list(csv.DictReader(io.StringIO(respuesta.content.decode("utf-8-sig")),
                                delimiter=";"))
    for esperado in (NC_A, "1"):
        assert any(f["despues"] == esperado and f["formato"] == "Evaluación 5S"
                   for f in filas)


def test_los_movimientos_se_leen_en_español(app):
    c = entrar_gs(app)
    r = c.get(BASE)
    assert r.status_code == 200, r.text
    datos = r.json()
    assert datos["resumen"]["total"] >= 3
    assert datos["resumen"]["usuarios"] >= 1 and datos["resumen"]["equipos"] >= 1

    marca = next(m for m in datos["movimientos"] if m["entidad"] == "asistencia")
    assert marca["entidad_nombre"] == "Asistencia"
    assert marca["accion"] == "Alta", "de vacío a algo es un alta"
    assert NC_A in marca["que"] and "cuadrante 1" in marca["que"].lower()
    assert "Entrenamiento" in marca["despues"], "E9 se traduce, no se enseña crudo"
    assert marca["usuario"] == "COLABORADOR DEMO 01" and marca["rol"] == "GS"
    assert marca["origen"] and marca["fecha"] == HOY.isoformat()

    entidades = {e["entidad_nombre"] if "entidad_nombre" in e else e["texto"]
                 for e in datos["entidades"]}
    assert {"Asistencia", "Metas", "Aviso de cambios"} <= entidades


def test_filtros(app):
    c = entrar_gs(app)
    todo = c.get(BASE).json()

    solo_metas = c.get(BASE, params={"entidad": "metas"}).json()
    assert solo_metas["encontrados"] >= 1
    assert {m["entidad"] for m in solo_metas["movimientos"]} == {"metas"}
    assert len(solo_metas["entidades"]) == len(todo["entidades"]), \
        "las opciones del filtro no se encogen al usar el filtro"

    # Se busca sobre el texto traducido: quien audita escribe «entrenamiento».
    buscado = c.get(BASE, params={"texto": "entrenamiento"}).json()
    assert buscado["encontrados"] >= 1
    assert all("asistencia" == m["entidad"] for m in buscado["movimientos"])

    assert c.get(BASE, params={"usuario": GS}).json()["encontrados"] >= 3
    assert c.get(BASE, params={"usuario": "000000"}).json()["encontrados"] == 0
    assert c.get(BASE, params={"texto": "nada de esto existe"}).json()["encontrados"] == 0

    otro_mes = 12 if HOY.month != 12 else 1
    assert c.get(BASE, params={"mes": otro_mes}).json()["encontrados"] == 0, \
        "el mes reparte por cuándo se hizo el cambio"
    assert c.get(BASE, params={"mes": HOY.month}).json()["encontrados"] >= 3


def test_paginacion(app):
    c = entrar_gs(app)
    todo = c.get(BASE).json()
    assert len(todo["movimientos"]) <= todo["limite"]

    segunda = c.get(BASE, params={"desde": 1}).json()
    assert segunda["encontrados"] == todo["encontrados"], "el total no cambia"
    assert segunda["movimientos"][0] == todo["movimientos"][1]
    assert c.get(BASE, params={"desde": 9999}).json()["movimientos"] == []


def test_csv_para_llevarselo(app):
    c = entrar_gs(app)
    r = c.get(f"{BASE}/csv")
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("text/csv")
    assert f"auditoria-{TABLERO}-{HOY.year}.csv" in r.headers["content-disposition"]

    assert r.content.startswith(b"\xef\xbb\xbf"), \
        "con BOM: si no, Excel se come los acentos"
    texto = r.content.decode("utf-8-sig")
    lineas = [x for x in texto.splitlines() if x]
    assert lineas[0].startswith("fecha;hora;tablero_id"), "punto y coma para Excel"
    assert len(lineas) >= 4
    assert any("Entrenamiento" in x for x in lineas[1:])


def test_el_csv_no_lleva_formulas(app):
    """
    Lo que alguien escribe como texto no se ejecuta al abrir la hoja.

    Un motivo que empieza por «=» es texto en la aplicación, pero en Excel
    sería una fórmula (inyección de CSV), y esta hoja la abre un auditor. El
    motivo es el campo libre que llega tal cual al principio de su celda.
    """
    c = entrar_gs(app)
    trampa = '=HIPERVINCULO("http://ejemplo.invalid";"clic")'
    r = c.put(f"/api/tableros/{TABLERO}/asistencia/{HOY}/{NC_A}/2", headers=CABECERA,
              json={"codigo": "E9", "todo_el_dia": False, "turno": "1", "motivo": trampa})
    assert r.status_code == 200, r.text

    texto = c.get(f"{BASE}/csv").content.decode("utf-8-sig")
    celdas = [x for fila in csv.reader(io.StringIO(texto), delimiter=";") for x in fila]
    assert "'" + trampa in celdas, "se conserva, con un apóstrofo delante"
    peligrosas = [x for x in celdas if x[:1] in ("=", "+", "-", "@")]
    assert not peligrosas, peligrosas


def test_el_gl_tambien_audita(app):
    gl = TestClient(app)
    assert gl.post("/api/sesion", json={"nc": GL, "pin": "778899"},
                   headers=CABECERA).status_code == 200
    datos = gl.get(BASE).json()
    assert datos["resumen"]["total"] >= 3, "auditar es de lectura: no depende de capturar"

    ajeno = "/api/tableros/9999_XX_1T/auditoria/%d" % HOY.year
    assert gl.get(ajeno).status_code == 404
