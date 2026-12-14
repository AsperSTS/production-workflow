"""
La plantilla del grupo: quién está y quién entra.

El alta es la misma venga de donde venga —de la asistencia del día, de la
matriz o de ajustes—, porque en el MVP tener un formulario por pantalla acabó
en dos listas que decían cosas distintas de la misma gente.

La letra la decide el servidor cuando la persona viene de fuera: `OE07` y
`EXTERN03` son identificadores correlativos, no una preferencia.
"""
from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException, Request, status

from ..core import administracion, almacen, auth, catalogo, catalogos_fijos
from ..core.asistencia import Asistencia
from ..core.catalogo import DEL_GRUPO, OTRO_GRUPO, PROCEDENCIAS, Colaborador, Tablero
from . import modelos
from .base import exigir_cabecera, exigir_captura, sesion_activa, tablero_visible

router = APIRouter(prefix="/api/tableros/{tablero_id}/plantilla", tags=["plantilla"],
                   dependencies=[Depends(exigir_cabecera)])


def a_colaborador(c: Colaborador) -> modelos.Colaborador:
    return modelos.Colaborador(
        nc=c.nc, letra=c.letra, nombre=c.nombre, funcion=c.funcion,
        es_gs=c.es_gs or c.letra == administracion.LETRA_PORTAVOZ,
        es_apoyo=c.es_apoyo, origen=c.origen_texto, procedencia=c.procedencia,
        grupo_origen=c.grupo_origen, tablero_origen=c.tablero_origen,
        vigente_desde=c.vigente_desde, vigente_hasta=c.vigente_hasta)


def dar_de_alta(t: Tablero, u: auth.Usuario, datos: modelos.AltaColaborador,
                mes_matriz: tuple[int, int] | None = None) -> modelos.Colaborador:
    """
    Alta en la plantilla, con las validaciones que en el escritorio hacía el
    formulario. `mes_matriz` añade además el renglón de la matriz de ese mes.
    """
    hoy = dt.date.today()
    exigir_captura(t, hoy.year, hoy.month, u)

    cat = catalogo.cargar()
    if any(c.nc == datos.nc for c in cat.plantilla_historica(t.tablero_id)):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"El número de control {datos.nc} ya existe en la plantilla de este "
            f"tablero. Si la persona volvió, se reactiva desde Ajustes.")

    propio = datos.procedencia == DEL_GRUPO
    if datos.procedencia == OTRO_GRUPO and not datos.grupo_origen:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "Indica de qué grupo viene.")
    if propio:
        libres = administracion.letras_libres(t.tablero_id, incluir_pv=True)
        letra = datos.letra.upper() or (libres[0] if libres else "")
        if not letra:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Ya se usaron todas las letras del tablero. Da de baja a alguien "
                "que ya no esté antes de agregar a otra persona.")
        if letra not in libres:
            raise HTTPException(status.HTTP_409_CONFLICT,
                                f"La letra {letra} ya está ocupada en este tablero.")
    else:
        letra = administracion.siguiente_letra(t.tablero_id, datos.procedencia)

    if datos.hasta and datos.hasta < datos.desde:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "La vigencia termina antes de empezar.")

    administracion.alta_colaborador(
        u, t.tablero_id, datos.nc, datos.nombre, letra, datos.desde,
        motivo=datos.motivo, procedencia=datos.procedencia,
        grupo_origen=datos.grupo_origen, hasta=datos.hasta)

    if mes_matriz is not None and not propio:
        anio, mes = mes_matriz
        a = Asistencia(t.tablero_id, anio, mes, catalogo.cargar(),
                       almacen.Journal(t.tablero_id, anio, mes, u))
        a.alta_externo(datos.nc, datos.nombre, datos.grupo_origen)
        a.journal.flush()

    cat = catalogo.recargar()
    nuevo = next((c for c in cat.plantilla_historica(t.tablero_id) if c.nc == datos.nc), None)
    if nuevo is None:  # pragma: no cover - el alta acaba de escribirse
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR,
                            "El alta se guardó pero no se pudo leer de vuelta.")
    return a_colaborador(nuevo)


@router.get("")
def ver_plantilla(tablero_id: str, request: Request,
                  fecha: dt.date | None = None) -> list[modelos.Colaborador]:
    """La plantilla vigente ese día; sin fecha, la de hoy."""
    with sesion_activa(request) as u:
        t = tablero_visible(u, tablero_id)
        return [a_colaborador(c)
                for c in catalogo.cargar().plantilla(t.tablero_id, fecha or dt.date.today())]


@router.get("/opciones")
def opciones(tablero_id: str, request: Request,
             procedencia: str = DEL_GRUPO) -> modelos.OpcionesPlantilla:
    """Lo que el formulario de alta necesita saber antes de enviarse."""
    with sesion_activa(request) as u:
        t = tablero_visible(u, tablero_id)
        if procedencia not in PROCEDENCIAS:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                                "Esa procedencia no existe.")
        libres = administracion.letras_libres(t.tablero_id, incluir_pv=True)
        sugerida = (libres[0] if libres else "") if procedencia == DEL_GRUPO \
            else administracion.siguiente_letra(t.tablero_id, procedencia)
        return modelos.OpcionesPlantilla(
            letra_sugerida=sugerida, letras_libres=libres,
            grupos=[g for g in catalogos_fijos.grupos() if g != t.grupo],
            procedencias=[modelos.Procedencia(clave=k, texto=v)
                          for k, v in PROCEDENCIAS.items()])


@router.post("", status_code=status.HTTP_201_CREATED)
def alta(tablero_id: str, datos: modelos.AltaColaborador,
         request: Request) -> modelos.Colaborador:
    with sesion_activa(request) as u:
        return dar_de_alta(tablero_visible(u, tablero_id), u, datos)
