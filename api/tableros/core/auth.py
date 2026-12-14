"""
Identidad y alcance.

En el escritorio esto era TRAZABILIDAD, no seguridad: la PC la compartían los
tres turnos de un grupo y lo único que se buscaba era saber quién capturó. En
la web también es seguridad, y cambian tres cosas respecto al MVP:

  · El PIN se guarda con Argon2id, no con SHA-256. Los hashes SHA-256 que
    vengan de la semilla o de la bitácora del MVP se siguen aceptando para
    poder importarlos, y dejan de usarse en cuanto la persona cambia su PIN.
  · Las cuentas de administración ya no están escritas en el código con su
    PIN: llegan por la configuración del servidor (`TABLEROS_ADMINS`).
  · La semilla de RH se lee de la base (tabla `semilla`), no de un Excel.

Alcance por rol:
    GS   -> sus tableros (donde figura como GS)
    GL   -> todos los tableros de sus grupos
    FAL  -> todos los tableros de su UO (gerente de unidad operativa)
"""
from __future__ import annotations

import datetime as dt
import hashlib
import hmac
from dataclasses import dataclass, field

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from ..ajustes import ajustes
from . import rutas

# Dias despues del fin de mes tras los cuales el mes queda cerrado.
# Pasado ese plazo NADIE modifica, sin importar el rol: es la garantia de que
# un mes auditado no se puede tocar despues. Consultarlo si se puede siempre.
DIAS_CIERRE = 15

ROLES = ("GS", "GL", "FAL", "ADMIN")

# Jerarquia de alcance. Cada nivel ve lo que cuelga del anterior:
#   Tablero (grupo + regla)  ->  GS y su comodin
#   GS                       ->  GL
#   GL                       ->  Gerente (FAL)
#   Todo                     ->  ADMIN
NIVEL = {"GS": 1, "GL": 2, "FAL": 3, "ADMIN": 4}

# Numero de control reservado para la cuenta de administrador que se creaba
# desde la aplicacion. Se conserva para que lo que firmo siga teniendo nombre.
NC_ADMIN = "000000"

_hasher = PasswordHasher()


def admins() -> list[dict]:
    """
    Las cuentas de administración que recibe el servidor por configuración.

    Siguen siendo "incrustadas" en el sentido que importaba en el MVP: existen
    en cualquier instalación, no se crean ni se dan de baja desde la
    aplicación, y una baja por error no puede dejar a la planta sin nadie
    capaz de arreglar nada. Lo que cambia es dónde viven.
    """
    return [a.model_dump() for a in ajustes().admins]


def nc_admins() -> tuple[str, ...]:
    return tuple(a["nc"] for a in admins())


def hash_pin(pin: str, nc: str) -> str:
    """Argon2id con sal aleatoria. `nc` se conserva en la firma del MVP."""
    del nc
    return _hasher.hash(pin)


def _hash_legado(pin: str, nc: str) -> str:
    """El SHA-256 del MVP, solo para verificar hashes importados."""
    return hashlib.sha256(f"{nc}:{pin}".encode("utf-8")).hexdigest()


def verificar_pin(pin: str, nc: str, guardado: str) -> bool:
    if not guardado or not pin:
        return False
    if guardado.startswith("$argon2"):
        try:
            return _hasher.verify(guardado, pin)
        except (VerificationError, InvalidHashError):
            return False
    # En bytes: compare_digest rechaza texto no ASCII, y un hash importado
    # podría traer cualquier cosa.
    return hmac.compare_digest(_hash_legado(pin, nc).encode("utf-8"),
                               guardado.encode("utf-8"))


def admin_incrustado(nc: str) -> dict | None:
    """La ficha de una de las cuentas de administracion, o None."""
    nc = str(nc).strip()
    for a in admins():
        if a["nc"] == nc:
            return a
    return None


