"""
Matriz de habilidades (flexmatrix), la hoja que sostiene a la asistencia.

Sin ella no se puede afirmar que alguien esté calificado para el puesto en el
que se le asignó, que es el hallazgo de auditoría más común. Tiene las tres
secciones del formato impreso: el equipo, los colaboradores de otros equipos
que pueden cubrir aquí, y hacia dónde puede cubrir este equipo.

La matriz es de un mes, como el resto de la bitácora, y casi nunca cambia de un
mes al siguiente: por eso se puede traer la del mes anterior, que se copia como
capturas nuevas firmadas por quien las trae.
"""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Request, status

from ..core import almacen, auth, catalogo, dominio
from ..core.asistencia import Asistencia
from ..core.catalogo import DEL_GRUPO, Tablero
from ..core.dominio import NIVEL_MINIMO_TITULAR, NIVEL_TUTOR
from . import modelos
from .base import (
    a_mes,
    a_tablero,
    exigir_cabecera,
    exigir_captura,
    por_que_no_se_edita,
    sesion_activa,
    tablero_visible,
)
from .plantilla import dar_de_alta

router = APIRouter(prefix="/api/tableros/{tablero_id}/matriz", tags=["matriz"],
                   dependencies=[Depends(exigir_cabecera)])

Puesto = Annotated[int, Path(ge=1, le=99)]


def _matriz_de(t: Tablero, anio: int, mes: int, u: auth.Usuario) -> Asistencia:
    return Asistencia(t.tablero_id, anio, mes, catalogo.cargar(),
                      almacen.Journal(t.tablero_id, anio, mes, u))


def _niveles(a: Asistencia, nc: str) -> list[modelos.NivelPuesto]:
    return [modelos.NivelPuesto(puesto=p, nivel=n)
            for p, n in sorted(a.niveles_de(nc).items())]


def _cobertura(a: Asistencia) -> modelos.CoberturaLinea:
    """
    Dónde está floja la línea: sin nadie calificado, con una sola persona
    (si falta, la línea se detiene) y sin nadie que pueda capacitar.
    """
    plantilla = a.plantilla()
    sin_titular, un_solo, sin_tutor = [], [], []
    for p in a.puestos():
        titulares = [c for c in plantilla
                     if (a.nivel_flex(c.nc, p.num) or 0) >= NIVEL_MINIMO_TITULAR]
        tutores = [c for c in plantilla
                   if (a.nivel_flex(c.nc, p.num) or 0) >= NIVEL_TUTOR]
        if not titulares:
            sin_titular.append(p.num)
        elif len(titulares) == 1:
            un_solo.append(p.num)
        if not tutores:
            sin_tutor.append(p.num)
    return modelos.CoberturaLinea(sin_titular=sin_titular, un_solo=un_solo,
                                  sin_tutor=sin_tutor)


def _anterior(a: Asistencia) -> modelos.MesConMatriz | None:
    previo = a.mes_con_flex_anterior()
    if previo is None:
        return None
    anio, mes = previo
    r = a.resumen_flex_de(anio, mes)
    return modelos.MesConMatriz(anio=anio, mes=mes, nombre=dominio.nombre_mes(mes), **r)


def _respuesta(t: Tablero, a: Asistencia, u: auth.Usuario) -> modelos.Matriz:
    motivo, solo_lectura = por_que_no_se_edita(t, a.anio, a.mes, u)
    grupos = a.grupos_cobertura()
    return modelos.Matriz(
        tablero=a_tablero(t),
        mes=modelos.Mes(anio=a.anio, mes=a.mes, nombre=dominio.nombre_mes(a.mes)),
        editable=not motivo, motivo_no_editable=motivo, solo_lectura=solo_lectura,
        puestos=[modelos.Puesto(num=p.num, descripcion=p.descripcion) for p in a.puestos()],
        equipo=[modelos.FilaMatriz(
            nc=c.nc, letra=c.letra, nombre=c.nombre,
            es_gs=c.es_gs or c.letra == "PV", es_apoyo=c.es_apoyo,
            origen=c.origen_texto, niveles=_niveles(a, c.nc),
            cubre=[g for g in grupos if a.cubre_en(c.nc, g)])
            for c in a.plantilla()],
        externos=[modelos.Externo(nc=e["nc"], nombre=e.get("nombre", ""),
                                  grupo=e.get("grupo", ""), niveles=_niveles(a, e["nc"]))
                  for e in a.externos()],
        grupos_cobertura=grupos,
        cobertura=_cobertura(a),
        anterior=_anterior(a),
    )


@contextmanager
def _abrir(request: Request, tablero_id: str, mes: str,
           escribir: bool) -> Iterator[tuple[Tablero, Asistencia, auth.Usuario]]:
    """La matriz de ese mes dentro de la transacción. Si `escribir`, exige poder capturar."""
    with sesion_activa(request) as u:
        t = tablero_visible(u, tablero_id)
        anio, numero = a_mes(mes)
        if escribir:
            exigir_captura(t, anio, numero, u)
        yield t, _matriz_de(t, anio, numero, u), u


