"""
Inicio del tablero por la API: «qué me falta».

Lo que se comprueba es que cada pendiente sea accionable —dice qué falta y
lleva al sitio exacto donde se arregla—, que lo urgente vaya arriba, y que la
pantalla no mienta cuando todavía no hay con qué medir: sin calificaciones la
matriz es «—», no «0 %».
"""
from __future__ import annotations

import datetime as dt

import pytest
from fastapi.testclient import TestClient
from soporte import TABLERO, base_temporal

from tableros.ajustes import aplicar_zona_horaria
from tableros.core import dominio

CABECERA = {"X-Tableros": "1"}
GS = "403069"
HOY = dt.date.today()
MES = f"{HOY:%Y-%m}"
BASE = f"/api/tableros/{TABLERO}/inicio"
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


@pytest.fixture(scope="module")
def gs(app) -> TestClient:
    c = TestClient(app)
    assert c.post("/api/sesion", json={"nc": GS, "pin": "3069"},
                  headers=CABECERA).status_code == 200
    assert c.post("/api/sesion/pin", json={"pin_actual": "3069", "pin_nuevo": "7788"},
                  headers=CABECERA).status_code == 200
    return c


def cifra(datos, clave: str):
    return next(c for c in datos["cifras"] if c["clave"] == clave)


def test_un_tablero_sin_capturar_dice_que_falta(gs):
    datos = gs.get(BASE).json()
    assert datos["mes"] == MES and datos["mes_texto"]
    assert datos["tablero"]["tablero_id"] == TABLERO
    assert [c["clave"] for c in datos["cifras"]] == [
        "asistencia", "contramedidas", "matriz", "metas", "rutina", "cincos"], \
        "la asistencia primero: es lo que se captura a diario y lo que se atrasa"

    hoy = datos["hoy"]
    assert hoy["fecha"] == HOY.isoformat(), "«hoy» sale del servidor"
    if hoy["habil"]:
        assert hoy["estado"] == "sin_capturar"

    asistencia = cifra(datos, "asistencia")
    habiles = sum(1 for d in range(1, HOY.day + 1)
                  if not dominio.es_domingo(HOY.replace(day=d)))
    assert int(asistencia["valor"]) >= habiles, \
        "cuenta los días hábiles ya pasados del mes (y los del anterior si sigue abierto)"
    assert asistencia["tono"] == "urgente"

    # Cada pendiente lleva a su sitio exacto.
    dias = [p for p in datos["pendientes"] if p["destino"] == "asistencia"]
    assert dias and all(p["dia"] == p["periodo"] for p in dias), \
        "la asistencia enlaza al día, no al mes"
    vacios = [p for p in dias if p["tipo"] == "dia_vacio"]
    assert len(vacios) == int(asistencia["valor"]), \
        "los días no llevan tope: se enseñan todos, como fechas juntas"
    assert datos["pendientes_total"] >= len(datos["pendientes"])


def test_sin_calificaciones_no_hay_porcentaje(gs):
    """Un 0 % diría que el grupo no sabe nada; lo cierto es que nadie capturó."""
    m = cifra(gs.get(BASE).json(), "matriz")
    if m["valor"] == "—":
        assert m["tono"] == "neutro"
    else:
        assert m["valor"].endswith("%")


def test_capturar_el_dia_lo_saca_de_la_lista(gs):
    r = gs.put(f"/api/tableros/{TABLERO}/asistencia/{HOY}/{NC_A}/1", headers=CABECERA,
               json={"codigo": "A", "todo_el_dia": True, "turno": "1"})
    assert r.status_code == 200, r.text

    datos = gs.get(BASE).json()
    hoy = datos["hoy"]
    if hoy["habil"]:
        assert hoy["estado"] == "a_medias", \
            "una persona capturada no es el día capturado: faltan los demás"
        assert hoy["cuadrantes_vacios"] > 0
        de_hoy = [p for p in datos["pendientes"] if p["dia"] == HOY.isoformat()]
        assert [p["tipo"] for p in de_hoy] == ["dia_a_medias"], "ya no es un día en blanco"
        assert de_hoy[0]["faltan"] == hoy["cuadrantes_vacios"]


def test_un_hallazgo_sin_medida_va_arriba_y_enlaza_a_su_formato(gs):
    r = gs.put(f"/api/tableros/{TABLERO}/rutina/{MES}/{HOY}/punto/5", headers=CABECERA,
               json={"estado": "no_conforme"})
    assert r.status_code == 200, r.text

    datos = gs.get(BASE).json()
    rutina = [p for p in datos["pendientes"] if p["destino"] == "rutina"]
    assert rutina and rutina[0]["tono"] == "urgente" and rutina[0]["periodo"] == MES
    assert "punto 5" in rutina[0]["texto"]
    assert rutina[0]["dia"] == HOY.isoformat(), "la hoja se abre en el día del hallazgo"

    tonos = [p["tono"] for p in datos["pendientes"]]
    assert tonos == sorted(tonos, key=lambda t: t != "urgente"), \
        "lo urgente arriba"

    # Abrir la contramedida saca el hallazgo. La medida nace con descripción y
    # con quién la halló, así que todavía no le falta nada: cuenta como
    # abierta, no como pendiente. Si le faltara algo, enlazaría a SU lista.
    r = gs.post(f"/api/tableros/{TABLERO}/rutina/{MES}/{HOY}/punto/5/contramedida",
                headers=CABECERA, json={})
    assert r.status_code == 201, r.text
    datos = gs.get(BASE).json()
    assert not [p for p in datos["pendientes"] if p["destino"] == "rutina"]
    assert cifra(datos, "contramedidas")["nota"] == "1 abierta en total"
    for p in datos["pendientes"]:
        if p["destino"] == "contramedidas":
            assert p["formato_cm"] == "rutina" and p["periodo"] == str(HOY.year)


def test_otro_tablero_no_se_ve(gs):
    assert gs.get("/api/tableros/1110_RG1_3T/inicio").status_code in (403, 404)


def test_el_control_y_el_inicio_dicen_lo_mismo(gs):
    """
    «Días sin capturar» es la misma pregunta en las dos pantallas y tiene que
    dar el mismo número. Antes el control contaba domingos y el inicio no.
    """
    inicio = gs.get(BASE).json()
    en_blanco = [p for p in inicio["pendientes"]
                 if p["tipo"] == "dia_vacio" and p["dia"].startswith(MES)]

    control = gs.get(f"/api/control/{MES}").json()
    fila = next(f for f in control["filas"] if f["tablero_id"] == TABLERO)
    senal = next((s for s in fila["senales"] if s["clave"] == "dias"), None)
    assert (senal["valor"] if senal else 0) == len(en_blanco)
    assert fila["dias_del_mes"] - fila["dias_capturados"] == len(en_blanco)