@dataclass
class Usuario:
    nc: str
    nombre: str
    rol: str
    alcance: list[str] = field(default_factory=list)
    uo: str = ""
    pin_temporal: bool = False

    @property
    def es_supervisor(self) -> bool:
        """GL, gerente y administrador administran; el GS solo captura."""
        return self.rol in ("GL", "FAL", "ADMIN")

    @property
    def es_admin(self) -> bool:
        return self.rol == "ADMIN"

    @property
    def nivel(self) -> int:
        return NIVEL.get(self.rol, 0)

    def puede_dar_de_baja_tablero(self) -> bool:
        """Un GS jamas puede desaparecer el tablero donde otro turno captura."""
        return self.rol in ("FAL", "ADMIN")

    def puede_administrar_a(self, otro: "Usuario") -> bool:
        """Solo se administra hacia abajo en la jerarquia."""
        if self.es_admin:
            return True
        return self.nivel > otro.nivel

    def puede_ver(self, t) -> bool:
        """
        El alcance se lee de forma amplia a propósito.

        Un GL puede tener varios grupos y un gerente varios centros de costos,
        pero en la práctica los capturan como les resulta natural: unos ponen el
        número de grupo, otros el centro de costos, otros la unidad. En vez de
        obligar a un formato, se acepta cualquiera de los tres.
        """
        if self.rol == "ADMIN":
            return True
        if self.rol == "GS":
            return t.tablero_id in self.alcance
        if self.rol == "GL":
            return (t.grupo in self.alcance or t.cc in self.alcance
                    or t.tablero_id in self.alcance or t.gl == self.nombre)
        if self.rol == "FAL":
            return (t.cc in self.alcance or t.uo in self.alcance
                    or t.grupo in self.alcance)
        return False

    def puede_editar(self, anio: int, mes: int) -> tuple[bool, str]:
        """
        (permitido, explicacion)

        Consultar el historial esta siempre permitido, para cualquier rol.
        Modificar solo mientras el mes siga abierto: pasados DIAS_CIERRE dias
        del cierre queda congelado para todos, GS, GL y gerente por igual.
        """
        if not mes_cerrado(anio, mes):
            return True, ""
        return False, (
            f"El mes cerró hace más de {DIAS_CIERRE} días. "
            f"Puedes consultarlo, pero ya no se puede modificar."
        )


def mes_cerrado(anio: int, mes: int, hoy: dt.date | None = None) -> bool:
    hoy = hoy or dt.date.today()
    ultimo = dt.date(anio + (mes == 12), (mes % 12) + 1, 1) - dt.timedelta(days=1)
    return hoy > ultimo + dt.timedelta(days=DIAS_CIERRE)


def _ultimo_pin() -> dict[str, dict]:
    """
    El último cambio de PIN de cada número de control, con quién lo hizo.

    La semilla es de solo lectura; cada cambio se anexa al registro de pines y
    aquí se fusionan: gana el más reciente.
    """
    from . import almacen
    return {e["nc"]: e for e in almacen.leer_registro("pines")
            if e.get("nc") and e.get("pin_hash")}


def _pin_overrides() -> dict[str, str]:
    """Solo los hashes vigentes, para autenticar."""
    return {nc: e["pin_hash"] for nc, e in _ultimo_pin().items()}


def pin_es_provisional(nc: str, ficha: dict) -> bool:
    """
    Si esta cuenta tiene que cambiar el PIN antes de poder capturar.

    Dos casos, y el segundo faltaba: el PIN inicial de la semilla, y el que
    **otra persona** acaba de reiniciar. Un PIN que eligió tu líder es un PIN
    que tu líder conoce; mientras no se cambie, lo que firmas con él lo podrían
    haber tecleado dos personas, y eso es justo lo que la bitácora promete que
    no pasa.
    """
    ultimo = _ultimo_pin().get(str(nc))
    if ultimo is not None:
        reiniciado_por = str(ultimo.get("reiniciado_por", "")).strip()
        return bool(reiniciado_por) and reiniciado_por != str(nc)
    return ficha.get("pin_temporal") == "1"


