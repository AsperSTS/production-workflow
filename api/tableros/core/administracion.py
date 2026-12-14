"""
Operaciones de administración de plantilla y puestos.

Todas escriben eventos versionados en plantilla/<tablero>.ndjson. Ninguna borra
nada: una baja es una fecha de fin de vigencia, no un delete. Y todo cambio que
lleva 'vigente_desde' abre una versión nueva en lugar de sobrescribir la
anterior, para que el historial de meses cerrados no se mueva.
"""
from __future__ import annotations

import datetime as dt
import json

import re

from . import almacen, catalogo, rutas
from .auth import Usuario
from .catalogo import DEL_GRUPO, EXTERNO, OTRO_GRUPO

ENTIDAD = "plantilla"

# El formato impreso salta la X (página 1: PV y A-M; página 2: N-W, Y, Z).
LETRAS = list("ABCDEFGHIJKLMNOPQRSTUVWYZ")

# La letra del portavoz. No se reparte como las demás: es un puesto, no un
# turno en la lista, y en el formato impreso encabeza la hoja.
LETRA_PORTAVOZ = "PV"

# Quien no pertenece al grupo no gasta una letra de la plantilla. Lleva su
# propia numeración para que se vea de un vistazo, en el tablero de papel y en
# el de control, que ese renglón es refuerzo y no gente del grupo.
PREFIJO = {EXTERNO: "EXTERN", OTRO_GRUPO: "OE"}

_RE_APOYO = re.compile(r"^(EXTERN|OE)(\d+)$", re.IGNORECASE)


def _evento(usuario: Usuario, tablero: str, clave: str, campos: dict,
            anterior: dict | None, motivo: str, seq: int) -> almacen.Evento:
    return almacen.Evento(
        ts=almacen.ahora_iso(), usuario_nc=usuario.nc,
        usuario_nombre=usuario.nombre, rol=usuario.rol, pc=rutas.nombre_pc(),
        seq=seq, entidad=ENTIDAD, tablero=tablero, clave=clave,
        valor=json.dumps(campos, ensure_ascii=False),
        anterior=json.dumps(anterior, ensure_ascii=False) if anterior else "",
        motivo=motivo,
    )


def _guardar(tablero: str, eventos: list[almacen.Evento]) -> None:
    almacen.anexar_plantilla(tablero, eventos)
    catalogo.recargar()


# ------------------------------------------------------------------ plantilla

def letras_libres(tablero: str, a_fecha: dt.date | None = None,
                  incluir_pv: bool = False) -> list[str]:
    """
    Las letras de la plantilla que nadie ocupa.

    `incluir_pv` ofrece además la del portavoz. Se pide a propósito en lugar de
    darla siempre: normalmente el portavoz se agrega solo al darse de alta, y
    la opción existe para el día en que eso falla o para corregir un tablero
    que venía de la carga inicial sin PV.
    """
    usadas = {c.letra for c in catalogo.cargar().plantilla(tablero, a_fecha)}
    libres = [l for l in LETRAS if l not in usadas]
    if incluir_pv and LETRA_PORTAVOZ not in usadas:
        libres.insert(0, LETRA_PORTAVOZ)
    return libres


def siguiente_letra(tablero: str, procedencia: str = DEL_GRUPO) -> str:
    """
    La letra que le toca a quien entra, según de dónde venga.

    Para el apoyo la numeración corre sobre TODO el histórico y nunca se
    reutiliza: `EXTERN03` identifica a una persona concreta en los reportes de
    marzo, y reciclar el número haría que dos personas distintas compartieran
    renglón al mirar el año entero.
    """
    if procedencia == DEL_GRUPO:
        libres = letras_libres(tablero)
        return libres[0] if libres else ""

    prefijo = PREFIJO.get(procedencia, PREFIJO[OTRO_GRUPO])
    usados = [0]
    for c in catalogo.cargar().plantilla_historica(tablero):
        m = _RE_APOYO.fullmatch((c.letra or "").strip())
        if m and m.group(1).upper() == prefijo:
            usados.append(int(m.group(2)))
    return f"{prefijo}{max(usados) + 1:02d}"


