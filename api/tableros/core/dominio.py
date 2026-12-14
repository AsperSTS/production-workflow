"""
Dominio de los tableros: nomenclatura de celda, semanas ISO y meses.

La nomenclatura sale tal cual del formato impreso M/G-4M42:
    PV  Portavoz              A   Ausente            CAP  Capacitacion (curso fuera de linea)
    S   Actividades soporte   AJ  Ausencia just.     E#   Entrenamiento en el puesto #
    V   Vacaciones            TL  Turno libre        KVP  Taller de mejora continua
    P   Prestado              /   Dia no laborable
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass
from enum import Enum

CUADRANTES = (1, 2, 3, 4)

# Horizonte del calendario de la aplicacion.
#
# Se publica entero desde el primer arranque —son cinco archivos de texto, no
# cuesta nada— para que ninguna fecha se quede sin renglon de calendario en el
# tablero de control. Que EXISTA 2030 no significa que se pueda capturar en
# 2030: `meses_capturables` no deja abrir un mes que todavia no empezo.
ANIO_INICIO = 2026
ANIO_FIN = 2030


def anios_del_calendario() -> list[int]:
    return list(range(ANIO_INICIO, ANIO_FIN + 1))


def meses_capturables(hoy: dt.date | None = None) -> list[tuple[int, int]]:
    """
    Los (anio, mes) que se pueden abrir, del mas reciente al mas antiguo.

    Se corta en el mes en curso a proposito. Un mes que no ha empezado no tiene
    nada que capturar, y dejarlo abierto es invitar a que alguien "adelante"
    trabajo: en un tablero que se firma, un dato con fecha futura no es un dato,
    es una invencion. Los meses van apareciendo conforme avanza el año.
    """
    hoy = hoy or dt.date.today()
    out: list[tuple[int, int]] = []
    for anio in range(ANIO_INICIO, min(hoy.year, ANIO_FIN) + 1):
        ultimo = 12 if anio < hoy.year else hoy.month
        out += [(anio, m) for m in range(1, ultimo + 1)]
    return sorted(out, reverse=True)


def mes_capturable(anio: int, mes: int, hoy: dt.date | None = None) -> bool:
    hoy = hoy or dt.date.today()
    return (ANIO_INICIO <= anio <= ANIO_FIN
            and (anio, mes) <= (hoy.year, hoy.month))

# Niveles de la matriz de habilidades (flexmatrix). Textos tal cual la leyenda
# del formato impreso: se muestran completos en pantalla, sin abreviar.
NIVELES = {
    0: "Requiere calificación. No puede quedarse solo en el puesto",
    1: "Se encuentra en fase de aprendizaje",
    2: "Es capaz de realizar la actividad en tiempo y calidad",
    3: "Es capaz de capacitar a alguien más",
    4: "Ha realizado una idea de mejora en este puesto",
}
NIVEL_CORTO = {
    0: "Requiere calificación",
    1: "En aprendizaje",
    2: "Capaz de realizarlo",
    3: "Capaz de capacitar",
    4: "Idea de mejora",
}
NIVEL_MINIMO_TITULAR = 2   # debajo de esto no puede ser titular de un puesto
NIVEL_TUTOR = 3            # nivel requerido para tener un aprendiz a cargo

MESES = [
    "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
    "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre",
]
DIAS_CORTOS = ["Lu", "Ma", "Mi", "Ju", "Vi", "Sa", "Do"]


class Tipo(Enum):
    VACIO = "vacio"
    PUESTO = "puesto"
    ENTRENAMIENTO = "entrenamiento"
    CAP = "cap"
    KVP = "kvp"
    SOPORTE = "soporte"
    PORTAVOZ = "portavoz"
    AUSENTE = "ausente"
    AUSENCIA_JUST = "ausencia_justificada"
    VACACIONES = "vacaciones"
    TURNO_LIBRE = "turno_libre"
    PRESTADO = "prestado"
    NO_LABORABLE = "no_laborable"


# Codigos sin numero de puesto asociado.
CODIGOS = {
    "PV": Tipo.PORTAVOZ,
    "CAP": Tipo.CAP,
    "KVP": Tipo.KVP,
    "S": Tipo.SOPORTE,
    "A": Tipo.AUSENTE,
    "AJ": Tipo.AUSENCIA_JUST,
    "V": Tipo.VACACIONES,
    "TL": Tipo.TURNO_LIBRE,
    "P": Tipo.PRESTADO,
    "/": Tipo.NO_LABORABLE,
}
_INVERSO = {v: k for k, v in CODIGOS.items()}

ETIQUETAS = {
    Tipo.PORTAVOZ: "Portavoz",
    Tipo.CAP: "Capacitación",
    Tipo.KVP: "Taller de mejora continua",
    Tipo.SOPORTE: "Actividades de soporte",
    Tipo.AUSENTE: "Ausente",
    Tipo.AUSENCIA_JUST: "Ausencia justificada",
    Tipo.VACACIONES: "Vacaciones",
    Tipo.TURNO_LIBRE: "Turno libre",
    Tipo.PRESTADO: "Prestado a otro grupo",
    Tipo.NO_LABORABLE: "Día no laborable",
}

# Explicacion larga para las leyendas: el codigo corto solo se entiende con esto.
EXPLICACIONES = {
    Tipo.PORTAVOZ: "El portavoz (GS) coordinando al grupo",
    Tipo.CAP: "En curso de capacitación fuera de la línea. No ocupa puesto",
    Tipo.KVP: "En taller de mejora continua. No ocupa puesto",
    Tipo.SOPORTE: "En actividades de soporte al grupo. No ocupa puesto",
    Tipo.AUSENTE: "No se presentó y la falta no está justificada",
    Tipo.AUSENCIA_JUST: "No se presentó, con justificación documentada",
    Tipo.VACACIONES: "Periodo vacacional autorizado",
    Tipo.TURNO_LIBRE: "Le corresponde descanso según su rol de turnos",
    Tipo.PRESTADO: "Trabajó en otro grupo. Ese grupo lo registra como préstamo",
    Tipo.NO_LABORABLE: "Día sin producción: domingo, festivo o paro técnico",
    Tipo.PUESTO: ("Se escribe el número del puesto. Es el titular: lo desempeña "
                  "por sí solo y solo puede haber uno por cuadrante"),
    Tipo.ENTRENAMIENTO: ("Se escribe E y el número del puesto, por ejemplo E9. "
                         "Es aprendiz y requiere un titular presente que pueda "
                         "capacitar"),
}

# Tipos que NO ocupan un lugar en la rotacion del turno.
FUERA_DE_ROTACION = {
    Tipo.VACIO, Tipo.CAP, Tipo.AUSENTE, Tipo.AUSENCIA_JUST,
    Tipo.VACACIONES, Tipo.TURNO_LIBRE, Tipo.PRESTADO, Tipo.NO_LABORABLE,
}

_RE_ENTRENAMIENTO = re.compile(r"^E(\d{1,2})$", re.IGNORECASE)

# «P1120» = prestado al grupo 1120. Un grupo son 3 o 4 digitos, asi que no se
# confunde con nada: los puestos van solos y el entrenamiento lleva E delante.
_RE_PRESTADO = re.compile(r"^P(\d{3,4})$", re.IGNORECASE)


@dataclass(frozen=True)
class Marca:
    """Contenido de una celda de asistencia (un colaborador, un dia, un cuadrante)."""

    tipo: Tipo = Tipo.VACIO
    puesto: int | None = None
    # A que grupo se fue, cuando el tipo es PRESTADO. Saber que alguien se
    # presto sin saber a donde no sirve para nada: es justo el dato que permite
    # cuadrar lo que un grupo dice que presto contra lo que el otro registro.
    grupo: str = ""

    def __str__(self) -> str:
        if self.tipo is Tipo.PUESTO:
            return str(self.puesto)
        if self.tipo is Tipo.ENTRENAMIENTO:
            return f"E{self.puesto}"
        if self.tipo is Tipo.VACIO:
            return ""
        if self.tipo is Tipo.PRESTADO and self.grupo:
            return f"P{self.grupo}"
        return _INVERSO[self.tipo]

    @property
    def vacia(self) -> bool:
        return self.tipo is Tipo.VACIO

    @property
    def ocupa_puesto(self) -> bool:
        """True si la marca reclama un puesto en la rotacion (titular o aprendiz)."""
        return self.tipo in (Tipo.PUESTO, Tipo.ENTRENAMIENTO)

    @property
    def descripcion(self) -> str:
        if self.tipo is Tipo.PUESTO:
            return f"Puesto {self.puesto}"
        if self.tipo is Tipo.ENTRENAMIENTO:
            return f"Entrenamiento en puesto {self.puesto}"
        if self.tipo is Tipo.PRESTADO and self.grupo:
            return f"Prestado al grupo {self.grupo}"
        return ETIQUETAS.get(self.tipo, "")


VACIA = Marca()


def parse_marca(texto: str | None) -> Marca:
    """Convierte lo capturado ('5', 'E9', 'AJ', '/') en una Marca. Nunca lanza."""
    if texto is None:
        return VACIA
    t = str(texto).strip().upper()
    if not t:
        return VACIA
    if t in CODIGOS:
        return Marca(CODIGOS[t])
    if t.isdigit():
        return Marca(Tipo.PUESTO, int(t))
    m = _RE_ENTRENAMIENTO.match(t)
    if m:
        return Marca(Tipo.ENTRENAMIENTO, int(m.group(1)))
    m = _RE_PRESTADO.match(t)
    if m:
        return Marca(Tipo.PRESTADO, grupo=m.group(1))
    return VACIA


# ---------------------------------------------------------------- calendario

def kw(fecha: dt.date) -> int:
    """Semana ISO. Confirmado contra el tablero: 27-jul-2026 = KW31."""
    return fecha.isocalendar()[1]


def anio_kw(fecha: dt.date) -> int:
    """Anio al que pertenece la semana ISO (difiere del anio civil en el cambio de anio)."""
    return fecha.isocalendar()[0]


def etiqueta_kw(fecha: dt.date) -> str:
    return f"{anio_kw(fecha)}-KW{kw(fecha):02d}"


def dias_del_mes(anio: int, mes: int) -> list[dt.date]:
    ultimo = (dt.date(anio + (mes == 12), (mes % 12) + 1, 1) - dt.timedelta(days=1)).day
    return [dt.date(anio, mes, d) for d in range(1, ultimo + 1)]


def semanas_del_mes(anio: int, mes: int) -> list[tuple[int, list[dt.date]]]:
    """
    Semanas ISO que tocan el mes, cada una con sus 7 dias (lunes a domingo).

    Replica el formato impreso: julio 2026 -> KW27..KW31, donde la KW27 arranca
    el 29-jun. Los dias fuera del mes se incluyen para que la rejilla quede
    completa; la vista los pinta en gris.
    """
    dias = dias_del_mes(anio, mes)
    lunes_vistos: list[dt.date] = []
    for d in dias:
        lunes = d - dt.timedelta(days=d.weekday())
        if lunes not in lunes_vistos:
            lunes_vistos.append(lunes)
    return [(kw(l), [l + dt.timedelta(days=i) for i in range(7)]) for l in lunes_vistos]


def es_domingo(fecha: dt.date) -> bool:
    return fecha.weekday() == 6


def nombre_mes(mes: int) -> str:
    return MESES[mes - 1]
