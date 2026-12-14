"""
Aviso de cambios: qué se modificó en la línea, cuándo y a quién preguntarle.

Mismo mecanismo que las contramedidas —lista anual, numeración corrida,
journal append-only— porque el problema es idéntico: renglones que se
capturan, se corrigen y a veces se retiran, y de los que hay que poder decir
después quién los tocó.

Con una diferencia importante: "eliminar" NO borra. Marca el aviso como
retirado y lo saca de la lista de trabajo, pero el renglón sigue en el
histórico con estado Eliminado. Un cambio de línea que se anunció y luego se
deshizo es información, no basura.

Columnas del formato impreso:
    Fecha · Puesto de trabajo afectado · Descripción de la modificación ·
    Información adicional (documentos) · Persona de contacto
"""
from __future__ import annotations

import datetime as dt
import json
from dataclasses import asdict, dataclass, field

from . import almacen, rutas
from .catalogo import Catalogo

ENTIDAD = "avisos"

ACTIVO = "activo"
ELIMINADO = "eliminado"

ESTADOS = {
    ACTIVO: "Vigente",
    ELIMINADO: "Eliminado",
}


@dataclass
class Aviso:
    numero: int
    fecha: str = ""                  # cuándo se hace el cambio
    puesto: str = ""                 # puesto de trabajo afectado
    descripcion: str = ""            # descripción de la modificación
    informacion: str = ""            # información adicional (documentos)
    contacto: str = ""               # persona de contacto
    estado: str = ACTIVO
    motivo_baja: str = ""

    @property
    def vigente(self) -> bool:
        return self.estado == ACTIVO

    @property
    def estado_texto(self) -> str:
        return ESTADOS.get(self.estado, self.estado)

    def faltantes(self) -> list[str]:
        """Qué le falta para estar completo. Vacío significa que está listo."""
        faltan = []
        if not self.fecha:
            faltan.append("la fecha")
        if not self.puesto.strip():
            faltan.append("el puesto de trabajo afectado")
        if len(self.descripcion.strip()) < 5:
            faltan.append("la descripción de la modificación")
        if not self.contacto.strip():
            faltan.append("la persona de contacto")
        return faltan

    @property
    def completo(self) -> bool:
        return not self.faltantes()

    @property
    def mes(self) -> int:
        try:
            return dt.date.fromisoformat(self.fecha).month
        except (ValueError, TypeError):
            return 0


@dataclass
class ListaAvisos:
    """Los avisos de cambio de un tablero durante un año."""

    tablero_id: str
    anio: int
    catalogo: Catalogo
    journal: object
    _items: dict[int, Aviso] = field(default_factory=dict)
    # El JSON tal como quedó escrito. Se compara contra esto y no contra el
    # objeto vivo: quien llama muta el aviso y luego lo guarda, y comparando
    # contra el objeto el cambio parecía inexistente.
    _persistido: dict[int, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.tablero = self.catalogo.tablero(self.tablero_id)
        self.recargar()

    # -------------------------------------------------------------- lectura

    def recargar(self) -> None:
        self._items = {}
        self._persistido = {}
        eventos = almacen.leer_eventos(
            rutas.anuales_de(ENTIDAD, self.tablero_id, self.anio))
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
            self._items[numero] = Aviso(**{
                k: v for k, v in d.items() if k in Aviso.__dataclass_fields__
            })
            self._persistido[numero] = ev.valor

    def todos(self, incluir_eliminados: bool = True) -> list[Aviso]:
        out = [self._items[n] for n in sorted(self._items)]
        return out if incluir_eliminados else [a for a in out if a.vigente]

    def get(self, numero: int) -> Aviso | None:
        return self._items.get(numero)

    def vigentes(self) -> list[Aviso]:
        return self.todos(incluir_eliminados=False)

    def incompletos(self) -> list[Aviso]:
        return [a for a in self.vigentes() if not a.completo]

    def del_mes(self, mes: int) -> list[Aviso]:
        return [a for a in self.todos() if a.mes == mes]

    def siguiente_numero(self) -> int:
        return max(self._items, default=0) + 1

    # ------------------------------------------------------------- escritura

    def nuevo(self, fecha: dt.date | None = None) -> Aviso:
        """Un aviso en blanco, ya numerado. No se guarda hasta que se llena."""
        return Aviso(numero=self.siguiente_numero(),
                     fecha=(fecha or dt.date.today()).isoformat())

    def guardar(self, a: Aviso, motivo: str = "") -> bool:
        datos = asdict(a)
        datos.pop("numero", None)
        valor = json.dumps(datos, ensure_ascii=False)
        prev = self._persistido.get(a.numero, "")
        if prev == valor:
            return False
        self._anexar(str(a.numero), valor, prev, motivo)
        self._items[a.numero] = a
        self._persistido[a.numero] = valor
        return True

    def eliminar(self, numero: int, motivo: str) -> tuple[bool, str]:
        """
        Retira un aviso de la lista de trabajo sin borrarlo.

        Queda con estado Eliminado, con su motivo y firmado por quien lo
        retiró. Sigue en el histórico: un cambio que se anunció y luego se
        canceló también es historia de la línea.
        """
        a = self._items.get(numero)
        if a is None:
            return False, f"No existe el aviso {numero}."
        if not a.vigente:
            return False, f"El aviso {numero} ya estaba eliminado."
        if len(motivo.strip()) < 4:
            return False, "Escribe el motivo: queda en la bitácora."
        a.estado = ELIMINADO
        a.motivo_baja = motivo.strip()
        self.guardar(a, motivo)
        return True, (
            f"El aviso {numero} quedó eliminado.\n\n"
            f"No se borró: sigue en el histórico marcado como Eliminado."
        )

    def restaurar(self, numero: int, motivo: str) -> tuple[bool, str]:
        a = self._items.get(numero)
        if a is None or a.vigente:
            return False, "Ese aviso no está eliminado."
        a.estado = ACTIVO
        a.motivo_baja = ""
        self.guardar(a, motivo)
        return True, f"El aviso {numero} vuelve a estar vigente."

    def _anexar(self, clave: str, valor: str, anterior: str, motivo: str) -> None:
        u = self.journal.usuario
        ev = almacen.Evento(
            ts=almacen.ahora_iso(), usuario_nc=u.nc, usuario_nombre=u.nombre,
            rol=u.rol, pc=rutas.nombre_pc(), seq=0,
            entidad=ENTIDAD, tablero=self.tablero_id, clave=clave,
            valor=valor, anterior=anterior, motivo=motivo,
        )
        almacen.anexar(rutas.archivo_anual(ENTIDAD, self.tablero_id, self.anio),
                       [ev])