def alta_colaborador(usuario: Usuario, tablero: str, nc: str, nombre: str,
                     letra: str, desde: dt.date, funcion: str = "",
                     tablero_origen: str = "", motivo: str = "",
                     procedencia: str = DEL_GRUPO, grupo_origen: str = "",
                     hasta: dt.date | None = None) -> None:
    """
    Alta en la plantilla.

    `hasta` cierra la vigencia por adelantado, que es el caso del refuerzo: se
    sabe desde el principio hasta cuándo viene. Sin fecha de fin se queda
    indefinidamente, que es lo normal para la gente del grupo.

    `tablero_origen` es aparte de `procedencia`: marca el préstamo formal entre
    dos tableros que ambos existen en la aplicación. Un apoyo puede venir de un
    grupo que no la usa, y ese caso también tiene que poder registrarse.
    """
    campos = {
        "nc": nc.strip(), "nombre": nombre.strip().upper(), "letra": letra,
        "funcion": funcion, "vigente_desde": desde.isoformat(),
        "vigente_hasta": hasta.isoformat() if hasta else "",
        "tablero_origen": tablero_origen,
        "procedencia": procedencia or DEL_GRUPO,
        "grupo_origen": (grupo_origen or "").strip(),
    }
    _guardar(tablero, [_evento(usuario, tablero, f"colaborador|{nc}", campos,
                               None, motivo, 1)])


def baja_colaborador(usuario: Usuario, tablero: str, nc: str,
                     hasta: dt.date, motivo: str) -> None:
    """
    Baja lógica. Lo capturado hasta esa fecha permanece intacto: el histórico
    guarda el nombre resuelto, no una referencia a la plantilla actual.
    """
    _guardar(tablero, [_evento(
        usuario, tablero, f"colaborador|{nc}",
        {"vigente_hasta": hasta.isoformat()}, None, motivo, 1,
    )])


def reactivar_colaborador(usuario: Usuario, tablero: str, nc: str,
                          desde: dt.date, motivo: str) -> None:
    """
    Vuelve a poner a alguien en la plantilla tras una baja.

    Abre una versión nueva desde la fecha indicada. El hueco entre la baja y la
    reactivación se conserva: si alguien estuvo tres meses fuera, los reportes
    de esos meses lo siguen mostrando fuera.
    """
    _guardar(tablero, [_evento(
        usuario, tablero, f"colaborador|{nc}",
        {"vigente_desde": desde.isoformat(), "vigente_hasta": ""},
        None, motivo, 1,
    )])


def corregir_colaborador(usuario: Usuario, tablero: str, nc: str,
                         nombre: str | None = None,
                         desde: dt.date | None = None,
                         motivo: str = "") -> None:
    """
    Arregla un error de captura: el nombre, la antigüedad o las dos.

    Es corrección, no cambio: aplica también al pasado, porque un nombre mal
    tecleado nunca fue el nombre bueno. Por eso NO lleva `vigente_desde` como
    apertura de versión, y por eso la antigüedad se toca aquí — si abriera
    versión, corregir la fecha de entrada dejaría a la persona con dos tramos.
    """
    campos: dict = {}
    if nombre is not None:
        campos["nombre"] = nombre.strip().upper()
    if desde is not None:
        campos["vigente_desde"] = desde.isoformat()
    if not campos:
        return
    # La bandera es lo que distingue «me equivoqué al teclear» de «esto cambió
    # a partir de hoy». Sin ella, corregir la antigüedad abriría una versión.
    campos["correccion"] = True
    _guardar(tablero, [_evento(usuario, tablero, f"colaborador|{nc}", campos,
                               None, motivo, 1)])


def cambiar_numero_control(usuario: Usuario, tablero: str, nc_viejo: str,
                           nc_nuevo: str, motivo: str,
                           asistencia=None) -> tuple[bool, str]:
    """
    Arregla un número de control mal tecleado. (aceptado, explicación).

    El número de control es la identidad de la persona en TODO: la plantilla,
    la asistencia, la matriz de habilidades. Cambiarlo no es editar un campo,
    es mover a alguien de casillero. Así que se hace en tres pasos:

      1. nace el colaborador con el número correcto, con los mismos datos;
      2. el equivocado se cierra el día anterior a su propia entrada, con lo
         que desaparece de la plantilla sin borrarse del histórico;
      3. lo que ya se hubiera capturado a su nombre EN ESTE MES se vuelve a
         escribir con el número bueno, y lo del número viejo se retira.

    El paso 3 se limita al mes abierto a propósito, y es la limitación que hay
    que conocer: esto sirve para el error que se descubre poco después de
    darlo de alta, que es cuando pasa de verdad. Si el número equivocado lleva
    meses capturando, lo correcto no es una corrección silenciosa sino un alta
    nueva y una baja, con sus fechas, para que el histórico siga cuadrando.
    """
    viejo, nuevo = str(nc_viejo).strip(), str(nc_nuevo).strip()
    if viejo == nuevo:
        return False, "El número de control es el mismo."
    if not nuevo.isdigit() or not 4 <= len(nuevo) <= 6:
        return False, "El número de control son de 4 a 6 dígitos."
    if len(motivo.strip()) < 4:
        return False, "Escribe el motivo: queda en la bitácora."

    cat = catalogo.cargar()
    historicos = {c.nc for c in cat.plantilla_historica(tablero)}
    if nuevo in historicos:
        return False, (
            f"El número {nuevo} ya está en la plantilla de este grupo. "
            f"Si son la misma persona, da de baja el renglón sobrante."
        )

    actual = None
    for c in cat.plantilla(tablero, dt.date(2099, 12, 31)):
        if c.nc == viejo:
            actual = c
    if actual is None:
        return False, f"No encuentro a nadie con el número {viejo}."

    desde = _fecha_o_hoy(actual.vigente_desde)
    campos = {
        "nc": nuevo, "nombre": actual.nombre, "letra": actual.letra,
        "funcion": actual.funcion, "vigente_desde": desde.isoformat(),
        "vigente_hasta": actual.vigente_hasta,
        "tablero_origen": actual.tablero_origen,
        "procedencia": actual.procedencia, "grupo_origen": actual.grupo_origen,
    }
    _guardar(tablero, [
        _evento(usuario, tablero, f"colaborador|{nuevo}", campos, None,
                motivo, 1),
        # Se cierra el día ANTES de su propia entrada: nunca llegó a estar.
        _evento(usuario, tablero, f"colaborador|{viejo}",
                {"vigente_hasta": (desde - dt.timedelta(days=1)).isoformat(),
                 "correccion": True},
                None, f"{motivo} (número corregido a {nuevo})", 2),
    ])

    movidas = _remarcar(asistencia, viejo, nuevo, motivo) if asistencia else 0
    extra = (f" Se reescribieron {movidas} captura(s) de este mes a su nombre."
             if movidas else "")
    return True, (
        f"{actual.nombre.title()} pasa a ser el número {nuevo}.{extra}\n\n"
        f"El número {viejo} queda en la bitácora con el motivo, pero ya no "
        f"aparece en la plantilla."
    )


