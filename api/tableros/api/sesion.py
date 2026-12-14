"""Entrar, salir y cambiar el PIN."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from .. import acceso, bd
from ..ajustes import ajustes
from ..core import auth
from . import modelos
from .base import a_usuario, exigir_cabecera, origen_de, sesion_activa, token_de

router = APIRouter(prefix="/api/sesion", tags=["sesión"],
                   dependencies=[Depends(exigir_cabecera)])


def _bloqueado(minutos: int) -> HTTPException:
    return HTTPException(
        status.HTTP_429_TOO_MANY_REQUESTS,
        f"Demasiados intentos fallidos. Espera {minutos} min o pide a tu líder de "
        f"grupo que reinicie tu PIN.")


@router.post("")
def entrar(datos: modelos.Credenciales, request: Request,
           response: Response) -> modelos.Usuario:
    origen = origen_de(request)
    error: HTTPException | None = None
    usuario = None
    token = ""
    # Los intentos se registran y se confirman ANTES de responder con error:
    # si el rechazo deshiciera la transacción, el bloqueo nunca contaría.
    with bd.unidad_de_trabajo(origen=origen):
        minutos = acceso.minutos_de_bloqueo(datos.nc, origen)
        if minutos:
            error = _bloqueado(minutos)
        else:
            usuario = acceso.autenticar(datos.nc, datos.pin)
            acceso.registrar_intento(datos.nc, origen, usuario is not None)
            if usuario is None:
                error = HTTPException(status.HTTP_401_UNAUTHORIZED,
                                      "Número de control o PIN incorrectos.")
            else:
                token = acceso.iniciar_sesion(usuario, origen)
    if error is not None:
        raise error

    a = ajustes()
    response.set_cookie(acceso.COOKIE, token, max_age=a.sesion_horas * 3600,
                        httponly=True, secure=a.cookie_segura, samesite="strict", path="/")
    return a_usuario(usuario)


@router.get("")
def quien_soy(request: Request) -> modelos.Usuario:
    with sesion_activa(request, permitir_pin_temporal=True) as usuario:
        return a_usuario(usuario)


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
def salir(request: Request, response: Response) -> None:
    with bd.unidad_de_trabajo(origen=origen_de(request)):
        acceso.cerrar_sesion(token_de(request))
    response.delete_cookie(acceso.COOKIE, path="/")


@router.post("/pin")
def cambiar_pin(datos: modelos.CambioPin, request: Request) -> modelos.Usuario:
    origen = origen_de(request)
    error: HTTPException | None = None
    with sesion_activa(request, permitir_pin_temporal=True) as usuario:
        minutos = acceso.minutos_de_bloqueo(usuario.nc, origen)
        if minutos:
            error = _bloqueado(minutos)
        elif datos.pin_nuevo == usuario.nc[-len(datos.pin_nuevo):]:
            error = HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                                  "El PIN nuevo no puede ser el final de tu número de control.")
        else:
            ok, mensaje = auth.cambiar_pin(usuario.nc, datos.pin_actual, datos.pin_nuevo)
            acceso.registrar_intento(usuario.nc, origen, ok)
            if not ok:
                error = HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, mensaje)
            else:
                usuario = auth.usuario_por_nc(usuario.nc)
    if error is not None:
        raise error
    return a_usuario(usuario)