@router.get("/{mes}")
def ver_matriz(tablero_id: str, mes: str, request: Request) -> modelos.Matriz:
    with _abrir(request, tablero_id, mes, escribir=False) as (t, a, u):
        return _respuesta(t, a, u)


@router.put("/{mes}/{nc}/{puesto}")
def calificar(tablero_id: str, mes: str, nc: str, puesto: Puesto,
              datos: modelos.CapturaNivel, request: Request) -> modelos.Matriz:
    """Fija el nivel 0-4 de una persona en un puesto, o lo deja sin registrar."""
    with _abrir(request, tablero_id, mes, escribir=True) as (t, a, u):
        conocidos = {c.nc for c in a.plantilla()} | {e["nc"] for e in a.externos()}
        if nc not in conocidos:
            raise HTTPException(status.HTTP_404_NOT_FOUND,
                                "Esa persona no está en la plantilla ni en los apoyos.")
        if puesto not in {p.num for p in a.puestos()}:
            raise HTTPException(status.HTTP_404_NOT_FOUND,
                                f"El puesto {puesto} no existe en este tablero.")
        if datos.nivel is None:
            a.quitar_flex(nc, puesto, datos.motivo)
        else:
            a.fijar_flex(nc, puesto, datos.nivel, datos.motivo)
        a.journal.flush()
        return _respuesta(t, a, u)


@router.post("/{mes}/traer")
def traer(tablero_id: str, mes: str, datos: modelos.TraerMatriz,
          request: Request) -> modelos.MatrizTraida:
    """
    Copia la matriz de otro mes a este. No es una migración silenciosa: se
    copia como capturas nuevas de este mes, firmadas por quien las trae, y lo
    ya capturado aquí manda.
    """
    with _abrir(request, tablero_id, mes, escribir=True) as (t, a, u):
        if (datos.anio, datos.mes) == (a.anio, a.mes):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                                "Ese es el mes que ya estás capturando.")
        copiadas = a.copiar_flex_desde(datos.anio, datos.mes)
        a.journal.flush()
        return modelos.MatrizTraida(copiadas=copiadas, matriz=_respuesta(t, a, u))


@router.post("/{mes}/colaboradores", status_code=status.HTTP_201_CREATED)
def alta_en_la_matriz(tablero_id: str, mes: str, datos: modelos.AltaColaborador,
                      request: Request) -> modelos.Colaborador:
    """
    Alta desde la matriz: entra a la plantilla Y a los renglones de la matriz.

    Quien se agregaba solo aquí podía calificarse para un puesto pero no
    aparecía en la captura del día; la matriz y la plantilla tienen que hablar
    de las mismas personas.
    """
    with sesion_activa(request) as u:
        t = tablero_visible(u, tablero_id)
        anio, numero = a_mes(mes)
        if datos.procedencia == DEL_GRUPO:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "Esta lista es de colaboradores de otros equipos. A la gente del "
                "grupo se le da de alta en la plantilla.")
        return dar_de_alta(t, u, datos, mes_matriz=(anio, numero))


@router.delete("/{mes}/externos/{nc}")
def quitar_externo(tablero_id: str, mes: str, nc: str, request: Request) -> modelos.Matriz:
    """Lo saca de la lista de apoyos externos; sus niveles siguen en la bitácora."""
    with _abrir(request, tablero_id, mes, escribir=True) as (t, a, u):
        a.quitar_externo(nc)
        a.journal.flush()
        return _respuesta(t, a, u)


@router.put("/{mes}/cobertura")
def fijar_grupos(tablero_id: str, mes: str, datos: modelos.GruposCobertura,
                 request: Request) -> modelos.Matriz:
    """Los grupos y actividades hacia los que este equipo puede cubrir."""
    with _abrir(request, tablero_id, mes, escribir=True) as (t, a, u):
        limpios = [g.strip()[:40] for g in datos.grupos if g.strip()]
        a.fijar_grupos_cobertura(limpios)
        a.journal.flush()
        return _respuesta(t, a, u)


@router.put("/{mes}/cobertura/{nc}/{grupo}")
def fijar_cobertura(tablero_id: str, mes: str, nc: str, grupo: str,
                    datos: modelos.Cobertura, request: Request) -> modelos.Matriz:
    with _abrir(request, tablero_id, mes, escribir=True) as (t, a, u):
        if grupo not in a.grupos_cobertura():
            raise HTTPException(status.HTTP_404_NOT_FOUND,
                                "Ese grupo no está en la lista de cobertura.")
        if nc not in {c.nc for c in a.plantilla()}:
            raise HTTPException(status.HTTP_404_NOT_FOUND,
                                "Esa persona no está en la plantilla.")
        a.fijar_cobertura(nc, grupo, datos.puede)
        a.journal.flush()
        return _respuesta(t, a, u)
