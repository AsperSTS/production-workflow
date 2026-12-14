"""
Datos de muestra para el frontend, sacados de la API real.

    python tests/muestras_frontend.py        (desde api/, con la base encendida)

Crea una base desechable con la semilla sintética de las pruebas, captura un
día con marcas de todos los tipos (y algunos errores a propósito para que
salgan hallazgos), y guarda lo que contesta la API en
`frontend/src/muestras/datos.json`.

La página `/muestras` del frontend (solo en desarrollo) pinta la captura con
esos datos, sin sesión. Sirve para revisar la interfaz sin tener que teclear
un PIN, y como las respuestas son las de la API de verdad, si el contrato
cambia basta con volver a generarlas. Los nombres son los de la semilla de
pruebas: no son de nadie.
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

_AQUI = Path(__file__).resolve()
sys.path[:0] = [str(_AQUI.parents[1]), str(_AQUI.parent)]

from fastapi.testclient import TestClient  # noqa: E402
from soporte import TABLERO, base_temporal  # noqa: E402

from tableros import bd  # noqa: E402
from tableros.ajustes import aplicar_zona_horaria  # noqa: E402
from tableros.core import almacen, auth, catalogo, registro  # noqa: E402
from tableros.core import avisos as avisos_nucleo  # noqa: E402
from tableros.core import contramedidas  # noqa: E402
from tableros.core.asistencia import Asistencia  # noqa: E402
from tableros.core.dominio import parse_marca  # noqa: E402
from tableros.core.cinco_s import PUNTOS as PUNTOS_5S  # noqa: E402
from tableros.core.cinco_s import CincoS  # noqa: E402
from tableros.core.cinco_s import Estado as Estado5S  # noqa: E402
from tableros.core.cinco_s import nombre_categoria, nombre_punto  # noqa: E402
from tableros.core import ciclos  # noqa: E402
from tableros.core.rutina import Estado as EstadoRutina  # noqa: E402
from tableros.core.rutina import NUM_PUNTOS, PUNTOS, Rutina  # noqa: E402
from tableros.core.metas import Estado as EstadoMeta  # noqa: E402
from tableros.core.metas import Metas  # noqa: E402

DESTINO = Path(__file__).resolve().parents[2] / "frontend" / "src" / "muestras" / "datos.json"
CABECERA = {"X-Tableros": "1"}
GS = "403069"

# Letra → número de control de la semilla (soporte.semilla).
NC = {letra: f"41{i:04d}" for i, letra in enumerate("ABCDEFGHIJKLM")}

NIVELES = {
    "A": {1: 3, 2: 2, 5: 3},
    "B": {2: 2, 3: 1, 5: 2},
    "C": {3: 2, 5: 1},
    "D": {4: 2, 6: 0},
    "E": {1: 2, 7: 4},
    "F": {8: 2, 9: 1},
    "G": {1: 1, 9: 2},
    "H": {6: 2},
    "I": {10: 2},
    "J": {2: 1, 4: 3},
    "L": {4: 2, 10: 3},
}

# Los cuatro cuadrantes de cada quien. Hay errores a propósito: B de titular
# en un puesto donde tiene nivel 1, y C de aprendiz sin tutor en C3 y C4.
MARCAS = {
    GS: ["PV", "PV", "PV", "PV"],
    "A": ["5", "5", "1", "1"],
    "B": ["2", "2", "3", "5"],
    "C": ["E5", "E5", "E5", "E5"],
    "D": ["A", "A", "A", "A"],
    "E": ["7", "7", "V", "V"],
    "F": ["CAP", "CAP", "8", "8"],
    "G": ["P1120", "P1120", "P1120", "P1120"],
    "H": ["AJ", "AJ", "6", "6"],
    "I": ["TL", "TL", "TL", "TL"],
    "J": ["KVP", "S", "4", "4"],
    "K": ["", "", "", ""],
    "L": ["4", "10", "", ""],
}


def _capturar(fecha: dt.date) -> None:
    gs = auth.Usuario(GS, "COLABORADOR DEMO 01", "GS", [TABLERO])
    a = Asistencia(TABLERO, fecha.year, fecha.month, catalogo.cargar(),
                   almacen.Journal(TABLERO, fecha.year, fecha.month, gs))
    a.fijar_turno("1")
    for letra, niveles in NIVELES.items():
        for puesto, nivel in niveles.items():
            a.fijar_flex(NC[letra], puesto, nivel)
    # La matriz también tiene sus otras dos secciones y un apoyo de fuera.
    a.fijar_grupos_cobertura(["2210", "2220", "Actividades de soporte"])
    a.fijar_cobertura(NC["A"], "2210", True)
    a.fijar_cobertura(NC["E"], "Actividades de soporte", True)
    a.alta_externo("500001", "APOYO EXTERNO PRUEBA", "1120")
    a.fijar_flex("500001", 5, 2)
    a.fijar_flex("500001", 6, 3)
    for clave, codigos in MARCAS.items():
        nc = NC.get(clave, clave)
        for q, codigo in enumerate(codigos, start=1):
            if codigo:
                a.fijar(fecha, nc, q, parse_marca(codigo))
    a.journal.flush()


def _metas(hoy: dt.date) -> None:
    """El formato de metas del mes, con su contramedida abierta."""
    gs = auth.Usuario(GS, "COLABORADOR DEMO 01", "GS", [TABLERO])
    m = Metas(TABLERO, hoy.year, hoy.month, catalogo.cargar(),
              almacen.Journal(TABLERO, hoy.year, hoy.month, gs))
    m.definir_meta(1, "Calidad — máximo 1 falla a la semana", "Diaria")
    m.definir_meta(2, "Cumplir el programa de producción del turno", "Diaria")
    m.definir_meta(3, "Cero retrabajos en la estación 5", "Diaria")

    sin_cumplir = None
    for i, d in enumerate(m.dias):
        if d > hoy:
            break
        domingo = d.weekday() == 6
        if domingo:
            estado = EstadoMeta.NO_LABORABLE
        elif i % 5 == 3:
            estado = EstadoMeta.NO_CUMPLIDA
            sin_cumplir = sin_cumplir or d
        else:
            estado = EstadoMeta.CUMPLIDA
        m.fijar_dia_meta(1, d, estado)
        m.fijar_dia_meta(2, d, EstadoMeta.NO_LABORABLE if domingo else EstadoMeta.CUMPLIDA)
        m.fijar_dia_seguridad(
            d, EstadoMeta.NO_LABORABLE if domingo else EstadoMeta.CUMPLIDA)
    for kw, _dias in m.semanas[:2]:
        m.fijar_semanal("revision_gl", kw, EstadoMeta.CUMPLIDA)
    m.fijar_semanal("reunion_equipo", m.semanas[0][0], EstadoMeta.NO_CUMPLIDA)
    m.journal.flush()

    lista = contramedidas.Lista(TABLERO, hoy.year, catalogo.cargar(), m.journal,
                                formato=contramedidas.FORMATO_METAS)
    if sin_cumplir:
        lista.abrir_desde_metas(
            sin_cumplir, "Meta 1",
            f"Meta 1: calidad — no cumplida el {sin_cumplir.day}",
            "COLABORADOR DEMO 01")
    manual = contramedidas.Contramedida(
        numero=lista.siguiente_numero(), fecha=m.dias[0].isoformat(),
        descripcion="Falta de material en la línea a media mañana",
        hallado_por="COLABORADOR DEMO 01",
        accion_correctiva="Revisar el surtido con logística al inicio del turno",
        responsable="LIDER DE GRUPO PRUEBA",
        fecha_meta=(hoy + dt.timedelta(days=5)).isoformat(), estatus=2)
    lista.guardar(manual, "Registro manual")


def _rutina(hoy: dt.date) -> None:
    """
    La evaluación del mes: días conformes, un día cerrado y dos puntos no
    conformes, uno con contramedida y otro sin ella para que se vea el aviso.
    """
    gs = auth.Usuario(GS, "COLABORADOR DEMO 01", "GS", [TABLERO])
    h = Rutina(TABLERO, hoy.year, hoy.month, catalogo.cargar(),
            almacen.Journal(TABLERO, hoy.year, hoy.month, gs))
    con_medida = None
    for i, d in enumerate(h.dias):
        if d > hoy:
            break
        if d.weekday() == 6:
            h.cerrar_dia(d, EstadoRutina.NO_LABORABLE)
            continue
        h.fijar_evaluado(d, NC["ABCDE"[i % 5]], 1 + i % 4)
        for punto in range(1, NUM_PUNTOS + 1):
            h.fijar_punto(d, punto, EstadoRutina.CONFORME)
        if i % 7 == 2:
            h.fijar_punto(d, 5, EstadoRutina.NO_CONFORME)
            con_medida = con_medida or (d, 5)
        elif i % 7 == 5:
            h.fijar_punto(d, 3, EstadoRutina.NO_APLICA)
    # El último día laborable deja un punto no conforme SIN contramedida.
    ultimo = max(d for d in h.dias if d <= hoy and d.weekday() != 6)
    h.fijar_punto(ultimo, 8, EstadoRutina.NO_CONFORME)
    for kw, _dias in h.semanas[:1]:
        h.fijar_revision_gl(kw, "Lider De Grupo Prueba")
    h.journal.flush()

    if con_medida:
        fecha, punto = con_medida
        lista = contramedidas.Lista(TABLERO, hoy.year, catalogo.cargar(), h.journal,
                                    formato=contramedidas.FORMATO_RUTINA)
        c = lista.abrir_desde_rutina(
            fecha, punto, f"{PUNTOS[punto][0]} — no conforme el {fecha.day}",
            "COLABORADOR DEMO 01")
        h.fijar_contramedida(fecha, punto, c.numero)
        h.journal.flush()


def _cincos(hoy: dt.date) -> None:
    """
    La hoja de 5S del mes: días con casi todo conforme, uno resuelto en el
    momento, uno con contramedida y otro pendiente, para ver los dos sabores.
    """
    gs = auth.Usuario(GS, "COLABORADOR DEMO 01", "GS", [TABLERO])
    c5 = CincoS(TABLERO, hoy.year, hoy.month, catalogo.cargar(),
                almacen.Journal(TABLERO, hoy.year, hoy.month, gs))
    con_medida = None
    for i, d in enumerate(c5.dias):
        if d > hoy:
            break
        if d.weekday() == 6:
            c5.cerrar_dia(d, Estado5S.NO_LABORABLE)
            continue
        c5.fijar_evaluado(d, NC["ABCDE"[i % 5]], 1 + i % 4)
        for cat, item in PUNTOS_5S:
            c5.fijar_punto(d, cat, item, Estado5S.OK)
        # Dos puntos que no aplican a este puesto y uno resuelto al momento.
        c5.fijar_punto(d, 6, 4, Estado5S.NO_APLICA)
        c5.fijar_punto(d, 7, 3, Estado5S.NO_APLICA)
        if i % 4 == 1:
            c5.fijar_punto(d, 4, 1, Estado5S.RESUELTO)
        if i % 6 == 3:
            c5.fijar_punto(d, 3, 1, Estado5S.CONTRAMEDIDA)
            con_medida = con_medida or (d, 3, 1)
    # El último día laborable deja uno pendiente, sin número todavía.
    ultimo = max(d for d in c5.dias if d <= hoy and d.weekday() != 6)
    c5.fijar_punto(ultimo, 2, 2, Estado5S.CONTRAMEDIDA)
    for kw, _dias in c5.semanas[:1]:
        c5.fijar_revision_gl(kw, "Lider De Grupo Prueba")
    c5.journal.flush()

    if con_medida:
        fecha, cat, item = con_medida
        lista = contramedidas.Lista(TABLERO, hoy.year, catalogo.cargar(), c5.journal,
                                    formato=contramedidas.FORMATO_5S)
        c = lista.abrir_desde_5s(
            fecha, cat, item,
            f"5S · {nombre_categoria(cat)}: {nombre_punto(cat, item)} — no cumple "
            f"el {fecha.day}", "COLABORADOR DEMO 01")
        c5.fijar_punto(fecha, cat, item, Estado5S.CONTRAMEDIDA, c.numero)
        c5.journal.flush()


def _avisos(hoy: dt.date) -> None:
    """Tres avisos: uno completo y reciente, uno a medias y uno retirado."""
    gs = auth.Usuario(GS, "COLABORADOR DEMO 01", "GS", [TABLERO])
    journal = almacen.Journal(TABLERO, hoy.year, hoy.month, gs)
    lista = avisos_nucleo.ListaAvisos(TABLERO, hoy.year, catalogo.cargar(), journal)

    uno = lista.nuevo(hoy)
    uno.puesto = "Puesto 3 — atornillado de puerta trasera"
    uno.descripcion = ("Cambia el par de apriete de 22 a 25 Nm por modificación "
                       "de la pieza")
    uno.informacion = "Instrucción de trabajo IT-4M42-118, rev. 3"
    uno.contacto = "Ingeniería de proceso, ext. 4412"
    lista.guardar(uno, "Aviso de cambio nuevo")

    dos = lista.nuevo(hoy)
    dos.puesto = "Puesto 7"
    dos.descripcion = "Se mueve el carro de herramienta al lado opuesto"
    lista.guardar(dos, "Aviso de cambio nuevo")

    tres = lista.nuevo(hoy - dt.timedelta(days=9) if hoy.day > 9 else hoy)
    tres.puesto = "Puesto 10 — prueba de estanqueidad"
    tres.descripcion = "Se adelanta el ciclo de la prueba 15 segundos"
    tres.contacto = "Mantenimiento, ext. 4490"
    lista.guardar(tres, "Aviso de cambio nuevo")
    lista.eliminar(tres.numero, "El cambio se canceló en planta")


def _auditoria_completa(pedir, base: str, anio: int) -> dict:
    """
    Varias páginas de auditoría en una sola muestra.

    La API pagina de cien en cien, pero el simulador filtra sobre lo que tiene:
    con una sola página, filtrar por «metas» dejaba la pantalla vacía y parecía
    un fallo de la interfaz en vez del final de la muestra.
    """
    primera = pedir(f"{base}/auditoria/{anio}")
    movimientos = list(primera["movimientos"])
    while len(movimientos) < 400 and len(movimientos) < primera["encontrados"]:
        pagina = pedir(f"{base}/auditoria/{anio}?desde={len(movimientos)}")
        if not pagina["movimientos"]:
            break
        movimientos.extend(pagina["movimientos"])
    return {**primera, "movimientos": movimientos}


def _linea(hoy: dt.date) -> None:
    """La planta de la línea: una columna por cada dos puestos, ya colocados."""
    gs = auth.Usuario(GS, "COLABORADOR DEMO 01", "GS", [TABLERO])
    journal = almacen.Journal(TABLERO, hoy.year, hoy.month, gs)
    d = ciclos.Distribucion(TABLERO, catalogo.cargar(), journal)
    d.sembrar_desde_puestos(201, "Línea sembrada desde los puestos")


def main() -> int:
    aplicar_zona_horaria()
    hoy = dt.date.today()
    ayer = hoy - dt.timedelta(days=1)
    with base_temporal():
        from tableros.api.app import crear_app

        with bd.unidad_de_trabajo(origen="MUESTRAS"):
            ok, mensaje = registro.crear_cuenta(registro.SolicitudCuenta(
                nc="990010", nombre="LIDER DE GRUPO PRUEBA", rol="GL", alcance=["2110"]),
                "246810")
            assert ok, mensaje
            # Los otros dos turnos del grupo 2110 y un gerente que ve los dos
            # centros de costos: así `/muestras?como=gerente` enseña lo que ve
            # un FAL, con un mismo grupo en sus tres reglas de trabajo.
            for regla in ("RG1_3T", "RG2_3T"):
                ok, mensaje = registro.crear_tablero(registro.SolicitudTablero(
                    grupo="2110", regla=regla, cc="6332600", uo="M/G-MA1.2",
                    banda="BA 1", gl="COLABORADOR DEMO 02"), creado_por="MUESTRAS")
                assert ok, mensaje
            ok, mensaje = registro.crear_cuenta(registro.SolicitudCuenta(
                nc="990030", nombre="GERENTE DE PRUEBA", rol="FAL",
                alcance=["6332600", "6332620"]), "135790")
            assert ok, mensaje
            _capturar(hoy)
            _metas(hoy)
            _rutina(hoy)
            _cincos(hoy)
            _avisos(hoy)
            _linea(hoy)
            if (ayer.year, ayer.month) == (hoy.year, hoy.month):
                _capturar(ayer)

        c = TestClient(crear_app())
        r = c.post("/api/sesion", json={"nc": GS, "pin": "3069"}, headers=CABECERA)
        assert r.status_code == 200, r.text
        r = c.post("/api/sesion/pin", json={"pin_actual": "3069", "pin_nuevo": "7788"},
                   headers=CABECERA)
        assert r.status_code == 200, r.text

        gl = TestClient(crear_app())
        assert gl.post("/api/sesion", json={"nc": "990010", "pin": "246810"},
                       headers=CABECERA).status_code == 200

        gerente = TestClient(crear_app())
        assert gerente.post("/api/sesion", json={"nc": "990030", "pin": "135790"},
                            headers=CABECERA).status_code == 200

        def pedir_gerente(ruta: str):
            respuesta = gerente.get(ruta)
            assert respuesta.status_code == 200, (ruta, respuesta.text)
            return respuesta.json()

        def pedir_gl(ruta: str):
            """Lo que solo ve un supervisor, con la cuenta de líder de prueba."""
            respuesta = gl.get(ruta)
            assert respuesta.status_code == 200, (ruta, respuesta.text)
            return respuesta.json()

        def pedir(ruta: str):
            respuesta = c.get(ruta)
            assert respuesta.status_code == 200, (ruta, respuesta.text)
            return respuesta.json()

        base = f"/api/tableros/{TABLERO}"
        datos = {
            "generado": hoy.isoformat(),
            "usuario": pedir("/api/sesion"),
            "usuarioGerente": pedir_gerente("/api/sesion"),
            "tablerosGerente": pedir_gerente("/api/tableros"),
            "tablero": pedir(base),
            "dias": {
                hoy.isoformat(): pedir(f"{base}/asistencia/{hoy.isoformat()}"),
                ayer.isoformat(): pedir(f"{base}/asistencia/{ayer.isoformat()}"),
            },
            "matriz": pedir(f"{base}/matriz/{hoy:%Y-%m}"),
            "metasFormato": pedir(f"{base}/metas/{hoy:%Y-%m}"),
            "rutina": pedir(f"{base}/rutina/{hoy:%Y-%m}"),
            "cincos": pedir(f"{base}/cincos/{hoy:%Y-%m}"),
            "avisos": pedir(f"{base}/avisos/{hoy.year}"),
            "auditoria": _auditoria_completa(pedir, base, hoy.year),
            "linea": pedir(f"{base}/linea/{hoy.isoformat()}?cuadrante=1"),
            "ajustesPlantilla": pedir(f"{base}/ajustes/plantilla"),
            "ajustesPuestos": pedir(f"{base}/ajustes/puestos"),
            "planta": pedir("/api/planta"),
            "control": pedir(f"/api/control/{hoy:%Y-%m}"),
            "inicio": pedir(f"{base}/inicio"),
            # El panel solo lo ve un supervisor: la muestra entra con el GL.
            "adminCuentas": pedir_gl("/api/admin/cuentas"),
            "adminTableros": pedir_gl("/api/admin/tableros"),
            "contramedidas": pedir(f"{base}/contramedidas/{hoy.year}?formato=metas"),
            "contramedidasRutina": pedir(f"{base}/contramedidas/{hoy.year}?formato=rutina"),
            "contramedidasCincos": pedir(f"{base}/contramedidas/{hoy.year}?formato=cincos"),
            "mes": pedir(f"{base}/mes/{hoy:%Y-%m}"),
            "opciones": pedir(f"{base}/plantilla/opciones?procedencia=otro_grupo"),
            "leyenda": pedir("/api/leyenda"),
            "grupos": pedir("/api/grupos"),
            "turnos": pedir("/api/turnos"),
            "autorizadores": pedir(f"{base}/autorizadores"),
        }

    DESTINO.parent.mkdir(parents=True, exist_ok=True)
    DESTINO.write_text(json.dumps(datos, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"Muestras escritas en {DESTINO}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
