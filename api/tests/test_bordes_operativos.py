"""Civil-date boundaries, idempotent capture and concurrent audit preservation."""
import datetime as dt
import threading
import time

import pytest
from soporte import TABLERO, base_temporal

from tableros import bd
from tableros.ajustes import aplicar_zona_horaria
from tableros.core import almacen, auth, candado, catalogo, configuracion
from tableros.core.asistencia import Asistencia
from tableros.core.contramedidas import Lista
from tableros.core.dominio import parse_marca

FECHA = dt.date(2026, 7, 15)
USUARIO = auth.Usuario("403069", "GS BORDE SINTETICO", "GS", [TABLERO])


@pytest.fixture(scope="module", autouse=True)
def base():
    aplicar_zona_horaria()
    with base_temporal():
        yield


def asistencia():
    return Asistencia(TABLERO, 2026, 7, catalogo.cargar(),
                      almacen.Journal(TABLERO, 2026, 7, USUARIO))


def test_medianoche_local_y_turno_tres():
    antes = dt.datetime(2026, 7, 16, 5, 59, 59, tzinfo=dt.UTC).timestamp()
    despues = antes + 1
    assert time.localtime(antes).tm_mday == 15
    assert time.localtime(despues).tm_mday == 16
    turno = configuracion.turnos_por_defecto()[3]
    assert turno.cruza_medianoche and turno.rango_cuadrante(2) == "00:00 a 02:00"
    with bd.unidad_de_trabajo(origen="MEDIANOCHE-SINTETICA"):
        a = asistencia()
        a.preparar_turno("3")
        a.fijar(FECHA, "410000", 2, parse_marca("5"))
    with bd.unidad_de_trabajo():
        a = asistencia()
        assert a.turno_de(FECHA) == "3"
        assert str(a.marca(FECHA, "410000", 2)) == "5"
        assert a.marca(FECHA + dt.timedelta(days=1), "410000", 2).vacia


@pytest.mark.parametrize("dias,ocupada,permitida", [
    (0, True, True), (1, True, False), (7, False, True), (8, False, False),
])
def test_huecos_y_cierre_del_dia(dias, ocupada, permitida):
    hoy = FECHA + dt.timedelta(days=dias)
    assert candado.evaluar(USUARIO, FECHA, ocupada, hoy)[0] is permitida


def test_reintentar_captura_confirmada_no_anexa_duplicados():
    with bd.unidad_de_trabajo(origen="REINTENTO-SINTETICO"):
        asistencia().fijar(FECHA, "410001", 1, parse_marca("CAP"))
    with bd.unidad_de_trabajo():
        antes = almacen.reconstruir(TABLERO, 2026, 7).eventos
    with bd.unidad_de_trabajo(origen="REINTENTO-SINTETICO"):
        a = asistencia()
        a.fijar(FECHA, "410001", 1, parse_marca("CAP"))
        assert a.journal.pendientes == 0
    with bd.unidad_de_trabajo():
        assert almacen.reconstruir(TABLERO, 2026, 7).eventos == antes


def test_dos_escrituras_simultaneas_conservan_ambos_eventos():
    barrera = threading.Barrier(2, timeout=10)
    errores = []

    def escribir(valor):
        try:
            with bd.unidad_de_trabajo(origen=f"CONCURRENTE-{valor}"):
                a = asistencia()
                barrera.wait()
                a.fijar(FECHA, "410002", 1, parse_marca(valor))
        except Exception as exc:  # report thread failures to the main assertion
            errores.append(exc)

    hilos = [threading.Thread(target=escribir, args=(v,)) for v in ("5", "6")]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join(15)
    assert not any(hilo.is_alive() for hilo in hilos)
    assert not errores, errores
    with bd.unidad_de_trabajo():
        flujo = almacen.Journal(TABLERO, 2026, 7, USUARIO).flujo
        eventos = [e for e in almacen.leer_eventos([flujo])
                   if e.entidad == "asistencia" and e.clave == f"{FECHA}|410002|1"]
        assert sorted(e.valor for e in eventos) == ["5", "6"]
        assert {e.pc for e in eventos} == {"CONCURRENTE-5", "CONCURRENTE-6"}
        assert str(asistencia().marca(FECHA, "410002", 1)) == eventos[-1].valor


def test_contramedidas_simultaneas_reciben_numeros_distintos():
    barrera = threading.Barrier(2, timeout=10)
    errores = []
    numeros = []

    def abrir(punto):
        try:
            with bd.unidad_de_trabajo(origen=f"CONTRAMEDIDA-{punto}"):
                lista = Lista(TABLERO, 2026, catalogo.cargar(),
                              almacen.Journal(TABLERO, 2026, 7, USUARIO))
                barrera.wait()
                c = lista.abrir_desde_rutina(FECHA, punto, f"Hallazgo {punto}", "GS")
                numeros.append(c.numero)
        except Exception as exc:
            errores.append(exc)

    hilos = [threading.Thread(target=abrir, args=(n,)) for n in (1, 2)]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join(15)
    assert not any(hilo.is_alive() for hilo in hilos)
    assert not errores, errores
    assert sorted(numeros) == [1, 2]
    with bd.unidad_de_trabajo():
        lista = Lista(TABLERO, 2026, catalogo.cargar(),
                      almacen.Journal(TABLERO, 2026, 7, USUARIO))
        assert [c.numero for c in lista.todas()] == [1, 2]
        assert {c.descripcion for c in lista.todas()} == {"Hallazgo 1", "Hallazgo 2"}
