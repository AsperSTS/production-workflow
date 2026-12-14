"""
Catalogo: semilla de RH + eventos de plantilla superpuestos.

La semilla (el catalogos.xlsx del MVP, importado a la tabla `semilla`) es la
carga inicial. A partir del primer ajuste que hace un GS, la verdad de
plantilla y puestos vive en el flujo plantilla/<tablero>. Aqui se fusionan las
dos capas y se resuelve todo A UNA FECHA DADA, que es lo que permite
reconstruir julio tal como estaba aunque hoy sea diciembre.
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field

import sqlalchemy as sa

from .. import bd, esquema
from . import almacen

# Un grupo es un numero y nada mas. La carga inicial de RH trae renglones con
# el grupo vacio, con "TDB"/"TBD" (por definir) o con restos de una celda mal
# copiada; ninguno de esos es un grupo de produccion, y dejarlos entrar llena
# el desplegable de tableros fantasma que nadie puede abrir.
_RE_GRUPO = re.compile(r"^\d{3,5}$")


def grupo_valido(grupo: str) -> bool:
    return bool(_RE_GRUPO.fullmatch(str(grupo or "").strip()))


@dataclass(frozen=True)
class Tablero:
    tablero_id: str
    grupo: str
    regla: str
    cc: str
    uo: str
    banda: str
    gl: str
    gs: str
    gs_nc: str
    activo: bool

    @property
    def etiqueta(self) -> str:
        return f"Grupo {self.grupo} · {self.regla}"


# De donde sale una persona que aparece en la plantilla de un grupo.
DEL_GRUPO = "grupo"
EXTERNO = "externo"
OTRO_GRUPO = "otro_grupo"

PROCEDENCIAS = {
    DEL_GRUPO: "Pertenece a este grupo",
    EXTERNO: "Apoyo exterior",
    OTRO_GRUPO: "Pertenece a otro grupo",
}


@dataclass
class Colaborador:
    letra: str
    nc: str
    nombre: str
    funcion: str = ""
    es_gs: bool = False
    vigente_desde: str = ""
    vigente_hasta: str = ""
    # Prestamos entrantes formales: de que tablero de la aplicacion viene.
    tablero_origen: str = ""
    # De donde sale la persona. Es lo que separa la plantilla real del
    # refuerzo, y sin ello no se puede medir el tamano de un grupo.
    procedencia: str = DEL_GRUPO
    # Numero del grupo del que viene, cuando procedencia es otro_grupo. Se
    # guarda aunque ese grupo no use la aplicacion: es el dato que el portavoz
    # conoce, y exigir un tablero dado de alta impediria registrar el apoyo.
    grupo_origen: str = ""

    @property
    def prestado(self) -> bool:
        return bool(self.tablero_origen)

    @property
    def es_del_grupo(self) -> bool:
        """
        Si cuenta como plantilla propia.

        Un colaborador viejo, de antes de que existiera `procedencia`, se
        reconoce por `tablero_origen`: si venia prestado, era de fuera.
        """
        if self.procedencia and self.procedencia != DEL_GRUPO:
            return False
        return not self.tablero_origen

    @property
    def es_apoyo(self) -> bool:
        return not self.es_del_grupo

    @property
    def procedencia_texto(self) -> str:
        if self.procedencia in PROCEDENCIAS:
            return PROCEDENCIAS[self.procedencia]
        return PROCEDENCIAS[OTRO_GRUPO] if self.tablero_origen else PROCEDENCIAS[DEL_GRUPO]

    @property
    def origen_texto(self) -> str:
        """Una linea para la tabla: de donde viene, con el grupo si se sabe."""
        if self.es_del_grupo:
            return PROCEDENCIAS[DEL_GRUPO]
        if self.grupo_origen:
            return f"Del grupo {self.grupo_origen}"
        if self.tablero_origen:
            return f"Prestado del tablero {self.tablero_origen}"
        return self.procedencia_texto

    @property
    def corto(self) -> str:
        """
        El nombre COMPLETO. Ya no recorta nada.

        Recortaba a tres palabras para que cupiera en las celdas estrechas, y
        el resultado era que «MARTINEZ DE LA CRUZ JOSE ANTONIO» aparecía como
        «MARTINEZ DE LA» — que no es esa persona ni ninguna otra. En una hoja
        que se firma, un nombre a medias no vale. Ahora el ancho lo resuelve la
        pantalla, ajustando el texto en varias líneas.

        Se conserva el nombre de la propiedad porque la usan muchas vistas y
        renombrarla no cambiaría nada de lo que se ve.
        """
        return self.nombre


@dataclass
class Puesto:
    num: int
    descripcion: str
    vigente_desde: str = ""
    vigente_hasta: str = ""


@dataclass
class Catalogo:
    tableros: dict[str, Tablero] = field(default_factory=dict)
    _plantilla: dict[str, list[Colaborador]] = field(default_factory=dict)
    _puestos: dict[str, list[Puesto]] = field(default_factory=dict)

    # ------------------------------------------------------------ consultas

    def tablero(self, tid: str) -> Tablero:
        return self.tableros[tid]

    def activos(self) -> list[Tablero]:
        return [t for t in self.tableros.values() if t.activo]

    def plantilla(self, tid: str, a_fecha: dt.date | None = None) -> list[Colaborador]:
        """Plantilla del tablero vigente a la fecha dada (hoy si se omite)."""
        base = [Colaborador(**vars(c)) for c in self._plantilla.get(tid, [])]
        base = _aplicar_eventos_plantilla(tid, base, "colaborador")
        return _vigentes(base, a_fecha)

    def puestos(self, tid: str, a_fecha: dt.date | None = None) -> list[Puesto]:
        base = [Puesto(**vars(p)) for p in self._puestos.get(tid, [])]
        base = _aplicar_eventos_plantilla(tid, base, "puesto")
        vig = _vigentes(base, a_fecha)
        return sorted(vig, key=lambda p: p.num)

    def puesto_desc(self, tid: str, num: int, a_fecha: dt.date | None = None) -> str:
        for p in self.puestos(tid, a_fecha):
            if p.num == num:
                return p.descripcion
        return f"Puesto {num}"

    # -------------------------------------------------- todas las versiones

    def plantilla_historica(self, tid: str) -> list[Colaborador]:
        """
        Todas las versiones, incluidas las que ya causaron baja.

        Una baja no borra: cierra la vigencia. Esto es lo que alimenta la
        columna `activo` que viaja al tablero de control, para poder responder
        en una auditoria "esta persona estuvo, y hasta cuando".
        """
        base = [Colaborador(**vars(c)) for c in self._plantilla.get(tid, [])]
        return _aplicar_eventos_plantilla(tid, base, "colaborador")

    def puestos_historicos(self, tid: str) -> list[Puesto]:
        base = [Puesto(**vars(p)) for p in self._puestos.get(tid, [])]
        return _aplicar_eventos_plantilla(tid, base, "puesto")


def _vigentes(items: list, a_fecha: dt.date | None):
    """Filtra por ventana de vigencia. Un item sin fecha_hasta sigue vivo."""
    ref = a_fecha or dt.date.today()
    out = []
    for it in items:
        desde = _fecha(getattr(it, "vigente_desde", ""))
        hasta = _fecha(getattr(it, "vigente_hasta", ""))
        if desde and ref < desde:
            continue
        if hasta and ref > hasta:
            continue
        out.append(it)
    return out


def _banda(cc: str, respaldo: str = "") -> str:
    """
    La banda sale SIEMPRE del centro de costos.

    Es un dato derivado, no capturado: la relacion centro-banda es de la planta
    y esta en catalogos.json. Se acepta el valor viejo como respaldo para no
    dejar en blanco a los tableros que se dieron de alta cuando la banda se
    escribia a mano.
    """
    from . import catalogos_fijos
    return catalogos_fijos.banda_de(cc) or (respaldo or "").strip().upper()


def _fecha(s: str) -> dt.date | None:
    s = (s or "").strip()
    if not s:
        return None
    try:
        return dt.date.fromisoformat(s[:10])
    except ValueError:
        return None


def _aplicar_eventos_plantilla(tid: str, base: list, clase: str) -> list:
    """
    Superpone los ajustes de los GS sobre la semilla del Excel.

    Clave del evento: "<clase>|<id>"  (id = NC para colaborador, num para puesto)
    Valor: JSON con los campos a fijar.

    Dos semanticas, y la distincion es la que protege el historico:

      CON 'vigente_desde'  -> nueva VERSION. Se cierra la version anterior el dia
                              previo y nace una nueva. Renombrar un puesto en
                              agosto NO cambia como se llamaba en julio.
      SIN 'vigente_desde'  -> correccion de la version vigente (arreglar un
                              nombre mal escrito, cerrar con 'vigente_hasta').

    Y una tercera, para el caso que las otras dos no cubren: un evento con
    'correccion': true aplica sus campos sobre la version vigente AUNQUE traiga
    'vigente_desde'. Es lo que permite arreglar una antiguedad mal tecleada.
    Sin esto, corregir la fecha de entrada abria un tramo nuevo y dejaba a la
    persona partida en dos, que es justo lo contrario de corregir.

    Nada se borra jamas: una baja es 'vigente_hasta', no un delete.
    """
    import dataclasses
    import json

    eventos = [e for e in almacen.leer_plantilla(tid) if e.entidad == "plantilla"]
    if not eventos:
        return base

    def ident_de(it) -> str:
        return it.nc if clase == "colaborador" else str(it.num)

    versiones: dict[str, list] = {}
    for it in base:
        versiones.setdefault(ident_de(it), []).append(it)

    for ev in eventos:
        partes = ev.clave.split("|", 1)
        if len(partes) != 2 or partes[0] != clase:
            continue
        ident = partes[1]
        try:
            campos = json.loads(ev.valor) if ev.valor else {}
        except json.JSONDecodeError:
            continue
        if not campos:
            continue

        es_correccion = bool(campos.get("correccion"))
        campos = {
            k: v for k, v in campos.items()
            if k in (Colaborador if clase == "colaborador" else Puesto).__dataclass_fields__
        }
        if not campos:
            continue

        lista = versiones.get(ident)
        if not lista:
            versiones[ident] = [_nuevo(clase, ident, campos)]
            continue

        actual = lista[-1]
        desde = None if es_correccion else _fecha(campos.get("vigente_desde", ""))
        if desde:
            actual.vigente_hasta = (desde - dt.timedelta(days=1)).isoformat()
            lista.append(dataclasses.replace(actual, **{**campos, "vigente_hasta": ""}))
        else:
            for k, v in campos.items():
                setattr(actual, k, v)

    return [it for lista in versiones.values() for it in lista]


def _nuevo(clase: str, ident: str, campos: dict):
    """Alta de alguien o algo que no venia en la semilla."""
    if clase == "colaborador":
        campos.setdefault("nc", ident)
        campos.setdefault("letra", "")
        campos.setdefault("nombre", "")
        return Colaborador(**campos)
    campos.setdefault("num", int(ident))
    campos.setdefault("descripcion", f"Puesto {ident}")
    return Puesto(**campos)


def filas_semilla(hoja: str) -> list[dict]:
    """
    Los renglones de una hoja de la semilla, en el orden en que venían.

    La hoja se importó tal cual desde catalogos.xlsx (ver
    `herramientas/importar_mvp.py`); aquí solo se lee. Sin semilla, lista vacía.
    """
    llave = ("semilla", hoja)
    ctx = bd.contexto()
    if ctx is not None and llave in ctx.cache:
        return ctx.cache[llave]
    t = esquema.semilla
    filas = [dict(f.datos) for f in bd.conexion().execute(
        sa.select(t.c.datos).where(t.c.hoja == hoja).order_by(t.c.fila))]
    if ctx is not None:
        ctx.cache[llave] = filas
    return filas


def _texto(fila: dict, columna: str) -> str:
    v = fila.get(columna, "")
    return "" if v is None else str(v).strip()


def problema_semilla() -> str:
    """
    Por qué no se pudo leer la semilla, o cadena vacía si todo bien.

    En el MVP existía porque leer el Excel podía fallar de mil formas dentro
    del ejecutable. En la web la semilla ya está en la base: si se pudo
    importar, se puede leer.
    """
    return ""


def cargar() -> Catalogo:
    """
    Semilla + lo dado de alta desde la aplicación.

    Si no hay semilla NO se falla: se arranca con el catálogo vacío y se
    superpone lo que se haya creado desde la app. Una instalación nueva tiene
    que poder crear su primera cuenta y su primer tablero sin nada más.

    Se calcula una vez por petición: en el escritorio vivía en memoria toda la
    sesión, pero en la web otra persona puede dar de alta un tablero en otra
    petición, y una caché global lo escondería.
    """
    ctx = bd.contexto()
    if ctx is not None and "catalogo" in ctx.cache:
        return ctx.cache["catalogo"]

    cat = Catalogo()

    for r in filas_semilla("Tableros"):
        grupo = _texto(r, "grupo")
        if not grupo_valido(grupo):
            continue
        tid = _texto(r, "tablero_id")
        cc = _texto(r, "cc")
        cat.tableros[tid] = Tablero(
            tablero_id=tid, grupo=grupo, regla=_texto(r, "regla"),
            cc=cc, uo=_texto(r, "uo"), banda=_banda(cc, _texto(r, "banda")),
            gl=_texto(r, "gl"), gs=_texto(r, "gs"), gs_nc=_texto(r, "gs_nc"),
            activo=_texto(r, "activo") == "1",
        )

    for r in filas_semilla("Colaboradores"):
        cat._plantilla.setdefault(_texto(r, "tablero_id"), []).append(
            Colaborador(
                letra=_texto(r, "letra"), nc=_texto(r, "nc"),
                nombre=_texto(r, "nombre"), funcion=_texto(r, "funcion"),
                es_gs=_texto(r, "es_gs") == "1",
                vigente_desde=_texto(r, "vigente_desde"),
                vigente_hasta=_texto(r, "vigente_hasta"),
                procedencia=_texto(r, "procedencia") or DEL_GRUPO,
                grupo_origen=_texto(r, "grupo_origen"),
            ))

    for r in filas_semilla("Puestos"):
        num = _texto(r, "num")
        if not num.isdigit():
            continue
        cat._puestos.setdefault(_texto(r, "tablero_id"), []).append(
            Puesto(
                num=int(num), descripcion=_texto(r, "descripcion"),
                vigente_desde=_texto(r, "vigente_desde"),
                vigente_hasta=_texto(r, "vigente_hasta"),
            ))

    _aplicar_tableros_registrados(cat)
    if ctx is not None:
        ctx.cache["catalogo"] = cat
    return cat


def _aplicar_tableros_registrados(cat: Catalogo) -> None:
    """
    Superpone los tableros dados de alta desde la aplicación.

    El Excel es la semilla; a partir del primer alta, los tableros nuevos y las
    bajas viven en el registro `tableros`. Una baja no borra: deja el tablero
    inactivo, así que desaparece al entrar pero su historial sigue intacto.
    """
    from .registro import tableros_registrados

    for tid, d in tableros_registrados().items():
        base = cat.tableros.get(tid)
        grupo = d.get("grupo") or (base.grupo if base else "")
        if not grupo_valido(grupo):
            continue
        cc = d.get("cc") or (base.cc if base else "")
        cat.tableros[tid] = Tablero(
            tablero_id=tid,
            grupo=grupo,
            regla=d.get("regla") or (base.regla if base else ""),
            cc=cc,
            uo=d.get("uo") or (base.uo if base else ""),
            banda=_banda(cc, d.get("banda") or (base.banda if base else "")),
            gl=d.get("gl") or (base.gl if base else ""),
            gs=d.get("gs") or (base.gs if base else ""),
            gs_nc=d.get("gs_nc") or (base.gs_nc if base else ""),
            activo=str(d.get("activo", "1")) == "1",
        )


def recargar() -> Catalogo:
    ctx = bd.contexto()
    if ctx is not None:
        ctx.cache.pop("catalogo", None)
    return cargar()
