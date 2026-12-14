"""
Evaluación de rutina (hoja de operación estándar), formato M/G-4M42.

Cada día el portavoz evalúa a un colaborador en un puesto contra ocho puntos de
revisión. El total de puntos conformes NO se captura: se calcula, y así se
elimina el error aritmético que el papel arrastra.

Un punto no conforme obliga a abrir una contramedida; el número de esa
contramedida es lo que se anota en la celda, igual que en el impreso.

Estados de una celda:
    conforme       el punto se cumple
    no_conforme    no se cumple; lleva número de contramedida
    no_aplica      el punto no aplica ese día
    no_laborable   día sin producción
    sin_portavoz   el portavoz no estuvo disponible
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from enum import Enum

from . import almacen, dominio
from .catalogo import Catalogo

ENTIDAD = "rutina"
NUM_PUNTOS = 8

# Los ocho puntos de la lista de revisión, con su criterio de conformidad.
PUNTOS = {
    1: ("El colaborador está calificado para el puesto de trabajo",
        "Su nombre está en la matriz de habilidades y su calificación tiene al "
        "menos dos cuadros",
        "No está en la matriz, o su calificación tiene un cuadro o menos"),
    2: ("La hoja de operación estándar y el diagrama de recorrido están en el puesto",
        "Ambos están disponibles y actualizados",
        "Falta alguno o no están actualizados"),
    3: ("Los pasos del proceso se realizan en la secuencia correcta",
        "Están completos, en la secuencia correcta, y usa las herramientas y "
        "medios de trabajo definidos",
        "Están incompletos, fuera de secuencia, o no usa lo definido"),
    4: ("El colaborador cumple las actividades en el área asignada y a tiempo",
        "Se desempeña entre el punto inicial y el final asignado",
        "Se desempeña fuera del punto inicial y final asignado"),
    5: ("El colaborador conoce el contenido de la hoja de operación estándar",
        "Lo conoce y lo puede explicar; la hoja no tiene errores",
        "No lo conoce o no lo puede explicar; la hoja tiene errores"),
    6: ("El colaborador conoce los puntos clave de la operación",
        "Los conoce y los puede explicar",
        "No los conoce o no los puede explicar"),
    7: ("El colaborador conoce las consecuencias de no cumplir los puntos clave",
        "Las conoce y las puede explicar",
        "No las conoce o no las puede explicar"),
    8: ("Las fallas del mes están documentadas en el puesto de trabajo",
        "La cantidad de fallas es correcta y están documentadas; conoce los "
        "puntos clave",
        "Hay fallas del mes sin documentar en el área, o desconoce los puntos clave"),
}


class Estado(Enum):
    VACIO = ""
    CONFORME = "conforme"
    NO_CONFORME = "no_conforme"
    NO_APLICA = "no_aplica"
    NO_LABORABLE = "no_laborable"
    SIN_PORTAVOZ = "sin_portavoz"


ETIQUETA = {
    Estado.CONFORME: "Conforme",
    Estado.NO_CONFORME: "No conforme",
    Estado.NO_APLICA: "No aplica",
    Estado.NO_LABORABLE: "Día no laborable o sin producción",
    Estado.SIN_PORTAVOZ: "Portavoz no disponible",
    Estado.VACIO: "Sin evaluar",
}
SIMBOLO = {
    Estado.CONFORME: "✓",
    Estado.NO_CONFORME: "!",
    Estado.NO_APLICA: "—",
    Estado.NO_LABORABLE: "╱",
    Estado.SIN_PORTAVOZ: "╱╱",
    Estado.VACIO: "",
}
# Estados que cierran el día entero: no se evalúa punto por punto.
CIERRAN_DIA = (Estado.NO_LABORABLE, Estado.SIN_PORTAVOZ)


def parse(txt: str | None) -> Estado:
    try:
        return Estado(txt or "")
    except ValueError:
        return Estado.VACIO


@dataclass
class Evaluacion:
    """Lo evaluado un día: a quién, en qué puesto y con qué resultado."""

    fecha: dt.date
    colaborador_nc: str = ""
    puesto: int | None = None
    puntos: dict[int, Estado] = None
    contramedidas: dict[int, int] = None

    def __post_init__(self) -> None:
        self.puntos = self.puntos or {}
        self.contramedidas = self.contramedidas or {}

    @property
    def evaluado(self) -> bool:
        return any(e is not Estado.VACIO for e in self.puntos.values())

    @property
    def cerrado(self) -> bool:
        return any(e in CIERRAN_DIA for e in self.puntos.values())

    @property
    def conformes(self) -> int:
        return sum(1 for e in self.puntos.values() if e is Estado.CONFORME)

    @property
    def no_conformes(self) -> list[int]:
        return sorted(p for p, e in self.puntos.items() if e is Estado.NO_CONFORME)

    @property
    def aplicables(self) -> int:
        return sum(1 for e in self.puntos.values()
                   if e in (Estado.CONFORME, Estado.NO_CONFORME))

    @property
    def total_texto(self) -> str:
        """Total de puntos conformes: calculado, nunca capturado."""
        if self.cerrado:
            return SIMBOLO[Estado.NO_LABORABLE]
        return str(self.conformes) if self.evaluado else ""


class Rutina:
    """Evaluación de rutina de un tablero-mes."""

    def __init__(self, tablero_id: str, anio: int, mes: int,
                 catalogo: Catalogo, journal: almacen.Journal):
        self.tablero_id = tablero_id
        self.anio = anio
        self.mes = mes
        self.catalogo = catalogo
        self.journal = journal
        self.tablero = catalogo.tablero(tablero_id)
        self.estado = almacen.reconstruir(tablero_id, anio, mes)

    # ------------------------------------------------------------ calendario

    @property
    def dias(self) -> list[dt.date]:
        return dominio.dias_del_mes(self.anio, self.mes)

    @property
    def semanas(self):
        return dominio.semanas_del_mes(self.anio, self.mes)

    # --------------------------------------------------------------- lectura

    def _get(self, clave: str) -> str:
        return self.estado.get(ENTIDAD, clave)

    def punto(self, fecha: dt.date, num: int) -> Estado:
        return parse(self._get(f"{fecha.isoformat()}|p{num}"))

    def contramedida_de(self, fecha: dt.date, num: int) -> int | None:
        v = self._get(f"{fecha.isoformat()}|cm{num}")
        return int(v) if v.isdigit() else None

    def colaborador(self, fecha: dt.date) -> str:
        return self._get(f"{fecha.isoformat()}|colaborador")

    def puesto(self, fecha: dt.date) -> int | None:
        v = self._get(f"{fecha.isoformat()}|puesto")
        return int(v) if v.isdigit() else None

    def evaluacion(self, fecha: dt.date) -> Evaluacion:
        return Evaluacion(
            fecha=fecha,
            colaborador_nc=self.colaborador(fecha),
            puesto=self.puesto(fecha),
            puntos={n: self.punto(fecha, n) for n in range(1, NUM_PUNTOS + 1)},
            contramedidas={n: cm for n in range(1, NUM_PUNTOS + 1)
                           if (cm := self.contramedida_de(fecha, n)) is not None},
        )

    def revisado_por_gl(self, kw: int) -> str:
        return self._get(f"gl|{kw}")

    # -------------------------------------------------------------- escritura

    def _set(self, clave: str, valor: str, motivo: str = "") -> None:
        anterior = self._get(clave)
        if anterior == valor:
            return
        self.journal.registrar(ENTIDAD, clave, valor, anterior, motivo)
        if valor:
            self.estado.valores[(ENTIDAD, clave)] = valor
        else:
            self.estado.valores.pop((ENTIDAD, clave), None)

    def fijar_punto(self, fecha: dt.date, num: int, estado: Estado,
                    motivo: str = "") -> None:
        self._set(f"{fecha.isoformat()}|p{num}", estado.value, motivo)
        if estado is not Estado.NO_CONFORME:
            self._set(f"{fecha.isoformat()}|cm{num}", "", motivo)

    def fijar_contramedida(self, fecha: dt.date, num: int, numero_cm: int,
                           motivo: str = "") -> None:
        self._set(f"{fecha.isoformat()}|cm{num}", str(numero_cm), motivo)

    def fijar_evaluado(self, fecha: dt.date, nc: str, puesto: int | None,
                       motivo: str = "") -> None:
        self._set(f"{fecha.isoformat()}|colaborador", nc, motivo)
        self._set(f"{fecha.isoformat()}|puesto",
                  str(puesto) if puesto else "", motivo)

    def cerrar_dia(self, fecha: dt.date, estado: Estado, motivo: str = "") -> None:
        """Día no laborable o sin portavoz: se marcan los ocho puntos igual."""
        for n in range(1, NUM_PUNTOS + 1):
            self.fijar_punto(fecha, n, estado, motivo)

    def fijar_revision_gl(self, kw: int, quien: str, motivo: str = "") -> None:
        self._set(f"gl|{kw}", quien, motivo)

    # --------------------------------------------------------------- resumen

    def dias_evaluados(self) -> list[dt.date]:
        return [d for d in self.dias if self.evaluacion(d).evaluado]

    def promedio(self) -> float | None:
        evaluados = [self.evaluacion(d) for d in self.dias]
        reales = [e for e in evaluados if e.evaluado and not e.cerrado]
        if not reales:
            return None
        return sum(e.conformes for e in reales) / len(reales)

    def sin_contramedida(self) -> list[tuple[dt.date, int]]:
        """
        Puntos no conformes que no tienen contramedida.

        Es el hallazgo más común en papel: se marca el problema y nadie abre la
        medida. Aquí se bloquea el cierre del día hasta resolverlo.
        """
        faltan = []
        for d in self.dias:
            ev = self.evaluacion(d)
            for p in ev.no_conformes:
                if p not in ev.contramedidas:
                    faltan.append((d, p))
        return faltan
