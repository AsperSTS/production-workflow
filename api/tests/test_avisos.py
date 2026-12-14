"""
Avisos de cambio por la API.

Las dos reglas que no son de formulario: eliminar no borra, y un aviso se
congela a los dos días porque para entonces la gente ya actuó según lo
anunciado.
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
GL = "990015"
HOY = dt.date.today()
BASE = f"/api/tableros/{TABLERO}/avisos/{HOY.year}"

COMPLETO = {
    "fecha": HOY.isoformat(),
    "puesto": "Puesto 3 — atornillado de puerta trasera",
    "descripcion": "Cambia el par de apriete de 22 a 25 Nm por modificación de pieza",
    "informacion": "Instrucción de trabajo IT-4M42-118, rev. 3",
    "contacto": "Ingeniería de proceso, ext. 4412",
}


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
            nc=GL, nombre="LIDER AVISOS PRUEBA", rol="GL", alcance=["2110"]), "445566")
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


def test_lista_vacia(app):
    c = entrar_gs(app)
    lista = c.get(BASE).json()
    assert lista["editable"] and lista["avisos"] == []
    assert lista["vigentes"] == 0 and lista["incompletos"] == 0
    assert lista["dias_abierto"] == 2


def test_anunciar_y_corregir(app):
    c = entrar_gs(app)
    r = c.post(BASE, headers=CABECERA, json=COMPLETO)
    assert r.status_code == 201, r.text
    lista = r.json()
    aviso = lista["avisos"][0]
    assert aviso["numero"] == 1 and aviso["vigente"] and aviso["abierto"]
    assert aviso["estado_texto"] == "Vigente"
    assert aviso["falta"] == [], "con fecha, puesto, descripción y contacto ya sirve"
    assert lista["vigentes"] == 1 and lista["incompletos"] == 0

    r = c.put(f"{BASE}/1", headers=CABECERA, json={
        **COMPLETO, "descripcion": "Cambia el par de apriete de 22 a 28 Nm",
        "motivo": "El área confirmó el valor"})
    assert r.status_code == 200, r.text
    assert "28 Nm" in r.json()["avisos"][0]["descripcion"]

    assert c.put(f"{BASE}/99", headers=CABECERA, json=COMPLETO).status_code == 404


def test_un_aviso_a_medias_queda_señalado(app):
    c = entrar_gs(app)
    r = c.post(BASE, headers=CABECERA, json={
        "fecha": HOY.isoformat(), "puesto": "Puesto 5", "descripcion": "",
        "informacion": "", "contacto": ""})
    assert r.status_code == 201, r.text
    lista = r.json()
    aviso = next(a for a in lista["avisos"] if a["numero"] == 2)
    assert aviso["falta"] == ["la descripción de la modificación",
                              "la persona de contacto"]
    assert lista["incompletos"] == 1, "se ve lo que falta sin tener que abrirlo"

    otro_anio = HOY.replace(year=HOY.year - 1).isoformat()
    assert c.post(BASE, headers=CABECERA,
                  json={**COMPLETO, "fecha": otro_anio}).status_code == 422


def test_eliminar_no_borra(app):
    c = entrar_gs(app)
    r = c.put(f"{BASE}/2/estado", headers=CABECERA,
              json={"estado": "eliminado", "motivo": "El cambio se canceló en planta"})
    assert r.status_code == 200, r.text
    lista = r.json()
    aviso = next(a for a in lista["avisos"] if a["numero"] == 2)
    assert not aviso["vigente"] and aviso["estado_texto"] == "Eliminado"
    assert aviso["motivo_baja"] == "El cambio se canceló en planta"
    assert len(lista["avisos"]) == 2, "sigue en el histórico, solo cambia de estado"
    assert lista["vigentes"] == 1

    # Dos veces no: ya no está en la lista de trabajo.
    assert c.put(f"{BASE}/2/estado", headers=CABECERA,
                 json={"estado": "eliminado", "motivo": "otra vez"}).status_code == 409
    # Y sin motivo tampoco: lo que se retira queda firmado.
    assert c.put(f"{BASE}/1/estado", headers=CABECERA,
                 json={"estado": "eliminado", "motivo": "x"}).status_code == 422

    r = c.put(f"{BASE}/2/estado", headers=CABECERA,
              json={"estado": "activo", "motivo": "Se retoma el cambio"})
    assert r.status_code == 200, r.text
    assert next(a for a in r.json()["avisos"] if a["numero"] == 2)["vigente"]


def test_a_los_dos_dias_el_aviso_se_congela(app):
    c = entrar_gs(app)
    viejo = (HOY - dt.timedelta(days=5)).isoformat()
    if dt.date.fromisoformat(viejo).year != HOY.year:
        pytest.skip("en los primeros días del año el aviso viejo cae en otra lista")

    r = c.post(BASE, headers=CABECERA, json={**COMPLETO, "fecha": viejo})
    assert r.status_code == 201, r.text
    aviso = next(a for a in r.json()["avisos"] if a["numero"] == 3)
    assert not aviso["abierto"], "cinco días después ya no se toca sin administración"

    r = c.put(f"{BASE}/3", headers=CABECERA,
              json={**COMPLETO, "fecha": viejo, "descripcion": "Otra cosa"})
    assert r.status_code == 409
    assert "más de 2 días" in r.json()["detail"]

    # Retirarlo sí se puede: eso no reescribe lo anunciado, lo cancela a la vista.
    assert c.put(f"{BASE}/3/estado", headers=CABECERA, json={
        "estado": "eliminado", "motivo": "Se anunció por error"}).status_code == 200


def test_con_el_gs_dentro_el_gl_solo_consulta(app):
    gs = entrar_gs(app)
    assert gs.post(f"/api/tableros/{TABLERO}/presencia",
                   headers=CABECERA).status_code == 200

    gl = TestClient(app)
    assert gl.post("/api/sesion", json={"nc": GL, "pin": "445566"},
                   headers=CABECERA).status_code == 200
    assert gl.get(BASE).json()["editable"] is False
    assert gl.post(BASE, headers=CABECERA, json=COMPLETO).status_code == 409
