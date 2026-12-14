"""
Administración: cuentas, tableros y quién es el portavoz de cada uno.

Es la superficie más delicada de la aplicación, así que aquí manda una regla
por encima de todo: **la autorización la decide el núcleo**. Cada operación de
`core/registro.py` comprueba la jerarquía por su cuenta —solo se administra
hacia abajo—, y este módulo no la reimplementa: la respeta, traduce el «no» a
un código HTTP y añade una puerta al principio para que un portavoz ni siquiera
llegue a rozarla.

Sobre los PIN, tres cosas que no se negocian:

  · El PIN viaja en el cuerpo y NUNCA vuelve. Ni en el alta, ni en el reinicio,
    ni en un error de validación (ver el manejador de `RequestValidationError`
    en `app.py`, que quita el `input` que FastAPI añade por defecto).
  · Nunca se guarda en claro: el núcleo lo cifra con Argon2id antes de
    anexarlo, y solo se anexa el hash.
  · El PIN que pone un administrador es provisional. Quien entra con él tiene
    que cambiarlo antes de poder capturar (`pin_temporal`).

Nada se borra: dar de baja una cuenta la deja inactiva, con su nombre
resolviéndose en todo lo que ya capturó. Un auditor tiene que poder preguntar
por alguien que ya no está.
"""
from __future__ import annotations

import datetime as dt
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Request, status
from fastapi.responses import StreamingResponse

from .. import acceso
from ..core import auth, catalogo, catalogos_fijos, registro
from . import modelos
from .base import exigir_cabecera, sesion_activa
from .hoja import csv_para_excel, respuesta_csv

router = APIRouter(prefix="/api/admin", tags=["admin"],
                   dependencies=[Depends(exigir_cabecera)])

Nc = Annotated[str, Path(pattern=r"^\d{4,6}$")]
TableroId = Annotated[str, Path(min_length=3, max_length=40)]

ROL_TEXTO = {**registro.ROLES, "ADMIN": "Administración de la aplicación"}


def _exigir_supervisor(u: auth.Usuario) -> auth.Usuario:
    """
    La puerta de entrada al panel.

    El núcleo vuelve a comprobar cada operación —esto no lo sustituye—, pero un
    portavoz no tiene nada que hacer aquí y merece un «no» claro en vez de un
    formulario que va a fallar al enviarlo.
    """
    if not u.es_supervisor:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Administrar cuentas y tableros es cosa del líder de grupo, el "
            "gerente o administración.")
    return u


def _a_cuenta(d: dict, quien: auth.Usuario,
              accesos: dict[str, dt.datetime],
              activos: list) -> modelos.CuentaAdministrada:
    objetivo = auth.Usuario(nc=d["nc"], nombre=d["nombre"], rol=d["rol"])
    vigente = auth.usuario_por_nc(d["nc"]) if d["activo"] else None
    return modelos.CuentaAdministrada(
        nc=d["nc"], nombre=d["nombre"].title(), rol=d["rol"],
        rol_texto=ROL_TEXTO.get(d["rol"], d["rol"]),
        alcance=[x for x in (d.get("alcance") or "").split(";") if x],
        uo=d.get("uo", ""), origen=d.get("origen", ""), activo=d["activo"],
        motivo_baja=d.get("motivo_baja", ""), fecha_baja=d.get("fecha_baja", ""),
        # Una cuenta del servidor no se administra desde aquí, y nadie se
        # administra a sí mismo.
        administrable=(d.get("origen") != "incrustada" and d["nc"] != quien.nc
                       and quien.puede_administrar_a(objetivo)),
        ultimo_acceso=accesos.get(d["nc"]),
        dias_sin_entrar=((dt.date.today() - accesos[d["nc"]].astimezone().date()).days
                         if d["nc"] in accesos else None),
        pin_provisional=bool(vigente and vigente.pin_temporal),
        tableros_visibles=(sum(1 for t in activos if vigente.puede_ver(t))
                           if vigente else 0))


def _cuentas(quien: auth.Usuario) -> modelos.Cuentas:
    filas = registro.listar_cuentas(incluir_bajas=True)
    accesos = acceso.ultimos_accesos()
    activos = catalogo.cargar().activos()
    return modelos.Cuentas(
        cuentas=[_a_cuenta(d, quien, accesos, activos) for d in filas],
        activas=sum(1 for d in filas if d["activo"]),
        roles=[modelos.Procedencia(clave=k, texto=v)
               for k, v in registro.ROLES.items()],
        puedo_crear=quien.es_supervisor)


def _tableros() -> modelos.TablerosAdministrados:
    cat = catalogo.cargar()
    activos = {t.tablero_id for t in cat.activos()}
    filas = []
    for t in sorted(cat.tableros.values(), key=lambda x: x.tablero_id):
        comodin = registro.comodin_actual(t.tablero_id)
        filas.append(modelos.TableroAdministrado(
            tablero_id=t.tablero_id, grupo=t.grupo, regla=t.regla, cc=t.cc,
            uo=t.uo, banda=t.banda, gl=t.gl.title() if t.gl else "",
            gs=t.gs.title() if t.gs else "", gs_nc=t.gs_nc or "",
            comodin=(comodin.get("nombre") or "").title(),
            comodin_nc=comodin.get("nc", ""),
            activo=t.tablero_id in activos))
    return modelos.TablerosAdministrados(
        tableros=filas, activos=len(activos), reglas=list(registro.REGLAS),
        centros_de_costo=registro.centros_de_costo(),
        huerfanos=registro.tableros_huerfanos())


