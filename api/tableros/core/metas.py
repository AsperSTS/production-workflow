"""
Formato de metas del grupo (M/G-4M42).

Cuatro bloques, todos con la misma señalética:

    1..4  Metas del mes, con descripción editable y seguimiento diario
          organizado por semana (filas = semanas, columnas = lunes a domingo).
    S     Seguridad, seguimiento diario de todo el mes.
    R     Revisión del tablero de trabajo en equipo con el líder de grupo,
          seguimiento semanal.
    E     Reunión del equipo realizada y documentada en protocolo,
          seguimiento semanal.

Colores, iguales en todo el formato:
    verde    la meta se cumplió
    rojo     la meta no se cumplió
    diagonal día o semana no laborable, sin planeación o no planeado
"""
from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass
from enum import Enum

from . import almacen, dominio
from .catalogo import Catalogo

ENTIDAD = "metas"
NUM_METAS = 4

# Los dos seguimientos semanales del formato.
SEGUIMIENTOS = {
    "revision_gl": "Revisión del tablero de trabajo en equipo con líder de grupo",
    "reunion_equipo": "Reunión del equipo realizada y documentada en protocolo",
}


class Estado(Enum):
    VACIO = ""
    CUMPLIDA = "cumplida"
    NO_CUMPLIDA = "no_cumplida"
    NO_LABORABLE = "no_laborable"


ETIQUETA_ESTADO = {
    Estado.CUMPLIDA: "Meta cumplida",
    Estado.NO_CUMPLIDA: "Meta no cumplida",
    Estado.NO_LABORABLE: "Día o semana no laborable, sin producción o no planeado",
    Estado.VACIO: "Sin registrar",
}

# Las cuatro metas del formato se siguen todos los días. La constante se queda
# porque los eventos ya guardados llevan el campo, pero desde la interfaz solo
# se escribe "Diaria": una meta marcada como semanal dejaba de pedir los otros
# seis días y nadie se enteraba hasta el cierre de mes.
FRECUENCIAS = ("Diaria", "Semanal")
FRECUENCIA_UNICA = "Diaria"


@dataclass
class Meta:
    numero: int
    descripcion: str = ""
    frecuencia: str = "Diaria"

    @property
    def titulo(self) -> str:
        return f"{self.numero}. {self.descripcion}" if self.descripcion \
            else f"{self.numero}. Sin descripción"


def parse_estado(txt: str | None) -> Estado:
    try:
        return Estado(txt or "")
    except ValueError:
        return Estado.VACIO