def cambiar_pin(nc: str, pin_actual: str, pin_nuevo: str) -> tuple[bool, str]:
    """
    Cambia el PIN del propio usuario.

    Exige el PIN vigente (sea el de la semilla o uno ya cambiado antes).
    Devuelve (aceptado, mensaje) para mostrarlo tal cual.
    """
    from . import almacen

    nc = str(nc).strip()
    if autenticar(nc, pin_actual) is None:
        return False, "El PIN actual no es correcto."
    if len(pin_nuevo) < 4 or not pin_nuevo.isdigit():
        return False, "El PIN nuevo debe tener al menos 4 dígitos."
    almacen.anexar_registro("pines", nc, {
        "ts": almacen.ahora_iso(), "nc": nc,
        "pin_hash": hash_pin(pin_nuevo, nc), "pc": rutas.nombre_pc(),
    })
    return True, "PIN actualizado."


COLUMNAS_USUARIO = ["nc", "nombre", "rol", "alcance", "uo", "pin_hash",
                    "pin_temporal", "activo"]


def _usuarios_semilla() -> list[dict]:
    """
    Los usuarios de la semilla de RH, como texto. Sin semilla, lista vacía.

    Una instalación nueva no tiene semilla y aun así tiene que poder crear su
    primera cuenta.
    """
    from . import catalogo
    return [{c: str(fila.get(c, "") or "") for c in COLUMNAS_USUARIO}
            for fila in catalogo.filas_semilla("Usuarios")]


def fichas_activas() -> dict[str, dict]:
    """
    Las cuentas activas por número de control, con su alcance.

    Junta las dos procedencias que tienen alcance —la semilla de RH y lo
    creado desde la aplicación— con la misma prioridad que `_ficha`: la app
    manda sobre la semilla, y una baja deja fuera aunque el renglón siguiera
    en la semilla.

    Existe porque preguntar «¿quién cubre este tablero?» mirando solo la tabla
    `usuarios` es mirar la mitad: en una planta recién importada TODAS las
    cuentas vienen de la semilla, y con esa mitad los 154 tableros salían
    huérfanos el primer día.

    Las cuentas de administración no entran: vienen del entorno del servidor,
    no tienen alcance y lo ven todo.
    """
    from .registro import usuarios_registrados

    por_nc: dict[str, dict] = {}
    for r in _usuarios_semilla():
        if r["activo"] == "1" and r["nc"]:
            por_nc[r["nc"]] = {"nc": r["nc"], "nombre": r["nombre"],
                               "rol": r["rol"], "alcance": r["alcance"],
                               "uo": r["uo"]}

    for nc, d in usuarios_registrados(incluir_bajas=True).items():
        if str(d.get("activo", "1")) != "1":
            # Dada de baja: sale de la lista aunque siguiera en la semilla.
            por_nc.pop(nc, None)
            continue
        por_nc[nc] = {"nc": nc, "nombre": d.get("nombre", ""),
                      "rol": d.get("rol", "GS"),
                      "alcance": str(d.get("alcance", "")),
                      "uo": d.get("uo", "")}
    return por_nc


def listar_usuarios() -> list[dict]:
    """
    Solo activos, ordenados por nombre. Junta la semilla y las cuentas
    creadas desde la propia aplicación.
    """
    por_nc = {nc: {"nc": nc, "nombre": d["nombre"], "rol": d["rol"],
                   "uo": d["uo"]}
              for nc, d in fichas_activas().items()}

    # Las cuentas de administracion existen en cualquier instalacion.
    for a in admins():
        por_nc[a["nc"]] = {"nc": a["nc"], "nombre": a["nombre"],
                           "rol": "ADMIN", "uo": ""}

    filas = [f for f in por_nc.values() if f["nombre"]]
    return sorted(filas, key=lambda d: (d["rol"] != "GS", d["nombre"]))


