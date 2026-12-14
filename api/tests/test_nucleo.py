"""
Pruebas del núcleo, portadas de `app/tests/test_nucleo.py` del MVP.

Mismos escenarios y en el MISMO ORDEN que el `main()` original: varias pruebas
dependen de lo que dejaron las anteriores (el PIN que cambió `test_cambio_pin`,
el gerente que dio de alta `test_gerente_en_la_isla`...), y pytest ejecuta las
funciones en el orden en que están escritas.

Diferencias con el MVP:
  · Corren contra una base PostgreSQL desechable, no contra una carpeta.
  · Cada prueba es una unidad de trabajo y se confirma al terminar, igual que
    una petición web.
  · Se quitaron las comprobaciones de Power BI (CSV, dimensiones, Excel) y las
    que solo tenían sentido con archivos (ruta del ejecutable, restos de
    OneDrive). Donde la idea seguía valiendo, se reescribió sobre la base:
    «ningún archivo lleva el nombre del equipo» es ahora «ningún flujo lleva
    el origen de la captura», y «una copia en conflicto no duplica» es
    «importar dos veces no duplica».
"""
from __future__ import annotations

import datetime as dt
import json

import pytest
import sqlalchemy as sa
from soporte import PINES_ADMIN, TABLERO, base_temporal

from tableros import bd, esquema
from tableros.ajustes import aplicar_zona_horaria
from tableros.core import (
    administracion,
    almacen,
    auth,
    catalogo,
    configuracion,
    dominio,
    rutas,
)
from tableros.core.asistencia import Asistencia, Nivel
from tableros.core.dominio import Marca, Tipo, parse_marca

FECHA = dt.date(2026, 7, 15)


@pytest.fixture(scope="module", autouse=True)
def base():
    aplicar_zona_horaria()
    with base_temporal() as nombre:
        yield nombre


@pytest.fixture(autouse=True)
def unidad(request):
    """Cada prueba es una transacción, como una petición web."""
    if request.node.get_closest_marker("sin_unidad"):
        yield None
        return
    with bd.unidad_de_trabajo(origen="PRUEBAS") as ctx:
        yield ctx


def gs_prueba() -> auth.Usuario:
    return auth.Usuario("403069", "COLABORADOR DEMO 01", "GS", [TABLERO])


def nueva_asistencia(usuario) -> Asistencia:
    j = almacen.Journal(TABLERO, 2026, 7, usuario)
    return Asistencia(TABLERO, 2026, 7, catalogo.cargar(), j)


def nueva_asistencia_mes(usuario, journal, mes: int) -> Asistencia:
    return Asistencia(TABLERO, 2026, mes, catalogo.cargar(), journal)


# ------------------------------------------------------------------ pruebas

def test_calendario():
    assert dominio.kw(dt.date(2026, 7, 27)) == 31, "27-jul-2026 es KW31"
    assert dominio.kw(dt.date(2026, 6, 29)) == 27, "KW27 arranca el 29-jun-2026"
    assert [k for k, _ in dominio.semanas_del_mes(2026, 7)] == [27, 28, 29, 30, 31]
    assert dominio.anio_kw(dt.date(2026, 1, 1)) == 2026


def test_nomenclatura():
    for t in ["5", "E9", "AJ", "/", "CAP", "P", "TL", "PV", ""]:
        assert str(parse_marca(t)) == t, f"'{t}' ida y vuelta"
    assert parse_marca("E9").ocupa_puesto, "E9 ocupa puesto en la rotacion"
    assert not parse_marca("CAP").ocupa_puesto, "CAP no ocupa puesto"
    assert parse_marca("9C").vacia, "'9C' ya no es notacion valida"


def test_roles():
    cat = catalogo.cargar()
    t = cat.tablero(TABLERO)
    gs = gs_prueba()
    gl = auth.Usuario("1", "COLABORADOR DEMO 02", "GL", ["2110"])
    fal = auth.Usuario("2", "GERENTE", "FAL", ["M/G-MA1.2"])
    otro = auth.Usuario("3", "OTRO GS", "GS", ["1110_RG1_3T"])

    assert gs.puede_ver(t), "el GS ve su tablero"
    assert not otro.puede_ver(t), "un GS ajeno NO ve este tablero"
    assert gl.puede_ver(t) and fal.puede_ver(t), "GL y FAL ven el tablero"
    assert not gs.es_supervisor and gl.es_supervisor

    for u in (gs, gl, fal):
        ok, nota = u.puede_editar(2020, 1)
        assert not ok and nota, f"{u.rol} no puede modificar un mes cerrado hace años"
    assert auth.DIAS_CIERRE == 15
    assert not auth.mes_cerrado(2026, 7, dt.date(2026, 8, 10)), "el 10-ago julio sigue abierto"
    assert auth.mes_cerrado(2026, 7, dt.date(2026, 8, 16)), "el 16-ago julio ya cerró"
    assert all(u.puede_ver(t) for u in (gs, gl, fal))


def test_cambio_pin():
    nc = "403069"
    assert auth.autenticar(nc, "3069") is not None, \
        "el PIN inicial de la semilla (SHA-256 del MVP) sigue funcionando"

    ok, msg = auth.cambiar_pin(nc, "0000", "9999")
    assert not ok, "rechaza el cambio si el PIN actual está mal"
    ok, msg = auth.cambiar_pin(nc, "3069", "12")
    assert not ok, "rechaza un PIN nuevo demasiado corto"
    ok, msg = auth.cambiar_pin(nc, "3069", "7412")
    assert ok, msg
    assert auth.autenticar(nc, "7412") is not None, "el PIN nuevo ya autentica"
    assert auth.autenticar(nc, "3069") is None, "el PIN viejo deja de servir"
    assert not auth.autenticar(nc, "7412").pin_temporal, "ya no es PIN temporal"

    auth.cambiar_pin(nc, "7412", "5150")
    assert auth.autenticar(nc, "5150") is not None and auth.autenticar(nc, "7412") is None, \
        "un segundo cambio reemplaza al anterior (último gana)"

    ultimo = [r for r in almacen.leer_registro("pines") if r["nc"] == nc][-1]
    assert ultimo["pin_hash"].startswith("$argon2id$"), "el PIN nuevo se guarda con Argon2id"


def test_journal_y_replay():
    gs = gs_prueba()
    a = nueva_asistencia(gs)
    a.fijar_turno("1")
    gente = a.plantilla()
    a.fijar(FECHA, gente[1].nc, 1, Marca(Tipo.PUESTO, 4))
    a.journal.flush()

    b = nueva_asistencia(gs)
    assert b.turno == "1", "el turno sobrevive al reinicio"
    assert str(b.marca(FECHA, gente[1].nc, 1)) == "4", "la marca se reconstruye"

    b.fijar(FECHA, gente[1].nc, 1, Marca(Tipo.PUESTO, 7))
    b.journal.flush()
    ev = almacen.reconstruir(TABLERO, 2026, 7).autor(
        "asistencia", f"{FECHA.isoformat()}|{gente[1].nc}|1")
    assert ev is not None and ev.anterior == "4" and ev.valor == "7", \
        "la bitácora guarda valor anterior y nuevo"
    assert ev.usuario_nc == "403069" and ev.pc, "el evento queda firmado por usuario y origen"


def test_dos_instancias():
    u1 = auth.Usuario("403069", "GS UNO", "GS", [TABLERO])
    u2 = auth.Usuario("999999", "GS DOS", "GS", [TABLERO])
    a1, a2 = nueva_asistencia(u1), nueva_asistencia(u2)
    gente = a1.plantilla()

    a1.fijar(FECHA, gente[2].nc, 2, Marca(Tipo.PUESTO, 5))
    a2.fijar(FECHA, gente[3].nc, 3, Marca(Tipo.PUESTO, 6))
    a1.journal.flush()
    a2.journal.flush()

    est = almacen.reconstruir(TABLERO, 2026, 7)
    assert est.get("asistencia", f"{FECHA.isoformat()}|{gente[2].nc}|2") == "5"
    assert est.get("asistencia", f"{FECHA.isoformat()}|{gente[3].nc}|3") == "6"
    assert est.corruptas == 0
    assert est.journals == [rutas.bitacora(TABLERO, 2026, 7)], \
        "las dos instancias escriben en el mismo flujo del mes"


def test_turnos():
    t = configuracion.turnos_por_defecto()[1]
    assert t.horario == "06:00 a 14:00"
    assert t.horario_comida == "10:00 a 11:00"
    assert t.trabajo_minutos == 420
    assert t.rango_cuadrante(1) == "06:00 a 08:00"
    assert t.rango_cuadrante(3) == "11:00 a 13:00"
    assert not t.incoherencias()

    t3 = configuracion.turnos_por_defecto()[3]
    assert t3.cruza_medianoche
    assert t3.duracion_minutos == 480
    assert t3.rango_cuadrante(2) == "00:00 a 02:00"

    t.comida_inicio = dt.time(9, 0)
    t.comida_fin = dt.time(10, 0)
    configuracion.guardar_turno(t, gs_prueba(), "prueba")
    assert configuracion.cargar_turnos()[1].horario_comida == "09:00 a 10:00", \
        "el cambio de horario persiste"
    assert configuracion.cargar_turnos()[1].incoherencias(), \
        "y avisa que los cuadrantes ya no cuadran con la comida"