def _fecha_o_hoy(iso: str) -> dt.date:
    try:
        return dt.date.fromisoformat((iso or "")[:10])
    except ValueError:
        return dt.date.today()


def _remarcar(asistencia, viejo: str, nuevo: str, motivo: str) -> int:
    """
    Reescribe con el número bueno lo capturado a nombre del equivocado.

    Solo del mes que está abierto: es el alcance de `asistencia`, y es donde
    está el error que esto arregla.
    """
    from . import dominio
    from .asistencia import ENTIDAD as ENT_ASISTENCIA
    from .asistencia import clave as clave_asistencia

    nota = f"{motivo} (número corregido de {viejo} a {nuevo})"
    movidas = 0

    for d in asistencia.dias:
        for q in dominio.CUADRANTES:
            k = clave_asistencia(d, viejo, q)
            valor = asistencia.estado.get(ENT_ASISTENCIA, k)
            if not valor:
                continue
            destino = clave_asistencia(d, nuevo, q)
            asistencia.journal.registrar(ENT_ASISTENCIA, destino, valor, "", nota)
            asistencia.estado.valores[(ENT_ASISTENCIA, destino)] = valor
            asistencia.journal.registrar(ENT_ASISTENCIA, k, "", valor, nota)
            asistencia.estado.valores.pop((ENT_ASISTENCIA, k), None)
            movidas += 1

    # La matriz de habilidades va con la persona: si se queda con el número
    # viejo, al día siguiente la validación dice que no está calificada.
    for k, valor in list(asistencia.estado.de_entidad("flex").items()):
        partes = k.split("|")
        if len(partes) != 2 or partes[0] != viejo:
            continue
        destino = f"{nuevo}|{partes[1]}"
        asistencia.journal.registrar("flex", destino, valor, "", nota)
        asistencia.estado.valores[("flex", destino)] = valor
        asistencia.journal.registrar("flex", k, "", valor, nota)
        asistencia.estado.valores.pop(("flex", k), None)
        movidas += 1
    asistencia.invalidar_flex()

    return movidas


def cambiar_letra(usuario: Usuario, tablero: str, nc: str, letra: str,
                  desde: dt.date, motivo: str = "") -> None:
    """Nueva versión desde la fecha dada: los meses anteriores conservan la letra vieja."""
    _guardar(tablero, [_evento(
        usuario, tablero, f"colaborador|{nc}",
        {"letra": letra, "vigente_desde": desde.isoformat()}, None, motivo, 1,
    )])


def corregir_nombre(usuario: Usuario, tablero: str, nc: str, nombre: str,
                    motivo: str = "") -> None:
    """Corrección de captura (un nombre mal escrito): aplica a todo, sin versionar."""
    _guardar(tablero, [_evento(
        usuario, tablero, f"colaborador|{nc}",
        {"nombre": nombre.strip().upper()}, None, motivo, 1,
    )])


# -------------------------------------------------------------------- puestos

