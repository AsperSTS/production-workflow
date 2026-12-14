"""
Cuanto tiempo sigue abierto un dia de captura, y quien puede reabrirlo.

El mes se cierra a los 15 dias (auth.DIAS_CIERRE), pero ese plazo es para el
cierre contable, no para la captura del dia a dia. Entre medias quedaba dos
semanas largas en las que el portavoz podia reescribir cualquier cosa de
cualquier dia sin que nadie se enterara, y una asistencia que se puede
reescribir una semana despues no es evidencia de nada.

La regla, en una frase: **lo que ya se escribio se congela al dia siguiente;
lo que quedo en blanco admite captura tardia una semana.**

    Cuadrante CON informacion
        el mismo dia          el portavoz lo cambia libremente
        al dia siguiente      solo lectura. Cambiarlo exige que un GL, un
                              gerente o el administrador ponga su PIN

    Cuadrante VACIO
        hasta 7 dias despues  el portavoz lo captura sin permiso
        a partir del octavo   exige autorizacion, como el anterior

La asimetria es deliberada y sale de como se usa el tablero de verdad. Olvidar
capturar un cuadrante es un descuido corriente y taparlo tarde no borra nada.
Cambiar lo que ya estaba escrito es otra cosa: alguien decidio que lo que se
registro no era lo que paso, y esa decision necesita testigo.

El permiso no es una llave maestra que se pide una vez: se otorga para UN dia
concreto y queda escrito dentro de cada evento que cubrio (`autorizado_por`),
asi que en la auditoria se ve exactamente que se cambio y con el respaldo de
quien.
"""
from __future__ import annotations

import datetime as dt

from . import auth

# Dias que un cuadrante VACIO admite captura tardia sin permiso.
DIAS_GRACIA_VACIO = 7

# Roles que pueden autorizar una correccion fuera de plazo.
ROLES_AUTORIZAN = ("GL", "FAL", "ADMIN")


def _hoy(hoy: dt.date | None = None) -> dt.date:
    return hoy or dt.date.today()


def dias_transcurridos(fecha: dt.date, hoy: dt.date | None = None) -> int:
    """Cuantos dias han pasado. Negativo si la fecha es futura."""
    return (_hoy(hoy) - fecha).days


def evaluar(usuario, fecha: dt.date, ocupada: bool,
            hoy: dt.date | None = None) -> tuple[bool, str]:
    """
    (se puede sin pedir permiso, por que no).

    Un supervisor nunca necesita permiso: el permiso ES el suyo. El portavoz
    lo necesita segun la tabla del encabezado.

    Los dias futuros se tratan como el dia en curso. Capturar por adelantado
    es raro pero no es una correccion encubierta, y bloquearlo obligaria a
    explicar una regla mas sin evitar ningun problema real.
    """
    if usuario is not None and getattr(usuario, "rol", "") in ROLES_AUTORIZAN:
        return True, ""

    dias = dias_transcurridos(fecha, hoy)
    if dias <= 0:
        return True, ""

    if not ocupada:
        if dias <= DIAS_GRACIA_VACIO:
            return True, ""
        return False, (
            f"Este cuadrante quedó en blanco hace {dias} días. La captura "
            f"tardía se admite hasta {DIAS_GRACIA_VACIO} días después; pasado "
            f"ese plazo hace falta que lo autorice un líder de grupo, el "
            f"gerente o el administrador."
        )

    return False, (
        f"Este cuadrante ya tenía información y se capturó hace "
        f"{'un día' if dias == 1 else f'{dias} días'}.\n\n"
        f"Lo que ya se registró no se cambia solo: hace falta que lo autorice "
        f"un líder de grupo, el gerente o el administrador. Ellos también "
        f"pueden hacerlo desde su propio panel."
    )


def dia_bloqueado(usuario, fecha: dt.date, hoy: dt.date | None = None) -> bool:
    """
    Si en ese dia hay algo que el portavoz ya no puede tocar por su cuenta.

    Sirve para avisar en pantalla antes de que lo intente, no para impedirlo:
    la decision celda a celda la toma `evaluar`, que sabe si esta ocupada.
    """
    if usuario is not None and getattr(usuario, "rol", "") in ROLES_AUTORIZAN:
        return False
    return dias_transcurridos(fecha, hoy) > 0


def autorizadores(tablero) -> list[dict]:
    """
    Quien puede autorizar una correccion en ESTE tablero.

    Se enseña la lista antes de pedir el PIN por una razon practica: el
    portavoz que necesita la firma tiene que saber a quien ir a buscar. Una
    caja de contraseña sin nombres no le dice a quien llamar.

    Un GL o un gerente solo aparecen si el tablero cae dentro de su alcance:
    la firma de alguien que no responde por ese grupo no es supervision.
    """
    from .registro import listar_cuentas

    out: list[dict] = []
    for c in listar_cuentas(incluir_bajas=False):
        if c["rol"] not in ROLES_AUTORIZAN:
            continue
        u = auth.Usuario(
            nc=c["nc"], nombre=c["nombre"], rol=c["rol"],
            alcance=[a for a in str(c.get("alcance", "")).split(";") if a],
            uo=c.get("uo", ""),
        )
        if tablero is not None and not u.puede_ver(tablero):
            continue
        out.append({"nc": c["nc"], "nombre": c["nombre"], "rol": c["rol"]})

    orden = {"GL": 0, "FAL": 1, "ADMIN": 2}
    return sorted(out, key=lambda d: (orden.get(d["rol"], 9), d["nombre"]))


def verificar(nc: str, pin: str, tablero) -> tuple[object | None, str]:
    """
    Comprueba las credenciales de quien autoriza. (usuario, explicacion).

    No abre sesion ni cambia quien captura: el evento sigue firmado por el
    portavoz, que es quien de verdad esta tecleando. Lo unico que se guarda es
    que este cambio concreto llevaba respaldo, y de quien.
    """
    u = auth.autenticar(str(nc).strip(), (pin or "").strip())
    if u is None:
        return None, "El PIN no es correcto."
    if u.rol not in ROLES_AUTORIZAN:
        return None, (
            "Esa cuenta no puede autorizar correcciones. Hace falta un líder "
            "de grupo, el gerente o el administrador."
        )
    if tablero is not None and not u.puede_ver(tablero):
        return None, (
            f"{u.nombre.title()} no tiene este tablero dentro de su alcance, "
            f"así que no puede autorizar cambios aquí."
        )
    return u, ""


def firma(usuario) -> str:
    """Como queda anotado quien autorizo, en el evento y en la auditoría."""
    if usuario is None:
        return ""
    return f"{usuario.nombre.title()} ({usuario.rol})"