def test_validaciones():
    a = nueva_asistencia(gs_prueba())
    gente = [c for c in a.plantilla() if not c.es_gs]
    f = dt.date(2026, 7, 20)

    def titulos(nivel=None) -> list[str]:
        return [x.titulo for x in a.validar_dia(f) if nivel is None or x.nivel is nivel]

    assert "Falta la matriz de habilidades" in titulos()

    a.fijar_flex(gente[0].nc, 3, 3)
    a.fijar_flex(gente[1].nc, 3, 2)
    a.fijar_flex(gente[2].nc, 3, 1)
    a.fijar_flex(gente[3].nc, 9, 2)
    a.fijar_flex(gente[4].nc, 2, 0)
    assert "Falta la matriz de habilidades" not in titulos()

    a.fijar(f, gente[0].nc, 1, Marca(Tipo.PUESTO, 3))
    a.fijar(f, gente[1].nc, 1, Marca(Tipo.PUESTO, 3))
    assert "Dos personas del grupo en el mismo puesto" in titulos(Nivel.BLOQUEO)

    a.fijar(f, gente[1].nc, 1, Marca(Tipo.ENTRENAMIENTO, 3))
    assert "Dos personas titulares en el mismo puesto" not in titulos()

    a.fijar(f, gente[2].nc, 2, Marca(Tipo.ENTRENAMIENTO, 3))
    assert "Aprendiz sin tutor en el puesto" in titulos(Nivel.BLOQUEO)

    for q in dominio.CUADRANTES:
        a.fijar(f, gente[3].nc, q, Marca(Tipo.PUESTO, 9))
    assert "No hubo rotación" in titulos(Nivel.ALERTA)

    a.fijar(f, gente[4].nc, 2, Marca(Tipo.PUESTO, 2))
    assert "No está calificado para ese puesto" in titulos(Nivel.BLOQUEO)

    assert a.puede_ser_titular(gente[1].nc, 3), "nivel 2 puede ser titular"
    assert not a.puede_ser_titular(gente[2].nc, 3), "nivel 1 no puede ser titular"
    assert a.tutores_de(3, f) == [gente[0].nc], "solo nivel 3 aparece como tutor"
    assert all(x.accion for x in a.validar_dia(f) if x.nivel is not Nivel.INFO), \
        "cada hallazgo trae una acción concreta"
    a.journal.flush()


def test_flexibilidad():
    a = nueva_asistencia(gs_prueba())
    a.alta_externo("406842", "COLABORADOR DEMO 04", "2220")
    a.alta_externo("401222", "COLABORADOR DEMO 05", "2210")
    ext = a.externos()
    assert len(ext) == 2
    assert ext[0]["grupo"] == "2210"

    a.fijar_flex("406842", 3, 2)
    assert a.nivel_flex("406842", 3) == 2
    assert a.puede_ser_titular("406842", 3)

    a.quitar_externo("401222")
    assert len(a.externos()) == 1

    grupos = ["2210", "2220", "Actividades de soporte"]
    a.fijar_grupos_cobertura(grupos)
    assert a.grupos_cobertura() == grupos

    nc = [c for c in a.plantilla() if not c.es_gs][0].nc
    a.fijar_cobertura(nc, "2220", True)
    assert a.cubre_en(nc, "2220")
    assert not a.cubre_en(nc, "2210")
    a.fijar_cobertura(nc, "2220", False)
    assert not a.cubre_en(nc, "2220")
    a.journal.flush()


def test_metas():
    from tableros.core.metas import Estado, Metas

    j = almacen.Journal(TABLERO, 2026, 7, gs_prueba())
    m = Metas(TABLERO, 2026, 7, catalogo.cargar(), j)

    assert [kw for kw, _ in m.semanas] == [27, 28, 29, 30, 31]
    assert len(m.semanas[0][1]) == 7
    assert not m.del_mes(dt.date(2026, 6, 29))

    m.definir_meta(2, "Calidad: maximo 1 falla a la semana", "Diaria")
    assert m.meta(2).descripcion.startswith("Calidad")

    for d in [dt.date(2026, 7, x) for x in (1, 2, 3)]:
        m.fijar_dia_meta(2, d, Estado.CUMPLIDA)
    m.fijar_dia_meta(2, dt.date(2026, 7, 6), Estado.NO_CUMPLIDA)
    m.fijar_dia_meta(2, dt.date(2026, 7, 5), Estado.NO_LABORABLE)
    assert m.resumen_meta(2) == (3, 1, 1)
    assert abs(m.cumplimiento(2) - 75.0) < 0.01, "el porcentaje ignora los no laborables"

    m.fijar_dia_seguridad(dt.date(2026, 7, 1), Estado.CUMPLIDA)
    assert m.dia_seguridad(dt.date(2026, 7, 1)) is Estado.CUMPLIDA

    m.fijar_semanal("revision_gl", 28, Estado.CUMPLIDA)
    m.fijar_semanal("reunion_equipo", 28, Estado.NO_CUMPLIDA)
    assert m.semanal("revision_gl", 28) is Estado.CUMPLIDA
    assert m.semanal("reunion_equipo", 28) is Estado.NO_CUMPLIDA
    j.flush()

    m2 = Metas(TABLERO, 2026, 7, catalogo.cargar(), j)
    assert m2.meta(2).descripcion.startswith("Calidad"), "todo sobrevive al reinicio"


def test_turno_por_dia():
    gs = gs_prueba()
    j = almacen.Journal(TABLERO, 2026, 9, gs)
    a = nueva_asistencia_mes(gs, j, 9)
    a.preparar_turno("1")
    assert j.pendientes == 0, "abrir el tablero no genera ningún evento"
    assert a.turno_de(dt.date(2026, 9, 10)) == ""

    gente = [c for c in a.plantilla() if not c.es_gs]
    a.fijar_flex(gente[0].nc, 1, 2)
    a.fijar(dt.date(2026, 9, 10), gente[0].nc, 1, Marca(Tipo.PUESTO, 1))
    assert a.turno_de(dt.date(2026, 9, 10)) == "1", "el turno se graba con la primera captura"
    assert j.pendientes > 0

    a.fijar_turno_desde(dt.date(2026, 9, 16), "3")
    assert a.turno_de(dt.date(2026, 9, 15)) == "1"
    assert a.turno_de(dt.date(2026, 9, 16)) == "3"
    assert a.turno_de(dt.date(2026, 9, 30)) == "3"
    assert len(a.cambios_de_turno()) == 1
    j.flush()

    b = nueva_asistencia_mes(gs, almacen.Journal(TABLERO, 2026, 9, gs), 9)
    assert b.turno_de(dt.date(2026, 9, 15)) == "1" and b.turno_de(dt.date(2026, 9, 20)) == "3"


def test_rutina_y_contramedidas():
    from tableros.core.contramedidas import ABIERTOS, Lista
    from tableros.core.rutina import NUM_PUNTOS, Rutina
    from tableros.core.rutina import Estado as EstadoRutina

    j = almacen.Journal(TABLERO, 2026, 8, gs_prueba())
    cat = catalogo.cargar()
    h = Rutina(TABLERO, 2026, 8, cat, j)
    cm = Lista(TABLERO, 2026, cat, j)
    f = dt.date(2026, 8, 5)

    nc = [c for c in cat.plantilla(TABLERO, f) if not c.es_gs][0].nc
    h.fijar_evaluado(f, nc, 3)
    for n in range(1, NUM_PUNTOS + 1):
        h.fijar_punto(f, n, EstadoRutina.CONFORME)
    assert h.evaluacion(f).conformes == 8
    assert h.evaluacion(f).total_texto == "8", "el total no se captura, se calcula"

    h.fijar_punto(f, 3, EstadoRutina.NO_CONFORME)
    ev = h.evaluacion(f)
    assert ev.conformes == 7 and ev.no_conformes == [3]
    assert (f, 3) in h.sin_contramedida()

    c = cm.abrir_desde_rutina(f, 3, "Secuencia incorrecta en el puesto 3", "GS")
    h.fijar_contramedida(f, 3, c.numero)
    assert not h.sin_contramedida()
    assert c.numero == 1 and c.estatus == 1
    assert c.origen_punto == 3 and c.origen_fecha == f.isoformat()
    assert not c.completa(), "recién notificada no se le exige acción ni meta"
    c.estatus = 2
    assert c.completa(), "definida ya exige acción, responsable y meta"
    c.estatus = 1

    h.fijar_punto(f, 4, EstadoRutina.NO_APLICA)
    assert h.evaluacion(f).aplicables == 7

    nl = dt.date(2026, 8, 9)
    h.cerrar_dia(nl, EstadoRutina.NO_LABORABLE)
    assert h.evaluacion(nl).cerrado
    assert h.evaluacion(nl).total_texto == "╱"

    c.accion_correctiva = "Reinstruccion en el puesto y verificacion a la semana"
    c.responsable = "COLABORADOR DEMO 01"
    c.fecha_meta = "2026-08-12"
    c.estatus = 2
    cm.guardar(c)
    assert not c.completa()
    assert c.estatus in ABIERTOS

    cm.cancelar(1, "Se resolvio con la instruccion diaria")
    assert cm.get(1).estatus == 0, "cancelar no borra: cambia el estatus a 0"
    assert len(cm.todas()) == 1

    c2 = cm.abrir_desde_rutina(f, 5, "Otro hallazgo", "GS")
    assert c2.numero == 2, "la numeración sigue corrida en el año"
    j.flush()

    cm2 = Lista(TABLERO, 2026, cat, j)
    assert len(cm2.todas()) == 2 and cm2.get(1).estatus == 0


