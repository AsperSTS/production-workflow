"""
Configuracion global de la planta: horarios de turno.

Es global a proposito: si el turno 1 come de 10 a 11, TODOS los del turno 1
comen de 10 a 11. No se configura por tablero.

Se guarda append-only igual que todo lo demas (flujo turnos/<numero>), asi
que queda el rastro de quien cambio un horario y cuando.

Reparto de cuadrantes por defecto (derivado, editable desde Ajustes):

    Turno 1   06:00 -> 14:00, comida 10:00-11:00
              C1 06-08   C2 08-10   [comida]   C3 11-13   C4 13-14

Un turno de 8 h con 1 h de comida deja 7 h de trabajo, que no se parten en
4 bloques de 2 h: el ultimo cuadrante queda mas corto. Si el reparto real es
otro, se ajusta desde la pantalla de Ajustes sin tocar codigo.
"""
from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass, field

from . import almacen, rutas

ENTIDAD = "turno"
ENTIDAD_KSU = "ksu"
NUM_CUADRANTES = 4

# Version del estandar (KSU) con la que se captura.
#
# ==========================================================================
#  ESTO SE CAMBIA AQUI, EN EL CODIGO, Y SE VUELVE A COMPILAR. Nunca desde la
#  interfaz. Es la version del software para compliance y trazabilidad: si
#  cualquiera pudiera editarla en caliente dejaria de identificar que codigo
#  produjo cada dato, que es exactamente para lo que sirve.
# ==========================================================================
KSU = "KSU 1.00 2026"

# Nombre anterior, por si algo externo todavia lo importa.
KSU_POR_DEFECTO = KSU

# Version de la aplicacion. Es OTRA COSA que el KSU y conviene no mezclarlas:
# el KSU es la version del estandar de captura, con la que se atribuye un dato
# a las reglas con las que se tomo; esto es la version del programa, para poder
# decir por telefono "estoy en la 3.0" cuando algo no cuadra.
# 2.x fue el escritorio (PySide6 + SharePoint); 3.x es la version web.
APP_VERSION = "3.0.0-dev"
APP_NOMBRE = "TABLEROS MA"


def _t(txt: str) -> dt.time:
    h, m = txt.split(":")
    return dt.time(int(h), int(m))


def _s(t: dt.time) -> str:
    return f"{t.hour:02d}:{t.minute:02d}"


def _minutos(t: dt.time) -> int:
    return t.hour * 60 + t.minute


