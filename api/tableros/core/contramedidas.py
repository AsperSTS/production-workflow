"""
Listas de contramedidas del grupo (M/G-4M42).

Hay una lista POR FORMATO: la de la evaluación de rutina y la del formato de metas.
Son hojas distintas en el tablero de papel y se numeran por separado, así que
aquí también viven en archivos separados y cada una lleva su propio 1, 2, 3…
Mezclarlas rompería la referencia cruzada del impreso, donde el número escrito
en una celda de rutina apunta a la lista de rutina.

A diferencia de los demás formatos, estas listas son ANUALES: la numeración
corre de 1 en adelante durante todo el año y una contramedida abierta en julio
se puede cerrar en septiembre. Por eso viven en su propio archivo, no en el
del mes.

Estatus, tal cual el formato impreso:
    1 Problema notificado    3 Medida implementada    0 Medida cancelada
    2 Medida definida        4 Medida efectiva
"""
from __future__ import annotations

import datetime as dt
import json
from dataclasses import asdict, dataclass, field

import sqlalchemy as sa

from .. import bd
from . import almacen, rutas
from .catalogo import Catalogo

ENTIDAD = "contramedidas"

# Los dos formatos que generan contramedidas, con el nombre que ve el usuario.
FORMATO_RUTINA = "rutina"
FORMATO_METAS = "metas"
FORMATO_5S = "cincos"
FORMATOS = {
    FORMATO_RUTINA: "Contramedidas de la evaluación de rutina",
    FORMATO_METAS: "Contramedidas del formato de metas",
    FORMATO_5S: "Contramedidas de la evaluación 5S",
}

ESTATUS = {
    1: "Problema notificado",
    2: "Medida definida",
    3: "Medida implementada",
    4: "Medida efectiva",
    0: "Medida cancelada",
}
# Orden en que se presentan: el avance natural primero, cancelada al final.
ORDEN_ESTATUS = [1, 2, 3, 4, 0]
ABIERTOS = {1, 2, 3}          # todavía requieren seguimiento
CERRADOS = {4, 0}


@dataclass
class Contramedida:
    numero: int
    fecha: str = ""                  # cuándo se detectó
    descripcion: str = ""            # descripción y causa de la no conformidad
    hallado_por: str = ""
    accion_correctiva: str = ""
    responsable: str = ""
    fecha_meta: str = ""
    estatus: int = 1
    origen_fecha: str = ""           # día del hallazgo que la originó
    origen_punto: int | None = None  # punto de la lista de revisión (RUTINA y 5S)
    # Qué la originó dentro del formato de metas: la meta 1..4, la seguridad o
    # uno de los dos seguimientos semanales. Vacío si nació a mano.
    origen_bloque: str = ""

    @property
    def estatus_texto(self) -> str:
        return ESTATUS.get(self.estatus, "Sin estatus")

    @property
    def abierta(self) -> bool:
        return self.estatus in ABIERTOS

    @property
    def vencida(self) -> bool:
        if not self.abierta or not self.fecha_meta:
            return False
        try:
            return dt.date.fromisoformat(self.fecha_meta) < dt.date.today()
        except ValueError:
            return False

    @property
    def dias_para_meta(self) -> int | None:
        if not self.fecha_meta:
            return None
        try:
            return (dt.date.fromisoformat(self.fecha_meta) - dt.date.today()).days
        except ValueError:
            return None

    @property
    def origen(self) -> str:
        # 5S guarda las dos cosas —la categoría en el bloque y el punto dentro
        # de ella—, así que se mira primero: si no, una medida de 5S diría que
        # nació en RUTINA, y en una auditoría el rastro lleva a la hoja que no es.
        if self.origen_fecha and self.origen_punto and self.origen_bloque:
            return (f"{self.origen_bloque}, punto {self.origen_punto} "
                    f"del {self.origen_fecha}")
        if self.origen_fecha and self.origen_punto:
            return f"Evaluación de rutina del {self.origen_fecha}, punto {self.origen_punto}"
        if self.origen_fecha and self.origen_bloque:
            return f"Metas: {self.origen_bloque}, {self.origen_fecha}"
        return "Registro manual"

    def completa(self) -> list[str]:
        """Campos que faltan para que la contramedida sirva en una auditoría."""
        faltan = []
        if len(self.descripcion.strip()) < 10:
            faltan.append("la descripción y causa de la no conformidad")
        if not self.hallado_por.strip():
            faltan.append("quién la encontró")
        if self.estatus >= 2 and len(self.accion_correctiva.strip()) < 10:
            faltan.append("la acción correctiva")
        if self.estatus >= 2 and not self.responsable.strip():
            faltan.append("el responsable")
        if self.estatus >= 2 and not self.fecha_meta:
            faltan.append("la fecha meta")
        return faltan


