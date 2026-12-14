"""
Asistencia actual (la línea por ciclos) por la API.

Lo que se comprueba es la decisión de fondo del formato: aquí NO se captura
gente. La letra de cada casilla se jala de la asistencia del día y del
cuadrante que se estén viendo, así que cambiar la marca allá cambia lo que se
ve aquí, y no hay ninguna ruta para tocarla desde este lado.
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
GL = "990017"
HOY = dt.date.today()
BASE = f"/api/tableros/{TABLERO}/linea/{HOY}"
NC_A = "410000"
NC_B = "410001"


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
            nc=GL, nombre="LIDER LINEA PRUEBA", rol="GL", alcance=["2110"]), "667788")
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


def casillas(linea) -> list:
    return [c for col in linea["columnas"] for c in col["casillas"]]


def test_la_linea_empieza_vacia_y_se_siembra(app):
    c = entrar_gs(app)
    linea = c.get(BASE).json()
    assert linea["columnas"] == []
    assert linea["resumen"]["posiciones"] == 0
    assert linea["sin_ubicar"], "los puestos del tablero esperan sitio en la línea"
    assert linea["columnas_por_bloque"] == 8
    assert len(linea["cuadrantes"]) == 4

    pendientes = list(linea["sin_ubicar"])
    r = c.post(f"{BASE}/sembrar", headers=CABECERA, json={"base": 201})
    assert r.status_code == 201, r.text
    linea = r.json()
    assert linea["sin_ubicar"] == [], "sembrar coloca todos los puestos"
    assert len(linea["columnas"]) == (len(pendientes) + 1) // 2, "una columna por cada dos"
    assert len(casillas(linea)) == len(pendientes)
    # Los dos carriles de la columna, como se nombran en la línea.
    assert linea["columnas"][0]["ciclo_arriba"] == "201-1"
    assert linea["columnas"][0]["ciclo_abajo"] == "201-2"
    lados = sorted(x["lado"] for x in linea["columnas"][0]["casillas"])
    assert lados == [1, 2], "los dos puestos de una columna van a lados distintos"

    # Dos veces no: ya no queda nada sin ubicar.
    assert c.post(f"{BASE}/sembrar", headers=CABECERA, json={}).status_code == 409


def test_la_letra_se_jala_de_la_asistencia(app):
    c = entrar_gs(app)
    linea = c.get(BASE).json()
    puesto = casillas(linea)[0]["puesto"]
    assert all(not x["cubierto"] for x in casillas(linea)), "sin marcas, nadie cubre"
    assert linea["resumen"]["descubiertas"] == linea["resumen"]["posiciones"]

    # Para ser titular hace falta nivel 2 en la matriz: es la misma regla de
    # siempre, y la línea no la esquiva.
    mes = f"{HOY:%Y-%m}"
    r = c.put(f"/api/tableros/{TABLERO}/matriz/{mes}/{NC_A}/{puesto}", headers=CABECERA,
              json={"nivel": 2})
    assert r.status_code == 200, r.text

    # Se captura en la asistencia del día, que es donde vive el dato.
    r = c.put(f"/api/tableros/{TABLERO}/asistencia/{HOY}/{NC_A}/1", headers=CABECERA,
              json={"codigo": str(puesto), "todo_el_dia": False, "turno": "1"})
    assert r.status_code == 200, r.text

    linea = c.get(BASE).json()
    cubierta = next(x for x in casillas(linea) if x["puesto"] == puesto)
    assert cubierta["cubierto"] and cubierta["nc"] == NC_A
    assert cubierta["letra"] and cubierta["nombre"]
    assert cubierta["codigo"] == str(puesto) and cubierta["tipo"] == "puesto"
    assert linea["resumen"]["cubiertas"] == 1
    assert linea["resumen"]["aprendices"] == 0

    # El cuadrante 2 es otra foto: ahí todavía no hay nadie.
    otra = c.get(BASE, params={"cuadrante": 2}).json()
    assert all(not x["cubierto"] for x in casillas(otra))
    assert otra["cuadrante"] == 2


def test_un_aprendiz_se_cuenta_aparte(app):
    c = entrar_gs(app)
    puesto = casillas(c.get(BASE).json())[1]["puesto"]
    r = c.put(f"/api/tableros/{TABLERO}/asistencia/{HOY}/{NC_B}/1", headers=CABECERA,
              json={"codigo": f"E{puesto}", "todo_el_dia": False})
    assert r.status_code == 200, r.text

    linea = c.get(BASE).json()
    casilla = next(x for x in casillas(linea) if x["puesto"] == puesto)
    assert casilla["cubierto"] and casilla["es_entrenamiento"]
    assert casilla["tipo"] == "entrenamiento"
    assert linea["resumen"]["aprendices"] == 1, \
        "un puesto cubierto por un aprendiz se ve, pero no cuenta igual"


def test_desde_aqui_no_se_captura(app):
    c = entrar_gs(app)
    # No hay ninguna ruta para tocar a una persona desde la línea: el formato
    # solo guarda el mapa ciclo → puesto.
    for metodo in ("put", "post"):
        r = getattr(c, metodo)(f"{BASE}/{NC_A}/1", headers=CABECERA, json={})
        assert r.status_code in (404, 405), f"{metodo} no debería existir"
    assert c.delete(f"{BASE}/{NC_A}/1", headers=CABECERA).status_code in (404, 405)


def test_fuera_del_calendario(app):
    c = entrar_gs(app)
    futuro = (HOY.replace(day=1) + dt.timedelta(days=400)).isoformat()
    assert c.get(f"/api/tableros/{TABLERO}/linea/{futuro}").status_code == 422
    assert c.get(BASE, params={"cuadrante": 9}).status_code == 422


def test_con_el_gs_dentro_el_gl_solo_consulta(app):
    gs = entrar_gs(app)
    assert gs.post(f"/api/tableros/{TABLERO}/presencia",
                   headers=CABECERA).status_code == 200

    gl = TestClient(app)
    assert gl.post("/api/sesion", json={"nc": GL, "pin": "667788"},
                   headers=CABECERA).status_code == 200
    linea = gl.get(BASE).json()
    assert linea["columnas"], "consultar la línea siempre se puede"
    assert not linea["editable"]
    assert gl.post(f"{BASE}/sembrar", headers=CABECERA, json={}).status_code == 409


def test_dibujar_la_linea_a_mano(app):
    c = entrar_gs(app)
    antes = c.get(BASE).json()
    columna = antes["columnas"][0]
    assert columna["ciclo_arriba_id"], "el identificador hace falta para renombrar"
    assert len(columna["libres"]) == 4, "seis huecos por columna, dos ya ocupados"

    # Renombrar sin fecha es corregir lo mal escrito.
    r = c.put(f"{BASE}/ciclos/{columna['ciclo_arriba_id']}", headers=CABECERA,
              json={"nombre": "301-1", "motivo": "Estaba mal el número"})
    assert r.status_code == 200, r.text
    assert r.json()["columnas"][0]["ciclo_arriba"] == "301-1"

    # Una columna más al final, con sus dos ciclos.
    r = c.post(f"{BASE}/columnas", headers=CABECERA, json={"motivo": "Entra un coche"})
    assert r.status_code == 201, r.text
    con_mas = r.json()
    assert len(con_mas["columnas"]) == len(antes["columnas"]) + 1
    nueva = con_mas["columnas"][-1]
    assert nueva["ciclo_arriba_id"] and nueva["casillas"] == []
    assert len(nueva["libres"]) == 6, "una columna vacía tiene los seis huecos"


def test_mover_un_puesto_de_casilla(app):
    c = entrar_gs(app)
    linea = c.get(BASE).json()
    origen = linea["columnas"][0]
    puesto = origen["casillas"][0]["puesto"]
    destino = linea["columnas"][-1]
    hueco = destino["libres"][0]

    r = c.put(f"{BASE}/puestos/{puesto}", headers=CABECERA, json={
        "ciclo_id": destino["ciclo_arriba_id"], "fila": hueco["fila"],
        "lado": hueco["lado"], "motivo": "Se movió la operación"})
    assert r.status_code == 200, r.text
    movida = r.json()
    assert puesto not in [x["puesto"] for x in movida["columnas"][0]["casillas"]]
    assert puesto in [x["puesto"] for x in movida["columnas"][-1]["casillas"]]

    # La casilla ocupada no admite otro puesto encima.
    otro = movida["columnas"][1]["casillas"][0]["puesto"]
    r = c.put(f"{BASE}/puestos/{otro}", headers=CABECERA, json={
        "ciclo_id": destino["ciclo_arriba_id"], "fila": hueco["fila"],
        "lado": hueco["lado"]})
    assert r.status_code == 409
    assert f"ocupa el puesto {puesto}" in r.json()["detail"]

    # Sale del mapa, pero sigue siendo un puesto del tablero.
    r = c.put(f"{BASE}/puestos/{puesto}/quitar", headers=CABECERA,
              json={"motivo": "Se queda sin sitio por ahora"})
    assert r.status_code == 200, r.text
    assert puesto in r.json()["sin_ubicar"]

    assert c.put(f"{BASE}/puestos/97", headers=CABECERA, json={
        "ciclo_id": destino["ciclo_arriba_id"], "fila": 1, "lado": 1}).status_code == 404
    assert c.put(f"{BASE}/ciclos/inventado", headers=CABECERA,
                 json={"nombre": "X"}).status_code == 404


def test_retirar_una_columna_deja_sus_puestos_sin_sitio(app):
    c = entrar_gs(app)
    linea = c.get(BASE).json()
    columna = next(x for x in linea["columnas"] if x["casillas"])
    puestos = [x["puesto"] for x in columna["casillas"]]

    r = c.put(f"{BASE}/columnas/{columna['orden']}/retiro", headers=CABECERA,
              json={"motivo": "Sale ese coche de la línea"})
    assert r.status_code == 200, r.text
    tras = r.json()
    assert columna["orden"] not in [x["orden"] for x in tras["columnas"]]
    assert set(puestos) <= set(tras["sin_ubicar"]), \
        "los puestos que estaban ahí quedan listos para recolocarse"

    # El motivo es obligatorio: lo que sale de la línea queda firmado.
    otra = tras["columnas"][0]["orden"]
    assert c.put(f"{BASE}/columnas/{otra}/retiro", headers=CABECERA,
                 json={"motivo": "x"}).status_code == 422