def _desde_minutos(m: int) -> dt.time:
    m %= 24 * 60
    return dt.time(m // 60, m % 60)


@dataclass
class Turno:
    numero: int
    nombre: str
    inicio: dt.time
    fin: dt.time
    comida_inicio: dt.time
    comida_fin: dt.time
    cuadrantes: list[tuple[dt.time, dt.time]] = field(default_factory=list)

    # --------------------------------------------------------------- calculo

    @property
    def cruza_medianoche(self) -> bool:
        return _minutos(self.fin) <= _minutos(self.inicio)

    @property
    def duracion_minutos(self) -> int:
        d = _minutos(self.fin) - _minutos(self.inicio)
        return d + 24 * 60 if d <= 0 else d

    @property
    def comida_minutos(self) -> int:
        d = _minutos(self.comida_fin) - _minutos(self.comida_inicio)
        return d + 24 * 60 if d <= 0 else d

    @property
    def trabajo_minutos(self) -> int:
        return self.duracion_minutos - self.comida_minutos

    @property
    def horario(self) -> str:
        return f"{_s(self.inicio)} a {_s(self.fin)}"

    @property
    def horario_comida(self) -> str:
        return f"{_s(self.comida_inicio)} a {_s(self.comida_fin)}"

    def rango_cuadrante(self, q: int) -> str:
        """q es 1..4. Texto explicito, sin abreviaturas."""
        if 1 <= q <= len(self.cuadrantes):
            ini, fin = self.cuadrantes[q - 1]
            return f"{_s(ini)} a {_s(fin)}"
        return ""

    def minutos_cuadrante(self, q: int) -> int:
        if not (1 <= q <= len(self.cuadrantes)):
            return 0
        ini, fin = self.cuadrantes[q - 1]
        d = _minutos(fin) - _minutos(ini)
        return d + 24 * 60 if d <= 0 else d

    def incoherencias(self) -> list[str]:
        """Avisos para la pantalla de Ajustes. No impiden guardar."""
        avisos = []
        suma = sum(self.minutos_cuadrante(q) for q in range(1, NUM_CUADRANTES + 1))
        if suma != self.trabajo_minutos:
            avisos.append(
                f"Los 4 cuadrantes suman {suma // 60} horas {suma % 60:02d} minutos, "
                f"pero el turno tiene {self.trabajo_minutos // 60} horas "
                f"{self.trabajo_minutos % 60:02d} minutos de trabajo "
                f"(descontando la comida)."
            )
        ini_c, fin_c = _minutos(self.comida_inicio), _minutos(self.comida_fin)
        for q in range(1, NUM_CUADRANTES + 1):
            a, b = self.cuadrantes[q - 1]
            if ini_c < _minutos(b) and _minutos(a) < fin_c and not self.cruza_medianoche:
                avisos.append(
                    f"El cuadrante {q} ({self.rango_cuadrante(q)}) se encima con "
                    f"la hora de comida ({self.horario_comida})."
                )
        return avisos

    # ------------------------------------------------------------ serializar

    def a_dict(self) -> dict:
        return {
            "numero": self.numero,
            "nombre": self.nombre,
            "inicio": _s(self.inicio),
            "fin": _s(self.fin),
            "comida_inicio": _s(self.comida_inicio),
            "comida_fin": _s(self.comida_fin),
            "cuadrantes": [[_s(a), _s(b)] for a, b in self.cuadrantes],
        }

    @staticmethod
    def de_dict(d: dict) -> "Turno":
        return Turno(
            numero=int(d["numero"]),
            nombre=d.get("nombre", f"Turno {d['numero']}"),
            inicio=_t(d["inicio"]), fin=_t(d["fin"]),
            comida_inicio=_t(d["comida_inicio"]), comida_fin=_t(d["comida_fin"]),
            cuadrantes=[(_t(a), _t(b)) for a, b in d.get("cuadrantes", [])],
        )


def repartir_cuadrantes(inicio: dt.time, fin: dt.time,
                        comida_inicio: dt.time, comida_fin: dt.time
                        ) -> list[tuple[dt.time, dt.time]]:
    """
    Reparto por defecto: bloques de 2 horas, saltando la comida, y el ultimo
    cuadrante absorbe el tiempo que sobra.
    """
    ini_m = _minutos(inicio)
    ini_c, fin_c = _minutos(comida_inicio), _minutos(comida_fin)
    if ini_c < ini_m:
        ini_c += 24 * 60
    if fin_c < ini_c:
        fin_c += 24 * 60
    fin_m = _minutos(fin)
    if fin_m <= ini_m:
        fin_m += 24 * 60

    bloques: list[tuple[int, int]] = []
    cursor = ini_m
    for i in range(NUM_CUADRANTES):
        ultimo = i == NUM_CUADRANTES - 1
        if cursor >= ini_c and cursor < fin_c:
            cursor = fin_c
        termina = fin_m if ultimo else min(cursor + 120, fin_m)
        if not ultimo and cursor < ini_c < termina:
            termina = ini_c
        bloques.append((cursor, termina))
        cursor = termina
    return [(_desde_minutos(a), _desde_minutos(b)) for a, b in bloques]


def _turno_por_defecto(numero: int, inicio: str, fin: str,
                       c_ini: str, c_fin: str) -> Turno:
    t = Turno(numero, f"Turno {numero}", _t(inicio), _t(fin), _t(c_ini), _t(c_fin))
    t.cuadrantes = repartir_cuadrantes(t.inicio, t.fin, t.comida_inicio, t.comida_fin)
    return t


def turnos_por_defecto() -> dict[int, Turno]:
    return {
        1: _turno_por_defecto(1, "06:00", "14:00", "10:00", "11:00"),
        2: _turno_por_defecto(2, "14:00", "22:00", "18:00", "19:00"),
        3: _turno_por_defecto(3, "22:00", "06:00", "02:00", "03:00"),
    }


# ------------------------------------------------------------- persistencia

def cargar_turnos() -> dict[int, Turno]:
    """Defaults + lo que se haya cambiado desde Ajustes (last-write-wins)."""
    turnos = turnos_por_defecto()
    for ev in _eventos():
        if ev.entidad != ENTIDAD or not ev.valor:
            continue
        try:
            t = Turno.de_dict(json.loads(ev.valor))
        except (json.JSONDecodeError, KeyError, ValueError):
            continue
        if not t.cuadrantes:
            t.cuadrantes = repartir_cuadrantes(
                t.inicio, t.fin, t.comida_inicio, t.comida_fin
            )
        turnos[t.numero] = t
    return turnos


def guardar_turno(turno: Turno, usuario, motivo: str = "") -> None:
    """Anexa el cambio. Nunca reescribe: queda el historial de horarios."""
    anterior = cargar_turnos().get(turno.numero)
    ev = almacen.Evento(
        ts=almacen.ahora_iso(), usuario_nc=usuario.nc,
        usuario_nombre=usuario.nombre, rol=usuario.rol, pc=rutas.nombre_pc(),
        seq=0, entidad=ENTIDAD, tablero="(global)",
        clave=f"turno|{turno.numero}",
        valor=json.dumps(turno.a_dict(), ensure_ascii=False),
        anterior=json.dumps(anterior.a_dict(), ensure_ascii=False) if anterior else "",
        motivo=motivo,
    )
    # Un flujo por turno: cambiar el horario del 1 y el del 2 no compite.
    almacen.anexar(rutas.turno(turno.numero), [ev])


def _eventos() -> list[almacen.Evento]:
    """
    Todos los eventos de configuracion, de todas las maquinas, ya ordenados.

    El horario vigente es la fusion de los flujos de los tres turnos por
    marca de tiempo.
    """
    return almacen.leer_prefijo(rutas.PREFIJO_TURNOS)


def ksu() -> str:
    """
    Version del estandar vigente. Sale del codigo y de ningun otro sitio.

    No se leen eventos ni archivos a proposito: la version tiene que quedar
    fijada por el binario que se instalo, para que un dato siempre se pueda
    atribuir a la version del software que lo capturo.
    """
    return KSU


def historial_ksu() -> list[tuple[str, str]]:
    """
    (fecha, version) de las versiones que hubo, para la dimension de Power BI.

    Se conservan los cambios que quedaron registrados cuando la version se
    podia editar desde la aplicacion, para no perder la trazabilidad de lo
    capturado entonces. De aqui en adelante solo crece al recompilar.
    """
    out: list[tuple[str, str]] = []
    for ev in _eventos():
        if ev.entidad == ENTIDAD_KSU and ev.valor:
            out.append((ev.ts[:10], ev.valor))
    return out


def turno_de(numero: str | int | None) -> Turno | None:
    if numero in (None, ""):
        return None
    try:
        return cargar_turnos().get(int(numero))
    except (TypeError, ValueError):
        return None
