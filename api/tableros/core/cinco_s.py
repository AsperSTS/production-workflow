"""
Evaluación 5S: hoja de verificación y hoja de resultados.

Es primo hermano de la evaluación de rutina —una lista de puntos que se revisa día a
día, con contramedidas para lo no conforme— pero con tres diferencias que
cambian el modelo:

  · Son 29 puntos repartidos en 8 categorías, no 8 sueltos.
  · "No OK" tiene DOS sabores. Si se resolvió en el momento se anota û y ahí
    muere. Si no, se anota el número de la contramedida que lo va a resolver,
    y ese número es el que aparece en la casilla. Por eso el valor de un punto
    no es un enum cerrado: puede ser un número.
  · La hoja de resultados es un porcentaje por día,
    [puntos OK / puntos aplicables] × 100, y se calcula, nunca se captura.

El mes se ve en cinco semanas de siete días, igual que el formato impreso.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from enum import Enum

from . import almacen, dominio
from .catalogo import Catalogo

ENTIDAD = "cincos"

# Las ocho categorías con sus puntos, tal cual la hoja impresa.
CATEGORIAS: dict[int, tuple[str, list[str]]] = {
    1: ("Herramientas y equipos", [
        "¿Existe solamente lo necesario?",
        "¿Se encuentran identificadas y dentro del periodo de calibración?",
        "¿Tienen definido un lugar asignado (en proceso y resguardo)?",
        "¿Se encuentran en condiciones óptimas (sin daños, limpios, etc.) y su "
        "uso es el adecuado?",
    ]),
    2: ("Seguridad laboral", [
        "¿No existen condiciones de riesgo? Las condiciones de trabajo son seguras.",
        "¿Los dispositivos de seguridad existen?",
        "¿Extintores, hidrantes y salidas de emergencia libres de obstrucción e "
        "identificados?",
    ]),
    3: ("Piso", [
        "¿No hay objetos tirados en piso, derrames de agua, aceite o cualquier "
        "otro líquido?",
        "¿Existen las señalizaciones en piso de acuerdo al estándar? (cosas, "
        "equipo, pasillo, estantería, racks, contenedores, tableros, scrap, etc.)",
    ]),
    4: ("Entorno", [
        "¿Superficies libres de polvo?",
        "Sin cosas personales en el área de trabajo (mochilas, ropa, etc.). Sin "
        "alimentos ni bebidas en el área de trabajo (solo en zonas asignadas).",
        "¿No hay elementos sin uso? (mesa de subensamble, carritos de "
        "transporte, escritorios en el área)",
        "¿La iluminación está completa y funciona?",
        "¿No hay daños visibles en las paredes, techo y piso, y la pintura no "
        "está en mal estado?",
        "¿Se respeta la separación de residuos y su identificación de acuerdo "
        "al estándar?",
        "¿El material de limpieza está completo, en buen estado y en su lugar?",
    ]),
    5: ("Racks, contenedores y material", [
        "¿No hay material mezclado, mal ubicado u objetos extraños?",
        "¿Racks y contenedores delimitados, identificados y se respeta su lugar "
        "asignado?",
        "¿Están marcados máximos y mínimos y se respetan?",
    ]),
    6: ("Mobiliario, gavetas y cajones", [
        "¿Existe solamente lo necesario?",
        "¿Está correctamente visualizado?",
        "¿Están en condiciones óptimas (limpias, sin daños)?",
        "¿Archivo y carpetas están identificadas y ordenadas?",
    ]),
    7: ("Visualización de información", [
        "¿Se encuentra la necesaria, vigente, no está dañada y es visible?",
        "¿Los tableros están actualizados y en su lugar asignado? (SFM, GA, "
        "control de proceso, etc.)",
        "¿Se cuenta con las hojas de información de sustancias peligrosas y "
        "están correctamente identificadas?",
    ]),
    8: ("Personal", [
        "¿Se respeta el uso del equipo de protección personal de su área?",
        "¿Conoce su área de responsabilidad de 5S? (preguntar a dos operadores)",
        "¿Su uniforme está limpio, completo y lo usa adecuadamente?",
    ]),
}

# (categoría, punto) de los 29, en el orden del formato.
PUNTOS: list[tuple[int, int]] = [
    (c, i + 1) for c, (_n, items) in CATEGORIAS.items() for i in range(len(items))
]
NUM_PUNTOS = len(PUNTOS)


class Estado(Enum):
    VACIO = ""
    OK = "ok"
    # No OK resuelto en el momento: no genera contramedida.
    RESUELTO = "resuelto"
    # No OK pendiente: en la casilla va el número de la contramedida.
    CONTRAMEDIDA = "contramedida"
    NO_APLICA = "no_aplica"
    SIN_PORTAVOZ = "sin_portavoz"
    NO_LABORABLE = "no_laborable"


# El símbolo que se pinta en la casilla, igual que en el papel.
SIMBOLO = {
    Estado.VACIO: "",
    Estado.OK: "✓",
    Estado.RESUELTO: "✗",
    Estado.NO_APLICA: "—",
    Estado.SIN_PORTAVOZ: "//",
    Estado.NO_LABORABLE: "/",
}

ETIQUETA = {
    Estado.OK: "Cumple",
    Estado.RESUELTO: "No cumple, se resolvió en el momento",
    Estado.CONTRAMEDIDA: "No cumple, con contramedida abierta",
    Estado.NO_APLICA: "No aplica",
    Estado.SIN_PORTAVOZ: "Portavoz no disponible",
    Estado.NO_LABORABLE: "Día no laborable o sin producción",
}

EXPLICACION = {
    Estado.OK: "El punto se revisó y está conforme",
    Estado.RESUELTO: ("Se encontró mal y se corrigió en el momento. No hace "
                      "falta contramedida"),
    Estado.CONTRAMEDIDA: ("Se encontró mal y no se pudo corregir ahí. En la "
                          "casilla va el número de la contramedida"),
    Estado.NO_APLICA: "El punto no aplica a este puesto de trabajo",
    Estado.SIN_PORTAVOZ: "No hubo portavoz para hacer la revisión",
    Estado.NO_LABORABLE: "Domingo, festivo o paro técnico",
}

# Estados que cierran el día entero de un golpe.
CIERRAN_DIA = (Estado.NO_LABORABLE, Estado.SIN_PORTAVOZ)

# Los que cuentan en el denominador del porcentaje.
APLICABLES = (Estado.OK, Estado.RESUELTO, Estado.CONTRAMEDIDA)


def clave_punto(fecha: dt.date, cat: int, item: int) -> str:
    return f"{fecha.isoformat()}|c{cat}i{item}"


def parse(valor: str) -> tuple[Estado, int | None]:
    """
    Devuelve (estado, número de contramedida).

    Un valor numérico es un "no OK" con contramedida: el número es el que se
    escribe en la casilla del formato impreso.
    """
    v = (valor or "").strip()
    if not v:
        return Estado.VACIO, None
    if v.isdigit():
        return Estado.CONTRAMEDIDA, int(v)
    try:
        return Estado(v), None
    except ValueError:
        return Estado.VACIO, None


def texto_casilla(valor: str) -> str:
    """Lo que se ve en la casilla: el símbolo, o el número de la contramedida."""
    est, num = parse(valor)
    return str(num) if est is Estado.CONTRAMEDIDA else SIMBOLO.get(est, "")


@dataclass
class Evaluacion:
    """Un día revisado: qué puesto, quién y con qué resultado por punto."""

    fecha: dt.date
    puesto: int | None = None
    colaborador_nc: str = ""
    puntos: dict[tuple[int, int], str] = field(default_factory=dict)

    def estado(self, cat: int, item: int) -> Estado:
        return parse(self.puntos.get((cat, item), ""))[0]

    @property
    def revisado(self) -> bool:
        return any(self.estado(c, i) is not Estado.VACIO for c, i in PUNTOS)

    @property
    def cerrado(self) -> bool:
        return any(self.estado(c, i) in CIERRAN_DIA for c, i in PUNTOS)

    @property
    def ok(self) -> int:
        return sum(1 for c, i in PUNTOS if self.estado(c, i) is Estado.OK)

    @property
    def aplicables(self) -> int:
        return sum(1 for c, i in PUNTOS if self.estado(c, i) in APLICABLES)

    @property
    def no_ok(self) -> list[tuple[int, int]]:
        return [(c, i) for c, i in PUNTOS
                if self.estado(c, i) in (Estado.RESUELTO, Estado.CONTRAMEDIDA)]

    @property
    def sin_contramedida(self) -> list[tuple[int, int]]:
        """No conformes que se marcaron como pendientes pero sin número."""
        out = []
        for c, i in PUNTOS:
            est, num = parse(self.puntos.get((c, i), ""))
            if est is Estado.CONTRAMEDIDA and not num:
                out.append((c, i))
        return out

    @property
    def porcentaje(self) -> float | None:
        """
        [puntos OK / puntos aplicables] × 100, tal cual la hoja de resultados.

        None si el día no se revisó: un día sin revisar no es un 0 %, es un
        hueco, y pintarlo como 0 falsearía la gráfica.
        """
        if not self.aplicables:
            return None
        return round(self.ok * 100 / self.aplicables, 1)

    @property
    def total_texto(self) -> str:
        if self.cerrado:
            est = next(self.estado(c, i) for c, i in PUNTOS
                       if self.estado(c, i) in CIERRAN_DIA)
            return SIMBOLO[est]
        return str(self.ok) if self.revisado else ""


class CincoS:
    """Evaluación 5S de un tablero-mes."""

    def __init__(self, tablero_id: str, anio: int, mes: int,
                 catalogo: Catalogo, journal):
        self.tablero_id = tablero_id
        self.anio = anio
        self.mes = mes
        self.catalogo = catalogo
        self.journal = journal
        self.tablero = catalogo.tablero(tablero_id)
        self.estado = almacen.reconstruir(tablero_id, anio, mes)

    # ----------------------------------------------------------- calendario

    @property
    def dias(self) -> list[dt.date]:
        return dominio.dias_del_mes(self.anio, self.mes)

    @property
    def semanas(self):
        return dominio.semanas_del_mes(self.anio, self.mes)

    # -------------------------------------------------------------- lectura

    def _get(self, clave: str) -> str:
        return self.estado.get(ENTIDAD, clave)

    def valor(self, fecha: dt.date, cat: int, item: int) -> str:
        return self._get(clave_punto(fecha, cat, item))

    def punto(self, fecha: dt.date, cat: int, item: int) -> tuple[Estado, int | None]:
        return parse(self.valor(fecha, cat, item))

    def puesto(self, fecha: dt.date) -> int | None:
        v = self._get(f"{fecha.isoformat()}|puesto")
        return int(v) if v.isdigit() else None

    def colaborador(self, fecha: dt.date) -> str:
        return self._get(f"{fecha.isoformat()}|colaborador")

    def evaluacion(self, fecha: dt.date) -> Evaluacion:
        return Evaluacion(
            fecha=fecha,
            puesto=self.puesto(fecha),
            colaborador_nc=self.colaborador(fecha),
            puntos={(c, i): self.valor(fecha, c, i) for c, i in PUNTOS},
        )

    def revisado_por_gl(self, kw: int) -> str:
        return self._get(f"gl|{kw}")

    # ------------------------------------------------------------- escritura

    def _set(self, clave: str, valor: str, motivo: str = "") -> None:
        anterior = self._get(clave)
        if anterior == valor:
            return
        self.journal.registrar(ENTIDAD, clave, valor, anterior, motivo)
        if valor:
            self.estado.valores[(ENTIDAD, clave)] = valor
        else:
            self.estado.valores.pop((ENTIDAD, clave), None)

    def fijar_punto(self, fecha: dt.date, cat: int, item: int, estado: Estado,
                    numero_cm: int | None = None, motivo: str = "") -> None:
        """
        Fija un punto. Si es "no OK con contramedida", el valor ES el número.

        Mientras no se le asigne número queda como pendiente, y la validación
        lo señala: un no conforme sin contramedida es exactamente lo que una
        auditoría busca.
        """
        if estado is Estado.CONTRAMEDIDA:
            valor = str(numero_cm) if numero_cm else Estado.CONTRAMEDIDA.value
        else:
            valor = estado.value
        self._set(clave_punto(fecha, cat, item), valor, motivo)

    def fijar_evaluado(self, fecha: dt.date, nc: str, puesto: int | None,
                       motivo: str = "") -> None:
        self._set(f"{fecha.isoformat()}|colaborador", nc, motivo)
        self._set(f"{fecha.isoformat()}|puesto",
                  str(puesto) if puesto else "", motivo)

    def cerrar_dia(self, fecha: dt.date, estado: Estado, motivo: str = "") -> None:
        """Día no laborable o sin portavoz: los 29 puntos quedan igual."""
        for c, i in PUNTOS:
            self.fijar_punto(fecha, c, i, estado, motivo=motivo)

    def limpiar_dia(self, fecha: dt.date, motivo: str = "") -> None:
        for c, i in PUNTOS:
            self._set(clave_punto(fecha, c, i), "", motivo)

    def fijar_revision_gl(self, kw: int, quien: str, motivo: str = "") -> None:
        self._set(f"gl|{kw}", quien, motivo)

    # --------------------------------------------------------------- resumen

    def dias_revisados(self) -> list[dt.date]:
        return [d for d in self.dias if self.evaluacion(d).revisado]

    def porcentajes(self) -> dict[dt.date, float]:
        """Serie para la hoja de resultados: un porcentaje por día revisado."""
        out = {}
        for d in self.dias:
            p = self.evaluacion(d).porcentaje
            if p is not None:
                out[d] = p
        return out

    def promedio(self) -> float | None:
        vals = list(self.porcentajes().values())
        return round(sum(vals) / len(vals), 1) if vals else None

    def promedio_semana(self, kw: int) -> float | None:
        dias = next((s for k, s in self.semanas if k == kw), [])
        vals = [p for d in dias
                if (p := self.evaluacion(d).porcentaje) is not None]
        return round(sum(vals) / len(vals), 1) if vals else None

    def pendientes_sin_contramedida(self) -> list[tuple[dt.date, int, int]]:
        out = []
        for d in self.dias:
            for c, i in self.evaluacion(d).sin_contramedida:
                out.append((d, c, i))
        return out


def nombre_punto(cat: int, item: int) -> str:
    nombre, items = CATEGORIAS[cat]
    return items[item - 1] if 1 <= item <= len(items) else ""


def nombre_categoria(cat: int) -> str:
    return CATEGORIAS[cat][0]