def test_contramedidas_por_formato():
    from tableros.core.contramedidas import FORMATO_5S, FORMATO_RUTINA, FORMATO_METAS, FORMATOS, Lista

    j = almacen.Journal(TABLERO, 2026, 8, gs_prueba())
    cat = catalogo.cargar()
    f = dt.date(2026, 8, 12)
    rutina = Lista(TABLERO, 2026, cat, j, formato=FORMATO_RUTINA)
    metas = Lista(TABLERO, 2026, cat, j, formato=FORMATO_METAS)
    cincos = Lista(TABLERO, 2026, cat, j, formato=FORMATO_5S)

    assert set(FORMATOS) == {FORMATO_RUTINA, FORMATO_METAS, FORMATO_5S}
    flujos = {rutas.archivo_anual(x.entidad, TABLERO, 2026) for x in (rutina, metas, cincos)}
    assert len(flujos) == 3, "cada lista guarda en su propio flujo"

    c5 = cincos.abrir_desde_5s(f, 4, 5, "Iluminación incompleta en el puesto", "GS")
    assert c5.numero == 1 and c5.estatus == 1
    assert c5.origen_punto == 5 and "categoría 4" in c5.origen_bloque
    assert c5.origen == f"5S · categoría 4, punto 5 del {f.isoformat()}", \
        "una medida de 5S no puede decir que nació en RUTINA: el rastro llevaría " \
        "a la hoja equivocada"
    assert cincos.siguiente_numero() == 2 and rutina.get(1) is not c5
    assert rutina.entidad == "contramedidas", "la de rutina conserva el nombre original"

    antes_rutina = len(rutina.todas())
    c = metas.abrir_desde_metas(f, "Meta 2", "Calidad no cumplida", "GS")
    assert c.numero == 1, "la lista de metas numera desde 1"
    assert len(rutina.todas()) == antes_rutina
    assert c.origen_bloque == "Meta 2" and c.origen_punto is None
    assert "Metas:" in c.origen
    j.flush()

    assert len(Lista(TABLERO, 2026, cat, j, formato=FORMATO_METAS).todas()) == 1


def test_registro_autonomo():
    from tableros.core import registro

    sol = registro.SolicitudCuenta(nc="990001", nombre="GS NUEVO DE PRUEBA", rol="GS",
                                   alcance=[TABLERO])
    ok, msg = registro.crear_cuenta(sol, "12")
    assert not ok, "rechaza un PIN demasiado corto"
    ok, msg = registro.crear_cuenta(
        registro.SolicitudCuenta(nc="990002", nombre="SIN ALCANCE", rol="GS", alcance=[]),
        "1234")
    assert not ok, "rechaza un GS sin tableros"
    ok, msg = registro.crear_cuenta(sol, "1234")
    assert ok, msg
    assert auth.autenticar("990001", "1234") is not None
    ok, msg = registro.crear_cuenta(sol, "5678")
    assert not ok, "no deja duplicar el número de control"

    nuevo = auth.autenticar("990001", "1234")
    assert nuevo.rol == "GS" and nuevo.alcance == [TABLERO]
    assert any(u["nc"] == "990001" for u in auth.listar_usuarios())

    cat = catalogo.cargar()
    t = cat.tablero(TABLERO)
    assert auth.Usuario("990010", "GL POR CC", "GL", [t.cc]).puede_ver(t)
    assert auth.Usuario("990011", "GERENTE POR CC", "FAL", [t.cc]).puede_ver(t)
    assert not auth.Usuario("990012", "GERENTE AJENO", "FAL", ["9999999"]).puede_ver(t)

    ok, msg = registro.crear_tablero(
        registro.SolicitudTablero(grupo="ABC", regla="RG1_3T", cc="6332620"))
    assert not ok, "rechaza un número de grupo no numérico"
    ok, msg = registro.crear_tablero(
        registro.SolicitudTablero(grupo=t.grupo, regla=t.regla, cc=t.cc))
    assert not ok, "no deja crear un tablero que ya existe"
    ok, msg = registro.crear_tablero(registro.SolicitudTablero(
        grupo="9910", regla="RG1_3T", cc="6332620", uo="M/G-MA1.2",
        gl="LIDER NUEVO", gs="PORTAVOZ NUEVO", gs_nc="990001"))
    assert ok, msg
    cat = catalogo.recargar()
    assert "9910_RG1_3T" in cat.tableros and cat.tablero("9910_RG1_3T").activo

    gs = auth.Usuario("403069", "COLABORADOR DEMO 01", "GS", ["9910_RG1_3T"])
    ok, msg = registro.dar_de_baja_tablero("9910_RG1_3T", "ya no opera", gs)
    assert not ok, "un GS no puede dar de baja un tablero"
    gl = auth.Usuario("990010", "GL POR CC", "GL", ["6332620"])
    ok, msg = registro.dar_de_baja_tablero("9910_RG1_3T", "El grupo se fusiono con el 2110", gl)
    assert not ok, "un GL tampoco"
    fal = auth.Usuario("990011", "GERENTE POR CC", "FAL", ["6332620"])
    ok, msg = registro.dar_de_baja_tablero("9910_RG1_3T", "no", fal)
    assert not ok, "exige un motivo con sustancia"
    ok, msg = registro.dar_de_baja_tablero("9910_RG1_3T", "El grupo se fusiono con el 2110", fal)
    assert ok, msg
    cat = catalogo.recargar()
    assert "9910_RG1_3T" in cat.tableros, "la baja NO borra el tablero"
    assert not cat.tablero("9910_RG1_3T").activo
    assert all(x.tablero_id != "9910_RG1_3T" for x in cat.activos())

    ok, msg = registro.reiniciar_pin("990001", "4321", gs)
    assert not ok, "un GS no puede reiniciar el PIN de otro"
    ok, msg = registro.reiniciar_pin("990001", "4321", gl)
    assert ok, msg
    assert auth.autenticar("990001", "4321") is not None
    assert auth.autenticar("990001", "1234") is None


def test_admin_y_jerarquia():
    from tableros.core import administrador, registro

    gs = auth.Usuario("990001", "GS NUEVO DE PRUEBA", "GS", [TABLERO])
    gl = auth.Usuario("990010", "GL POR CC", "GL", ["6332620"])
    fal = auth.Usuario("990011", "GERENTE POR CC", "FAL", ["6332620"])

    assert auth.NIVEL["GS"] < auth.NIVEL["GL"] < auth.NIVEL["FAL"] < auth.NIVEL["ADMIN"]

    assert registro.existe_admin(), "hay administración configurada en el servidor"
    ok, msg = registro.crear_admin("OTRO ADMIN", "112233")
    assert not ok, "y no se puede crear ninguna más desde la aplicación"
    admins = auth.admins()
    assert len(admins) == 3 and len({a["nc"] for a in admins}) == 3
    assert all(a["pin_hash"].startswith("$argon2id$") and "pin" not in a for a in admins), \
        "la configuración nunca lleva el PIN en claro"

    nc0 = admins[0]["nc"]
    admin = auth.autenticar(nc0, PINES_ADMIN[nc0])
    assert admin is not None and admin.es_admin
    assert auth.autenticar(nc0, "000000") is None
    assert all(auth.autenticar(a["nc"], PINES_ADMIN[a["nc"]]) is not None for a in admins)
    assert any(c["nc"] == nc0 and c["origen"] == "incrustada"
               for c in registro.listar_cuentas())
    ok, msg = registro.baja_cuenta(admins[1]["nc"], "prueba de baja", admin)
    assert not ok, "no se pueden dar de baja"
    cat = catalogo.recargar()
    assert all(admin.puede_ver(t) for t in list(cat.tableros.values())[:20])

    assert not gs.puede_dar_de_baja_tablero() and not gl.puede_dar_de_baja_tablero()
    assert fal.puede_dar_de_baja_tablero() and admin.puede_dar_de_baja_tablero()
    assert gl.puede_administrar_a(gs) and not gs.puede_administrar_a(gl)
    assert fal.puede_administrar_a(gl) and admin.puede_administrar_a(fal)

    ok, msg = registro.baja_cuenta(gl.nc, "prueba", gs)
    assert not ok, "un GS no puede dar de baja a su GL"
    ok, msg = registro.baja_cuenta(admin.nc, "prueba", admin)
    assert not ok, "ni el administrador se da de baja a sí mismo"

    est_antes = almacen.reconstruir(TABLERO, 2026, 7)
    ok, msg = registro.cambiar_alcance("990001", ["1110_RG1_3T"], gl, "Se movio de banda")
    assert ok, msg
    movido = auth.autenticar("990001", "4321")
    assert movido is not None and movido.alcance == ["1110_RG1_3T"]
    assert almacen.reconstruir(TABLERO, 2026, 7).eventos == est_antes.eventos, \
        "el historial del tablero anterior no se toca"

    ok, msg = administrador.purgar_historico(fal, "quiero limpiar las pruebas")
    assert not ok, "un gerente no puede borrar el histórico"
    ok, msg = administrador.purgar_historico(admin, "corto")
    assert not ok, "el administrador debe justificar el borrado"
    assert administrador.inventario().archivos > 0, "hay histórico que purgar"


