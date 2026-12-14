"""
Inicio del tablero: en qué está el grupo hoy.

Es la pantalla «Inicio» del escritorio (`app/src/ui/vista_inicio.py`) y
responde a una sola pregunta: **qué me falta**. No compite con el tablero de
control, que compara grupos; aquí solo va lo accionable de este grupo, y cada
pendiente trae el sitio exacto donde se arregla.

Seis cifras y una lista. Todo se calcula de lo ya capturado: abrir esta
pantalla no escribe nada ni deja rastro, igual que consultar un mes cerrado.

Dos cosas que el escritorio no hacía:

  · Mira el mes anterior mientras siga abierto. El día 3 de octubre, los
    huecos de septiembre todavía se pueden llenar —y dentro de unos días ya
    no—; enseñar solo octubre los escondería justo cuando aún tienen arreglo.
  · «Hoy» sale del reloj del servidor, nunca del equipo.
"""
from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, Request

from ..core import almacen, auth, catalogo, cinco_s, contramedidas, dominio, rutina
from ..core.asistencia import Asistencia
from ..core.catalogo import Tablero
from ..core.dominio import NIVEL_MINIMO_TITULAR
from ..core.metas import NUM_METAS, Metas
from . import modelos
from .base import a_tablero, exigir_cabecera, sesion_activa, tablero_visible
from .indicadores import huecos

router = APIRouter(prefix="/api/tableros/{tablero_id}/inicio", tags=["inicio"],
                   dependencies=[Depends(exigir_cabecera)])

# Umbral de «va bien». El mismo en todo el tablero, para que un verde
# signifique lo mismo en todas las pantallas.
OBJETIVO = 90

# Cuántos pendientes de cada tipo se listan. Más no se leen: se dice cuántos
# quedan y el formato enseña el resto. Los días de asistencia no llevan tope:
# se enseñan como fechas juntas, y un mes entero cabe en dos renglones.
TOPE_POR_TIPO = 8
SIN_TOPE = 10_000


# El nombre corto de cada lista, para el renglón del pendiente.
CORTO_CM = {"rutina": "RUTINA", "metas": "metas", "cincos": "5S"}


class _Pendientes:
    """La lista que se enseña, recortada por tipo, y cuántos había de verdad."""

    def __init__(self) -> None:
        self.items: list[modelos.PendienteInicio] = []
        self.total = 0

    def agregar(self, nuevos: list[modelos.PendienteInicio],
                tope: int = TOPE_POR_TIPO) -> None:
        self.total += len(nuevos)
        self.items.extend(nuevos[:tope])


def _dia(d: dt.date) -> str:
    return f"{d.day}/{d.month:02d} ({dominio.DIAS_CORTOS[d.weekday()]})"


def _asistencia(t: Tablero, u: auth.Usuario, a: Asistencia, hoy: dt.date,
                pendientes: _Pendientes) -> modelos.CifraInicio:
    vacios, incompletos = huecos(a, hoy)

    # El mes anterior, mientras todavía se pueda corregir.
    anterior = (hoy.replace(day=1) - dt.timedelta(days=1))
    del_anterior = 0
    if not auth.mes_cerrado(anterior.year, anterior.month, hoy):
        previo = Asistencia(t.tablero_id, anterior.year, anterior.month,
                            catalogo.cargar(),
                            almacen.Journal(t.tablero_id, anterior.year,
                                            anterior.month, u))
        v, i = huecos(previo, anterior)
        del_anterior = len(v) + len(i)
        vacios = v + vacios
        incompletos = i + incompletos

    total = len(vacios) + len(incompletos)
    pendientes.agregar([modelos.PendienteInicio(
        tipo="dia_vacio", formato="Asistencia del día", tono="urgente",
        texto=f"El {_dia(d)} no tiene ninguna marca",
        destino="asistencia", periodo=d.isoformat(), dia=d) for d in vacios],
        tope=SIN_TOPE)
    pendientes.agregar([modelos.PendienteInicio(
        tipo="dia_a_medias", formato="Asistencia del día", tono="atencion",
        texto=(f"Al {_dia(d)} le falta {faltan} cuadrante por marcar"
               if faltan == 1 else
               f"Al {_dia(d)} le faltan {faltan} cuadrantes por marcar"),
        destino="asistencia", periodo=d.isoformat(), dia=d, faltan=faltan)
        for d, faltan in incompletos], tope=SIN_TOPE)

    # «Por capturar» y no «sin capturar»: la cifra junta los días en blanco y
    # los que están a medias, y la nota dice cuántos de cada uno.
    if not total:
        return modelos.CifraInicio(
            clave="asistencia", titulo="Días por capturar", valor="0",
            nota="Todos los días hábiles están capturados", tono="bien")
    nota = []
    if vacios:
        nota.append(f"{len(vacios)} sin nada capturado")
    if incompletos:
        nota.append(f"{len(incompletos)} a medias")
    texto = ", ".join(nota)
    if del_anterior:
        texto += (f"; {del_anterior} de {dominio.nombre_mes(anterior.month).lower()}, "
                  f"que todavía se puede corregir")
    return modelos.CifraInicio(
        clave="asistencia", titulo="Días por capturar", valor=str(total),
        nota=texto, tono="urgente" if vacios else "atencion")