@dataclass
class Lista:
    """
    Las contramedidas de UN formato de un tablero durante un año.

    `formato` es "rutina" o "metas". Cada una guarda en su propio archivo y lleva
    su propia numeración, igual que las dos hojas del tablero de papel.
    """

    tablero_id: str
    anio: int
    catalogo: Catalogo
    journal: almacen.Journal
    formato: str = FORMATO_RUTINA
    _items: dict[int, Contramedida] = field(default_factory=dict)
    # JSON tal como quedo escrito. Se compara contra esto y no contra el objeto
    # vivo: quien llama suele mutar la contramedida y luego guardarla, y
    # comparando contra el objeto el cambio parecia inexistente.
    _persistido: dict[int, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.formato not in FORMATOS:
            raise ValueError(f"Formato de contramedidas desconocido: {self.formato}")
        self.tablero = self.catalogo.tablero(self.tablero_id)
        self.recargar()

    @property
    def entidad(self) -> str:
        """
        Nombre del almacén de este formato.

        El de rutina conserva el nombre original ("contramedidas") para no dejar
        huérfano lo ya capturado antes de separar las listas; el de metas usa
        su propio sufijo.
        """
        return ENTIDAD if self.formato == FORMATO_RUTINA else f"{ENTIDAD}_{self.formato}"

    @property
    def titulo(self) -> str:
        return FORMATOS[self.formato]

    # ------------------------------------------------------------- lectura

    def recargar(self) -> None:
        self._items = {}
        self._persistido = {}
        eventos = almacen.leer_eventos(
            rutas.anuales_de(self.entidad, self.tablero_id, self.anio))
        for ev in eventos:
            if not ev.clave.isdigit():
                continue
            numero = int(ev.clave)
            if not ev.valor:
                self._items.pop(numero, None)
                self._persistido.pop(numero, None)
                continue
            try:
                d = json.loads(ev.valor)
            except json.JSONDecodeError:
                continue
            d["numero"] = numero
            self._items[numero] = Contramedida(**{
                k: v for k, v in d.items()
                if k in Contramedida.__dataclass_fields__
            })
            self._persistido[numero] = ev.valor

    def todas(self) -> list[Contramedida]:
        return [self._items[n] for n in sorted(self._items)]

    def get(self, numero: int) -> Contramedida | None:
        return self._items.get(numero)

    def abiertas(self) -> list[Contramedida]:
        return [c for c in self.todas() if c.abierta]

    def vencidas(self) -> list[Contramedida]:
        return [c for c in self.todas() if c.vencida]

    def del_mes(self, mes: int) -> list[Contramedida]:
        return [c for c in self.todas() if c.fecha[5:7] == f"{mes:02d}"]

    def siguiente_numero(self) -> int:
        # The lock lasts through commit. Refresh after waiting: another
        # transaction may have appended since this list was constructed.
        flujo = rutas.archivo_anual(self.entidad, self.tablero_id, self.anio)
        bd.conexion().execute(sa.text(
            "SELECT pg_advisory_xact_lock(hashtextextended(:flujo, 0))"),
            {"flujo": flujo})
        almacen.invalidar_flujo(flujo)
        self.recargar()
        return max(self._items, default=0) + 1

    def resumen(self) -> dict[int, int]:
        conteo = {e: 0 for e in ORDEN_ESTATUS}
        for c in self.todas():
            conteo[c.estatus] = conteo.get(c.estatus, 0) + 1
        return conteo

    # ------------------------------------------------------------ escritura

    def guardar(self, c: Contramedida, motivo: str = "") -> None:
        datos = asdict(c)
        datos.pop("numero", None)
        valor = json.dumps(datos, ensure_ascii=False)
        prev = self._persistido.get(c.numero, "")
        if prev == valor:
            return
        self._anexar(str(c.numero), valor, prev, motivo)
        self._items[c.numero] = c
        self._persistido[c.numero] = valor

    def cancelar(self, numero: int, motivo: str) -> None:
        """No se borra: se marca como cancelada, que es lo que pide auditoría."""
        c = self._items.get(numero)
        if c is None:
            return
        c.estatus = 0
        self.guardar(c, motivo)

    def abrir_desde_rutina(self, fecha: dt.date, punto: int, descripcion: str,
                        hallado_por: str) -> Contramedida:
        c = Contramedida(
            numero=self.siguiente_numero(),
            fecha=fecha.isoformat(),
            descripcion=descripcion,
            hallado_por=hallado_por,
            estatus=1,
            origen_fecha=fecha.isoformat(),
            origen_punto=punto,
        )
        self.guardar(c, "Abierta desde un punto no conforme de la evaluación de rutina")
        return c

    def abrir_desde_5s(self, fecha: dt.date, categoria: int, punto: int,
                       descripcion: str, hallado_por: str) -> Contramedida:
        """
        Un punto 5S no conforme abre su contramedida, igual que en RUTINA.

        En la hoja impresa el número que se escribe en la casilla ES el de
        esta lista, así que abrirla aquí y anotar el número allá es el mismo
        gesto que hace el portavoz con el lápiz.
        """
        c = Contramedida(
            numero=self.siguiente_numero(),
            fecha=fecha.isoformat(),
            descripcion=descripcion,
            hallado_por=hallado_por,
            estatus=1,
            origen_fecha=fecha.isoformat(),
            origen_punto=punto,
            origen_bloque=f"5S · categoría {categoria}",
        )
        self.guardar(c, "Abierta desde un punto no conforme de la evaluación 5S")
        return c

    def abrir_desde_metas(self, fecha: dt.date, bloque: str, descripcion: str,
                          hallado_por: str) -> Contramedida:
        """Una meta no cumplida también obliga a definir qué se va a hacer."""
        c = Contramedida(
            numero=self.siguiente_numero(),
            fecha=fecha.isoformat(),
            descripcion=descripcion,
            hallado_por=hallado_por,
            estatus=1,
            origen_fecha=fecha.isoformat(),
            origen_bloque=bloque,
        )
        self.guardar(c, "Abierta desde una meta no cumplida")
        return c

    def _anexar(self, clave: str, valor: str, anterior: str, motivo: str) -> None:
        ev = almacen.Evento(
            ts=almacen.ahora_iso(), usuario_nc=self.journal.usuario.nc,
            usuario_nombre=self.journal.usuario.nombre,
            rol=self.journal.usuario.rol, pc=rutas.nombre_pc(), seq=0,
            entidad=self.entidad, tablero=self.tablero_id, clave=clave,
            valor=valor, anterior=anterior, motivo=motivo,
        )
        almacen.anexar(
            rutas.archivo_anual(self.entidad, self.tablero_id, self.anio), [ev])
