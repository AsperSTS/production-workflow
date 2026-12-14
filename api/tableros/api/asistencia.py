"""
Asistencia del día: la pantalla de captura.

La captura se sigue haciendo con el núcleo del MVP (`Asistencia.fijar`) y las
validaciones son las mismas (`validar_dia`). Lo que se añade aquí son las
reglas que en el escritorio vivían en la pantalla y que en la web tienen que
vivir en el servidor, porque cualquiera puede llamar a la API sin pasar por la
interfaz:

  · la paleta no dejaba marcar Titular sin nivel 2 en la matriz, ni dos del
    mismo origen en el mismo puesto y cuadrante;
  · un préstamo tiene que decir a qué grupo;
  · el candado del día pide autorización para corregir lo ya escrito;
  · con el portavoz dentro, GL y gerente solo consultan.
"""
from __future__ import annotations

import datetime as dt
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Request, status

from .. import acceso
from ..core import almacen, auth, candado, catalogo, configuracion, dominio
from ..core.asistencia import Asistencia, Nivel
from ..core.catalogo import Tablero
from ..core.dominio import CUADRANTES, NIVEL_MINIMO_TITULAR, Tipo, parse_marca
from . import modelos
from .base import (
    a_tablero,
    exigir_cabecera,
    exigir_captura,
    origen_de,
    por_que_no_se_edita,
    sesion_activa,
    tablero_visible,
    token_de,
)
from .tableros import a_turno

router = APIRouter(prefix="/api/tableros/{tablero_id}/asistencia", tags=["asistencia"],
                   dependencies=[Depends(exigir_cabecera)])

Cuadrante = Annotated[int, Path(ge=1, le=4)]

_NIVEL = {Nivel.BLOQUEO: "BLOQUEO", Nivel.ALERTA: "ALERTA", Nivel.INFO: "INFO"}


def _asistencia(t: Tablero, fecha: dt.date, u: auth.Usuario) -> Asistencia:
    return Asistencia(t.tablero_id, fecha.year, fecha.month, catalogo.cargar(),
                      almacen.Journal(t.tablero_id, fecha.year, fecha.month, u))


def _dia(t: Tablero, fecha: dt.date, u: auth.Usuario, token: str | None) -> modelos.DiaAsistencia:
    a = _asistencia(t, fecha, u)
    motivo, solo_lectura = por_que_no_se_edita(t, fecha.year, fecha.month, u)
    permiso = acceso.permiso_vigente(token, t.tablero_id, fecha)
    plantilla = a.plantilla(fecha)

    colaboradores = []
    capturados = 0
    for c in plantilla:
        marcas = []
        for q in CUADRANTES:
            m = a.marca(fecha, c.nc, q)
            capturados += not m.vacia
            libre, _ = candado.evaluar(u, fecha, ocupada=not m.vacia)
            autor = a.autor(fecha, c.nc, q) if not m.vacia else None
            marcas.append(modelos.Marca(
                cuadrante=q, codigo=str(m), tipo=m.tipo.value, descripcion=m.descripcion,
                requiere_autorizacion=not libre and not permiso,
                capturado_por=autor.usuario_nombre.title() if autor else "",
                capturado_en=autor.ts if autor else "",
                autorizado_por=autor.autorizado_por if autor else ""))
        colaboradores.append(modelos.ColaboradorDia(
            nc=c.nc, nombre=c.nombre, letra=c.letra, es_gs=c.es_gs or c.letra == "PV",
            es_apoyo=c.es_apoyo, origen=c.origen_texto, marcas=marcas,
            niveles=[modelos.NivelPuesto(puesto=p, nivel=n)
                     for p, n in sorted(a.niveles_de(c.nc).items())]))

    return modelos.DiaAsistencia(
        tablero=a_tablero(t), fecha=fecha, hoy=dt.date.today(), semana=dominio.kw(fecha),
        turno=a_turno(configuracion.turno_de(a.turno_de(fecha))),
        editable=not motivo, motivo_no_editable=motivo, solo_lectura=solo_lectura,
        candado=modelos.Candado(bloqueado=candado.dia_bloqueado(u, fecha),
                                dias=candado.dias_transcurridos(fecha),
                                dias_gracia=candado.DIAS_GRACIA_VACIO),
        permiso=permiso, hay_matriz=a.hay_flex,
        puestos=[modelos.Puesto(num=p.num, descripcion=p.descripcion)
                 for p in a.puestos(fecha)],
        colaboradores=colaboradores,
        alertas=[modelos.Alerta(nivel=_NIVEL[x.nivel], titulo=x.titulo, detalle=x.detalle,
                                accion=x.accion, nc=x.nc, cuadrante=x.cuadrante,
                                puesto=x.puesto)
                 for x in a.validar_dia(fecha)],
        capturados=capturados, total=len(plantilla) * len(CUADRANTES))


def _firma_para(t: Tablero, fecha: dt.date, u: auth.Usuario, ocupada: bool,
                token: str | None) -> str:
    """La firma de autorización si hace falta; 403 si hace falta y no la hay."""
    libre, explicacion = candado.evaluar(u, fecha, ocupada)
    if libre:
        return ""
    firma = acceso.permiso_vigente(token, t.tablero_id, fecha)
    if not firma:
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                            {"codigo": "requiere_autorizacion", "mensaje": explicacion})
    return firma