def test_sesiones():
    from tableros.core import sesiones

    gs = gs_prueba()
    gs2 = auth.Usuario("404719", "OTRO PORTAVOZ", "GS", [TABLERO])
    gl = auth.Usuario("990010", "GL POR CC", "GL", ["6332620"])
    fal = auth.Usuario("990011", "GERENTE POR CC", "FAL", ["6332620"])
    for u in (gs, gs2, gl, fal):
        sesiones.cerrar(TABLERO, u)

    ok, _aviso, solo_lectura = sesiones.abrir(TABLERO, gs)
    assert ok and not solo_lectura, "el GS entra a capturar"
    ok2, aviso2, _ = sesiones.abrir(TABLERO, gs2)
    assert not ok2, "un segundo GS en el mismo tablero no entra"
    ok3, aviso3, sl3 = sesiones.abrir(TABLERO, gl)
    assert ok3 and sl3, "el GL entra en consulta: el GS tiene prioridad"
    assert "capturando" in aviso3
    ok4, _, sl4 = sesiones.abrir(TABLERO, fal)
    assert ok4 and sl4
    assert len(sesiones.activas(TABLERO)) == 3, "un GS, un GL y un gerente"

    sesiones.cerrar(TABLERO, gs)
    assert len(sesiones.activas(TABLERO)) == 2
    sesiones.cerrar(TABLERO, gl)
    ok5, _, sl5 = sesiones.abrir(TABLERO, gl)
    assert ok5 and not sl5, "sin GS dentro, el GL sí captura"

    assert sesiones.ocupada_por(TABLERO, "GL", gl.nc) is None
    assert sesiones.ocupada_por(TABLERO, "GL", "999999") is not None
    assert "GERENTE" in sesiones.resumen(TABLERO, gl.nc).upper()

    for u in (gs, gs2, gl, fal):
        sesiones.cerrar(TABLERO, u)
    assert sesiones.activas(TABLERO) == []


def test_auditoria():
    from tableros.core import auditoria

    cat = catalogo.cargar()
    movs = auditoria.movimientos(TABLERO, 2026)
    assert movs, "encuentra movimientos del año"
    assert all(movs[i].ts >= movs[i + 1].ts for i in range(len(movs) - 1))
    assert len({m.entidad for m in movs}) >= 4
    assert any(m.origen == auditoria.ORIGEN_MENSUAL for m in movs)
    assert any(m.origen == auditoria.ORIGEN_ANUAL for m in movs)
    assert all(m.entidad_nombre for m in movs)

    con_anterior = [m for m in movs if m.anterior and m.valor]
    if con_anterior:
        assert con_anterior[0].accion == "Cambio" and "→" in con_anterior[0].resumen
    altas = [m for m in movs if not m.anterior and m.valor]
    assert altas and altas[0].accion == "Alta"

    r = auditoria.resumen(movs)
    assert r["total"] == len(movs) and r["usuarios"] >= 1 and r["por_entidad"]

    solo = auditoria.filtrar(movs, entidad="asistencia")
    assert all(m.entidad == "asistencia" for m in solo) and len(solo) < len(movs)
    assert not auditoria.filtrar(movs, texto="zzzz-no-existe")

    filas = auditoria.filas(TABLERO, 2026, cat)
    assert len(filas) == len(movs)
    assert list(filas[0].keys()) == auditoria.COLUMNAS
    assert not [f for f in filas if "|" in f["que_cambio"]], "ninguna clave cruda"

    assert auditoria.describir_clave("asistencia", "2026-07-18|404719|2") \
        == "18/07 · colaborador 404719 · cuadrante 2"
    assert auditoria.describir_clave("asistencia", "meta|turno") == "Turno del mes"
    assert auditoria.describir_clave("rutina", "2026-07-18|p3") == "18/07 · punto 3"
    assert auditoria.describir_clave("plantilla", "puesto|7") == "Puesto 7"
    assert auditoria.describir_valor("asistencia", "E9") == "Entrenamiento en puesto 9"
    assert auditoria.describir_valor("asistencia", "AJ") == "Ausencia justificada"
    assert auditoria.describir_valor("rutina", "no_conforme") == "No conforme"
    assert auditoria.describir_valor("asistencia", "") == "(vacío)"
    con_json = auditoria.describir_valor(
        "plantilla", '{"letra":"D","nombre":"PEREZ JUAN","es_gs":"0"}')
    assert "letra: D" in con_json and "nombre: PEREZ JUAN" in con_json


def test_administracion():
    gs = gs_prueba()
    cat = catalogo.recargar()
    antes = len(cat.plantilla(TABLERO))

    libres = administracion.letras_libres(TABLERO)
    assert libres and "X" not in libres

    administracion.alta_colaborador(gs, TABLERO, "999001", "PRUEBA ALTA UNO", libres[0],
                                    dt.date(2026, 7, 1), motivo="prueba")
    cat = catalogo.recargar()
    assert len(cat.plantilla(TABLERO, dt.date(2026, 7, 15))) == antes + 1
    assert all(c.nc != "999001" for c in cat.plantilla(TABLERO, dt.date(2026, 6, 15)))

    administracion.alta_colaborador(gs, TABLERO, "999002", "PRUEBA PRESTAMO", libres[1],
                                    dt.date(2026, 7, 1), tablero_origen="2210_RG3_3T",
                                    motivo="prueba")
    cat = catalogo.recargar()
    prestado = next(c for c in cat.plantilla(TABLERO, dt.date(2026, 7, 15)) if c.nc == "999002")
    assert prestado.prestado and prestado.tablero_origen == "2210_RG3_3T"

    administracion.baja_colaborador(gs, TABLERO, "999001", dt.date(2026, 7, 20), "fin")
    cat = catalogo.recargar()
    assert any(c.nc == "999001" for c in cat.plantilla(TABLERO, dt.date(2026, 7, 15)))
    assert all(c.nc != "999001" for c in cat.plantilla(TABLERO, dt.date(2026, 7, 25)))

    n = administracion.siguiente_num_puesto(TABLERO)
    administracion.alta_puesto(gs, TABLERO, n, "PUESTO NUEVO DE PRUEBA",
                               dt.date(2026, 7, 1), "prueba")
    cat = catalogo.recargar()
    assert cat.puesto_desc(TABLERO, n, dt.date(2026, 7, 15)) == "PUESTO NUEVO DE PRUEBA"

    hist = administracion.historial(TABLERO)
    assert len(hist) >= 4
    que, sobre = administracion.describir(hist[0])
    assert que and sobre
    assert all(e.usuario_nc and e.pc for e in hist[:4])


def test_historico_inmutable():
    gs = gs_prueba()
    cat = catalogo.cargar()
    a = nueva_asistencia(gs)
    victima = [c for c in a.plantilla() if not c.es_gs][5]
    f = dt.date(2026, 7, 10)
    a.fijar(f, victima.nc, 1, Marca(Tipo.PUESTO, 1))
    a.journal.flush()

    letra_antes = next(c.letra for c in cat.plantilla(TABLERO, f) if c.nc == victima.nc)
    desc_antes = cat.puesto_desc(TABLERO, 1, f)

    almacen.anexar_plantilla(TABLERO, [
        almacen.Evento(ts=almacen.ahora_iso(), usuario_nc=gs.nc, usuario_nombre=gs.nombre,
                       rol=gs.rol, pc=rutas.nombre_pc(), seq=1, entidad="plantilla",
                       tablero=TABLERO, clave=f"colaborador|{victima.nc}",
                       valor=json.dumps({"vigente_hasta": "2026-07-31"})),
        almacen.Evento(ts=almacen.ahora_iso(), usuario_nc=gs.nc, usuario_nombre=gs.nombre,
                       rol=gs.rol, pc=rutas.nombre_pc(), seq=2, entidad="plantilla",
                       tablero=TABLERO, clave="puesto|1",
                       valor=json.dumps({"descripcion": "NUEVO NOMBRE DEL PUESTO 1",
                                         "vigente_desde": "2026-08-01"})),
    ])
    cat = catalogo.recargar()

    assert victima.nc not in [c.nc for c in cat.plantilla(TABLERO, dt.date(2026, 9, 1))]
    en_julio = {c.nc: c for c in cat.plantilla(TABLERO, f)}
    assert victima.nc in en_julio and en_julio[victima.nc].letra == letra_antes, \
        "julio conserva la letra de quien causó baja"
    assert cat.puesto_desc(TABLERO, 1, f) == desc_antes, \
        "julio conserva la descripción del puesto de esa fecha"
    assert cat.puesto_desc(TABLERO, 1, dt.date(2026, 9, 1)) == "NUEVO NOMBRE DEL PUESTO 1"
    assert str(nueva_asistencia(gs).marca(f, victima.nc, 1)) == "1", "la captura sigue ahí"

    ficha = next((c for c in cat.plantilla_historica(TABLERO) if c.nc == victima.nc), None)
    assert ficha is not None and ficha.vigente_hasta == "2026-07-31"
    assert ficha.nombre == victima.nombre