def _resultado(ok: bool, mensaje: str) -> None:
    """El «no» del núcleo se traduce tal cual: ya viene escrito para leerse."""
    if not ok:
        raise HTTPException(status.HTTP_409_CONFLICT, mensaje)


# ------------------------------------------------------------------- cuentas

@router.get("/cuentas")
def ver_cuentas(request: Request) -> modelos.Cuentas:
    with sesion_activa(request) as u:
        return _cuentas(_exigir_supervisor(u))


@router.post("/cuentas", status_code=status.HTTP_201_CREATED)
def alta_cuenta(datos: modelos.AltaCuenta, request: Request) -> modelos.Cuentas:
    """
    Alta de cuenta con un PIN provisional. El PIN no vuelve en la respuesta.

    No se valida el número contra el maestro de RH a propósito: exigirlo
    dejaría a un grupo nuevo sin poder arrancar hasta la siguiente carga, que
    es justo la dependencia que esta migración quita.
    """
    with sesion_activa(request) as u:
        _exigir_supervisor(u)
        if datos.rol != "GS" and not u.es_admin and u.rol != "FAL":
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                "Un líder de grupo da de alta portavoces. Para crear otro "
                "líder o un gerente hace falta el gerente o administración.")
        ok, mensaje = registro.crear_cuenta(
            registro.SolicitudCuenta(nc=datos.nc, nombre=datos.nombre,
                                     rol=datos.rol, alcance=datos.alcance,
                                     uo=datos.uo, cc=datos.cc),
            datos.pin, creada_por=u.nc)
        _resultado(ok, mensaje)
        return _cuentas(u)


@router.put("/cuentas/{nc}/baja")
def baja_cuenta(nc: Nc, datos: modelos.BajaCuenta,
                request: Request) -> modelos.Cuentas:
    """Deja de poder entrar. Su nombre sigue resolviéndose en lo que capturó."""
    with sesion_activa(request) as u:
        _exigir_supervisor(u)
        ok, mensaje = registro.baja_cuenta(nc, datos.motivo, u)
        _resultado(ok, mensaje)
        return _cuentas(u)


@router.put("/cuentas/{nc}/alta")
def reactivar_cuenta(nc: Nc, datos: modelos.BajaCuenta,
                     request: Request) -> modelos.Cuentas:
    with sesion_activa(request) as u:
        _exigir_supervisor(u)
        ok, mensaje = registro.reactivar_cuenta(nc, datos.motivo, u)
        _resultado(ok, mensaje)
        return _cuentas(u)


@router.put("/cuentas/{nc}/alcance")
def cambiar_alcance(nc: Nc, datos: modelos.CambioAlcance,
                    request: Request) -> modelos.Cuentas:
    """
    Mueve a alguien de tablero o le cambia los grupos a su cargo.

    Es un cambio de relación, no de historial: lo capturado en el tablero
    anterior se queda ahí tal cual.
    """
    with sesion_activa(request) as u:
        _exigir_supervisor(u)
        ok, mensaje = registro.cambiar_alcance(nc, datos.alcance, u, datos.motivo)
        _resultado(ok, mensaje)
        return _cuentas(u)


@router.put("/cuentas/{nc}/pin", status_code=status.HTTP_204_NO_CONTENT)
def reiniciar_pin(nc: Nc, datos: modelos.ReinicioPin, request: Request) -> None:
    """
    Reinicia el PIN de quien lo olvidó. Queda firmado con quién lo hizo.

    Contesta 204 sin cuerpo a propósito: no hay nada que devolver, y una
    respuesta vacía no puede llevarse por delante el PIN que se acaba de fijar.
    """
    with sesion_activa(request) as u:
        _exigir_supervisor(u)
        ok, mensaje = registro.reiniciar_pin(nc, datos.pin, u)
        _resultado(ok, mensaje)


COLUMNAS_INVENTARIO = [
    "Número de control", "Nombre", "Rol", "Alcance", "Tableros que ve",
    "Estado", "Motivo de baja", "Fecha de baja", "Origen", "Último acceso",
    "PIN provisional",
]
ORIGEN_TEXTO = {"semilla": "Maestro de RH", "app": "Creada en la aplicación",
                "incrustada": "Configuración del servidor"}


@router.get("/inventario.csv", response_class=StreamingResponse,
            responses={200: {"content": {"text/csv": {"schema": {"type": "string"}}}}})