def _ficha(nc: str) -> dict | None:
    """
    Datos de la cuenta, priorizando lo creado desde la app.

    Una baja registrada en la app manda sobre la semilla: si no, dar de baja a
    alguien que venia de la semilla no lo dejaria fuera.
    """
    from .registro import usuarios_registrados

    incrustado = admin_incrustado(nc)
    if incrustado is not None:
        return {"nombre": incrustado["nombre"], "rol": "ADMIN", "alcance": "",
                "uo": "", "pin_hash": incrustado["pin_hash"],
                "pin_temporal": "0"}

    d = usuarios_registrados(incluir_bajas=True).get(nc)
    if d is not None:
        if str(d.get("activo", "1")) != "1":
            return None
        return {"nombre": d.get("nombre", ""), "rol": d.get("rol", "GS"),
                "alcance": d.get("alcance", ""), "uo": d.get("uo", ""),
                "pin_hash": d.get("pin_hash", ""), "pin_temporal": "0"}

    for r in _usuarios_semilla():
        if r["nc"] == nc and r["activo"] == "1":
            return {"nombre": r["nombre"], "rol": r["rol"],
                    "alcance": r["alcance"], "uo": r["uo"],
                    "pin_hash": r["pin_hash"],
                    "pin_temporal": r["pin_temporal"]}
    return None


def autenticar(nc: str, pin: str) -> Usuario | None:
    nc = str(nc)
    f = _ficha(nc)
    if f is None:
        return None
    overrides = _pin_overrides()
    # Un PIN cambiado desde el login gana sobre el registrado.
    hash_vigente = overrides.get(nc) or f["pin_hash"]
    if not verificar_pin(pin, nc, hash_vigente):
        return None
    return Usuario(
        nc=nc, nombre=f["nombre"], rol=f["rol"],
        alcance=[a for a in f["alcance"].split(";") if a],
        uo=f["uo"],
        pin_temporal=pin_es_provisional(nc, f),
    )


def usuario_por_nc(nc: str) -> Usuario | None:
    """
    La cuenta vigente de un número de control, sin pedir PIN.

    Lo usa la sesión web en cada petición: si la cuenta se dio de baja o le
    cambiaron el alcance, la sesión lo refleja al instante.
    """
    f = _ficha(str(nc))
    if f is None:
        return None
    return Usuario(
        nc=str(nc), nombre=f["nombre"], rol=f["rol"],
        alcance=[a for a in f["alcance"].split(";") if a], uo=f["uo"],
        pin_temporal=pin_es_provisional(str(nc), f),
    )


def gerente_de(tablero) -> str:
    """
    Nombre del gerente (FAL) cuyo alcance cubre el tablero, o cadena vacia.

    No hay una columna "gerente" en el tablero: la relacion sale del alcance
    de la cuenta, que es lo que se mantiene solo.
    """
    from .registro import usuarios_registrados

    registrados = usuarios_registrados()
    candidatos: list[tuple[str, str, str]] = [
        (nc, d.get("nombre", ""), d.get("alcance", ""))
        for nc, d in registrados.items() if d.get("rol") == "FAL"
    ]
    for r in _usuarios_semilla():
        if r["rol"] == "FAL" and r["activo"] == "1" and r["nc"] not in registrados:
            candidatos.append((r["nc"], r["nombre"], r["alcance"]))

    for nc, nombre, alcance in candidatos:
        u = Usuario(nc=nc, nombre=nombre, rol="FAL",
                    alcance=[a for a in alcance.split(";") if a])
        if u.puede_ver(tablero):
            return nombre
    return ""


def tableros_visibles(usuario: Usuario, catalogo) -> list:
    return sorted(
        (t for t in catalogo.activos() if usuario.puede_ver(t)),
        key=lambda t: (t.grupo, t.regla),
    )