def alta_puesto(usuario: Usuario, tablero: str, num: int, descripcion: str,
                desde: dt.date, motivo: str = "") -> None:
    _guardar(tablero, [_evento(
        usuario, tablero, f"puesto|{num}",
        {"num": num, "descripcion": descripcion.strip(),
         "vigente_desde": desde.isoformat(), "vigente_hasta": ""},
        None, motivo, 1,
    )])


def renombrar_puesto(usuario: Usuario, tablero: str, num: int, descripcion: str,
                     desde: dt.date, motivo: str = "") -> None:
    """
    Nueva versión del puesto. Renombrarlo en agosto NO cambia cómo aparece en
    los reportes de julio.
    """
    _guardar(tablero, [_evento(
        usuario, tablero, f"puesto|{num}",
        {"descripcion": descripcion.strip(), "vigente_desde": desde.isoformat()},
        None, motivo, 1,
    )])


def corregir_puesto(usuario: Usuario, tablero: str, num: int, descripcion: str,
                    motivo: str = "") -> None:
    """Corrección de captura: aplica también al pasado."""
    _guardar(tablero, [_evento(
        usuario, tablero, f"puesto|{num}",
        {"descripcion": descripcion.strip()}, None, motivo, 1,
    )])


def retirar_puesto(usuario: Usuario, tablero: str, num: int,
                   hasta: dt.date, motivo: str) -> None:
    _guardar(tablero, [_evento(
        usuario, tablero, f"puesto|{num}",
        {"vigente_hasta": hasta.isoformat()}, None, motivo, 1,
    )])


def reactivar_puesto(usuario: Usuario, tablero: str, num: int,
                     desde: dt.date, motivo: str = "") -> int:
    """
    Vuelve a poner en servicio un puesto retirado. Devuelve su NUEVO número.

    No recupera el que tenía. Si el 3 se retiró y el hueco ya lo ocupa otro
    puesto, devolvérselo pondría dos puestos distintos con el mismo número a la
    vez, y `asistencia[puesto] = 3` dejaría de significar una sola cosa. Se
    reincorpora al final de la lista, como uno nuevo.
    """
    p = None
    for x in catalogo.cargar().puestos_historicos(tablero):
        if x.num == num:
            p = x
    if p is None:
        return 0

    destino = siguiente_num_puesto(tablero)
    _guardar(tablero, [_evento(
        usuario, tablero, f"puesto|{destino}",
        {"num": destino, "descripcion": p.descripcion,
         "vigente_desde": desde.isoformat(), "vigente_hasta": ""},
        None, motivo or f"Reactivación del puesto {num}", 1,
    )])
    return destino


def siguiente_num_puesto(tablero: str, a_fecha: dt.date | None = None) -> int:
    """
    El número que le toca al siguiente puesto: el hueco libre más bajo.

    Los puestos activos van numerados del 1 al N sin saltos, porque así se leen
    en la línea y así se dictan en voz alta. Cuando se retira el 3 de cinco
    puestos queda un hueco, y el siguiente que se dé de alta lo ocupa en vez de
    irse al 6.

    Consecuencia que hay que tener presente: un número puede pertenecer a dos
    puestos distintos en épocas distintas. No se pisan —el retirado ya cerró su
    vigencia antes de que naciera el nuevo— y todo lo que resuelve puestos lo
    hace siempre a una fecha, así que julio sigue viendo el puesto de julio.
    """
    activos = {p.num for p in catalogo.cargar().puestos(tablero, a_fecha)}
    n = 1
    while n in activos:
        n += 1
    return n


# ------------------------------------------------------------------ historial

def historial(tablero: str) -> list[almacen.Evento]:
    """Todos los movimientos de plantilla y puestos, del más reciente al más viejo."""
    return sorted(almacen.leer_plantilla(tablero), key=almacen.Evento.orden,
                  reverse=True)


def describir(ev: almacen.Evento) -> tuple[str, str]:
    """(qué se hizo, sobre qué) en lenguaje llano, para la tabla de historial."""
    try:
        campos = json.loads(ev.valor) if ev.valor else {}
    except json.JSONDecodeError:
        campos = {}

    clase, _, ident = ev.clave.partition("|")
    objeto = f"Colaborador {ident}" if clase == "colaborador" else f"Puesto {ident}"

    if campos.get("vigente_hasta"):
        return f"Baja con efecto {campos['vigente_hasta']}", objeto
    if "letra" in campos and "nombre" not in campos:
        return f"Cambio de letra a {campos['letra']}", objeto
    if "descripcion" in campos and "num" not in campos:
        return f"Renombrado a «{campos['descripcion']}»", objeto
    if "nombre" in campos and "nc" in campos:
        return f"Alta de {campos['nombre']}", objeto
    if "num" in campos:
        return f"Alta del puesto «{campos.get('descripcion', '')}»", objeto
    if "nombre" in campos:
        return f"Corrección de nombre a {campos['nombre']}", objeto
    return "Modificación", objeto