def test_bajas_marcan_inactivo():
    from tableros.core import registro

    gerente = auth.Usuario("999001", "GERENTE PRUEBA", "FAL", ["4020"])
    ok, _ = registro.crear_cuenta(registro.SolicitudCuenta(
        nc="987654", nombre="COLABORADOR TEMPORAL", rol="GS", alcance=[TABLERO]), "9876")
    assert ok
    assert auth.autenticar("987654", "9876") is not None

    ok, msg = registro.baja_cuenta("987654", "Cambio de area", gerente)
    assert ok, msg
    assert auth.autenticar("987654", "9876") is None, "deja de poder entrar"
    assert all(u["nc"] != "987654" for u in auth.listar_usuarios())

    todas = registro.listar_cuentas(incluir_bajas=True)
    ficha = next((c for c in todas if c["nc"] == "987654"), None)
    assert ficha is not None and not ficha["activo"], "sigue existiendo, inactiva"
    assert ficha["nombre"] == "COLABORADOR TEMPORAL"
    assert ficha["motivo_baja"] == "Cambio de area"
    assert all("pin_hash" not in c for c in todas), "el listado nunca lleva credenciales"

    ok, _ = registro.reactivar_cuenta("987654", "Regreso al area", gerente)
    assert ok and auth.autenticar("987654", "9876") is not None

    cat = catalogo.recargar()
    bajas = [c for c in cat.plantilla_historica(TABLERO) if c.vigente_hasta]
    assert bajas and all(c.nombre for c in bajas), \
        "los colaboradores dados de baja siguen en el histórico, con su nombre"


def test_gerente_en_la_isla():
    from tableros.core import registro

    cat = catalogo.recargar()
    t = cat.tablero(TABLERO)
    assert auth.gerente_de(t) == "", "sin gerente registrado, no se inventa uno"
    assert t.uo

    ok, msg = registro.crear_cuenta(registro.SolicitudCuenta(
        nc="900001", nombre="COLABORADOR DEMO 03", rol="FAL", alcance=[t.cc], cc=t.cc),
        "900001")
    assert ok, msg
    assert auth.gerente_de(t) == "COLABORADOR DEMO 03"
    otro = next(x for x in cat.tableros.values() if x.cc != t.cc)
    assert auth.gerente_de(otro) == ""


def test_cinco_s():
    from tableros.core import cinco_s
    from tableros.core.cinco_s import CincoS, Estado

    gs = gs_prueba()
    j = almacen.Journal(TABLERO, 2026, 9, gs)
    cat = catalogo.cargar()
    c5 = CincoS(TABLERO, 2026, 9, cat, j)

    assert len(cinco_s.CATEGORIAS) == 8 and cinco_s.NUM_PUNTOS == 29

    f = dt.date(2026, 9, 7)
    nc = [c for c in cat.plantilla(TABLERO, f) if not c.es_gs][0].nc
    c5.fijar_evaluado(f, nc, 3)
    for cate, item in cinco_s.PUNTOS:
        c5.fijar_punto(f, cate, item, Estado.OK)
    ev = c5.evaluacion(f)
    assert ev.ok == 29 and ev.porcentaje == 100.0

    c5.fijar_punto(f, 1, 2, Estado.NO_APLICA)
    ev = c5.evaluacion(f)
    assert ev.aplicables == 28 and ev.porcentaje == 100.0

    c5.fijar_punto(f, 3, 1, Estado.RESUELTO)
    ev = c5.evaluacion(f)
    assert ev.ok == 27 and ev.aplicables == 28 and ev.porcentaje == round(27 * 100 / 28, 1)
    assert cinco_s.texto_casilla(c5.valor(f, 3, 1)) == "✗"

    c5.fijar_punto(f, 4, 5, Estado.CONTRAMEDIDA, numero_cm=7)
    assert cinco_s.texto_casilla(c5.valor(f, 4, 5)) == "7"
    assert c5.punto(f, 4, 5) == (Estado.CONTRAMEDIDA, 7)

    c5.fijar_punto(f, 4, 6, Estado.CONTRAMEDIDA)
    assert len(c5.pendientes_sin_contramedida()) == 1

    nl = dt.date(2026, 9, 13)
    c5.cerrar_dia(nl, Estado.NO_LABORABLE)
    evnl = c5.evaluacion(nl)
    assert evnl.cerrado and evnl.porcentaje is None, "un día no laborable es un hueco"
    assert evnl.total_texto == "/"

    ev = c5.evaluacion(f)
    assert ev.ok == 25 and ev.aplicables == 28 and ev.porcentaje == 89.3

    j.flush()
    c6 = CincoS(TABLERO, 2026, 9, cat, almacen.Journal(TABLERO, 2026, 9, gs))
    assert c6.evaluacion(f).porcentaje == ev.porcentaje
    assert len(c6.porcentajes()) == 1


def test_avisos_de_cambio():
    from tableros.core import auditoria
    from tableros.core.avisos import ListaAvisos

    gs = gs_prueba()
    j = almacen.Journal(TABLERO, 2026, 9, gs)
    cat = catalogo.cargar()
    lista = ListaAvisos(TABLERO, 2026, cat, j)

    a = lista.nuevo(dt.date(2026, 9, 3))
    assert a.numero == 1
    assert not a.completo and "el puesto de trabajo afectado" in a.faltantes()

    a.puesto = "7"
    a.descripcion = "Se cambia el orden de dos pasos por el nuevo herraje"
    a.informacion = "RUTINA-2026-114 rev. B"
    a.contacto = "INGENIERIA DE PROCESO — RESPONSABLE DEMO"
    assert lista.guardar(a) and a.completo

    b = lista.nuevo(dt.date(2026, 9, 10))
    b.puesto = "12"
    b.descripcion = "Se retira el subensamble del puesto 12"
    b.contacto = "MANTENIMIENTO"
    lista.guardar(b)
    assert b.numero == 2

    a.descripcion = "Se cambia el orden de tres pasos por el nuevo herraje"
    assert lista.guardar(a)

    l2 = ListaAvisos(TABLERO, 2026, cat, almacen.Journal(TABLERO, 2026, 9, gs))
    assert l2.get(1).descripcion.startswith("Se cambia el orden de tres")

    ok, msg = l2.eliminar(2, "El cambio se canceló antes de aplicarse")
    assert ok, msg
    assert len(l2.todos()) == 2 and len(l2.vigentes()) == 1
    assert l2.get(2).estado_texto == "Eliminado"

    ok, _ = l2.restaurar(2, "Se retoma el cambio")
    assert ok and len(l2.vigentes()) == 2

    movs = auditoria.movimientos(TABLERO, 2026)
    de_avisos = [m for m in movs if m.entidad == "avisos"]
    assert de_avisos and de_avisos[0].que.startswith("Aviso de cambio")
    de_5s = [m for m in movs if m.entidad == "cincos"]
    assert any("Entorno" in m.que for m in de_5s)
    assert any(m.despues == "No cumple · contramedida 7" for m in de_5s)


@pytest.mark.sin_unidad
def test_un_pin_que_puso_otro_es_provisional():
    """
    Quien te reinicia el PIN lo conoce: hasta que lo cambies, lo que firmas
    con él lo podrían haber tecleado dos personas, y eso es justo lo que la
    bitácora promete que no pasa.
    """
    from tableros.core import auth, registro

    with base_temporal(), bd.unidad_de_trabajo(origen="PRUEBAS"):
        ok, msg = registro.crear_cuenta(registro.SolicitudCuenta(
            nc="990500", nombre="LIDER DE PRUEBA", rol="GL", alcance=["2110"]), "112233")
        assert ok, msg
        ok, msg = registro.crear_cuenta(registro.SolicitudCuenta(
            nc="410500", nombre="PORTAVOZ DE PRUEBA", rol="GS",
            alcance=[TABLERO]), "445566")
        assert ok, msg

        # Un PIN que eligió su dueño no es provisional.
        propio = auth.autenticar("410500", "445566")
        assert propio is not None and not propio.pin_temporal

        gl = auth.autenticar("990500", "112233")
        ok, msg = registro.reiniciar_pin("410500", "778899", gl)
        assert ok, msg

        reiniciado = auth.autenticar("410500", "778899")
        assert reiniciado is not None
        assert reiniciado.pin_temporal, "el que puso otra persona sí lo es"
        assert auth.usuario_por_nc("410500").pin_temporal, \
            "y la sesión lo ve igual en cada petición"

        # Al cambiarlo su dueño, deja de serlo.
        ok, msg = auth.cambiar_pin("410500", "778899", "246810")
        assert ok, msg
        assert not auth.autenticar("410500", "246810").pin_temporal


