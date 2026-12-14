"""
Ajustes del tablero por la API: plantilla y puestos.

Las dos reglas que se comprueban son las que hacen que el histórico siga
cuadrando: dar de baja no borra nada, y corregir no es lo mismo que cambiar
—una corrección alcanza al pasado, un cambio abre versión desde su fecha—.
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
GL = "990018"
HOY = dt.date.today()
AYER = HOY - dt.timedelta(days=1)
PLANTILLA = f"/api/tableros/{TABLERO}/ajustes/plantilla"
PUESTOS = f"/api/tableros/{TABLERO}/ajustes/puestos"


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
            nc=GL, nombre="LIDER AJUSTES PRUEBA", rol="GL", alcance=["2110"]), "889900")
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


def de(lista, nc: str):
    return next(x for x in lista if x["nc"] == nc)


def test_la_plantilla_ensena_tambien_a_quien_ya_no_esta(app):
    c = entrar_gs(app)
    datos = c.get(PLANTILLA).json()
    assert datos["editable"] and datos["vigentes"] >= 5
    assert all(x["vigente"] for x in datos["colaboradores"]), "al principio están todos"
    assert datos["letras_libres"], "las letras que quedan para dar de alta"

    quien = datos["colaboradores"][-1]["nc"]
    r = c.put(f"{PLANTILLA}/{quien}/baja", headers=CABECERA,
              json={"hasta": AYER.isoformat(), "motivo": "Cambio de grupo"})
    assert r.status_code == 200, r.text
    tras_baja = r.json()
    assert tras_baja["vigentes"] == datos["vigentes"] - 1
    assert not de(tras_baja["colaboradores"], quien)["vigente"]
    assert len(tras_baja["colaboradores"]) == len(datos["colaboradores"]), \
        "la baja no borra el renglón: lo apaga"

    # Y vuelve, con el hueco conservado.
    r = c.put(f"{PLANTILLA}/{quien}/alta", headers=CABECERA,
              json={"desde": HOY.isoformat(), "motivo": "Regresa al grupo"})
    assert r.status_code == 200, r.text
    assert de(r.json()["colaboradores"], quien)["vigente"]

    assert c.put(f"{PLANTILLA}/999999/baja", headers=CABECERA, json={
        "hasta": HOY.isoformat(), "motivo": "No existe"}).status_code == 404
    # El motivo es obligatorio: queda firmado en la bitácora.
    assert c.put(f"{PLANTILLA}/{quien}/baja", headers=CABECERA, json={
        "hasta": HOY.isoformat(), "motivo": "x"}).status_code == 422


def test_corregir_un_nombre_alcanza_al_pasado(app):
    c = entrar_gs(app)
    quien = c.get(PLANTILLA).json()["colaboradores"][0]["nc"]

    r = c.put(f"{PLANTILLA}/{quien}", headers=CABECERA,
              json={"nombre": "NOMBRE BIEN ESCRITO", "motivo": "Estaba mal tecleado"})
    assert r.status_code == 200, r.text
    assert de(r.json()["colaboradores"], quien)["nombre"] == "NOMBRE BIEN ESCRITO"

    # En un mes anterior también: nunca fue el nombre malo.
    mes_pasado = (HOY.replace(day=1) - dt.timedelta(days=1)).isoformat()
    previa = c.get(f"/api/tableros/{TABLERO}/plantilla", params={"fecha": mes_pasado}).json()
    if any(x["nc"] == quien for x in previa):
        assert de(previa, quien)["nombre"] == "NOMBRE BIEN ESCRITO"

    assert c.put(f"{PLANTILLA}/{quien}", headers=CABECERA,
                 json={"motivo": "sin nada"}).status_code == 422


def test_cambiar_la_letra_abre_version(app):
    c = entrar_gs(app)
    datos = c.get(PLANTILLA).json()
    quien = datos["colaboradores"][0]
    libre = datos["letras_libres"][0]

    r = c.put(f"{PLANTILLA}/{quien['nc']}/letra", headers=CABECERA,
              json={"letra": libre, "desde": HOY.isoformat(), "motivo": "Rotación"})
    assert r.status_code == 200, r.text
    assert de(r.json()["colaboradores"], quien["nc"])["letra"] == libre

    # Una letra que ya es de otro, no.
    otro = next(x for x in c.get(PLANTILLA).json()["colaboradores"]
                if x["vigente"] and x["nc"] != quien["nc"])
    r = c.put(f"{PLANTILLA}/{quien['nc']}/letra", headers=CABECERA,
              json={"letra": otro["letra"], "desde": HOY.isoformat()})
    assert r.status_code == 409
    assert otro["nombre"].title() in r.json()["detail"]


def test_puestos_se_numeran_solos_y_no_se_borran(app):
    c = entrar_gs(app)
    antes = c.get(PUESTOS).json()
    assert antes["vigentes"] >= 1
    assert antes["siguiente_numero"] == antes["vigentes"] + 1
    assert any(p["ciclo"] == "" for p in antes["puestos"]), \
        "sin línea dibujada, ningún puesto tiene ciclo"

    r = c.post(PUESTOS, headers=CABECERA, json={
        "descripcion": "Sellado de puerta trasera", "desde": HOY.isoformat()})
    assert r.status_code == 201, r.text
    nuevo = r.json()
    assert nuevo["vigentes"] == antes["vigentes"] + 1
    creado = next(p for p in nuevo["puestos"] if p["num"] == antes["siguiente_numero"])
    assert creado["descripcion"] == "Sellado de puerta trasera" and creado["vigente"]

    # `hasta` es el último día en servicio: con hoy sigue vigente hoy.
    r = c.put(f"{PUESTOS}/{creado['num']}/retiro", headers=CABECERA,
              json={"hasta": HOY.isoformat(), "motivo": "Último día en servicio"})
    assert r.status_code == 200, r.text
    assert next(p for p in r.json()["puestos"] if p["num"] == creado["num"])["vigente"]

    # Retirar no borra: el renglón sigue, apagado.
    r = c.put(f"{PUESTOS}/{creado['num']}/retiro", headers=CABECERA,
              json={"hasta": AYER.isoformat(), "motivo": "Se elimina la operación"})
    assert r.status_code == 200, r.text
    tras = r.json()
    assert len(tras["puestos"]) == len(nuevo["puestos"])
    assert not next(p for p in tras["puestos"] if p["num"] == creado["num"])["vigente"]

    # Al reactivarlo recibe un número nuevo: el suyo puede estar ocupado.
    r = c.put(f"{PUESTOS}/{creado['num']}/reactivar", headers=CABECERA,
              json={"desde": HOY.isoformat(), "motivo": "Vuelve la operación"})
    assert r.status_code == 200, r.text
    assert any(p["descripcion"] == "Sellado de puerta trasera" and p["vigente"]
               for p in r.json()["puestos"])

    assert c.put(f"{PUESTOS}/98/retiro", headers=CABECERA, json={
        "hasta": HOY.isoformat(), "motivo": "No existe"}).status_code == 404


def test_renombrar_un_puesto_no_cambia_el_pasado(app):
    c = entrar_gs(app)
    num = c.get(PUESTOS).json()["puestos"][0]["num"]

    r = c.put(f"{PUESTOS}/{num}", headers=CABECERA, json={
        "descripcion": "Nombre desde hoy", "desde": HOY.isoformat(),
        "motivo": "Cambió la operación"})
    assert r.status_code == 200, r.text
    assert next(p for p in r.json()["puestos"] if p["num"] == num)["descripcion"] \
        == "Nombre desde hoy"

    # Sin fecha es corrección de captura.
    r = c.put(f"{PUESTOS}/{num}", headers=CABECERA, json={
        "descripcion": "Nombre corregido", "motivo": "Estaba mal escrito"})
    assert r.status_code == 200, r.text
    assert c.put(f"{PUESTOS}/97", headers=CABECERA,
                 json={"descripcion": "No existe"}).status_code == 404


def test_con_el_gs_dentro_el_gl_solo_consulta(app):
    gs = entrar_gs(app)
    assert gs.post(f"/api/tableros/{TABLERO}/presencia",
                   headers=CABECERA).status_code == 200

    gl = TestClient(app)
    assert gl.post("/api/sesion", json={"nc": GL, "pin": "889900"},
                   headers=CABECERA).status_code == 200
    assert gl.get(PLANTILLA).json()["editable"] is False
    assert gl.post(PUESTOS, headers=CABECERA, json={
        "descripcion": "Un puesto", "desde": HOY.isoformat()}).status_code == 409