def inventario_de_accesos(request: Request) -> StreamingResponse:
    """
    Quién tiene acceso a qué, en una hoja: la revisión periódica de accesos.

    Es el `inventario_accesos.py` del escritorio, que sacaba un .txt. Aquí sale
    como CSV (BOM y punto y coma, igual que la auditoría) para poder filtrarlo
    en Excel: las cuentas activas que llevan meses sin entrar y las que siguen
    con un PIN puesto por otra persona son lo primero que pregunta un auditor.

    Nunca lleva PIN ni hash. Es una foto para revisar, no un respaldo de
    credenciales.
    """
    with sesion_activa(request) as u:
        _exigir_supervisor(u)
        cuentas = _cuentas(u).cuentas

    def fila(c: modelos.CuentaAdministrada) -> list[object]:
        ultimo = (c.ultimo_acceso.astimezone().strftime("%Y-%m-%d %H:%M")
                  if c.ultimo_acceso else "Nunca")
        alcance = "Toda la planta" if c.rol == "ADMIN" else " ".join(c.alcance)
        return [c.nc, c.nombre, c.rol_texto, alcance, c.tableros_visibles,
                "Activa" if c.activo else "Baja", c.motivo_baja, c.fecha_baja,
                ORIGEN_TEXTO.get(c.origen, c.origen), ultimo,
                "Sí" if c.pin_provisional else "No"]

    contenido = csv_para_excel(COLUMNAS_INVENTARIO, (fila(c) for c in cuentas))
    return respuesta_csv(contenido, f"inventario-de-accesos-{dt.date.today():%Y-%m-%d}.csv")


# ------------------------------------------------------------------ tableros

@router.get("/tableros")
def ver_tableros(request: Request) -> modelos.TablerosAdministrados:
    with sesion_activa(request) as u:
        _exigir_supervisor(u)
        return _tableros()


@router.post("/tableros", status_code=status.HTTP_201_CREATED)
def alta_tablero(datos: modelos.AltaTablero,
                 request: Request) -> modelos.TablerosAdministrados:
    with sesion_activa(request) as u:
        _exigir_supervisor(u)
        ok, mensaje = registro.crear_tablero(
            registro.SolicitudTablero(grupo=datos.grupo, regla=datos.regla,
                                      cc=datos.cc, uo=datos.uo,
                                      banda=datos.banda, gl=datos.gl),
            creado_por=u.nc)
        _resultado(ok, mensaje)
        catalogo.recargar()
        return _tableros()


@router.put("/tableros/{tablero_id}/baja")
def baja_tablero(tablero_id: TableroId, datos: modelos.BajaCuenta,
                 request: Request) -> modelos.TablerosAdministrados:
    """Un portavoz no puede: desaparecería el tablero donde otro turno captura."""
    with sesion_activa(request) as u:
        _exigir_supervisor(u)
        ok, mensaje = registro.dar_de_baja_tablero(tablero_id, datos.motivo, u)
        _resultado(ok, mensaje)
        catalogo.recargar()
        return _tableros()


@router.put("/tableros/{tablero_id}/alta")
def reactivar_tablero(tablero_id: TableroId, datos: modelos.BajaCuenta,
                      request: Request) -> modelos.TablerosAdministrados:
    with sesion_activa(request) as u:
        _exigir_supervisor(u)
        ok, mensaje = registro.reactivar_tablero(tablero_id, datos.motivo, u)
        _resultado(ok, mensaje)
        catalogo.recargar()
        return _tableros()


@router.put("/tableros/{tablero_id}/portavoz")
def asignar_portavoz(tablero_id: TableroId, datos: modelos.AsignarPortavoz,
                     request: Request) -> modelos.TablerosAdministrados:
    """
    Pone a alguien como portavoz: el tablero lo registra, entra en su alcance
    y entra en la plantilla con la letra PV.

    Las tres cosas pasan juntas o no pasan. La tercera se olvidaba en el
    escritorio y era la causa de «me di de alta y no aparezco en mi propio
    tablero»: el portavoz es parte del grupo, no un administrador externo.

    Si el tablero YA tiene portavoz esto es un relevo, y el relevo tiene una
    segunda pregunta: qué letra se lleva el que estaba. `anterior_a_comodin`
    lo pone en la A —el que cubre al portavoz cuando falta—; sin ella se queda
    con la primera letra libre. Ninguna de las dos lo da de baja: cambia el
    papel, no la persona, y lo que capturó sigue firmado con su nombre.

    El escritorio preguntaba además si el nuevo sustituye (`sustituir` en el
    núcleo). Aquí no hace falta: elegir a alguien en este diálogo ya es esa
    respuesta, y decir que no era lo mismo que cancelar.
    """
    with sesion_activa(request) as u:
        _exigir_supervisor(u)
        ok, mensaje = registro.asignar_gs(
            tablero_id, datos.nc, u, datos.motivo,
            anterior_a_comodin=datos.anterior_a_comodin)
        _resultado(ok, mensaje)
        catalogo.recargar()
        return _tableros()


@router.get("/grupos")
def grupos(request: Request) -> list[str]:
    """Los grupos conocidos, para el alta de cuentas de líder."""
    with sesion_activa(request) as u:
        _exigir_supervisor(u)
        return catalogos_fijos.grupos()
