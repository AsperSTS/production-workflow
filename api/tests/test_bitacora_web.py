"""
Lo que la versión web garantiza además del MVP.

  · La base impide reescribir la bitácora, se lo pida quien se lo pida.
  · La aplicación corre con un rol que ni siquiera tiene permiso de intentarlo.
  · Los PIN nuevos van con Argon2id y los del MVP se siguen aceptando.
  · El candado de sesión es atómico: dos portavoces a la vez, entra uno.
  · Importar los datos del MVP es repetible y no duplica nada.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import threading
import time

import pytest
import sqlalchemy as sa
from pydantic import ValidationError
from soporte import PINES_ADMIN, TABLERO, base_temporal

from tableros import bd, esquema
from tableros.ajustes import CuentaAdmin, aplicar_zona_horaria
from tableros.core import administrador, almacen, auth, catalogo, sesiones
from tableros.core.asistencia import Asistencia
from tableros.core.contramedidas import Lista
from tableros.core.dominio import Marca, Tipo
from tableros.herramientas import importar_mvp

GS1 = auth.Usuario("403069", "COLABORADOR DEMO 01", "GS", [TABLERO])
GS2 = auth.Usuario("400001", "PORTAVOZ UNO PRUEBA", "GS", [TABLERO])


@pytest.fixture(scope="module", autouse=True)
def base():
    aplicar_zona_horaria()
    with base_temporal() as nombre:
        yield nombre


def _sqlstate(error: Exception) -> str | None:
    return getattr(getattr(error, "orig", None), "sqlstate", None)


def _capturar_algo(dia: int = 1) -> None:
    with bd.unidad_de_trabajo(origen="PRUEBAS"):
        a = Asistencia(TABLERO, 2026, 7, catalogo.cargar(),
                       almacen.Journal(TABLERO, 2026, 7, GS1))
        nc = [c for c in a.plantilla() if not c.es_gs][0].nc
        a.fijar(dt.date(2026, 7, dia), nc, 1, Marca(Tipo.CAP))


# ------------------------------------------------------------- permisos

def test_la_aplicacion_corre_con_el_rol_restringido():
    with bd.unidad_de_trabajo():
        assert bd.conexion().execute(sa.text("select current_user")).scalar_one() \
            == "tableros_app"
    with bd.unidad_de_trabajo(admin=True):
        assert bd.conexion().execute(sa.text("select current_user")).scalar_one() \
            == "tableros_owner"


@pytest.mark.parametrize("sql", [
    "UPDATE eventos SET valor = 'x'",
    "DELETE FROM eventos",
    "TRUNCATE eventos",
    "UPDATE registros SET ts = 'x'",
    "DELETE FROM registros",
    "DELETE FROM semilla",
    "INSERT INTO semilla (hoja, fila, datos, lote) VALUES ('X', 99, '{}', repeat('0', 64))",
])
def test_la_aplicacion_no_tiene_permiso_de_reescribir(sql):
    _capturar_algo()
    with bd.unidad_de_trabajo():
        con = bd.conexion()
        with pytest.raises(sa.exc.DBAPIError) as error, con.begin_nested():
            con.execute(sa.text(sql))
        assert _sqlstate(error.value) == "42501", "permiso denegado"


@pytest.mark.parametrize("sql", [
    "UPDATE eventos SET valor = 'x'",
    "DELETE FROM eventos",
    "TRUNCATE eventos",
    "UPDATE registros SET ts = 'x'",
    "DELETE FROM registros",
    "TRUNCATE registros",
])
def test_ni_el_dueno_de_las_tablas_reescribe_la_bitacora(sql):
    _capturar_algo()
    with bd.unidad_de_trabajo(admin=True):
        con = bd.conexion()
        with pytest.raises(sa.exc.DBAPIError) as error, con.begin_nested():
            con.execute(sa.text(sql))
        assert _sqlstate(error.value) == "42501"
        assert "solo anexar" in str(error.value)


def test_purgar_desde_la_web_lo_rechaza_la_base():
    _capturar_algo()
    with bd.unidad_de_trabajo():
        admin = auth.autenticar("000001", PINES_ADMIN["000001"])
        antes = administrador.inventario().archivos
        ok, msg = administrador.purgar_historico(admin, "limpieza de la fase de pruebas")
        assert not ok and "rechazó" in msg
        assert administrador.inventario().archivos == antes, "no se borró nada"
    with bd.unidad_de_trabajo():
        estados = {p["estado"] for p in administrador.historial_purgas()}
        assert {"iniciada", "rechazada"} <= estados, "el intento queda registrado"


def test_purgar_con_el_rol_dueno_borra_solo_el_historial():
    with base_temporal():
        _capturar_algo()
        with bd.unidad_de_trabajo(origen="ADMIN", admin=True):
            admin = auth.autenticar("000001", PINES_ADMIN["000001"])
            ok, msg = administrador.purgar_historico(admin, "limpieza de la fase de pruebas")
            assert ok, msg
        with bd.unidad_de_trabajo():
            assert administrador.inventario().archivos == 0
            assert catalogo.cargar().tableros, "la semilla se conserva"
            assert "completada" in {p["estado"] for p in administrador.historial_purgas()}
        with bd.unidad_de_trabajo(admin=True):
            permiso = bd.conexion().execute(sa.text(
                "select coalesce(current_setting('tableros.purga', true), '')")).scalar_one()
            assert permiso == "", "la autorización no sobrevive a su transacción"


# ------------------------------------------------------------------- PIN

def test_pin_argon2_y_hashes_del_mvp():
    legado = hashlib.sha256(b"403069:3069").hexdigest()
    assert auth.verificar_pin("3069", "403069", legado)
    assert not auth.verificar_pin("3070", "403069", legado)

    nuevo = auth.hash_pin("4455", "1")
    assert nuevo.startswith("$argon2id$")
    assert auth.verificar_pin("4455", "1", nuevo)
    assert not auth.verificar_pin("4456", "1", nuevo)
    assert nuevo != auth.hash_pin("4455", "1"), "cada hash lleva su propia sal"

    assert not auth.verificar_pin("4455", "1", "")
    assert not auth.verificar_pin("", "1", nuevo)
    assert not auth.verificar_pin("4455", "1", "ñ-no-es-un-hash"), "texto raro no revienta"


def test_la_configuracion_rechaza_admins_sin_argon2():
    with pytest.raises(ValidationError):
        CuentaAdmin(nc="000001", nombre="ADMIN", pin_hash="199502")
    with pytest.raises(ValidationError):
        CuentaAdmin(nc="000001", nombre="ADMIN",
                    pin_hash=hashlib.sha256(b"000001:199502").hexdigest())


# ------------------------------------------------------------- sesiones

def test_el_candado_de_sesion_caduca_y_se_hereda():
    with bd.unidad_de_trabajo():
        for u in (GS1, GS2):
            sesiones.cerrar(TABLERO, u)
        assert sesiones.abrir(TABLERO, GS1)[0]
        ok, aviso, _ = sesiones.abrir(TABLERO, GS2)
        assert not ok and "ya tiene abierto" in aviso
        assert not sesiones.latir(TABLERO, GS2), "el latido de otro no roba el candado"

        # Se va la luz: el portavoz no cierra y su latido envejece.
        t = esquema.sesiones_tablero
        bd.conexion().execute(
            sa.update(t).where(t.c.tablero_id == TABLERO, t.c.rol == "GS")
            .values(latido=sa.func.now() - sa.text("interval '10 minutes'")))
        assert sesiones.abrir(TABLERO, GS2)[0], "caducado, el candado se hereda"
        assert [s.nc for s in sesiones.activas(TABLERO) if s.rol == "GS"] == [GS2.nc]
        sesiones.cerrar(TABLERO, GS2)


def test_dos_portavoces_al_mismo_tiempo_solo_entra_uno():
    """
    En el MVP, con archivos, dos portavoces que abrían en el mismo instante
    podían quedarse los dos. Aquí el segundo espera a la transacción del
    primero y pierde.
    """
    with bd.unidad_de_trabajo():
        for u in (GS1, GS2):
            sesiones.cerrar(TABLERO, u)

    tomado = threading.Event()
    soltar = threading.Event()
    resultado: dict[str, bool] = {}

    def portavoz_a():
        with bd.unidad_de_trabajo(origen="PC-A"):
            resultado["a"] = sesiones.abrir(TABLERO, GS1)[0]
            tomado.set()
            soltar.wait(10)

    def portavoz_b():
        tomado.wait(10)
        with bd.unidad_de_trabajo(origen="PC-B"):
            resultado["b"] = sesiones.abrir(TABLERO, GS2)[0]

    hilos = [threading.Thread(target=portavoz_a), threading.Thread(target=portavoz_b)]
    for h in hilos:
        h.start()
    tomado.wait(10)
    time.sleep(0.5)  # B queda esperando la transacción de A
    soltar.set()
    for h in hilos:
        h.join(15)
    assert resultado == {"a": True, "b": False}

    with bd.unidad_de_trabajo():
        sesiones.cerrar(TABLERO, GS1)


# ------------------------------------------------------------ importación

def _ndjson(ruta, filas: list[dict], extra: str = "") -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text("".join(json.dumps(f, ensure_ascii=False) + "\n" for f in filas) + extra,
                    encoding="utf-8")


def _evento(ts: str, entidad: str, tablero: str, clave: str, valor: str, seq: int) -> dict:
    return {"ts": ts, "usuario_nc": "412732", "usuario_nombre": "PORTAVOZ IMPORTADO",
            "rol": "GS", "pc": "PC-DEMO-01", "seq": seq, "entidad": entidad,
            "tablero": tablero, "clave": clave, "valor": valor, "anterior": "",
            "motivo": "", "autorizado_por": ""}


def test_importar_datos_del_mvp(tmp_path):
    from openpyxl import Workbook

    t = "0000_RG1_3T"
    raiz = tmp_path / "data"
    app = raiz / "app"
    _ndjson(app / "config/usuarios/412732.ndjson", [{
        "ts": "2026-08-04T08:00:00.000001", "nc": "412732", "nombre": "PORTAVOZ IMPORTADO",
        "rol": "GS", "alcance": t, "uo": "M/G-MA5", "cc": "6332500",
        "pin_hash": hashlib.sha256(b"412732:2732").hexdigest(), "activo": "1",
        "creada_por": "", "pc": "PC-DEMO-01"}])
    _ndjson(app / f"config/tableros/{t}.ndjson", [{
        "ts": "2026-08-04T08:00:01.000001", "tablero_id": t, "grupo": "0000",
        "regla": "RG1_3T", "cc": "6332500", "uo": "M/G-MA5", "banda": "", "gl": "",
        "gs": "PORTAVOZ IMPORTADO", "gs_nc": "412732", "activo": "1"}])
    _ndjson(app / f"plantilla/{t}.ndjson", [_evento(
        "2026-08-04T08:00:02.000001", "plantilla", t, "colaborador|412732",
        json.dumps({"nc": "412732", "nombre": "PORTAVOZ IMPORTADO", "letra": "PV",
                    "vigente_desde": "2026-08-01"}), 1)])
    mes = [_evento("2026-08-04T08:39:26.573852", "asistencia", t, "meta|turno", "1", 1),
           _evento("2026-08-04T08:39:26.573876", "asistencia", t, "2026-08-01|412732|1", "PV", 2)]
    _ndjson(app / f"bitacora/2026/{t}__2026-08.ndjson", mes, extra='{"ts": "2026-08-0')
    # La copia que OneDrive deja cuando no puede fusionar: mismas líneas.
    _ndjson(app / f"bitacora/2026/{t}__2026-08-LAPTOP-AJENA (2).ndjson", mes)
    _ndjson(app / f"bitacora/2026/contramedidas/{t}.ndjson", [_evento(
        "2026-08-05T09:00:00.000001", "contramedidas", t, "1",
        json.dumps({"fecha": "2026-08-05", "descripcion": "Hallazgo importado del MVP",
                    "hallado_por": "GS", "estatus": 1}), 0)])
    (raiz / "powerbi/asistencia").mkdir(parents=True)
    (raiz / "catalogos.json").write_text(json.dumps({"grupos": ["9999"]}), encoding="utf-8")

    libro = Workbook()
    hoja = libro.active
    hoja.title = "Usuarios"
    hoja.append(["nc", "nombre", "rol", "alcance", "uo", "pin_hash", "pin_temporal", "activo"])
    hoja.append([400123, "USUARIO DE SEMILLA", "GS", t, "M/G-MA5",
                 hashlib.sha256(b"400123:0123").hexdigest(), 1, 1.0])
    semilla = tmp_path / "catalogos.xlsx"
    libro.save(semilla)

    with base_temporal(con_semilla=False):
        with bd.unidad_de_trabajo(origen="IMPORTACION-MVP", admin=True):
            informe = importar_mvp.importar(raiz, semilla)
        assert informe.eventos_nuevos == 4, informe.texto()
        assert informe.eventos_leidos == 6, "la copia en conflicto se lee, pero no suma"
        assert informe.lineas_invalidas == 1, "la línea truncada por un corte se cuenta"
        assert informe.registros_nuevos == 2 and informe.semilla_filas["Usuarios"] == 1
        assert any("catalogos.json" in a for a in informe.avisos)

        with bd.unidad_de_trabajo(origen="IMPORTACION-MVP", admin=True):
            otra_vez = importar_mvp.importar(raiz, semilla)
        assert otra_vez.eventos_nuevos == 0 and otra_vez.registros_nuevos == 0, \
            "importar dos veces no duplica"

        with bd.unidad_de_trabajo():
            u = auth.autenticar("412732", "2732")
            assert u is not None and u.alcance == [t], "la cuenta del MVP entra con su PIN"
            assert auth.autenticar("400123", "0123") is not None, "y la de la semilla también"
            cat = catalogo.cargar()
            a = Asistencia(t, 2026, 8, cat, almacen.Journal(t, 2026, 8, u))
            assert a.turno == "1" and str(a.marca(dt.date(2026, 8, 1), "412732", 1)) == "PV"
            assert [c.letra for c in a.plantilla(dt.date(2026, 8, 1))] == ["PV"]
            lista = Lista(t, 2026, cat, almacen.Journal(t, 2026, 8, u))
            assert lista.get(1).descripcion == "Hallazgo importado del MVP"
            ev = a.autor(dt.date(2026, 8, 1), "412732", 1)
            assert ev.ts == "2026-08-04T08:39:26.573876", "la hora original se conserva exacta"
            assert ev.pc == "PC-DEMO-01"
