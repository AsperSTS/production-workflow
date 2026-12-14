"""
Tablero de control: el estado de los tableros a mi cargo, en una pantalla.

Sustituye al informe de Power BI, y no lo copia. El informe era un archivo que
alguien abría el lunes; esto responde a la pregunta con la que se empieza el
día: **qué tablero necesita que lo mire hoy**. Por eso cada renglón no trae
todo lo que se puede medir, sino las señales que piden una acción, ya
ordenadas por urgencia.

Los indicadores son los mismos del modelo de Power BI (`app/src/core/export_bi.py`),
calculados aquí sobre la bitácora en vez de exportarlos a un CSV:

  · presencia y ausencias del mes;
  · titulares sin la calificación mínima —el que más riesgo tiene y el que
    nadie ve hasta que pasa algo—;
  · huecos de cobertura de la línea;
  · contramedidas abiertas y vencidas de los tres formatos;
  · hallazgos de rutina y 5S que todavía no tienen contramedida;
  · días de metas sin registrar y avisos de cambio a medias.
"""
from __future__ import annotations

import datetime as dt

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from ..core import almacen, auth, avisos, catalogo, cinco_s, contramedidas, dominio, rutina
from ..core.asistencia import Asistencia
from ..core.catalogo import Tablero
from ..core.dominio import NIVEL_MINIMO_TITULAR, Tipo
from ..core.metas import Metas
from . import modelos
from .base import a_mes, exigir_cabecera, sesion_activa
from .indicadores import dias_habiles

router = APIRouter(prefix="/api/control", tags=["control"],
                   dependencies=[Depends(exigir_cabecera)])

# Lo que cuenta como ausencia, igual que en el modelo de Power BI.
AUSENCIAS = {Tipo.AUSENTE, Tipo.AUSENCIA_JUST, Tipo.VACACIONES,
             Tipo.TURNO_LIBRE, Tipo.PRESTADO}


def _senal(clave: str, texto: str, valor: int, detalle: str,
           urgente_desde: int = 1, atencion_desde: int = 1) -> modelos.SenalControl:
    tono = ("urgente" if valor >= urgente_desde
            else "atencion" if valor >= atencion_desde else "bien")
    return modelos.SenalControl(clave=clave, texto=texto, valor=valor,
                                tono=tono, detalle=detalle)


def _asistencia(a: Asistencia, dias: list[dt.date]) -> tuple[int, int, int, int]:
    """(días capturados, marcas presentes, ausencias, titulares sin calificación)."""
    capturados = presentes = ausentes = sin_calificacion = 0
    for d in dias:
        if not a.dia_capturado(d):
            continue
        capturados += 1
        for c in a.plantilla(d):
            for q in dominio.CUADRANTES:
                m = a.marca(d, c.nc, q)
                if m.vacia or m.tipo is Tipo.NO_LABORABLE:
                    continue
                if m.tipo in AUSENCIAS:
                    ausentes += 1
                else:
                    presentes += 1
                if m.tipo is Tipo.PUESTO and m.puesto is not None:
                    nivel = a.nivel_flex(c.nc, m.puesto)
                    if nivel is not None and nivel < NIVEL_MINIMO_TITULAR:
                        sin_calificacion += 1
    return capturados, presentes, ausentes, sin_calificacion


def _cobertura(a: Asistencia) -> tuple[int, int]:
    """(puestos sin nadie calificado, puestos con una sola persona)."""
    plantilla = a.plantilla()
    sin_titular = un_solo = 0
    for p in a.puestos():
        titulares = sum(1 for c in plantilla
                        if (a.nivel_flex(c.nc, p.num) or 0) >= NIVEL_MINIMO_TITULAR)
        if not titulares:
            sin_titular += 1
        elif titulares == 1:
            un_solo += 1
    return sin_titular, un_solo


