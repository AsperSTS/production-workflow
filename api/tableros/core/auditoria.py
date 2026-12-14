"""
Trazabilidad: quién tocó qué, cuándo y desde qué equipo.

Todo lo que la aplicación escribe pasa por una bitácora append-only, pero esas
bitácoras están repartidas: el journal mensual del tablero, la plantilla
permanente, las listas anuales de contramedidas y la configuración global.
Este módulo las recorre TODAS y las presenta como una sola lista ordenada.

Y sobre todo las TRADUCE. Un renglón crudo dice
`asistencia · 2026-07-18|404719|2 · "" -> "E9"`, que no significa nada para
quien audita. Aquí se convierte en

    18/07 · colaborador 404719 · cuadrante 2
    (vacío) → Entrenamiento en el puesto 9

Es la misma información, con la misma trazabilidad, escrita para que la lea
una persona. El detalle crudo sigue estando en la tabla `eventos`.
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import json
import re
from dataclasses import dataclass

from . import almacen, rutas
from .contramedidas import ENTIDAD as ENTIDAD_CM
from .contramedidas import ESTATUS
from .contramedidas import FORMATOS as FORMATOS_CM

# Nombre legible de cada entidad. Sin esto la auditoría es una sopa de claves.
NOMBRE_ENTIDAD = {
    "asistencia": "Asistencia",
    "flex": "Matriz de habilidades",
    "externo": "Colaborador de otro equipo",
    "cobertura": "Flexibilidad fuera del equipo",
    "metas": "Metas",
    "rutina": "Evaluación de rutina",
    "plantilla": "Plantilla y puestos",
    "turno": "Horarios de turno",
    "ksu": "Versión del estándar",
    "cincos": "Evaluación 5S",
    "avisos": "Aviso de cambios",
    ENTIDAD_CM: "Contramedidas de rutina",
    f"{ENTIDAD_CM}_metas": "Contramedidas de metas",
    f"{ENTIDAD_CM}_cincos": "Contramedidas de 5S",
}

# De dónde sale cada bitácora, para poder decirlo en la pantalla.
ORIGEN_MENSUAL = "Bitácora del mes"
ORIGEN_PLANTILLA = "Plantilla del grupo"
ORIGEN_ANUAL = "Lista anual"
ORIGEN_GLOBAL = "Configuración de planta"

_RE_FECHA = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _dm(iso: str) -> str:
    """2026-07-18 -> 18/07. La fecha completa ya va en su propia columna."""
    try:
        d = dt.date.fromisoformat(iso)
    except ValueError:
        return iso
    return f"{d.day:02d}/{d.month:02d}"


# ------------------------------------------------------- traducir la clave

def describir_clave(entidad: str, clave: str) -> str:
    """La clave técnica, dicha en español."""
    p = clave.split("|")

    if entidad == "asistencia":
        if clave == "meta|turno":
            return "Turno del mes"
        if len(p) == 2 and p[0] == "turno":
            return f"Turno vigente a partir del {_dm(p[1])}"
        if len(p) == 3 and _RE_FECHA.match(p[0]):
            return f"{_dm(p[0])} · colaborador {p[1]} · cuadrante {p[2]}"

    elif entidad == "flex" and len(p) == 2:
        return f"Colaborador {p[0]} · puesto {p[1]}"

    elif entidad == "externo":
        return f"Colaborador de otro equipo {clave}"

    elif entidad == "cobertura":
        if clave == "grupos":
            return "Grupos que el equipo puede cubrir"
        if len(p) == 2:
            return f"Colaborador {p[0]} · cubre el grupo {p[1]}"

    elif entidad == "rutina":
        if len(p) == 2 and p[0] == "gl":
            return f"Revisión del líder de grupo · semana {p[1]}"
        if len(p) == 2 and _RE_FECHA.match(p[0]):
            resto = p[1]
            if resto.startswith("p") and resto[1:].isdigit():
                return f"{_dm(p[0])} · punto {resto[1:]}"
            if resto.startswith("cm") and resto[2:].isdigit():
                return f"{_dm(p[0])} · contramedida del punto {resto[2:]}"
            if resto == "colaborador":
                return f"{_dm(p[0])} · colaborador evaluado"
            if resto == "puesto":
                return f"{_dm(p[0])} · puesto evaluado"

    elif entidad == "metas":
        if len(p) == 3 and p[0] == "meta":
            if p[2] == "definicion":
                return f"Definición de la meta {p[1]}"
            return f"{_dm(p[2])} · meta {p[1]}"
        if len(p) == 2 and p[0] == "seguridad":
            return f"{_dm(p[1])} · seguridad"
        if len(p) == 2 and p[1].isdigit():
            from .metas import SEGUIMIENTOS
            return f"Semana {p[1]} · {SEGUIMIENTOS.get(p[0], p[0])}"

    elif entidad == "cincos":
        if len(p) == 2 and p[0] == "gl":
            return f"Revisión del líder de grupo · semana {p[1]}"
        if len(p) == 2 and _RE_FECHA.match(p[0]):
            resto = p[1]
            if resto in ("puesto", "colaborador"):
                return f"{_dm(p[0])} · {resto} revisado"
            m = re.fullmatch(r"c(\d+)i(\d+)", resto)
            if m:
                from .cinco_s import nombre_categoria
                cat, item = int(m.group(1)), int(m.group(2))
                return (f"{_dm(p[0])} · {nombre_categoria(cat)} · "
                        f"punto {item}")

    elif entidad == "avisos" and clave.isdigit():
        return f"Aviso de cambio {clave}"

    elif entidad == "plantilla" and len(p) == 2:
        return (f"Colaborador {p[1]}" if p[0] == "colaborador"
                else f"Puesto {p[1]}")

    elif entidad == "turno" and len(p) == 2:
        return f"Horario del turno {p[1]}"

    elif entidad == "ksu":
        return "Versión del estándar"

    elif entidad.startswith(ENTIDAD_CM):
        if clave.isdigit():
            return f"Contramedida {clave}"

    return clave


# ------------------------------------------------------- traducir el valor

# Campos de los JSON de plantilla y contramedidas, en español.
_CAMPOS = {
    "letra": "letra", "nc": "número de control", "nombre": "nombre",
    "funcion": "función", "es_gs": "es portavoz",
    "vigente_desde": "vigente desde", "vigente_hasta": "vigente hasta",
    "tablero_origen": "viene del tablero", "num": "número",
    "descripcion": "descripción", "frecuencia": "frecuencia",
    "hallado_por": "hallado por", "accion_correctiva": "acción correctiva",
    "responsable": "responsable", "fecha_meta": "fecha meta",
    "estatus": "estatus", "origen_fecha": "origen", "origen_punto": "punto",
    "origen_bloque": "bloque", "inicio": "entrada", "fin": "salida",
    "comida_inicio": "comida desde", "comida_fin": "comida hasta",
    "cuadrantes": "cuadrantes", "numero": "número",
    # Aviso de cambios
    "puesto": "puesto afectado", "informacion": "información adicional",
    "contacto": "persona de contacto", "estado": "estado",
    "motivo_baja": "motivo de la baja",
}


def describir_valor(entidad: str, valor: str, clave: str = "") -> str:
    """El valor capturado, dicho en español."""
    v = (valor or "").strip()
    if not v:
        return "(vacío)"

    if v.startswith("{"):
        return _describir_json(v)

    if entidad == "asistencia":
        from .dominio import parse_marca
        m = parse_marca(v)
        return m.descripcion or v

    if entidad == "flex" and v.isdigit():
        from .dominio import NIVEL_CORTO
        return f"Nivel {v} · {NIVEL_CORTO.get(int(v), '')}".strip(" ·")

    if entidad == "rutina":
        return {
            "conforme": "Conforme", "no_conforme": "No conforme",
            "no_aplica": "No aplica", "no_laborable": "Día no laborable",
            "sin_portavoz": "Portavoz no disponible",
        }.get(v, v)

    if entidad == "metas":
        return {
            "cumplida": "Cumplida", "no_cumplida": "No cumplida",
            "no_laborable": "Día no laborable",
        }.get(v, v)

    if entidad == "cincos":
        # Only evaluation points encode a result or countermeasure number.
        # Reviewer IDs, position numbers and weekly signatures are metadata.
        if clave and not re.fullmatch(r"\d{4}-\d{2}-\d{2}\|c\d+i\d+", clave):
            return v
        if v.isdigit():
            return f"No cumple · contramedida {v}"
        from .cinco_s import ETIQUETA, parse as parse_5s
        est, _ = parse_5s(v)
        return ETIQUETA.get(est, v)

    if entidad in ("cobertura", "externo") and v == "1":
        return "Sí"

    return v


def _describir_json(v: str) -> str:
    """Un JSON de plantilla, turno o contramedida, resumido en campos leíbles."""
    try:
        d = json.loads(v)
    except json.JSONDecodeError:
        return v
    if not isinstance(d, dict):
        return v

    partes = []
    for k, valor in d.items():
        if valor in ("", None, []):
            continue
        etiqueta = _CAMPOS.get(k, k)
        if k == "estatus":
            valor = ESTATUS.get(int(valor), valor) if str(valor).isdigit() else valor
        elif k == "es_gs":
            valor = "sí" if str(valor) in ("1", "True", "true") else "no"
        elif k == "cuadrantes":
            valor = ", ".join(f"{a}-{b}" for a, b in valor)
        partes.append(f"{etiqueta}: {valor}")
    return " · ".join(partes) if partes else "(vacío)"


@dataclass
class Movimiento:
    """Un cambio, ya traducido a algo que un auditor pueda leer."""

    ts: str
    usuario_nc: str
    usuario_nombre: str
    rol: str
    pc: str
    entidad: str
    tablero: str
    clave: str
    valor: str
    anterior: str
    motivo: str
    origen: str
    # Quien respaldo una correccion fuera de plazo. Vacio en la captura normal.
    autorizado_por: str = ""

    @property
    def cuando(self) -> str:
        return self.ts[:19].replace("T", " ")

    @property
    def fecha(self) -> str:
        return self.ts[:10]

    @property
    def hora(self) -> str:
        return self.ts[11:19]

    @property
    def entidad_nombre(self) -> str:
        return NOMBRE_ENTIDAD.get(self.entidad, self.entidad)

    @property
    def accion(self) -> str:
        if not self.anterior and self.valor:
            return "Alta"
        if self.anterior and not self.valor:
            return "Borrado"
        return "Cambio"

    # ------------------------------------------------------------- legible

    @property
    def que(self) -> str:
        """Qué se tocó, en español."""
        return describir_clave(self.entidad, self.clave)

    @property
    def antes(self) -> str:
        return describir_valor(self.entidad, self.anterior, self.clave)

    @property
    def despues(self) -> str:
        return describir_valor(self.entidad, self.valor, self.clave)

    @property
    def resumen(self) -> str:
        """De qué a qué, en una línea."""
        return f"{_corto(self.antes)} → {_corto(self.despues)}"

    @property
    def usuario_texto(self) -> str:
        """
        Quién hizo el cambio, diciendo también quién lo respaldó.

        Cuando un portavoz corrige un día ya cerrado, el cambio lo teclea él
        pero no lo decide él solo: hay un GL, un gerente o administración
        delante poniendo su PIN. Las dos cosas tienen que verse en el mismo
        renglón, porque leer solo el nombre del portavoz haría pensar que se
        saltó el candado, y leer solo el del supervisor borraría a quien de
        verdad estaba capturando.

        Cuando el supervisor lo hace desde su propia cuenta no hay petición de
        nadie, así que sale su nombre a secas.
        """
        quien = self.usuario_nombre.title()
        if not self.autorizado_por:
            return quien
        return (f"Petición de {quien} ({self.rol}) "
                f"con apoyo de {self.autorizado_por}")

    @property
    def frase(self) -> str:
        """El movimiento entero en una frase, para el tooltip y el Excel."""
        return (f"{self.usuario_nombre.title()} ({self.rol}) — "
                f"{self.entidad_nombre}: {self.que}. "
                f"{self.antes} → {self.despues}"
                + (f". Motivo: {self.motivo}" if self.motivo else "")
                + (f". Autorizado por {self.autorizado_por}"
                   if self.autorizado_por else ""))


def _corto(valor: str, n: int = 60) -> str:
    v = (valor or "").strip()
    return v if len(v) <= n else v[: n - 1] + "…"


def _movimientos(eventos: list[almacen.Evento], origen: str) -> list[Movimiento]:
    return [
        Movimiento(
            ts=e.ts, usuario_nc=e.usuario_nc, usuario_nombre=e.usuario_nombre,
            rol=e.rol, pc=e.pc, entidad=e.entidad, tablero=e.tablero,
            clave=e.clave, valor=e.valor, anterior=e.anterior,
            motivo=e.motivo, origen=origen, autorizado_por=e.autorizado_por,
        )
        for e in eventos
    ]


def movimientos(tablero_id: str, anio: int,
                mes: int | None = None) -> list[Movimiento]:
    """
    Todos los movimientos del tablero, del más reciente al más antiguo.

    Si se pasa `mes`, la bitácora mensual se limita a ese mes; la plantilla,
    las contramedidas y la configuración se incluyen siempre, porque un cambio
    de plantilla en agosto explica lo que se ve en el tablero de agosto.
    """
    out: list[Movimiento] = []

    meses = [mes] if mes else list(range(1, 13))
    mensuales = [f for m in meses
                 for f in rutas.bitacoras_del_mes(tablero_id, anio, m)]
    out.extend(_movimientos(almacen.leer_eventos(mensuales), ORIGEN_MENSUAL))

    out.extend(_movimientos(almacen.leer_plantilla(tablero_id), ORIGEN_PLANTILLA))

    anuales = [ENTIDAD_CM if f == "rutina" else f"{ENTIDAD_CM}_{f}"
               for f in FORMATOS_CM]
    anuales.append("avisos")
    flujos_anuales = [f for entidad in anuales
                      for f in rutas.anuales_de(entidad, tablero_id, anio)]
    out.extend(_movimientos(almacen.leer_eventos(flujos_anuales), ORIGEN_ANUAL))

    # La configuración es global; se incluye porque cambiar un horario altera
    # cómo se leen los cuadrantes de todos los tableros.
    out.extend(_movimientos(almacen.leer_prefijo(rutas.PREFIJO_TURNOS),
                            ORIGEN_GLOBAL))

    out.sort(key=lambda m: m.ts, reverse=True)
    # Las correcciones seguidas de un mismo aviso se presentan como una sola.
    # El .ndjson las conserva todas: esto es la lectura, no el registro.
    return agrupar_rafagas(out)


# Ráfaga de correcciones seguidas sobre el mismo renglón: se presentan como
# una sola. Es el dedazo recién escrito, no un cambio de criterio.
VENTANA_RAFAGA_S = 300


def _instante(ts: str) -> dt.datetime | None:
    try:
        return dt.datetime.fromisoformat(ts)
    except (ValueError, TypeError):
        return None


def agrupar_rafagas(movs: list[Movimiento],
                    entidades: tuple[str, ...] = ("avisos",)) -> list[Movimiento]:
    """
    Junta las correcciones seguidas del mismo renglón por la misma persona.

    Escribir un aviso son cinco campos, y corregir una letra recién tecleada
    generaba un renglón de auditoría por cada retoque: el log acababa siendo
    una lista de erratas donde ya no se veía el cambio de verdad.

    **No se deja de escribir nada.** La bitácora sigue teniendo cada evento, que
    es lo que hace que esto sea auditable; lo que cambia es cómo se presenta y
    qué viaja al informe. El movimiento que queda es el último —el valor bueno—
    pero con el `anterior` del primero, así que la pareja «de qué a qué» sigue
    siendo cierta de punta a punta.

    Solo se agrupa dentro de los primeros cinco minutos y para la misma
    persona: pasado ese rato ya no es una errata, es alguien reconsiderando, y
    eso sí tiene que verse.
    """
    ordenados = sorted(movs, key=lambda m: m.ts)
    ultimo: dict[tuple, Movimiento] = {}
    salida: list[Movimiento] = []

    for m in ordenados:
        if m.entidad not in entidades:
            salida.append(m)
            continue
        llave = (m.entidad, m.tablero, m.clave, m.usuario_nc)
        previo = ultimo.get(llave)
        t_actual, t_previo = _instante(m.ts), _instante(previo.ts) if previo else None
        if (previo is not None and t_actual is not None and t_previo is not None
                and (t_actual - t_previo).total_seconds() <= VENTANA_RAFAGA_S):
            # Se queda el valor nuevo, pero arrancando del valor original.
            fusionado = dataclasses.replace(m, anterior=previo.anterior)
            salida[salida.index(previo)] = fusionado
            ultimo[llave] = fusionado
            continue
        salida.append(m)
        ultimo[llave] = m

    salida.sort(key=lambda m: m.ts, reverse=True)
    return salida


def resumen(movs: list[Movimiento]) -> dict:
    """Cifras para la cabecera de la pantalla de auditoría."""
    usuarios = {m.usuario_nombre for m in movs if m.usuario_nombre}
    equipos = {m.pc for m in movs if m.pc}
    por_entidad: dict[str, int] = {}
    for m in movs:
        por_entidad[m.entidad_nombre] = por_entidad.get(m.entidad_nombre, 0) + 1
    return {
        "total": len(movs),
        "usuarios": len(usuarios),
        "equipos": len(equipos),
        "primero": movs[-1].cuando if movs else "",
        "ultimo": movs[0].cuando if movs else "",
        "por_entidad": dict(sorted(por_entidad.items(),
                                   key=lambda kv: -kv[1])),
        "con_motivo": sum(1 for m in movs if m.motivo),
    }


def filtrar(movs: list[Movimiento], texto: str = "", entidad: str = "",
            usuario: str = "") -> list[Movimiento]:
    t = texto.strip().lower()
    out = movs
    if entidad:
        out = [m for m in out if m.entidad == entidad]
    if usuario:
        out = [m for m in out if m.usuario_nc == usuario]
    if t:
        # Se busca sobre el texto traducido además del crudo: quien audita
        # escribe "entrenamiento", no "E9".
        out = [m for m in out
               if t in m.clave.lower() or t in m.valor.lower()
               or t in m.anterior.lower() or t in m.motivo.lower()
               or t in m.usuario_nombre.lower()
               or t in m.que.lower() or t in m.despues.lower()]
    return out


# --------------------------------------------------------------- exportacion

# Trece columnas, todas en español y todas legibles sin manual. La versión
# cruda de cada movimiento sigue en la bitácora: esto es el reporte, no el log.
COLUMNAS = [
    "fecha", "hora", "tablero_id", "formato", "accion", "que_cambio",
    "antes", "despues", "motivo", "usuario", "rol", "autorizado_por", "origen",
]


def filas(tablero_id: str, anio: int, catalogo=None,
          mes: int | None = None) -> list[dict]:
    """
    Una fila por movimiento, ya traducida.

    `mes` reparte por CUÁNDO SE HIZO el cambio, no por qué mes de datos tocó.
    Es el eje que usa una auditoría: "qué se modificó en agosto" incluye una
    corrección hecha en agosto sobre el tablero de julio, y esa es justo la
    que interesa revisar. Por eso se leen todas las bitácoras y se filtra por
    la marca de tiempo, no por el archivo del que salió el renglón.
    """
    out = []
    for m in movimientos(tablero_id, anio):
        if mes:
            try:
                if dt.date.fromisoformat(m.fecha).month != mes:
                    continue
            except ValueError:
                continue
        out.append({
            "fecha": m.fecha, "hora": m.hora, "tablero_id": tablero_id,
            "formato": m.entidad_nombre, "accion": m.accion,
            "que_cambio": m.que, "antes": m.antes, "despues": m.despues,
            "motivo": m.motivo, "usuario": m.usuario_texto,
            "rol": m.rol, "autorizado_por": m.autorizado_por,
            "origen": m.origen,
        })
    return out