def _contramedidas(t: Tablero, anio: int, journal: almacen.Journal,
                   pendientes: _Pendientes) -> modelos.CifraInicio:
    cat = catalogo.cargar()
    incompletas = abiertas = vencidas = 0
    lineas_incompletas: list[modelos.PendienteInicio] = []
    lineas_vencidas: list[modelos.PendienteInicio] = []
    for formato in contramedidas.FORMATOS:
        lista = contramedidas.Lista(t.tablero_id, anio, cat, journal, formato=formato)
        corto = CORTO_CM.get(formato, formato)
        for c in lista.todas():
            if not c.abierta:
                continue
            abiertas += 1
            if faltan := c.completa():
                incompletas += 1
                lineas_incompletas.append(modelos.PendienteInicio(
                    tipo="cm_incompleta", formato=f"Contramedidas · {corto}", tono="atencion",
                    texto=f"La {c.numero} está abierta y le falta " + ", ".join(faltan),
                    destino="contramedidas", periodo=str(anio), formato_cm=formato))
            if c.vencida:
                vencidas += 1
                lineas_vencidas.append(modelos.PendienteInicio(
                    tipo="cm_vencida", formato=f"Contramedidas · {corto}", tono="urgente",
                    texto=f"La {c.numero} pasó su fecha meta ({c.fecha_meta}) y sigue abierta",
                    destino="contramedidas", periodo=str(anio), formato_cm=formato))
    # Lo vencido primero: ya llegó tarde.
    pendientes.agregar(lineas_vencidas)
    pendientes.agregar(lineas_incompletas)

    if not abiertas:
        nota = "Ninguna abierta"
    else:
        nota = (f"{abiertas} abierta en total" if abiertas == 1
                else f"{abiertas} abiertas en total")
        if vencidas:
            nota += f", {vencidas} vencida" if vencidas == 1 else f", {vencidas} vencidas"
    return modelos.CifraInicio(
        clave="contramedidas", titulo="Contramedidas por completar",
        valor=str(incompletas), nota=nota,
        tono="urgente" if vencidas else "atencion" if incompletas else "bien")


def _matriz(a: Asistencia, mes: str,
            pendientes: _Pendientes) -> modelos.CifraInicio:
    """
    Qué tan cubierto está el grupo: puestos con dos o más personas
    calificadas. Un puesto que solo sabe hacer una persona es el riesgo que el
    tablero busca, no un número bonito.
    """
    puestos = [p.num for p in a.puestos()]
    if not puestos or not a.hay_flex:
        pendientes.agregar([modelos.PendienteInicio(
            tipo="puesto", formato="Matriz de habilidades", tono="atencion",
            texto="No hay ninguna calificación capturada",
            destino="matriz", periodo=mes)])
        return modelos.CifraInicio(
            clave="matriz", titulo="Matriz de habilidades", valor="—",
            nota="Todavía sin calificaciones", tono="neutro")

    gente = a.plantilla()
    fragiles: list[tuple[int, int]] = []
    for p in puestos:
        capaces = sum(1 for c in gente
                      if (n := a.nivel_flex(c.nc, p)) is not None
                      and n >= NIVEL_MINIMO_TITULAR)
        if capaces < 2:
            fragiles.append((p, capaces))

    pendientes.agregar([modelos.PendienteInicio(
        tipo="puesto", formato="Matriz de habilidades",
        tono="urgente" if not capaces else "atencion",
        texto=(f"El puesto {p} no lo puede cubrir nadie" if not capaces
               else f"El puesto {p} solo lo puede cubrir una persona"),
        destino="matriz", periodo=mes) for p, capaces in fragiles])

    cubiertos = len(puestos) - len(fragiles)
    pct = round(cubiertos * 100 / len(puestos))
    return modelos.CifraInicio(
        clave="matriz", titulo="Matriz de habilidades", valor=f"{pct} %",
        nota=f"{cubiertos} de {len(puestos)} puestos con dos o más personas calificadas",
        tono="bien" if pct >= OBJETIVO else "atencion")


def _metas(m: Metas, hoy: dt.date, mes: str,
           pendientes: _Pendientes) -> modelos.CifraInicio:
    sin_registrar = m.dias_sin_registrar(hoy)
    cumplidas = total = 0
    # Los días no laborables no entran en el denominador: un domingo sin meta
    # no es una meta incumplida.
    for numero in range(1, NUM_METAS + 1):
        c, n, _l = m.resumen_meta(numero)
        cumplidas += c
        total += c + n
    c, n, _l = m.resumen_seguridad()
    cumplidas += c
    total += c + n

    if sin_registrar:
        pendientes.agregar([modelos.PendienteInicio(
            tipo="metas", formato="Metas", tono="urgente" if sin_registrar >= 5 else "atencion",
            texto=(f"{sin_registrar} día del mes sin registrar el seguimiento"
                   if sin_registrar == 1 else
                   f"{sin_registrar} días del mes sin registrar el seguimiento"),
            destino="metas", periodo=mes)])

    if not total:
        return modelos.CifraInicio(
            clave="metas", titulo="Metas del mes", valor="—",
            nota="Todavía sin seguimientos", tono="neutro")
    pct = round(cumplidas * 100 / total)
    return modelos.CifraInicio(
        clave="metas", titulo="Metas del mes", valor=f"{pct} %",
        nota=f"{cumplidas} de {total} seguimientos cumplidos",
        tono="bien" if pct >= OBJETIVO else "atencion")