def test_asistencia_actual():
    from tableros.core import auditoria
    from tableros.core.ciclos import LINEA_1, LINEA_2, Distribucion, ocupacion, resumen

    gs = gs_prueba()
    a = nueva_asistencia(gs)
    cat = catalogo.cargar()
    d = Distribucion(TABLERO, cat, a.journal)

    assert d.ciclos() == []
    assert d.puestos_sin_ubicar()

    assert d.sembrar_por_defecto() == 10 and len(d.columnas()) == 5
    assert [t.nombre for t in d.ciclos()][:2] == ["Ciclo 1", "Ciclo 6"]
    assert d.sembrar_por_defecto() == 0

    # Sembrar desde los puestos coloca TODOS: los dos de una columna van uno a
    # cada lado del coche. Con los dos en la misma casilla, el segundo se
    # rechazaba en silencio y la mitad se quedaba sin ubicar.
    pendientes = list(d.puestos_sin_ubicar())
    assert pendientes, "la semilla trae puestos que ubicar"
    assert d.sembrar_desde_puestos(301) == (len(pendientes) + 1) // 2
    assert d.puestos_sin_ubicar() == []
    primera = d.rejilla()[max(int(t.orden or 0) for t in d.ciclos()) - (len(pendientes) - 1) // 2]
    assert sorted(k[1] for k in primera) == [1, 2], "uno a la izquierda y otro a la derecha"

    for t in d.ciclos():
        d.retirar_ciclo(t.id, dt.date(2020, 1, 1), "Reinicio tras sembrar")
    for puesto in pendientes:
        d.quitar_posicion(puesto)
    assert d.sembrar_por_defecto() == 10

    ok, _ = d.agregar_columna()
    assert ok and len(d.columnas()) == 6
    ok, msg = d.quitar_ultima_columna("Se retiro la estacion")
    assert ok and len(d.columnas()) == 5, msg
    assert len(d.ciclos(dt.date(2026, 1, 15))) == 12, "en el pasado la columna sigue"

    for t in d.ciclos():
        d.retirar_ciclo(t.id, dt.date(2020, 1, 1), "Reinicio de la prueba")
    assert d.ciclos() == []

    ok, msg = d.crear_columna("201")
    assert ok, msg
    assert [t.nombre for t in d.ciclos()] == ["201-1", "201-2"]
    assert [t.linea for t in d.ciclos()] == [LINEA_1, LINEA_2]
    ok, _ = d.crear_columna("201")
    assert not ok

    d.crear_columna("202")
    cols = d.columnas()
    assert len(cols) == 2 and cols[0][0].nombre == "201-1" and cols[0][1].nombre == "201-2"

    t1_arriba, t1_abajo = cols[0]
    t2_arriba, _t2_abajo = cols[1]
    ok, _ = d.fijar_posicion(1, t1_arriba.id, fila=1, lado=1)
    assert ok
    ok, msg = d.fijar_posicion(2, t1_arriba.id, fila=1, lado=1)
    assert not ok, msg
    ok, _ = d.fijar_posicion(2, t1_abajo.id, fila=1, lado=2)
    assert ok
    d.fijar_posicion(3, t2_arriba.id, fila=2, lado=1)
    assert d.mapa()[t1_abajo.id] == 2
    assert d.ciclo_de_puesto(3).ciclo_id == t2_arriba.id

    col1 = d.rejilla()[int(t1_arriba.orden or 0)]
    assert {k: p.puesto for k, p in col1.items()} == {(1, 1): 1, (1, 2): 2}
    assert len(d.casillas_libres(int(t1_arriba.orden or 0))) == 4

    f = dt.date(2026, 7, 21)
    gente = [c for c in a.plantilla(f) if not c.es_gs]
    titular, aprendiz = gente[0], gente[1]
    a.fijar(f, titular.nc, 1, Marca(Tipo.PUESTO, 1))
    a.fijar(f, aprendiz.nc, 1, Marca(Tipo.ENTRENAMIENTO, 3))

    cas = ocupacion(d, a, f, 1)
    assert cas[t1_arriba.id].letra == titular.letra
    assert cas[t1_arriba.id].texto_puesto == "1"
    assert not cas[t1_abajo.id].cubierto
    assert cas[t2_arriba.id].es_entrenamiento
    assert not ocupacion(d, a, f, 2)[t1_arriba.id].cubierto

    r = resumen(cas)
    assert (r["posiciones"], r["cubiertas"], r["descubiertas"], r["aprendices"]) == (3, 2, 1, 1)

    ok, _ = d.fijar_posicion(1, t2_arriba.id, desde=dt.date(2026, 8, 1), fila=2, lado=1)
    assert not ok, "no se puede mover a una casilla ocupada"
    d.quitar_posicion(3, desde=dt.date(2026, 8, 1))
    ok, _ = d.fijar_posicion(1, t2_arriba.id, desde=dt.date(2026, 8, 1), fila=2, lado=1)
    assert ok
    assert d.mapa(dt.date(2026, 7, 21))[t1_arriba.id] == 1
    assert d.mapa(dt.date(2026, 8, 15)).get(t1_arriba.id) is None
    assert d.mapa(dt.date(2026, 8, 15))[t2_arriba.id] == 1

    a.journal.flush()
    d2 = Distribucion(TABLERO, cat, a.journal)
    assert len(d2.ciclos()) == 4 and len(d2.columnas()) == 2

    movs = [m for m in auditoria.movimientos(TABLERO, 2026) if m.entidad == "ciclos"]
    assert len(movs) >= 8, "cada cambio de la línea deja rastro"


@pytest.mark.sin_unidad
def test_sin_semilla():
    from tableros.core import administrador, registro

    with base_temporal(con_semilla=False), bd.unidad_de_trabajo(origen="PRUEBAS"):
        assert catalogo.cargar().tableros == {}, "el catálogo carga vacío"
        usuarios = auth.listar_usuarios()
        assert [u["nc"] for u in usuarios] == list(auth.nc_admins()), \
            "una instalación nueva solo trae las cuentas de administración"
        assert all(u["rol"] == "ADMIN" for u in usuarios)
        nc0 = auth.nc_admins()[0]
        assert auth.autenticar(nc0, PINES_ADMIN[nc0]) is not None
        assert administrador.semilla_intacta() == (True, "")

        ok, _ = registro.crear_tablero(registro.SolicitudTablero(
            grupo="9110", regla="RG1_3T", cc="6332600"))
        assert ok, "se da de alta el primer tablero sin semilla"
        ok, _ = registro.crear_cuenta(registro.SolicitudCuenta(
            nc="404719", nombre="PEREZ LOPEZ JUAN", rol="GS", alcance=["9110_RG1_3T"]), "4719")
        assert ok, "y la primera cuenta"
        u = auth.autenticar("404719", "4719")
        assert u is not None and len(auth.tableros_visibles(u, catalogo.recargar())) == 1


def test_ksu_solo_en_codigo():
    assert configuracion.ksu() == configuracion.KSU
    assert not hasattr(configuracion, "guardar_ksu")

    ev = almacen.Evento(ts=almacen.ahora_iso(), usuario_nc="1", usuario_nombre="X", rol="GL",
                        pc="PC", seq=0, entidad=configuracion.ENTIDAD_KSU,
                        tablero="(global)", clave="ksu", valor="KSU 9.99 INVENTADA")
    almacen.anexar(rutas.turno(1), [ev])
    assert configuracion.ksu() == configuracion.KSU, "un evento antiguo no la sobrescribe"
    assert any(v == "KSU 9.99 INVENTADA" for _f, v in configuracion.historial_ksu()), \
        "pero se conserva en el historial"


def test_cada_flujo_se_llama_como_su_dato():
    """La regla que sostenía el MVP, ahora sobre la base: la identidad es el dato."""
    assert rutas.bitacora(TABLERO, 2026, 7) == f"mes/{TABLERO}/2026-07"
    assert rutas.plantilla(TABLERO) == f"plantilla/{TABLERO}"
    assert rutas.archivo_anual("contramedidas", TABLERO, 2026) \
        == f"anual/contramedidas/{TABLERO}/2026"
    assert rutas.turno(1) == "turnos/1"

    con = bd.conexion()
    r = esquema.registros
    llaves = dict(con.execute(sa.select(r.c.registro, sa.func.array_agg(r.c.llave.distinct()))
                              .group_by(r.c.registro)).all())
    assert all(ll.isdigit() for ll in llaves["usuarios"]), "cuentas por número de control"
    assert all("_" in ll for ll in llaves["tableros"]), "tableros por su id"

    flujos = [f for (f,) in con.execute(sa.select(esquema.eventos.c.flujo).distinct())]
    assert flujos and not [f for f in flujos if "PRUEBAS" in f], \
        "ningún flujo lleva el origen de la captura"


@pytest.mark.sin_unidad
def test_cambio_de_computadora():
    """La misma persona, el mismo tablero, otro equipo: nada se parte en dos."""
    gs = gs_prueba()
    f = dt.date(2026, 7, 23)
    with bd.unidad_de_trabajo(origen="LAPTOP-VIEJA-001"):
        a = nueva_asistencia(gs)
        gente = [c for c in a.plantilla() if not c.es_gs]
        a.fijar(f, gente[0].nc, 1, Marca(Tipo.PUESTO, 1))

    with bd.unidad_de_trabajo(origen="LAPTOP-NUEVA-999"):
        b = nueva_asistencia(gs)
        assert str(b.marca(f, gente[0].nc, 1)) == "1", \
            "lo capturado en la laptop vieja se ve en la nueva"
        b.fijar(f, gente[1].nc, 2, Marca(Tipo.PUESTO, 2))

    with bd.unidad_de_trabajo(origen="PRUEBAS"):
        c = nueva_asistencia(gs)
        assert str(c.marca(f, gente[0].nc, 1)) == "1" and str(c.marca(f, gente[1].nc, 2)) == "2"
        e = esquema.eventos
        del_mes = bd.conexion().execute(
            sa.select(e.c.flujo).distinct()
            .where(e.c.flujo.startswith(f"mes/{TABLERO}/2026-07"))).all()
        assert len(del_mes) == 1, "sigue habiendo UN solo flujo del mes"
        assert c.autor(f, gente[0].nc, 1).pc == "LAPTOP-VIEJA-001"
        assert c.autor(f, gente[1].nc, 2).pc == "LAPTOP-NUEVA-999", \
            "el origen queda DENTRO de cada evento"


def test_reimportar_no_duplica():
    """Importar dos veces la misma bitácora no cuenta nada doble."""
    gs = gs_prueba()
    a = nueva_asistencia(gs)
    f = dt.date(2026, 7, 24)
    gente = [c for c in a.plantilla() if not c.es_gs]
    a.fijar(f, gente[0].nc, 3, Marca(Tipo.PUESTO, 5))
    a.journal.flush()

    flujo = rutas.bitacora(TABLERO, 2026, 7)
    antes = almacen.reconstruir(TABLERO, 2026, 7)
    almacen.anexar(flujo, almacen.leer_eventos([flujo]))
    despues = almacen.reconstruir(TABLERO, 2026, 7)
    e = esquema.eventos
    en_base = bd.conexion().execute(
        sa.select(sa.func.count()).select_from(e).where(e.c.flujo == flujo)).scalar_one()
    assert despues.eventos == antes.eventos == en_base
    assert despues.get("asistencia", f"{f.isoformat()}|{gente[0].nc}|3") == "5"


def test_matriz_se_arrastra():
    gs = gs_prueba()
    cat = catalogo.cargar()

    j8 = almacen.Journal(TABLERO, 2026, 8, gs)
    a8 = Asistencia(TABLERO, 2026, 8, cat, j8)
    assert not a8.hay_flex
    assert a8.mes_con_flex_anterior() == (2026, 7)
    r = a8.resumen_flex_de(2026, 7)
    assert r["calificaciones"] > 0 and r["personas"] > 0
    copiadas = a8.copiar_flex_desde(2026, 7)
    assert copiadas == r["calificaciones"] and a8.hay_flex

    j9 = almacen.Journal(TABLERO, 2026, 9, gs)
    a9 = Asistencia(TABLERO, 2026, 9, cat, j9)
    gente = [c for c in a9.plantilla() if not c.es_gs]
    a9.fijar_flex(gente[0].nc, 1, 4)
    a9.copiar_flex_desde(2026, 7)
    assert a9.nivel_flex(gente[0].nc, 1) == 4, "traer el mes anterior NO pisa lo capturado"

    a7 = Asistencia(TABLERO, 2026, 7, cat, almacen.Journal(TABLERO, 2026, 7, gs))
    assert a7.hay_flex, "el mes de origen queda intacto"
    j8.flush()


def test_catalogos_de_planta():
    from tableros.core import catalogos_fijos

    catalogos_fijos.recargar()
    assert "RG1_3T" in catalogos_fijos.reglas()
    assert catalogos_fijos.banda_de("6332620") == "LINE SECTION 01,02"
    assert catalogos_fijos.uo_de("6332620") == "M/G-MA1.2"
    assert catalogos_fijos.banda_de("999") == ""
    assert all(c["cc"] in {x["cc"] for x in catalogos_fijos.centros()}
               for c in catalogos_fijos.centros_de("M/G-MA4"))
    assert set(catalogos_fijos.unidades()) == {c["uo"] for c in catalogos_fijos.centros()}


def test_grupos_basura_fuera():
    assert catalogo.grupo_valido("2110")
    for malo in ("", "TBD", "tbd", "Central", "AU436", "  "):
        assert not catalogo.grupo_valido(malo), f"«{malo}» no es un grupo"
    cat = catalogo.cargar()
    assert all(catalogo.grupo_valido(t.grupo) for t in cat.tableros.values())
    assert "TBD_RG1_3T" not in cat.tableros, "el renglón basura de la semilla no entra"


def test_admins_de_configuracion():
    from tableros.core import registro

    admins = auth.admins()
    assert len(admins) == 3
    for a in admins:
        u = auth.autenticar(a["nc"], PINES_ADMIN[a["nc"]])
        assert u is not None and u.rol == "ADMIN", a["nc"]
    assert auth.autenticar(admins[0]["nc"], "000000") is None
    assert registro.existe_admin()

    ok, msg = registro.crear_admin("OTRO MAS", "123456")
    assert not ok and "no se pueden crear" in msg
    admin = auth.autenticar(admins[0]["nc"], PINES_ADMIN[admins[0]["nc"]])
    ok, msg = registro.baja_cuenta(admins[1]["nc"], "Prueba de baja", admin)
    assert not ok and "no se pueden dar de baja" in msg

    ncs = {u["nc"] for u in auth.listar_usuarios()}
    assert all(a["nc"] in ncs for a in admins)
    filas = {c["nc"]: c for c in registro.listar_cuentas()}
    assert all(filas[a["nc"]]["origen"] == "incrustada" for a in admins)


def test_candado_del_dia():
    from tableros.core import auditoria, candado

    gs = auth.Usuario(nc="404719", nombre="PORTAVOZ", rol="GS", alcance=[TABLERO])
    gl = auth.Usuario(nc="403069", nombre="LIDER", rol="GL", alcance=["2110"])
    hoy = dt.date(2026, 7, 20)

    libre, _ = candado.evaluar(gs, hoy, ocupada=True, hoy=hoy)
    assert libre, "el día en curso se captura y se corrige sin permiso"
    libre, razon = candado.evaluar(gs, hoy - dt.timedelta(days=1), ocupada=True, hoy=hoy)
    assert not libre and "autorice" in razon, "lo capturado AYER ya es de solo lectura"
    libre, _ = candado.evaluar(gs, hoy - dt.timedelta(days=1), ocupada=False, hoy=hoy)
    assert libre, "un cuadrante VACÍO de ayer sí se puede llenar"

    limite = hoy - dt.timedelta(days=candado.DIAS_GRACIA_VACIO)
    libre, _ = candado.evaluar(gs, limite, ocupada=False, hoy=hoy)
    assert libre
    libre, razon = candado.evaluar(gs, limite - dt.timedelta(days=1), ocupada=False, hoy=hoy)
    assert not libre and razon, "al octavo día, ni los huecos"
    libre, _ = candado.evaluar(gl, hoy - dt.timedelta(days=30), ocupada=True, hoy=hoy)
    assert libre, "un GL no pasa por el candado: el candado ES pedirle permiso"

    t = catalogo.cargar().tablero(TABLERO)
    quienes = candado.autorizadores(t)
    assert quienes and all(q["rol"] in candado.ROLES_AUTORIZAN for q in quienes)
    assert not any(q["rol"] == "GS" for q in quienes)

    u, _ = candado.verificar("900001", "900001", t)
    assert u is not None and u.rol == "FAL", "el gerente autoriza con su propio PIN"
    u, msg = candado.verificar("900001", "000000", t)
    assert u is None and msg
    u, msg = candado.verificar("403069", "5150", t)
    assert u is None and "líder de grupo" in msg, "un portavoz no autoriza"

    j = almacen.Journal(TABLERO, 2026, 7, gs)
    a = Asistencia(TABLERO, 2026, 7, catalogo.cargar(), j)
    a.fijar(dt.date(2026, 7, 3), "404719", 1, Marca(Tipo.SOPORTE),
            "Correccion tardia", autorizado_por=candado.firma(gl))
    j.flush()
    ev = almacen.reconstruir(TABLERO, 2026, 7).autor("asistencia", "2026-07-03|404719|1")
    assert ev is not None and ev.autorizado_por == "Lider (GL)"
    assert ev.usuario_nc == "404719", "firmado por quien tecleó, no por quien autorizó"

    hoy_real = dt.date.today()
    fila = next((f for f in auditoria.filas(TABLERO, 2026, catalogo.cargar(), hoy_real.month)
                 if f["autorizado_por"]), None)
    assert fila is not None, "la auditoría lo publica en su propia columna"


def test_procedencia_del_apoyo():
    from tableros.core.catalogo import EXTERNO, OTRO_GRUPO

    gs = auth.Usuario(nc="404719", nombre="PORTAVOZ", rol="GS", alcance=[TABLERO])
    l1 = administracion.siguiente_letra(TABLERO, EXTERNO)
    assert l1.startswith("EXTERN")
    l2 = administracion.siguiente_letra(TABLERO, OTRO_GRUPO)
    assert l2.startswith("OE")

    administracion.alta_colaborador(gs, TABLERO, "990001", "APOYO EXTERIOR UNO", l1,
                                    dt.date(2026, 7, 1), procedencia=EXTERNO,
                                    motivo="Prueba", hasta=dt.date(2026, 7, 31))
    administracion.alta_colaborador(gs, TABLERO, "990002", "VIENE DEL 1120", l2,
                                    dt.date(2026, 7, 1), procedencia=OTRO_GRUPO,
                                    grupo_origen="1120", motivo="Prueba")
    assert administracion.siguiente_letra(TABLERO, EXTERNO) != l1, "no se reutiliza"

    cat = catalogo.recargar()
    pl = {c.nc: c for c in cat.plantilla(TABLERO, dt.date(2026, 7, 15))}
    assert pl["990001"].es_apoyo and not pl["990001"].es_del_grupo
    assert pl["990002"].grupo_origen == "1120"
    assert pl["990001"].vigente_hasta == "2026-07-31"
    alguien = next(c for c in cat.plantilla(TABLERO, dt.date(2026, 7, 15)) if c.es_del_grupo)
    assert alguien.procedencia_texto == "Pertenece a este grupo"
    assert all(c.nc != "990001" for c in cat.plantilla(TABLERO, dt.date(2026, 8, 15)))
    assert any(c.nc == "990001" for c in cat.plantilla_historica(TABLERO))


def test_dos_en_un_puesto_solo_con_apoyo():
    gs = auth.Usuario(nc="404719", nombre="PORTAVOZ", rol="GS", alcance=[TABLERO])
    j = almacen.Journal(TABLERO, 2026, 9, gs)
    a = Asistencia(TABLERO, 2026, 9, catalogo.recargar(), j)
    f = dt.date(2026, 9, 24)

    propios = [c.nc for c in a.plantilla(f) if c.es_del_grupo][:2]
    for nc in propios:
        a.fijar(f, nc, 1, Marca(Tipo.PUESTO, 1))
    titulo = "Dos personas del grupo en el mismo puesto"
    assert any(al.titulo == titulo and al.nivel is Nivel.BLOQUEO for al in a.validar_dia(f))

    a.fijar(f, propios[1], 1, Marca())
    administracion.alta_colaborador(
        gs, TABLERO, "990003", "REFUERZO DE SEPTIEMBRE",
        administracion.siguiente_letra(TABLERO, "otro_grupo"),
        dt.date(2026, 9, 1), procedencia="otro_grupo", grupo_origen="1130", motivo="Prueba")
    a2 = Asistencia(TABLERO, 2026, 9, catalogo.recargar(), j)
    a2.fijar(f, propios[0], 1, Marca(Tipo.PUESTO, 1))
    a2.fijar(f, "990003", 1, Marca(Tipo.PUESTO, 1))
    assert not any(al.titulo == titulo for al in a2.validar_dia(f)), \
        "uno del grupo más un refuerzo: eso es apoyo, no error"
    j.flush()

    pl = {c.nc: c for c in catalogo.cargar().plantilla(TABLERO, f)}
    assert pl["990003"].es_apoyo and pl[propios[0]].es_del_grupo


def test_puestos_continuos():
    gs = auth.Usuario(nc="404719", nombre="PORTAVOZ", rol="GS", alcance=[TABLERO])
    hoy = dt.date(2026, 10, 1)

    activos = sorted(p.num for p in catalogo.recargar().puestos(TABLERO, hoy))
    assert activos == list(range(1, len(activos) + 1))
    assert administracion.siguiente_num_puesto(TABLERO, hoy) == len(activos) + 1

    hueco = activos[len(activos) // 2]
    administracion.retirar_puesto(gs, TABLERO, hueco, hoy - dt.timedelta(days=1), "Prueba")
    assert administracion.siguiente_num_puesto(TABLERO, hoy) == hueco

    administracion.alta_puesto(gs, TABLERO, hueco, "PUESTO QUE TAPA EL HUECO", hoy, "Prueba")
    ahora = sorted(p.num for p in catalogo.recargar().puestos(TABLERO, hoy))
    assert ahora == list(range(1, len(ahora) + 1))

    antes = catalogo.cargar().puesto_desc(TABLERO, hueco, dt.date(2026, 7, 15))
    assert antes != "PUESTO QUE TAPA EL HUECO"
    assert catalogo.cargar().puesto_desc(TABLERO, hueco, hoy) == "PUESTO QUE TAPA EL HUECO"


def test_horizonte_del_calendario():
    assert dominio.anios_del_calendario() == [2026, 2027, 2028, 2029, 2030]
    hoy = dt.date(2026, 8, 3)
    assert dominio.mes_capturable(2026, 7, hoy) and dominio.mes_capturable(2026, 8, hoy)
    assert not dominio.mes_capturable(2026, 9, hoy)
    assert not dominio.mes_capturable(2025, 12, hoy)
    meses = dominio.meses_capturables(hoy)
    assert meses[0] == (2026, 8) and meses[-1] == (2026, 1) and len(meses) == 8


def test_prestado_dice_a_donde():
    m = parse_marca("P1120")
    assert m.tipo is Tipo.PRESTADO and m.grupo == "1120"
    assert str(m) == "P1120"
    assert m.descripcion == "Prestado al grupo 1120"
    viejo = parse_marca("P")
    assert viejo.tipo is Tipo.PRESTADO and viejo.grupo == "" and str(viejo) == "P"

    gs = auth.Usuario(nc="404719", nombre="PORTAVOZ", rol="GS", alcance=[TABLERO])
    j = almacen.Journal(TABLERO, 2026, 11, gs)
    a = Asistencia(TABLERO, 2026, 11, catalogo.cargar(), j)
    f = dt.date(2026, 11, 9)
    nc = a.plantilla(f)[0].nc
    a.fijar(f, nc, 1, Marca(Tipo.PRESTADO, grupo="1130"))
    j.flush()

    b = Asistencia(TABLERO, 2026, 11, catalogo.cargar(), almacen.Journal(TABLERO, 2026, 11, gs))
    assert b.marca(f, nc, 1) == Marca(Tipo.PRESTADO, grupo="1130"), "el destino sobrevive"


def test_geometria_de_la_linea():
    from tableros.core.ciclos import LADOS, PUESTOS_POR_COLUMNA, Distribucion

    assert PUESTOS_POR_COLUMNA == 6
    gs = auth.Usuario(nc="404719", nombre="PORTAVOZ", rol="GS", alcance=[TABLERO])
    d = Distribucion(TABLERO, catalogo.cargar(), almacen.Journal(TABLERO, 2026, 7, gs))
    assert d.casillas_libres(99) and len(d.casillas_libres(99)) == PUESTOS_POR_COLUMNA
    for col in d.rejilla().values():
        for (fila, lado), pos in col.items():
            assert 1 <= fila <= 3 and lado in LADOS and pos.lado_nombre in ("Izquierda", "Derecha")


def test_log_dice_quien_autorizo():
    from tableros.core.auditoria import Movimiento

    base = dict(ts="2026-07-01T10:00:00", pc="X", entidad="asistencia", tablero=TABLERO,
                clave="k", valor="1", anterior="", motivo="", origen="")
    solo = Movimiento(usuario_nc="1", usuario_nombre="COLABORADOR DEMO 01", rol="GS", **base)
    assert solo.usuario_texto == "COLABORADOR DEMO 01"

    con = Movimiento(usuario_nc="1", usuario_nombre="COLABORADOR DEMO 01", rol="GS",
                     autorizado_por="COLABORADOR DEMO 06 (GL)", **base)
    assert con.usuario_texto == \
        "Petición de COLABORADOR DEMO 01 (GS) con apoyo de COLABORADOR DEMO 06 (GL)"

    jefe = Movimiento(usuario_nc="2", usuario_nombre="COLABORADOR DEMO 06", rol="GL", **base)
    assert jefe.usuario_texto == "COLABORADOR DEMO 06"


def test_un_portavoz_de_la_semilla_cubre_su_tablero():
    """
    Las cuentas no vienen de un solo sitio, y «¿quién cubre este tablero?»
    tiene que mirarlos todos.

    Mirando solo lo creado desde la aplicación, una planta recién importada
    —donde TODAS las cuentas vienen de la semilla de RH— reportaba sus 154
    tableros como huérfanos: el panel enseñaba el nombre del portavoz y, dos
    renglones más arriba, que nadie podía capturar ahí.
    """
    from tableros.core import auth, registro

    de_la_app = set(registro.usuarios_registrados(incluir_bajas=True))
    semilla = {nc for nc, d in auth.fichas_activas().items()
               if d["rol"] == "GS" and nc not in de_la_app}
    assert semilla, "la semilla de pruebas trae portavoces"

    quien = registro.portavoz_de(TABLERO)
    assert quien is not None, "y ninguno se creó desde la app: el caso que falló"
    assert quien["nc"] in semilla
    assert TABLERO not in registro.tableros_huerfanos()