def _fila(t: Tablero, anio: int, mes: int, u: auth.Usuario) -> modelos.FilaControl:
    cat = catalogo.cargar()
    journal = almacen.Journal(t.tablero_id, anio, mes, u)
    a = Asistencia(t.tablero_id, anio, mes, cat, journal)
    hoy = dt.date.today()

    # Solo los días hábiles que ya pasaron: un mes en curso no se compara con
    # 31, y un domingo sin capturar no es un olvido. La regla es la misma del
    # inicio del tablero (`indicadores.dias_habiles`).
    dias = dias_habiles(a, hoy)
    capturados, presentes, ausentes, sin_calificacion = _asistencia(a, dias)
    sin_titular, un_solo = _cobertura(a)

    abiertas = vencidas = 0
    for formato in contramedidas.FORMATOS:
        lista = contramedidas.Lista(t.tablero_id, anio, cat, journal, formato=formato)
        abiertas += len(lista.abiertas())
        vencidas += len(lista.vencidas())

    h = rutina.Rutina(t.tablero_id, anio, mes, cat, journal)
    c5 = cinco_s.CincoS(t.tablero_id, anio, mes, cat, journal)
    sin_medida = len(h.sin_contramedida()) + len(c5.pendientes_sin_contramedida())

    m = Metas(t.tablero_id, anio, mes, cat, journal)
    lista_avisos = avisos.ListaAvisos(t.tablero_id, anio, cat, journal)

    total_marcas = presentes + ausentes
    fila = modelos.FilaControl(
        tablero_id=t.tablero_id, grupo=t.grupo, regla=t.regla,
        cc=t.cc, uo=t.uo, gs=t.gs.title() if t.gs else "",
        turno=a.turno_de(hoy) or "",
        dias_del_mes=len(dias), dias_capturados=capturados,
        presencia=round(presentes * 100 / total_marcas, 1) if total_marcas else None,
        ausencias=ausentes,
        titulares_sin_calificacion=sin_calificacion,
        puestos_sin_titular=sin_titular, puestos_con_uno_solo=un_solo,
        contramedidas_abiertas=abiertas, contramedidas_vencidas=vencidas,
        hallazgos_sin_contramedida=sin_medida,
        metas_sin_registrar=m.dias_sin_registrar(),
        avisos_incompletos=len(lista_avisos.incompletos()),
        senales=[])

    sin_capturar = len(dias) - capturados
    fila.senales = [s for s in (
        _senal("dias", "Días sin capturar", sin_capturar,
               "Cada día sin capturar es un hueco que después nadie recuerda.",
               urgente_desde=3, atencion_desde=1),
        _senal("vencidas", "Contramedidas vencidas", vencidas,
               "Pasó su fecha meta y siguen abiertas.",
               urgente_desde=1, atencion_desde=1),
        _senal("sin_medida", "Hallazgos sin contramedida", sin_medida,
               "Un punto no conforme sin medida es el hallazgo de auditoría más repetido.",
               urgente_desde=1, atencion_desde=1),
        _senal("sin_calificacion", "Titulares sin calificación", sin_calificacion,
               f"Marcas de titular con nivel por debajo de {NIVEL_MINIMO_TITULAR} "
               f"en la matriz.", urgente_desde=1, atencion_desde=1),
        _senal("sin_titular", "Puestos sin nadie calificado", sin_titular,
               "Si falta quien lo cubre hoy, no hay a quién poner.",
               urgente_desde=1, atencion_desde=1),
        _senal("un_solo", "Puestos con una sola persona", un_solo,
               f"Nadie más llega al nivel {NIVEL_MINIMO_TITULAR}: si falta, la "
               f"línea se detiene.", urgente_desde=99, atencion_desde=1),
        _senal("metas", "Días de metas sin registrar", m.dias_sin_registrar(),
               "El formato de metas se llena a diario, no a fin de mes.",
               urgente_desde=5, atencion_desde=1),
        _senal("avisos", "Avisos de cambio a medias", len(lista_avisos.incompletos()),
               "Un aviso sin contacto o sin descripción no avisa de nada.",
               urgente_desde=99, atencion_desde=1),
    ) if s.valor]
    # Primero lo urgente, y dentro de cada tono, lo más grande.
    fila.senales.sort(key=lambda s: (s.tono != "urgente", -s.valor))
    return fila


# Cuántos meses hacia atrás dibuja la tendencia. Seis es un semestre: lo que
# se mira en una revisión, y lo que se puede calcular sin que la pantalla
# tarde en abrir.
MESES_TENDENCIA = 6


def _mes_de_tendencia(tableros, anio: int, mes: int,
                      u: auth.Usuario) -> modelos.PuntoTendencia:
    """Un mes de la serie, sumando todos los tableros a la vista."""
    cat = catalogo.cargar()
    hoy = dt.date.today()
    presentes = ausentes = capturados = esperados = 0
    metas: list[float] = []
    cincos: list[float] = []

    for t in tableros:
        journal = almacen.Journal(t.tablero_id, anio, mes, u)
        a = Asistencia(t.tablero_id, anio, mes, cat, journal)
        dias = dias_habiles(a, hoy)
        cap, pres, aus, _ = _asistencia(a, dias)
        capturados += cap
        esperados += len(dias)
        presentes += pres
        ausentes += aus

        m = Metas(t.tablero_id, anio, mes, cat, journal)
        por_meta = [m.cumplimiento(i) for i in range(1, 5)]
        reales = [x for x in por_meta if x is not None]
        if reales:
            metas.append(sum(reales) / len(reales))

        c5 = cinco_s.CincoS(t.tablero_id, anio, mes, cat, journal)
        promedio = c5.promedio()
        if promedio is not None:
            cincos.append(promedio)

    marcas = presentes + ausentes
    media = lambda xs: round(sum(xs) / len(xs), 1) if xs else None  # noqa: E731
    return modelos.PuntoTendencia(
        mes=f"{anio}-{mes:02d}", nombre=dominio.nombre_mes(mes),
        presencia=round(presentes * 100 / marcas, 1) if marcas else None,
        metas=media(metas), cinco_s=media(cincos),
        dias_capturados=capturados, dias_esperados=esperados)