class Metas:
    """Vista mutable del formato de metas de un tablero-mes."""

    def __init__(self, tablero_id: str, anio: int, mes: int,
                 catalogo: Catalogo, journal: almacen.Journal):
        self.tablero_id = tablero_id
        self.anio = anio
        self.mes = mes
        self.catalogo = catalogo
        self.journal = journal
        self.tablero = catalogo.tablero(tablero_id)
        self.estado = almacen.reconstruir(tablero_id, anio, mes)

    # ------------------------------------------------------------- calendario

    @property
    def dias(self) -> list[dt.date]:
        return dominio.dias_del_mes(self.anio, self.mes)

    @property
    def semanas(self) -> list[tuple[int, list[dt.date]]]:
        """Semanas ISO que tocan el mes, cada una con sus siete días."""
        return dominio.semanas_del_mes(self.anio, self.mes)

    def del_mes(self, fecha: dt.date) -> bool:
        return fecha.month == self.mes and fecha.year == self.anio

    # ----------------------------------------------------------------- metas

    def meta(self, numero: int) -> Meta:
        crudo = self.estado.get(ENTIDAD, f"meta|{numero}|definicion")
        if crudo:
            try:
                d = json.loads(crudo)
                return Meta(numero, d.get("descripcion", ""),
                            d.get("frecuencia", "Diaria"))
            except json.JSONDecodeError:
                pass
        return Meta(numero)

    def todas(self) -> list[Meta]:
        return [self.meta(n) for n in range(1, NUM_METAS + 1)]

    def definir_meta(self, numero: int, descripcion: str, frecuencia: str,
                     motivo: str = "") -> None:
        clave = f"meta|{numero}|definicion"
        anterior = self.estado.get(ENTIDAD, clave)
        valor = json.dumps({"descripcion": descripcion.strip(),
                            "frecuencia": frecuencia}, ensure_ascii=False)
        if anterior == valor:
            return
        self.journal.registrar(ENTIDAD, clave, valor, anterior, motivo)
        self.estado.valores[(ENTIDAD, clave)] = valor

    # ------------------------------------------------------- seguimiento diario

    def _get(self, clave: str) -> Estado:
        return parse_estado(self.estado.get(ENTIDAD, clave))

    def _set(self, clave: str, estado: Estado, motivo: str = "") -> None:
        anterior = self.estado.get(ENTIDAD, clave)
        valor = estado.value
        if anterior == valor:
            return
        self.journal.registrar(ENTIDAD, clave, valor, anterior, motivo)
        if valor:
            self.estado.valores[(ENTIDAD, clave)] = valor
        else:
            self.estado.valores.pop((ENTIDAD, clave), None)

    def dia_meta(self, numero: int, fecha: dt.date) -> Estado:
        return self._get(f"meta|{numero}|{fecha.isoformat()}")

    def fijar_dia_meta(self, numero: int, fecha: dt.date, estado: Estado,
                       motivo: str = "") -> None:
        self._set(f"meta|{numero}|{fecha.isoformat()}", estado, motivo)

    def dia_seguridad(self, fecha: dt.date) -> Estado:
        return self._get(f"seguridad|{fecha.isoformat()}")

    def fijar_dia_seguridad(self, fecha: dt.date, estado: Estado,
                            motivo: str = "") -> None:
        self._set(f"seguridad|{fecha.isoformat()}", estado, motivo)

    # ----------------------------------------------------- seguimiento semanal

    def semanal(self, clave: str, kw: int) -> Estado:
        return self._get(f"{clave}|{kw}")

    def fijar_semanal(self, clave: str, kw: int, estado: Estado,
                      motivo: str = "") -> None:
        self._set(f"{clave}|{kw}", estado, motivo)

    # --------------------------------------------------------------- resumen

    def resumen_meta(self, numero: int) -> tuple[int, int, int]:
        """(cumplidos, no cumplidos, no laborables) de los días del mes."""
        c = n = l = 0
        for d in self.dias:
            e = self.dia_meta(numero, d)
            c += e is Estado.CUMPLIDA
            n += e is Estado.NO_CUMPLIDA
            l += e is Estado.NO_LABORABLE
        return c, n, l

    def resumen_seguridad(self) -> tuple[int, int, int]:
        c = n = l = 0
        for d in self.dias:
            e = self.dia_seguridad(d)
            c += e is Estado.CUMPLIDA
            n += e is Estado.NO_CUMPLIDA
            l += e is Estado.NO_LABORABLE
        return c, n, l

    def cumplimiento(self, numero: int) -> float | None:
        """Porcentaje de días cumplidos sobre los días con registro real."""
        c, n, _ = self.resumen_meta(numero)
        total = c + n
        return (c / total * 100) if total else None

    def dias_sin_registrar(self, hasta: dt.date | None = None) -> int:
        """Días laborables ya pasados que ninguna meta ni seguridad registró."""
        tope = hasta or dt.date.today()
        pendientes = 0
        for d in self.dias:
            if d > tope:
                continue
            marcado = any(
                self.dia_meta(n, d) is not Estado.VACIO
                for n in range(1, NUM_METAS + 1)
            ) or self.dia_seguridad(d) is not Estado.VACIO
            if not marcado:
                pendientes += 1
        return pendientes