def _porcentaje(clave: str, titulo: str, promedio: float | None,
                dias: int, participio: str) -> modelos.CifraInicio:
    """Una evaluación: su promedio del mes, o «—» si todavía no hay ninguna."""
    if promedio is None:
        return modelos.CifraInicio(clave=clave, titulo=titulo, valor="—",
                                   nota=f"Ningún día {participio} todavía",
                                   tono="neutro")
    nota = (f"1 día {participio}" if dias == 1
            else f"{dias} días {participio}s")
    return modelos.CifraInicio(
        clave=clave, titulo=titulo, valor=f"{promedio:.0f} %", nota=nota,
        tono="bien" if promedio >= OBJETIVO else "atencion")


def _evaluaciones(h: rutina.Rutina, c5: cinco_s.CincoS, mes: str,
                  pendientes: _Pendientes) -> list[modelos.CifraInicio]:
    """
    RUTINA y 5S, cada una con su cifra.

    El escritorio las juntaba en una tarjeta con el color de la peor, y eso
    escondía cuál de las dos iba mal: «RUTINA 8 % · 5S 98 %» en ámbar dice «algo
    falla» sin decir qué.
    """
    pendientes.agregar([modelos.PendienteInicio(
        tipo="rutina", formato="Evaluación de rutina", tono="urgente",
        texto=(f"El punto {punto} del {_dia(fecha)} salió no conforme "
               f"y no tiene contramedida"),
        destino="rutina", periodo=mes, dia=fecha) for fecha, punto in h.sin_contramedida()])
    pendientes.agregar([modelos.PendienteInicio(
        tipo="cincos", formato="Evaluación 5S", tono="urgente",
        texto=(f"La categoría {cat}, punto {item} del {_dia(fecha)} no cumple "
               f"y le falta el número de contramedida"),
        destino="cincos", periodo=mes, dia=fecha)
        for fecha, cat, item in c5.pendientes_sin_contramedida()])

    return [
        _porcentaje("rutina", "Evaluación de rutina", h.promedio(),
                    len(h.dias_evaluados()), "evaluado"),
        _porcentaje("cincos", "Evaluación 5S", c5.promedio(),
                    len(c5.dias_revisados()), "revisado"),
    ]


def _hoy(a: Asistencia, hoy: dt.date) -> modelos.HoyInicio:
    plantilla = a.plantilla(hoy)
    habil = bool(plantilla) and not dominio.es_domingo(hoy)
    vacios = (sum(1 for c in plantilla for q in dominio.CUADRANTES
                  if a.marca(hoy, c.nc, q).vacia) if habil else 0)
    if not habil:
        estado = "capturado"
    elif not a.dia_capturado(hoy):
        estado = "sin_capturar"
    elif vacios:
        estado = "a_medias"
    else:
        estado = "capturado"
    return modelos.HoyInicio(fecha=hoy, habil=habil, turno=a.turno_de(hoy) or "",
                             colaboradores=len(plantilla), estado=estado,
                             cuadrantes_vacios=vacios)


@router.get("")
def ver_inicio(tablero_id: str, request: Request) -> modelos.Inicio:
    with sesion_activa(request) as u:
        t: Tablero = tablero_visible(u, tablero_id)
        hoy = dt.date.today()
        anio, numero = hoy.year, hoy.month
        mes = f"{anio}-{numero:02d}"
        cat = catalogo.cargar()
        journal = almacen.Journal(t.tablero_id, anio, numero, u)
        a = Asistencia(t.tablero_id, anio, numero, cat, journal)

        pendientes = _Pendientes()
        # La asistencia va primero porque es lo que se captura todos los días
        # y lo que primero se queda atrás.
        cifras = [
            _asistencia(t, u, a, hoy, pendientes),
            _contramedidas(t, anio, journal, pendientes),
            _matriz(a, mes, pendientes),
            _metas(Metas(t.tablero_id, anio, numero, cat, journal), hoy, mes, pendientes),
            *_evaluaciones(rutina.Rutina(t.tablero_id, anio, numero, cat, journal),
                           cinco_s.CincoS(t.tablero_id, anio, numero, cat, journal),
                           mes, pendientes),
        ]
        # Dentro de la lista, lo urgente arriba; el orden por formato se
        # conserva dentro de cada tono (el ordenamiento es estable).
        lista = sorted(pendientes.items, key=lambda p: p.tono != "urgente")
        return modelos.Inicio(
            tablero=a_tablero(t), mes=mes,
            mes_texto=f"{dominio.nombre_mes(numero)} {anio}",
            hoy=_hoy(a, hoy), cifras=cifras,
            pendientes=lista, pendientes_total=pendientes.total)