def _tendencia(tableros, anio: int, mes: int,
               u: auth.Usuario) -> list[modelos.PuntoTendencia]:
    """
    Los últimos meses, del más antiguo al más reciente.

    Un mes sin datos entra con huecos, no con ceros: una línea que baja a cero
    porque nadie capturó cuenta una historia que no pasó.
    """
    puntos = []
    for atras in range(MESES_TENDENCIA - 1, -1, -1):
        total = (anio * 12 + mes - 1) - atras
        a, m = divmod(total, 12)
        if not dominio.mes_capturable(a, m + 1):
            continue
        puntos.append(_mes_de_tendencia(tableros, a, m + 1, u))
    return puntos


def _alcance(u: auth.Usuario, filas: list[modelos.FilaControl]) -> str:
    """
    Qué está mirando esta persona, en una frase.

    Los tres roles ven la misma pantalla con distinta profundidad, y decirlo
    evita la duda de «¿esto es todo lo mío o solo una parte?».
    """
    if not filas:
        return "No tienes tableros a la vista."
    grupos = sorted({f.grupo for f in filas})
    centros = sorted({f.cc for f in filas if f.cc})
    reglas = sorted({f.regla for f in filas if f.regla})
    if u.rol == "GS":
        return "Tu tablero."
    if u.rol == "GL":
        return (f"{len(filas)} tableros de {len(grupos)} "
                f"{'grupo' if len(grupos) == 1 else 'grupos'} "
                f"({', '.join(grupos)}).")
    return (f"{len(filas)} tableros de {len(centros)} "
            f"{'centro de costos' if len(centros) == 1 else 'centros de costo'}"
            f"{' · ' + ', '.join(centros) if centros else ''}"
            f" · {len(reglas)} {'regla' if len(reglas) == 1 else 'reglas'} de trabajo.")


def _opciones(tableros, clave) -> list[modelos.OpcionFiltro]:
    cuenta: dict[str, int] = {}
    for t in tableros:
        valor = (clave(t) or "").strip()
        if valor:
            cuenta[valor] = cuenta.get(valor, 0) + 1
    return [modelos.OpcionFiltro(clave=k, cantidad=n) for k, n in sorted(cuenta.items())]


Filtro = Annotated[str, Query(max_length=40)]


@router.get("/{mes}")
def ver_control(mes: str, request: Request, cc: Filtro = "", grupo: Filtro = "",
                regla: Filtro = "") -> modelos.Control:
    """
    El estado de todos los tableros que esta persona puede ver.

    Los filtros son las tres cosas que relacionan un tablero con los demás: el
    centro de costos, el grupo y la regla de trabajo. Un portavoz tiene un
    tablero y no los necesita; administración tiene ciento cincuenta y cuatro y
    sin ellos la pantalla no se puede leer.
    """
    with sesion_activa(request) as u:
        anio, numero = a_mes(mes)
        cat = catalogo.cargar()
        visibles = [t for t in cat.activos() if u.puede_ver(t)]
        tableros = [t for t in visibles
                    if (not cc or t.cc == cc)
                    and (not grupo or t.grupo == grupo)
                    and (not regla or t.regla == regla)]
        filas = [_fila(t, anio, numero, u) for t in tableros]
        filas.sort(key=lambda f: (-sum(1 for s in f.senales if s.tono == "urgente"),
                                  f.grupo))

        presentes = sum(f.dias_capturados for f in filas)
        esperados = sum(f.dias_del_mes for f in filas)
        con_presencia = [f.presencia for f in filas if f.presencia is not None]
        return modelos.Control(
            mes=modelos.Mes(anio=anio, mes=numero, nombre=dominio.nombre_mes(numero)),
            alcance=_alcance(u, filas),
            # Las opciones salen de TODO lo visible, no de lo ya filtrado: si
            # se encogieran, elegir un centro borraría los demás de la lista.
            centros_de_costo=_opciones(visibles, lambda t: t.cc),
            grupos=_opciones(visibles, lambda t: t.grupo),
            reglas=_opciones(visibles, lambda t: t.regla),
            tendencia=_tendencia(tableros, anio, numero, u),
            hoy=dt.date.today(), filas=filas, tableros=len(filas),
            dias_capturados=presentes, dias_esperados=esperados,
            presencia=round(sum(con_presencia) / len(con_presencia), 1)
            if con_presencia else None,
            urgentes=sum(1 for f in filas
                         if any(s.tono == "urgente" for s in f.senales)),
        )
