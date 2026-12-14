"""
Alta autónoma de cuentas y tableros: la app se administra sola.

catalogos.xlsx es la SEMILLA que salió del maestro de RH. A partir de ahí nadie
tiene que volver a tocarlo: las cuentas nuevas y los tableros nuevos se dan de
alta desde la propia aplicación y viven en registros append-only (tabla
`registros`), superpuestos sobre la semilla al cargar. Ese es el mismo patrón
que ya usan la plantilla, los puestos y los horarios.

Alcance por rol, con el centro de costos como columna vertebral:

    GS   -> los tableros donde está dado de alta
    GL   -> uno o varios grupos; ve todos los tableros de esos grupos
    FAL  -> uno o varios centros de costos; ve todo lo que cuelga de ellos

Dar de baja un tablero es exclusivo de GL y gerente: un GS no puede desaparecer
el tablero donde otro turno está capturando.
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass

from . import almacen, rutas

# Reglas de trabajo conocidas. La lista es abierta: si mañana aparece otra, se
# escribe a mano en el alta y funciona igual.
REGLAS = ("RG1_3T", "RG2_3T", "RG3_3T", "RG1_2T", "RG2_2T", "T_CENT")

# Roles que se pueden elegir al crear una cuenta. ADMIN no está aquí a
# propósito: es una sola cuenta y se crea aparte, no desde el alta normal.
ROLES = {
    "GS": "Portavoz / GS — captura el tablero de su grupo",
    "GL": "Líder de grupo — varios grupos a su cargo",
    "FAL": "Gerente de unidad — uno o varios centros de costos",
}

MIN_PIN = 4

# Lo que RH usa como número de control. Se acota arriba a propósito: un campo
# sin tope acababa con números pegados dos veces, y ese registro ya no se puede
# distinguir después de uno bueno.
MAX_NC = 6


# ------------------------------------------------------------------ cuentas

@dataclass
class SolicitudCuenta:
    nc: str
    nombre: str
    rol: str
    alcance: list[str]
    uo: str = ""
    cc: str = ""


def _leer(nombre: str) -> list[dict]:
    """
    Todas las líneas del registro, ordenadas por fecha.

    Cada dato tiene su llave (el número de control de una cuenta, el id de un
    tablero). Leer es recorrerlas todas en orden: el resultado sale igual se
    lea desde donde se lea.
    """
    return almacen.leer_registro(nombre)


def _anexar(nombre: str, clave: str, datos: dict) -> None:
    """
    Anexa al registro de ESE dato, nombrado por su propia identidad.

    En el MVP, además, regeneraba la dimensión de Power BI. En la web el
    tablero de control consulta la base directamente, así que no hay nada
    que republicar.
    """
    almacen.anexar_registro(nombre, clave, datos)


def usuarios_registrados(incluir_bajas: bool = False) -> dict[str, dict]:
    """
    Cuentas creadas desde la app. Gana la última versión de cada NC.

    Una baja NO desaparece la cuenta: la marca inactiva. Un auditor pregunta
    "quién capturó esto" tres meses después, y si la cuenta se hubiera borrado
    la respuesta sería un número de control huérfano. Por defecto se devuelven
    solo las activas, porque es lo que necesita el login; con
    `incluir_bajas=True` salen todas, que es lo que necesitan el panel de
    administración y la publicación a Power BI.
    """
    out: dict[str, dict] = {}
    for d in _leer("usuarios"):
        nc = str(d.get("nc", "")).strip()
        if not nc:
            continue
        if d.get("baja"):
            # Se conserva la ficha anterior y se le apaga la bandera, para no
            # perder nombre, rol ni alcance al dar de baja.
            previa = dict(out.get(nc, {}))
            previa.update({
                "nc": nc, "activo": "0",
                "nombre": previa.get("nombre") or d.get("nombre", ""),
                "rol": previa.get("rol") or d.get("rol", "GS"),
                "motivo_baja": d.get("motivo", ""),
                "fecha_baja": d.get("ts", ""),
                "baja_por": d.get("baja_por", ""),
            })
            out[nc] = previa
        else:
            d = dict(d)
            d["activo"] = "1"
            d.pop("motivo_baja", None)
            d.pop("fecha_baja", None)
            out[nc] = d

    if incluir_bajas:
        return out
    return {nc: d for nc, d in out.items() if str(d.get("activo", "1")) == "1"}


def listar_cuentas(incluir_bajas: bool = True) -> list[dict]:
    """
    Todas las cuentas de las dos capas, con su bandera de activo.

    Es lo que ve el panel de administración y lo que viaja a Power BI. Nunca
    incluye el PIN ni su hash: esta lista se exporta y se comparte.
    """
    from . import auth

    por_nc: dict[str, dict] = {}
    for r in auth._usuarios_semilla():
        nc = r["nc"].strip()
        if not nc:
            continue
        por_nc[nc] = {
            "nc": nc, "nombre": r["nombre"], "rol": r["rol"],
            "alcance": r["alcance"], "uo": r["uo"],
            "origen": "semilla", "activo": r["activo"] == "1",
            "motivo_baja": "", "fecha_baja": "",
        }

    for nc, d in usuarios_registrados(incluir_bajas=True).items():
        activo = str(d.get("activo", "1")) == "1"
        base = por_nc.get(nc, {})
        por_nc[nc] = {
            "nc": nc,
            "nombre": d.get("nombre") or base.get("nombre", ""),
            "rol": d.get("rol") or base.get("rol", "GS"),
            "alcance": d.get("alcance", base.get("alcance", "")),
            "uo": d.get("uo", base.get("uo", "")),
            "origen": "app", "activo": activo,
            "motivo_baja": d.get("motivo_baja", ""),
            "fecha_baja": str(d.get("fecha_baja", ""))[:10],
        }

    # Las cuentas de administración vienen de la configuración del servidor.
    # Van al listado como cualquier otra —hay que poder resolver quién firmó
    # un cambio— y marcadas para poder distinguirlas.
    for a in auth.admins():
        por_nc[a["nc"]] = {
            "nc": a["nc"], "nombre": a["nombre"], "rol": "ADMIN",
            "alcance": "", "uo": "", "origen": "incrustada", "activo": True,
            "motivo_baja": "", "fecha_baja": "",
        }

    filas = [f for f in por_nc.values() if f["nombre"]]
    if not incluir_bajas:
        filas = [f for f in filas if f["activo"]]
    orden = {"ADMIN": 0, "FAL": 1, "GL": 2, "GS": 3}
    return sorted(filas, key=lambda d: (not d["activo"],
                                        orden.get(d["rol"], 9), d["nombre"]))


def existe_usuario(nc: str) -> bool:
    """Mira en las tres capas: incrustadas, semilla del Excel y altas de la app."""
    from . import auth
    nc = str(nc).strip()
    if auth.admin_incrustado(nc) is not None:
        return True
    if nc in usuarios_registrados():
        return True
    return any(r["nc"] == nc for r in auth._usuarios_semilla())


def crear_cuenta(sol: SolicitudCuenta, pin: str,
                 creada_por: str = "") -> tuple[bool, str]:
    """
    Alta de cuenta. Devuelve (aceptada, mensaje) para mostrarlo tal cual.

    No valida contra RH a propósito: si exigiéramos que el NC exista en el
    maestro, un grupo nuevo no podría arrancar hasta la siguiente carga, que es
    justo la dependencia que este proyecto quiere quitarse.
    """
    from . import auth

    nc = str(sol.nc).strip()
    nombre = sol.nombre.strip().upper()

    if not nc.isdigit() or not 4 <= len(nc) <= MAX_NC:
        return False, (
            f"El número de control son de 4 a {MAX_NC} dígitos, sin letras "
            f"(por ejemplo 412732)."
        )
    if len(nombre) < 5:
        return False, "Escribe el nombre completo."
    if sol.rol not in ROLES:
        return False, "Elige un rol válido."
    if not sol.alcance:
        return False, {
            "GS": "Elige al menos un tablero.",
            "GL": "Indica al menos un número de grupo.",
            "FAL": "Indica al menos un centro de costos.",
        }[sol.rol]
    if len(pin) < MIN_PIN or not pin.isdigit():
        return False, f"El PIN debe tener al menos {MIN_PIN} dígitos."
    if existe_usuario(nc):
        return False, (
            f"El número de control {nc} ya tiene cuenta. "
            f"Si olvidaste tu PIN, pídele a tu líder de grupo que lo reinicie."
        )

    _anexar("usuarios", nc, {
        "ts": almacen.ahora_iso(), "nc": nc, "nombre": nombre, "rol": sol.rol,
        "alcance": ";".join(sol.alcance), "uo": sol.uo, "cc": sol.cc,
        "pin_hash": auth.hash_pin(pin, nc), "activo": "1",
        "creada_por": creada_por, "pc": rutas.nombre_pc(),
    })
    return True, f"Cuenta creada para {nombre}. Ya puedes entrar con tu PIN."


def existe_admin() -> bool:
    """
    Si el servidor recibió al menos una cuenta de administración.

    En el MVP siempre era cierto porque venían dentro del programa. En la web
    llegan por configuración: un servidor sin ninguna es un servidor mal
    configurado, y es mejor poder decirlo.
    """
    from . import auth
    return bool(auth.admins())


def crear_admin(nombre: str, pin: str) -> tuple[bool, str]:
    """
    Ya no se crean cuentas de administrador. Existe para decirlo.

    Viven en la configuración del servidor (`TABLEROS_ADMINS`). Que se
    pudieran crear desde la interfaz era el problema: la única cuenta capaz de
    purgar el histórico no puede estar al alcance de cualquiera que abra la
    página.
    """
    del nombre, pin
    return False, (
        "Las cuentas de administración vienen de la configuración del servidor "
        "y no se pueden crear desde aquí.\n\n"
        "Si hace falta una nueva, la agrega quien administra el servidor."
    )


def baja_cuenta(nc: str, motivo: str, quien) -> tuple[bool, str]:
    """
    Baja de una cuenta. Solo hacia abajo en la jerarquía.

    No borra: marca la cuenta como inactiva. Deja de poder entrar, pero su
    nombre sigue resolviéndose en todo lo que ya capturó, y sigue apareciendo
    en el modelo de Power BI con estado Inactivo. Un auditor tiene que poder
    preguntar por alguien que ya no está.

    Un GS no da de baja a nadie; un GL solo a sus GS; un gerente a GL y GS; el
    administrador a cualquiera menos a sí mismo.
    """
    from . import auth

    nc = str(nc).strip()
    if nc == quien.nc:
        return False, "No puedes dar de baja tu propia cuenta."
    if auth.admin_incrustado(nc) is not None:
        return False, (
            "Las cuentas de administración vienen de la configuración del "
            "servidor y no se pueden dar de baja.\n\n"
            "Si se pudieran, una baja por error dejaría a la planta sin nadie "
            "capaz de arreglar nada."
        )
    if len(motivo.strip()) < 4:
        return False, "Escribe el motivo de la baja: queda en la bitácora."

    ficha = auth._ficha(nc)
    if ficha is None:
        previa = usuarios_registrados(incluir_bajas=True).get(nc)
        if previa is not None:
            return False, (
                f"La cuenta de {previa.get('nombre', nc).title()} ya estaba "
                f"dada de baja el {str(previa.get('fecha_baja', ''))[:10]}."
            )
        return False, f"No encuentro una cuenta con el número {nc}."

    objetivo = auth.Usuario(nc=nc, nombre=ficha["nombre"], rol=ficha["rol"])
    if not quien.puede_administrar_a(objetivo):
        return False, (
            f"Un {quien.rol} no puede dar de baja a un {objetivo.rol}. "
            f"Solo se administra hacia abajo en la jerarquía."
        )

    _anexar("usuarios", nc, {
        "ts": almacen.ahora_iso(), "nc": nc, "nombre": ficha["nombre"],
        "rol": ficha["rol"], "alcance": ficha.get("alcance", ""),
        "uo": ficha.get("uo", ""), "pin_hash": ficha.get("pin_hash", ""),
        "baja": True, "motivo": motivo.strip(),
        "baja_por": quien.nc, "pc": rutas.nombre_pc(),
    })

    huerfanos = _sacar_de_plantillas(nc, ficha, quien, motivo.strip())
    aviso = ""
    if huerfanos:
        aviso = (
            f"\n\nOJO: {', '.join(huerfanos)} se queda sin portavoz. "
            f"Asígnale otro desde el panel de administración o nadie podrá "
            f"capturar ahí."
        )
    return True, (
        f"La cuenta de {ficha['nombre'].title()} quedó INACTIVA.\n\n"
        f"No se borró: ya no puede entrar, pero todo lo que capturó sigue "
        f"firmado con su nombre y aparece en los reportes como Inactivo."
        + aviso
    )


def _sacar_de_plantillas(nc: str, ficha: dict, quien,
                         motivo: str) -> list[str]:
    """
    Al dar de baja a un portavoz, sale también de las plantillas que encabeza.

    Devuelve los tableros que quedan huérfanos, para poder decirlo. Si la
    cuenta se apagara y la persona siguiera figurando en el grupo, seguiría
    contando como plantilla y como PV en un tablero donde ya no entra nadie.
    """
    import datetime as _dt

    from . import administracion, catalogo

    if ficha.get("rol") != "GS":
        return []

    hoy = _dt.date.today()
    tocados: list[str] = []
    for tid in [a for a in str(ficha.get("alcance", "")).split(";") if a]:
        try:
            vigente = {c.nc for c in catalogo.cargar().plantilla(tid)}
        except Exception:
            continue
        if nc in vigente:
            administracion.baja_colaborador(
                quien, tid, nc, hoy,
                motivo or "Baja de la cuenta del portavoz")
        tocados.append(tid)

    catalogo.recargar()
    return [t for t in tocados if portavoz_de(t) is None]


def reactivar_cuenta(nc: str, motivo: str, quien) -> tuple[bool, str]:
    """Vuelve a activar una cuenta dada de baja, dejando el rastro del porqué."""
    from . import auth

    nc = str(nc).strip()
    if len(motivo.strip()) < 4:
        return False, "Escribe el motivo: la reactivación también queda registrada."

    previa = usuarios_registrados(incluir_bajas=True).get(nc)
    if previa is None or str(previa.get("activo", "1")) == "1":
        return False, "Esa cuenta no está dada de baja."

    objetivo = auth.Usuario(nc=nc, nombre=previa.get("nombre", ""),
                            rol=previa.get("rol", "GS"))
    if not quien.puede_administrar_a(objetivo):
        return False, (
            f"Un {quien.rol} no puede reactivar a un {objetivo.rol}. "
            f"Solo se administra hacia abajo en la jerarquía."
        )

    _anexar("usuarios", nc, {
        "ts": almacen.ahora_iso(), "nc": nc, "nombre": previa.get("nombre", ""),
        "rol": previa.get("rol", "GS"), "alcance": previa.get("alcance", ""),
        "uo": previa.get("uo", ""), "pin_hash": previa.get("pin_hash", ""),
        "activo": "1", "motivo": motivo.strip(),
        "reactivada_por": quien.nc, "pc": rutas.nombre_pc(),
    })
    return True, f"La cuenta de {previa.get('nombre', nc).title()} está activa de nuevo."


def cambiar_alcance(nc: str, alcance: list[str], quien,
                    motivo: str = "") -> tuple[bool, str]:
    """
    Mueve a alguien de tablero o le cambia los grupos a su cargo.

    Es un cambio de RELACIÓN, no de historial: lo que ya se capturó en el
    tablero anterior se queda ahí tal cual. A partir de ahora simplemente
    escribe en otro sitio.
    """
    from . import auth

    if not alcance:
        return False, "Indica al menos un tablero, grupo o centro de costos."
    ficha = auth._ficha(str(nc).strip())
    if ficha is None:
        return False, f"No encuentro una cuenta con el número {nc}."

    objetivo = auth.Usuario(nc=str(nc), nombre=ficha["nombre"], rol=ficha["rol"])
    if not (quien.puede_administrar_a(objetivo) or quien.nc == str(nc)):
        return False, "No puedes cambiar el alcance de esa cuenta."

    _anexar("usuarios", str(nc).strip(), {
        "ts": almacen.ahora_iso(), "nc": str(nc).strip(),
        "nombre": ficha["nombre"], "rol": ficha["rol"],
        "alcance": ";".join(alcance), "uo": ficha.get("uo", ""),
        "cc": "", "pin_hash": ficha["pin_hash"], "activo": "1",
        "motivo": motivo.strip(), "cambiado_por": quien.nc,
        "pc": rutas.nombre_pc(),
    })
    return True, (
        f"{ficha['nombre'].title()} ahora administra: {', '.join(alcance)}.\n\n"
        f"Lo capturado antes en otros tableros no se toca."
    )


def reiniciar_pin(nc: str, pin_nuevo: str, quien) -> tuple[bool, str]:
    """
    Un GL o gerente reinicia el PIN de alguien que lo olvidó.

    No requiere el PIN anterior —esa es justo la situación— así que queda
    firmado con quién lo hizo.
    """
    if quien.rol not in ("GL", "FAL", "ADMIN"):
        return False, "Solo el líder de grupo, el gerente o el administrador pueden reiniciar un PIN."
    if len(pin_nuevo) < MIN_PIN or not pin_nuevo.isdigit():
        return False, f"El PIN debe tener al menos {MIN_PIN} dígitos."
    if not existe_usuario(nc):
        return False, f"No encuentro una cuenta con el número de control {nc}."

    from . import auth
    _anexar("pines", str(nc).strip(), {
        "ts": almacen.ahora_iso(), "nc": str(nc).strip(),
        "pin_hash": auth.hash_pin(pin_nuevo, str(nc).strip()),
        "pc": rutas.nombre_pc(), "reiniciado_por": quien.nc,
    })
    return True, "PIN reiniciado. Dile a la persona que entre y lo cambie."


# ----------------------------------------------------------------- tableros

@dataclass
class SolicitudTablero:
    grupo: str
    regla: str
    cc: str
    uo: str = ""
    banda: str = ""
    gl: str = ""
    gs: str = ""
    gs_nc: str = ""

    @property
    def tablero_id(self) -> str:
        return f"{self.grupo}_{self.regla}"


def tableros_registrados() -> dict[str, dict]:
    """Tableros dados de alta desde la app, con su última versión."""
    out: dict[str, dict] = {}
    for d in _leer("tableros"):
        tid = d.get("tablero_id", "")
        if not tid:
            continue
        out[tid] = d
    return out


def crear_tablero(sol: SolicitudTablero, creado_por: str = "") -> tuple[bool, str]:
    """
    Alta de tablero. Se puede hacer ANTES de entrar: un grupo nuevo tiene que
    poder arrancar sin esperar a que alguien mantenga el catálogo.
    """
    from . import catalogo

    grupo = sol.grupo.strip()
    regla = sol.regla.strip().upper()
    cc = sol.cc.strip()

    if not re.fullmatch(r"\d{3,5}", grupo):
        return False, "El número de grupo debe tener entre 3 y 5 dígitos."
    if not regla:
        return False, "Indica la regla de trabajo (por ejemplo RG1_3T)."
    if not re.fullmatch(r"\d{4,10}", cc):
        return False, "El centro de costos debe ser numérico."

    tid = f"{grupo}_{regla}"
    cat = catalogo.cargar()
    if tid in cat.tableros:
        return False, f"El tablero {grupo} · {regla} ya existe."

    # La banda no se captura: sale del centro de costos. Si viniera escrita a
    # mano acabaría habiendo tres formas de nombrar la misma banda.
    from . import catalogos_fijos
    banda = catalogos_fijos.banda_de(cc) or sol.banda.strip().upper()
    uo = sol.uo.strip().upper() or catalogos_fijos.uo_de(cc)

    _anexar("tableros", tid, {
        "ts": almacen.ahora_iso(), "tablero_id": tid, "grupo": grupo,
        "regla": regla, "cc": cc, "uo": uo, "banda": banda,
        "gl": sol.gl.strip().upper(), "gs": sol.gs.strip().upper(),
        "gs_nc": sol.gs_nc.strip(), "activo": "1",
        "creado_por": creado_por, "pc": rutas.nombre_pc(),
    })
    catalogo.recargar()

    # El portavoz entra en su propia plantilla y el tablero entra en su
    # alcance. Sin esto el tablero nace huérfano: existe, pero quien lo creó no
    # lo ve al iniciar sesión y no aparece en su propio grupo.
    if sol.gs_nc.strip():
        asignar_gs(tid, sol.gs_nc.strip(), None,
                   motivo="Alta del tablero")

    return True, f"Tablero {grupo} · {regla} creado. Ya aparece al iniciar sesión."


def dar_de_baja_tablero(tablero_id: str, motivo: str, quien) -> tuple[bool, str]:
    """
    Baja de tablero: exclusiva de GL y gerente.

    No borra nada. El tablero deja de ofrecerse al entrar, pero todo lo
    capturado sigue en su sitio y sigue exportándose.
    """
    from . import catalogo

    # La baja de tablero es del gerente o del administrador: un GL administra
    # gente, pero desaparecer un tablero afecta a los tres turnos que capturan
    # en el.
    if not quien.puede_dar_de_baja_tablero():
        return False, (
            "Solo el gerente o el administrador pueden dar de baja un tablero."
        )
    if len(motivo.strip()) < 4:
        return False, "Escribe el motivo de la baja: queda en la bitácora."

    cat = catalogo.cargar()
    t = cat.tableros.get(tablero_id)
    if t is None:
        return False, "Ese tablero no existe."
    if not quien.puede_ver(t):
        return False, "Ese tablero no está dentro de tu alcance."

    _anexar("tableros", tablero_id, {
        "ts": almacen.ahora_iso(), "tablero_id": tablero_id,
        "grupo": t.grupo, "regla": t.regla, "cc": t.cc, "uo": t.uo,
        "banda": t.banda, "gl": t.gl, "gs": t.gs, "gs_nc": t.gs_nc,
        "activo": "0", "motivo": motivo.strip(),
        "baja_por": quien.nc, "pc": rutas.nombre_pc(),
    })
    catalogo.recargar()
    return True, (
        f"El tablero {t.grupo} · {t.regla} quedó INACTIVO.\n\n"
        f"No se borró: deja de ofrecerse al entrar, pero todo lo capturado "
        f"se conserva y sigue en los reportes marcado como Inactivo."
    )


def reactivar_tablero(tablero_id: str, motivo: str, quien) -> tuple[bool, str]:
    """Vuelve a poner en servicio un tablero que se había dado de baja."""
    from . import catalogo

    if not quien.puede_dar_de_baja_tablero():
        return False, "Solo el gerente o el administrador pueden reactivar un tablero."
    if len(motivo.strip()) < 4:
        return False, "Escribe el motivo: la reactivación también queda registrada."

    cat = catalogo.cargar()
    t = cat.tableros.get(tablero_id)
    if t is None:
        return False, "Ese tablero no existe."
    if t.activo:
        return False, "Ese tablero ya está activo."

    _anexar("tableros", tablero_id, {
        "ts": almacen.ahora_iso(), "tablero_id": tablero_id,
        "grupo": t.grupo, "regla": t.regla, "cc": t.cc, "uo": t.uo,
        "banda": t.banda, "gl": t.gl, "gs": t.gs, "gs_nc": t.gs_nc,
        "activo": "1", "motivo": motivo.strip(),
        "reactivado_por": quien.nc, "pc": rutas.nombre_pc(),
    })
    catalogo.recargar()
    return True, f"El tablero {t.grupo} · {t.regla} está activo de nuevo."


def tableros_disponibles() -> list[tuple[str, str]]:
    """
    (tablero_id, etiqueta) de los tableros activos, para elegir en un alta.

    Se marcan los que no tienen portavoz: es la información que decide, porque
    un tablero huérfano es justo el que hace falta que alguien tome.
    """
    from . import catalogo

    out = []
    for t in sorted(catalogo.cargar().activos(), key=lambda x: (x.grupo, x.regla)):
        gs = portavoz_de(t.tablero_id)
        estado = f"GS {gs['nombre'].title()}" if gs else "SIN PORTAVOZ"
        out.append((t.tablero_id,
                    f"Grupo {t.grupo} · {t.regla} · CC {t.cc} — {estado}"))
    return out


def _portavoces() -> dict[str, dict]:
    """
    Por tablero, la cuenta de GS activa que lo tiene en su alcance.

    El alcance es lo único que deja entrar (`auth.Usuario.puede_ver`), así que
    es lo que se mira aquí. El `gs_nc` del tablero dice a quién se nombró, no
    quién puede capturar: si los dos no coinciden, el que manda es este.
    """
    from . import auth

    out: dict[str, dict] = {}
    for nc, d in auth.fichas_activas().items():
        if d["rol"] != "GS":
            continue
        for tid in str(d["alcance"]).split(";"):
            tid = tid.strip()
            if tid and tid not in out:
                out[tid] = {"nc": nc, "nombre": d["nombre"]}
    return out


def portavoz_de(tablero_id: str) -> dict | None:
    """La cuenta de GS que tiene ese tablero a su cargo, o None si está huérfano."""
    return _portavoces().get(tablero_id)


def tableros_huerfanos() -> list[str]:
    """
    Tableros activos sin ninguna cuenta de portavoz que pueda entrar.

    Pasa cuando el GS se va del grupo: el tablero se queda con su historial y
    sin nadie que pueda capturar. Un GL, el gerente o el administrador le
    asignan otro desde el panel; el portavoz no puede porque no vería el
    tablero para empezar.

    También sale aquí el tablero que nombra un portavoz en `gs_nc` pero no lo
    tiene en el alcance de esa cuenta: el nombre está en el formato y aun así
    nadie captura. Volver a asignarlo escribe las dos cosas.
    """
    from . import catalogo

    con_portavoz = _portavoces()
    return sorted(t.tablero_id for t in catalogo.cargar().activos()
                  if t.tablero_id not in con_portavoz)


def gs_actual(tablero_id: str) -> dict:
    """
    Quién es hoy el portavoz de un tablero, o {} si no tiene.

    Lo pregunta la pantalla de alta antes de poner a otro: si el tablero ya
    tiene portavoz hay que decidir qué pasa con el que estaba, y esa decisión
    la toma una persona, no un `last write wins` silencioso.
    """
    from . import catalogo

    t = catalogo.cargar().tableros.get(tablero_id)
    if t is None or not (t.gs_nc or "").strip():
        return {}
    return {"nc": t.gs_nc.strip(), "nombre": t.gs or ""}


def comodin_actual(tablero_id: str) -> dict:
    """
    El comodín del grupo: la letra A de la plantilla, si la hay.

    No hay un campo «comodín» en el tablero. El comodín es, por convención del
    formato, quien lleva la letra A —el que cubre al portavoz cuando falta—, y
    eso es lo que se mira aquí.
    """
    from . import catalogo

    for c in catalogo.cargar().plantilla(tablero_id):
        if (c.letra or "").upper() == "A":
            return {"nc": c.nc, "nombre": c.nombre}
    return {}


def asignar_gs(tablero_id: str, nc: str, quien, motivo: str = "",
               sustituir: bool = True,
               anterior_a_comodin: bool = False) -> tuple[bool, str]:
    """
    Pone a alguien como portavoz de un tablero. (aceptado, mensaje).

    Hace las tres cosas que tienen que pasar juntas o no pasar:
      1. el tablero registra quién es su GS;
      2. el tablero entra en el alcance de esa cuenta, para que lo vea al
         iniciar sesión;
      3. la persona entra en la plantilla del grupo con la letra PV.

    El paso 3 se olvidaba y era la causa de la pregunta más repetida: «me di de
    alta y no aparezco en mi propio tablero». El portavoz es parte del grupo,
    no un administrador externo.

    Cuando el tablero YA tiene portavoz hay que decir qué pasa con el anterior,
    y son dos preguntas independientes:

      `sustituir`            si el nuevo se queda con el puesto de portavoz.
      `anterior_a_comodin`   si el que estaba pasa a ser el comodín (letra A).

    Ninguna de las dos da de baja a nadie. Un portavoz que deja de serlo sigue
    en el grupo y sigue firmando lo que capturó: cambia el papel, no la
    persona.
    """
    from . import auth, catalogo

    nc = str(nc).strip()
    cat = catalogo.cargar()
    t = cat.tableros.get(tablero_id)
    if t is None:
        return False, "Ese tablero no existe."

    ficha = auth._ficha(nc)
    if ficha is None:
        return False, f"No encuentro una cuenta activa con el número {nc}."
    if ficha["rol"] != "GS":
        return False, (
            f"{ficha['nombre'].title()} no es una cuenta de portavoz. "
            f"El portavoz de un tablero tiene que ser un GS."
        )

    nombre = ficha["nombre"]

    previo = gs_actual(tablero_id)
    if previo and previo["nc"] != nc and not sustituir:
        return False, (
            f"El grupo {t.grupo} · {t.regla} ya tiene portavoz: "
            f"{previo['nombre'].title()}.\n\n"
            f"No se hizo ningún cambio."
        )

    # El portavoz saliente, ANTES de escribir el nuevo: después ya no habría
    # forma de saber a quién sustituyó.
    if previo and previo["nc"] != nc:
        _relevar_portavoz(previo, tablero_id, nc, nombre, quien,
                          anterior_a_comodin, motivo)

    _anexar("tableros", tablero_id, {
        "ts": almacen.ahora_iso(), "tablero_id": tablero_id,
        "grupo": t.grupo, "regla": t.regla, "cc": t.cc, "uo": t.uo,
        "banda": t.banda, "gl": t.gl, "gs": nombre, "gs_nc": nc,
        "activo": "1" if t.activo else "0",
        "motivo": motivo, "asignado_por": getattr(quien, "nc", ""),
        "pc": rutas.nombre_pc(),
    })

    alcance = [a for a in str(ficha.get("alcance", "")).split(";") if a]
    if tablero_id not in alcance:
        alcance.append(tablero_id)
        _anexar("usuarios", nc, {
            "ts": almacen.ahora_iso(), "nc": nc, "nombre": nombre,
            "rol": "GS", "alcance": ";".join(alcance),
            "uo": ficha.get("uo", ""), "pin_hash": ficha.get("pin_hash", ""),
            "activo": "1", "motivo": motivo or "Asignación de tablero",
            "cambiado_por": getattr(quien, "nc", ""), "pc": rutas.nombre_pc(),
        })

    catalogo.recargar()
    autor = quien or auth.Usuario(nc=nc, nombre=nombre, rol="GS",
                                  alcance=alcance)
    puesto_en_plantilla(autor, tablero_id, nc, nombre)

    extra = ""
    if previo and previo["nc"] != nc:
        extra = (f"\n\n{previo['nombre'].title()} deja de ser portavoz")
        extra += (" y pasa a ser el comodín del grupo (letra A)."
                  if anterior_a_comodin else
                  " y se queda en la plantilla con su propia letra.")
        extra += " Nadie se dio de baja: lo que capturó sigue firmado por él."
    return True, (
        f"{nombre.title()} es el portavoz del grupo {t.grupo} · {t.regla}.\n\n"
        f"Ya aparece en la plantilla del grupo como PV." + extra
    )


def _relevar_portavoz(previo: dict, tablero_id: str, nc_nuevo: str,
                      nombre_nuevo: str, quien, a_comodin: bool,
                      motivo: str) -> None:
    """
    Saca al portavoz saliente de la letra PV sin darlo de baja.

    Si se quedara con PV habría dos PV en la plantilla y el formato dejaría de
    tener sentido. Se le mueve de letra —a la A si va a ser el comodín, o a la
    primera libre si no— y se deja el rastro de por qué.

    Cuando pasa a comodín y ya había uno, el que estaba NO se da de baja: solo
    deja de llevar la A. Sigue en el grupo, que es lo único que importa.
    """
    from . import administracion, auth, catalogo

    autor = quien or auth.Usuario(nc=nc_nuevo, nombre=nombre_nuevo, rol="GS")
    razon = motivo or f"Relevo de portavoz por {nombre_nuevo.title()}"
    hoy = dt.date.today()

    if a_comodin:
        # El comodín que hubiera cede la letra A: se le da la primera libre.
        anterior = comodin_actual(tablero_id)
        if anterior and anterior["nc"] not in (previo["nc"], nc_nuevo):
            libres = [l for l in administracion.letras_libres(tablero_id)
                      if l != "A"]
            if libres:
                administracion.cambiar_letra(
                    autor, tablero_id, anterior["nc"], libres[0], hoy,
                    f"Deja de ser comodín: {razon}")
        destino = "A"
    else:
        libres = [l for l in administracion.letras_libres(tablero_id)
                  if l != "A"]
        destino = libres[0] if libres else "A"

    administracion.cambiar_letra(autor, tablero_id, previo["nc"], destino,
                                 hoy, razon)
    catalogo.recargar()


def puesto_en_plantilla(autor, tablero_id: str, nc: str,
                        nombre: str) -> bool:
    """
    Mete al portavoz en la plantilla con la letra PV, si no estaba ya.

    Devuelve si hizo falta darlo de alta. Es idempotente a propósito: se llama
    desde el alta de tablero y desde la reasignación de portavoz, y llamarla
    dos veces no puede duplicar a nadie.
    """
    import datetime as _dt

    from . import administracion, catalogo

    cat = catalogo.cargar()
    for c in cat.plantilla_historica(tablero_id):
        if c.nc == str(nc).strip():
            return False

    administracion.alta_colaborador(
        autor, tablero_id, str(nc).strip(), nombre,
        administracion.LETRA_PORTAVOZ, _dt.date.today(),
        motivo="Alta automática del portavoz en su propia plantilla",
    )
    catalogo.recargar()
    return True


def centros_de_costo() -> list[str]:
    """Los CC que ya existen, para sugerirlos en el alta."""
    from . import catalogo
    return sorted({t.cc for t in catalogo.cargar().tableros.values() if t.cc})


def unidades() -> list[str]:
    from . import catalogo
    return sorted({t.uo for t in catalogo.cargar().tableros.values() if t.uo})


def grupos_de_cc(cc: str) -> list[str]:
    """Grupos que cuelgan de un centro de costos. Es el alcance típico de un GL."""
    from . import catalogo
    return sorted({t.grupo for t in catalogo.cargar().tableros.values()
                   if t.cc == cc})