def _invalida(mensaje: str) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, mensaje)


@router.get("/{fecha}")
def ver_dia(tablero_id: str, fecha: dt.date, request: Request) -> modelos.DiaAsistencia:
    with sesion_activa(request) as u:
        return _dia(tablero_visible(u, tablero_id), fecha, u, token_de(request))


@router.put("/{fecha}/{nc}/{cuadrante}")
def capturar(tablero_id: str, fecha: dt.date, nc: str, cuadrante: Cuadrante,
             datos: modelos.CapturaMarca, request: Request) -> modelos.DiaAsistencia:
    token = token_de(request)
    with sesion_activa(request) as u:
        t = tablero_visible(u, tablero_id)
        exigir_captura(t, fecha.year, fecha.month, u)
        a = _asistencia(t, fecha, u)

        c = next((x for x in a.plantilla(fecha) if x.nc == nc), None)
        if c is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND,
                                "Esa persona no está en la plantilla de ese día.")

        marca = parse_marca(datos.codigo)
        if datos.codigo.strip() and marca.vacia:
            raise _invalida(f"«{datos.codigo}» no es un código del formato.")
        if marca.tipo is Tipo.PRESTADO:
            if not marca.grupo:
                raise _invalida("Indica a qué grupo se prestó, por ejemplo P1120.")
            if marca.grupo == t.grupo:
                raise _invalida("Prestarse al propio grupo no es un préstamo.")
        if marca.ocupa_puesto and marca.puesto not in {p.num for p in a.puestos(fecha)}:
            raise _invalida(f"El puesto {marca.puesto} no existe en este tablero ese día.")

        cuadrantes = CUADRANTES if datos.todo_el_dia else (cuadrante,)
        if marca.tipo is Tipo.PUESTO:
            nivel = a.nivel_flex(c.nc, marca.puesto)
            if nivel is None or nivel < NIVEL_MINIMO_TITULAR:
                raise _invalida(
                    f"No puede ser titular del puesto {marca.puesto}: se requiere nivel "
                    f"{NIVEL_MINIMO_TITULAR} o más en la matriz de habilidades. Si se "
                    f"está entrenando, márcalo como E{marca.puesto}.")
            for q in cuadrantes:
                for otro in a.plantilla(fecha):
                    m = a.marca(fecha, otro.nc, q)
                    if (otro.nc != c.nc and m.tipo is Tipo.PUESTO
                            and m.puesto == marca.puesto and otro.es_apoyo == c.es_apoyo):
                        quienes = "dos personas de apoyo" if c.es_apoyo \
                            else "dos personas del grupo"
                        raise _invalida(
                            f"El puesto {marca.puesto} ya lo ocupa {otro.nombre.title()} en "
                            f"el cuadrante {q}, y no puede haber {quienes} en el mismo "
                            f"puesto. Si se está entrenando, márcalo como E{marca.puesto}.")

        ocupada = any(not a.marca(fecha, c.nc, q).vacia for q in cuadrantes)
        firma = _firma_para(t, fecha, u, ocupada, token)
        if datos.turno:
            a.preparar_turno(datos.turno)
        for q in cuadrantes:
            a.fijar(fecha, c.nc, q, marca, datos.motivo.strip(), firma)
        a.journal.flush()
        return _dia(t, fecha, u, token)


@router.post("/{fecha}/no-laborable")
def marcar_no_laborable(tablero_id: str, fecha: dt.date, datos: modelos.DiaNoLaborable,
                        request: Request) -> modelos.DiaAsistencia:
    token = token_de(request)
    with sesion_activa(request) as u:
        t = tablero_visible(u, tablero_id)
        exigir_captura(t, fecha.year, fecha.month, u)
        a = _asistencia(t, fecha, u)
        firma = _firma_para(t, fecha, u, a.dia_capturado(fecha), token)
        a.marcar_no_laborable(fecha, datos.motivo.strip(), firma)
        a.journal.flush()
        return _dia(t, fecha, u, token)


@router.post("/{fecha}/autorizacion")
def autorizar(tablero_id: str, fecha: dt.date, datos: modelos.Autorizacion,
              request: Request) -> modelos.Permiso:
    """
    Un GL, gerente o administrador teclea su PIN para autorizar corregir UN día.

    El cambio lo sigue firmando quien captura; lo que se guarda es quién lo
    respaldó. Los PIN fallidos cuentan para el bloqueo de ESA cuenta.
    """
    token = token_de(request)
    origen = origen_de(request)
    error: HTTPException | None = None
    firma = ""
    with sesion_activa(request) as u:
        t = tablero_visible(u, tablero_id)
        minutos = acceso.minutos_de_bloqueo(datos.nc, origen)
        if minutos:
            error = HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                                  f"Demasiados intentos fallidos con esa cuenta. "
                                  f"Espera {minutos} min.")
        else:
            autorizador, mensaje = candado.verificar(datos.nc, datos.pin, t)
            acceso.registrar_intento(datos.nc, origen, autorizador is not None)
            if autorizador is None:
                error = HTTPException(status.HTTP_403_FORBIDDEN, mensaje)
            else:
                firma = candado.firma(autorizador)
                acceso.conceder_permiso(token, t.tablero_id, fecha, autorizador, firma)
    if error is not None:
        raise error
    return modelos.Permiso(firma=firma)
