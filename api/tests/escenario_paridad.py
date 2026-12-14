"""Identical synthetic workflow for the reference and migrated domain."""
from __future__ import annotations

import datetime as dt
import importlib


def capturar(paquete: str) -> dict:
    if paquete not in {"src.core", "tableros.core"}:
        raise ValueError("Unknown verification domain")

    def modulo(nombre: str):
        return importlib.import_module(f"{paquete}.{nombre}")

    almacen, auth, catalogo = (modulo(n) for n in ("almacen", "auth", "catalogo"))
    asistencia, dominio = modulo("asistencia"), modulo("dominio")
    metas, rutina, cinco_s = (modulo(n) for n in ("metas", "rutina", "cinco_s"))
    contramedidas = modulo("contramedidas")
    tablero = "2110_RG3_3T"
    cat = catalogo.cargar()
    usuario = auth.Usuario("403069", "GS PARIDAD SINTETICA", "GS", [tablero])
    fecha = dt.date(2026, 7, 15)

    def journal(mes=7):
        return almacen.Journal(tablero, 2026, mes, usuario)

    j = journal()
    a = asistencia.Asistencia(tablero, 2026, 7, cat, j)
    a.fijar_turno("3")
    for nc, cuadrante, texto in (("410000", 1, "5"), ("410000", 2, "E5"),
                                 ("410001", 3, "CAP"), ("410002", 4, "AJ")):
        a.fijar(fecha, nc, cuadrante, dominio.parse_marca(texto))
    a.fijar_flex("410000", 5, 3)
    a.fijar_flex("410001", 5, 2)
    a.fijar_cobertura("410000", "2220", True)
    j.flush()
    a = asistencia.Asistencia(tablero, 2026, 7, cat, journal())
    a.fijar(fecha, "410000", 1, dominio.parse_marca("5"))
    reintento = a.journal.pendientes
    ja = journal(8)
    agosto = asistencia.Asistencia(tablero, 2026, 8, cat, ja)
    copiadas = agosto.copiar_flex_desde(2026, 7)
    ja.flush()
    matriz = [[nc, p, a.nivel_flex(nc, p)]
              for nc, p in (("410000", 5), ("410001", 5))]

    jm = journal()
    m = metas.Metas(tablero, 2026, 7, cat, jm)
    m.definir_meta(2, "Meta sintetica de calidad", "Diaria")
    for dia, estado in ((1, metas.Estado.CUMPLIDA), (2, metas.Estado.CUMPLIDA),
                        (3, metas.Estado.NO_CUMPLIDA), (4, metas.Estado.NO_LABORABLE)):
        m.fijar_dia_meta(2, dt.date(2026, 7, dia), estado)
    m.fijar_semanal("revision_gl", 28, metas.Estado.CUMPLIDA)
    jm.flush()
    m = metas.Metas(tablero, 2026, 7, cat, journal())

    jh = journal()
    h = rutina.Rutina(tablero, 2026, 7, cat, jh)
    h.fijar_evaluado(fecha, "410000", 5)
    for punto in range(1, rutina.NUM_PUNTOS + 1):
        h.fijar_punto(fecha, punto, rutina.Estado.CONFORME)
    h.fijar_punto(fecha, 3, rutina.Estado.NO_CONFORME)
    h.fijar_punto(fecha, 4, rutina.Estado.NO_APLICA)
    cm = contramedidas.Lista(tablero, 2026, cat, jh)
    c = cm.abrir_desde_rutina(fecha, 3, "Hallazgo sintetico", "GS")
    h.fijar_contramedida(fecha, 3, c.numero)
    h.cerrar_dia(dt.date(2026, 7, 19), rutina.Estado.NO_LABORABLE)
    jh.flush()
    h = rutina.Rutina(tablero, 2026, 7, cat, journal())
    eh = h.evaluacion(fecha)

    j5 = journal()
    s = cinco_s.CincoS(tablero, 2026, 7, cat, j5)
    s.fijar_evaluado(fecha, "410000", 5)
    for categoria, punto in cinco_s.PUNTOS:
        s.fijar_punto(fecha, categoria, punto, cinco_s.Estado.OK)
    s.fijar_punto(fecha, 1, 2, cinco_s.Estado.NO_APLICA)
    s.fijar_punto(fecha, 3, 1, cinco_s.Estado.RESUELTO)
    s.fijar_punto(fecha, 4, 5, cinco_s.Estado.CONTRAMEDIDA, numero_cm=7)
    s.cerrar_dia(dt.date(2026, 7, 19), cinco_s.Estado.NO_LABORABLE)
    j5.flush()
    s = cinco_s.CincoS(tablero, 2026, 7, cat, journal())
    e5 = s.evaluacion(fecha)

    return {
        "attendance": {"shift": a.turno_de(fecha), "retry_events": reintento,
                       "cells": [str(a.marca(fecha, nc, q)) for nc, q in
                                 (("410000", 1), ("410000", 2), ("410001", 3), ("410002", 4))]},
        "matrix": {"ratings": matriz, "carryover_count": copiadas,
                   "carried_rating": agosto.nivel_flex("410000", 5),
                   "coverage": a.cubre_en("410000", "2220")},
        "goals": {"description": m.meta(2).descripcion,
                  "summary": list(m.resumen_meta(2)), "percent": m.cumplimiento(2),
                  "weeks": [kw for kw, _ in m.semanas]},
        "rutina": {"conforming": eh.conformes, "applicable": eh.aplicables,
                "nonconforming": eh.no_conformes, "total": eh.total_texto,
                "missing_countermeasures": len(h.sin_contramedida()),
                "closed_day": h.evaluacion(dt.date(2026, 7, 19)).total_texto},
        "5s": {"ok": e5.ok, "applicable": e5.aplicables, "percent": e5.porcentaje,
               "resolved_symbol": cinco_s.texto_casilla(s.valor(fecha, 3, 1)),
               "countermeasure_symbol": cinco_s.texto_casilla(s.valor(fecha, 4, 5)),
               "closed_day": s.evaluacion(dt.date(2026, 7, 19)).total_texto},
    }
