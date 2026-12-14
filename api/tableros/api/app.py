"""
La aplicación FastAPI.

    uvicorn tableros.api.app:app --reload          (desarrollo, desde api/)

En producción sirve también el frontend ya compilado (`frontend/dist`), así
que la aplicación entera es un solo proceso detrás del proxy de la planta.
"""
from __future__ import annotations

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from ..ajustes import RAIZ_WEB, ajustes, aplicar_zona_horaria
# Dos módulos se llaman «ajustes»: el de la aplicación (arriba) y el de los
# catálogos del tablero. El alias deja claro cuál es cuál en este archivo.
from .ajustes import router as router_ajustes
from ..core import configuracion
from . import (
    admin,
    asistencia,
    auditoria,
    control,
    avisos,
    cincos,
    contramedidas,
    rutina,
    inicio,
    linea,
    matriz,
    mes,
    metas,
    planta,
    plantilla,
    sesion,
    tableros,
)

_CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; font-src 'self'; connect-src 'self'; "
        "frame-ancestors 'none'; base-uri 'self'; form-action 'self'")


class CabecerasSeguras:
    """Cabeceras de seguridad en todas las respuestas; sin caché en la API."""

    def __init__(self, app: ASGIApp, documentacion: bool) -> None:
        self.app = app
        self.documentacion = documentacion

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        ruta: str = scope.get("path", "")

        async def enviar(mensaje: Message) -> None:
            if mensaje["type"] == "http.response.start":
                h = MutableHeaders(scope=mensaje)
                h.setdefault("X-Content-Type-Options", "nosniff")
                h.setdefault("Referrer-Policy", "same-origin")
                h.setdefault("X-Frame-Options", "DENY")
                h.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
                # La documentación interactiva de desarrollo carga su propio JS.
                if not (self.documentacion and ruta.startswith("/api/docs")):
                    h.setdefault("Content-Security-Policy", _CSP)
                if ruta.startswith("/api/"):
                    h["Cache-Control"] = "no-store"
                elif ruta.startswith("/assets/"):
                    # Llevan el hash del contenido en el nombre: nunca cambian.
                    h["Cache-Control"] = "public, max-age=31536000, immutable"
                else:
                    # index.html y compañía: siempre se revalidan, para que una
                    # versión nueva llegue a las computadoras de la línea sin
                    # pedirle a nadie que borre la caché.
                    h["Cache-Control"] = "no-cache"
            await send(mensaje)

        await self.app(scope, receive, enviar)


def crear_app() -> FastAPI:
    aplicar_zona_horaria()
    documentacion = not ajustes().es_produccion
    app = FastAPI(
        title="Production Workflow",
        version=configuracion.APP_VERSION,
        docs_url="/api/docs" if documentacion else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if documentacion else None,
    )
    app.add_middleware(CabecerasSeguras, documentacion=documentacion)

    @app.exception_handler(RequestValidationError)
    async def _validacion(_peticion: Request, exc: RequestValidationError) -> JSONResponse:
        """
        Un 422 dice QUÉ campo está mal, nunca lo que la persona escribió.

        FastAPI devuelve por defecto un `input` con el valor recibido. En un
        PIN mal tecleado eso es el PIN en claro dentro del cuerpo de la
        respuesta, y de ahí pasa al registro del proxy, a las herramientas del
        navegador y a cualquier recolector de errores. Se conserva `loc` —el
        nombre del campo— y se tiran `input` y `ctx`.
        """
        limpio = [{"type": e.get("type", ""), "loc": e.get("loc", []),
                   "msg": e.get("msg", "")} for e in exc.errors()]
        return JSONResponse(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                            content={"detail": limpio})

    app.include_router(sesion.router)
    app.include_router(tableros.router)
    app.include_router(inicio.router)
    app.include_router(asistencia.router)
    app.include_router(mes.router)
    app.include_router(matriz.router)
    app.include_router(metas.router)
    app.include_router(rutina.router)
    app.include_router(cincos.router)
    app.include_router(avisos.router)
    app.include_router(auditoria.router)
    app.include_router(linea.router)
    app.include_router(router_ajustes)
    app.include_router(planta.router)
    app.include_router(control.router)
    app.include_router(admin.router)
    app.include_router(contramedidas.router)
    app.include_router(plantilla.router)

    # Una ruta de la API que no existe es un 404 en JSON, también cuando la pide
    # un navegador: si no, el frontend contestaría con su index.html.
    @app.api_route("/api/{resto:path}", include_in_schema=False,
                   methods=["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
    def api_desconocida(resto: str) -> None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Esa ruta de la API no existe.")

    compilado = RAIZ_WEB / "frontend" / "dist"
    if compilado.is_dir():
        app.frontend("/", directory=compilado)
    return app


app = crear_app()
