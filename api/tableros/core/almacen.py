"""
Persistencia: bitácora append-only en PostgreSQL + reconstrucción de estado.

Regla única del diseño, heredada del MVP: la aplicación NUNCA reescribe un
dato. Solo anexa eventos, y el estado de un tablero-mes es la reproducción
ordenada de su bitácora. En el escritorio esa bitácora eran archivos NDJSON en
SharePoint; aquí son renglones de la tabla `eventos`, y la base impide
modificarlos o borrarlos (ver `tableros/esquema.py`).

Se conservan los nombres de las funciones del MVP (`reconstruir`, `Journal`,
`leer_plantilla`, `anexar_plantilla`…) para que el dominio no cambie. La
diferencia está debajo: donde había un `open(ruta, "a")` ahora hay un INSERT
dentro de la transacción de la petición.

Se conserva también el seguro contra duplicados: al leer, los eventos con la
misma firma se descartan. Con la base de por medio ya no hay copias en
conflicto de OneDrive, pero importar dos veces la bitácora del MVP tampoco
debe contar nada doble, y la restricción única `(flujo, firma)` lo garantiza
desde la escritura.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from dataclasses import asdict, dataclass, field
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert as pg_insert

from .. import bd, esquema
from ..ajustes import ajustes
from . import rutas

if TYPE_CHECKING:
    from .auth import Usuario


def _zona() -> ZoneInfo:
    return ZoneInfo(ajustes().zona_horaria)


def ahora_iso() -> str:
    """Hora de la planta, sin zona, con microsegundos: el formato del MVP."""
    return dt.datetime.now(_zona()).replace(tzinfo=None).isoformat(
        timespec="microseconds")


def _a_instante(ts: str) -> dt.datetime:
    """Texto ISO de hora local de la planta -> instante con zona."""
    d = dt.datetime.fromisoformat(ts)
    return d if d.tzinfo else d.replace(tzinfo=_zona())


def _a_texto(instante: dt.datetime) -> str:
    """Instante de la base -> texto ISO de hora local, igual que en el MVP."""
    return instante.astimezone(_zona()).replace(tzinfo=None).isoformat(
        timespec="microseconds")


@dataclass
class Evento:
    """Un cambio atómico. La unión ordenada de todos los eventos ES el estado."""

    ts: str
    usuario_nc: str
    usuario_nombre: str
    rol: str
    pc: str
    seq: int
    entidad: str          # asistencia | rutina | metas | contramedidas | flex | plantilla
    tablero: str
    clave: str            # p.ej. "2026-07-15|404719|2"
    valor: str
    anterior: str = ""
    motivo: str = ""      # obligatorio al editar un mes cerrado
    # Quién dio permiso para tocar un día ya cerrado. Va DENTRO del evento: el
    # permiso solo significa algo pegado al cambio concreto que autorizó.
    autorizado_por: str = ""

    def orden(self) -> tuple:
        return (self.ts, self.pc, self.seq)


def _firma(e: Evento) -> tuple:
    """Identidad de un evento, para descartar duplicados exactos."""
    return (e.ts, e.pc, e.seq, e.entidad, e.tablero, e.clave, e.valor)


def _huella(obj) -> str:
    texto = json.dumps(obj, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


# ------------------------------------------------------------ caché

def _cache() -> dict | None:
    ctx = bd.contexto()
    return ctx.cache if ctx is not None else None


def invalidar_flujo(flujo: str) -> None:
    """Discard request-local event reads after writes or transaction locks."""
    cache = _cache()
    if cache is None:
        return
    for k in [k for k in cache if k[0] == "flujos" and flujo in k[1]]:
        del cache[k]
    for k in [k for k in cache if k[0] == "prefijo" and flujo.startswith(k[1])]:
        del cache[k]


# ----------------------------------------------------------- eventos

def anexar(flujo: str, eventos: list[Evento]) -> int:
    """Anexa eventos a un flujo. Append puro: no reescribe nada previo."""
    if not eventos:
        return 0
    filas = [
        {**asdict(e), "flujo": flujo, "ts": _a_instante(e.ts),
         "firma": _huella(list(_firma(e)))}
        for e in eventos
    ]
    stmt = pg_insert(esquema.eventos).on_conflict_do_nothing(
        index_elements=["flujo", "firma"])
    bd.conexion().execute(stmt, filas)
    invalidar_flujo(flujo)
    return len(filas)


_COLUMNAS = [esquema.eventos.c[n] for n in (
    "ts", "usuario_nc", "usuario_nombre", "rol", "pc", "seq", "entidad",
    "tablero", "clave", "valor", "anterior", "motivo", "autorizado_por")]


def _deduplicar(filas) -> list[Evento]:
    out: list[Evento] = []
    vistos: set[tuple] = set()
    for f in filas:
        ev = Evento(**{**f, "ts": _a_texto(f["ts"])})
        firma = _firma(ev)
        if firma in vistos:
            continue
        vistos.add(firma)
        out.append(ev)
    # Orden del MVP: (ts, pc, seq). Los empates conservan el orden de
    # inserción porque la consulta ya viene ordenada por id.
    out.sort(key=Evento.orden)
    return out


def leer_eventos(flujos: list[str]) -> list[Evento]:
    """Los eventos de uno o varios flujos, ordenados y sin duplicados."""
    if not flujos:
        return []
    llave = ("flujos", tuple(sorted(set(flujos))))
    cache = _cache()
    if cache is not None and llave in cache:
        return list(cache[llave])
    consulta = (sa.select(*_COLUMNAS)
                .where(esquema.eventos.c.flujo.in_(llave[1]))
                .order_by(esquema.eventos.c.id))
    out = _deduplicar(bd.conexion().execute(consulta).mappings())
    if cache is not None:
        cache[llave] = out
    return list(out)


def leer_prefijo(prefijo: str) -> list[Evento]:
    """Todos los flujos que empiezan igual, p. ej. los horarios de turno."""
    llave = ("prefijo", prefijo)
    cache = _cache()
    if cache is not None and llave in cache:
        return list(cache[llave])
    consulta = (sa.select(*_COLUMNAS)
                .where(esquema.eventos.c.flujo.startswith(prefijo, autoescape=True))
                .order_by(esquema.eventos.c.id))
    out = _deduplicar(bd.conexion().execute(consulta).mappings())
    if cache is not None:
        cache[llave] = out
    return list(out)


class Journal:
    """Escritor append-only con búfer. Un journal por tablero y mes."""

    def __init__(self, tablero: str, anio: int, mes: int, usuario: Usuario):
        self.tablero = tablero
        self.anio = anio
        self.mes = mes
        self.usuario = usuario
        self.flujo = rutas.bitacora(tablero, anio, mes)
        self.pc = rutas.nombre_pc()
        self._buffer: list[Evento] = []
        self._seq = 0
        # La unidad de trabajo vuelca los journals antes de confirmar, así que
        # nada capturado en una petición se queda en el búfer.
        ctx = bd.contexto()
        if ctx is not None:
            ctx.journals.append(self)

    def registrar(self, entidad: str, clave: str, valor: str,
                  anterior: str = "", motivo: str = "",
                  autorizado_por: str = "") -> Evento:
        self._seq += 1
        ev = Evento(
            ts=ahora_iso(), usuario_nc=self.usuario.nc,
            usuario_nombre=self.usuario.nombre, rol=self.usuario.rol,
            pc=self.pc, seq=self._seq, entidad=entidad, tablero=self.tablero,
            clave=clave, valor=valor, anterior=anterior, motivo=motivo,
            autorizado_por=autorizado_por,
        )
        self._buffer.append(ev)
        return ev

    @property
    def pendientes(self) -> int:
        return len(self._buffer)

    def flush(self) -> int:
        """Anexa el búfer a la bitácora. Append puro: no reescribe nada previo."""
        if not self._buffer:
            return 0
        n = anexar(self.flujo, self._buffer)
        self._buffer.clear()
        return n

    def cerrar(self) -> None:
        self.flush()


@dataclass
class Estado:
    """Resultado de reproducir la bitácora de un tablero-mes."""

    valores: dict[tuple[str, str], str] = field(default_factory=dict)
    ultimo_por_clave: dict[tuple[str, str], Evento] = field(default_factory=dict)
    eventos: int = 0
    journals: list[str] = field(default_factory=list)
    # Se conserva por compatibilidad: con la base de por medio no hay líneas
    # truncadas por un corte de luz.
    corruptas: int = 0

    def get(self, entidad: str, clave: str, defecto: str = "") -> str:
        return self.valores.get((entidad, clave), defecto)

    def autor(self, entidad: str, clave: str) -> Evento | None:
        return self.ultimo_por_clave.get((entidad, clave))

    def de_entidad(self, entidad: str) -> dict[str, str]:
        return {k[1]: v for k, v in self.valores.items() if k[0] == entidad}


def reconstruir(tablero: str, anio: int, mes: int) -> Estado:
    """
    Reproduce la bitácora del tablero-mes en orden y devuelve el estado.

    Last-write-wins por clave. El resultado es siempre el mismo, lo lea quien
    lo lea.
    """
    flujos = rutas.bitacoras_del_mes(tablero, anio, mes)
    eventos = leer_eventos(flujos)
    est = Estado(eventos=len(eventos), journals=flujos)
    for ev in eventos:
        clave = (ev.entidad, ev.clave)
        if ev.valor == "":
            est.valores.pop(clave, None)
        else:
            est.valores[clave] = ev.valor
        est.ultimo_por_clave[clave] = ev
    return est


def leer_plantilla(tablero: str) -> list[Evento]:
    """Eventos de plantilla (altas, bajas, cambios de letra, puestos). Permanentes."""
    return leer_eventos(rutas.plantillas_de(tablero))


def anexar_plantilla(tablero: str, eventos: list[Evento]) -> None:
    anexar(rutas.plantilla(tablero), eventos)


# --------------------------------------------------------- registros

def leer_registro(nombre: str) -> list[dict]:
    """
    Todas las líneas de un registro de configuración, ordenadas por su `ts`.

    Es lo que en el MVP era recorrer `config/<nombre>/*.ndjson` y ordenar.
    """
    if nombre not in rutas.REGISTROS:
        raise ValueError(f"Registro desconocido: {nombre}")
    llave = ("registro", nombre)
    cache = _cache()
    if cache is not None and llave in cache:
        return [dict(d) for d in cache[llave]]
    t = esquema.registros
    consulta = (sa.select(t.c.datos).where(t.c.registro == nombre)
                .order_by(t.c.ts, t.c.id))
    out = [dict(fila.datos) for fila in bd.conexion().execute(consulta)]
    if cache is not None:
        cache[llave] = out
    return [dict(d) for d in out]


def anexar_registro(nombre: str, clave, datos: dict) -> None:
    """Anexa una línea al registro de UN dato, nombrado por su propia llave."""
    if nombre not in rutas.REGISTROS:
        raise ValueError(f"Registro desconocido: {nombre}")
    fila = {
        "registro": nombre, "llave": rutas.llave(clave),
        "ts": str(datos.get("ts", "")), "datos": datos,
        "firma": _huella(datos),
    }
    stmt = pg_insert(esquema.registros).on_conflict_do_nothing(
        index_elements=["registro", "llave", "firma"])
    bd.conexion().execute(stmt, [fila])
    cache = _cache()
    if cache is not None:
        cache.pop(("registro", nombre), None)
