"""
Lo que entra y sale de la API.

Son el contrato con el frontend: de aquí sale el OpenAPI y de ese OpenAPI los
tipos de TypeScript. Cambiar un campo aquí rompe la compilación del frontend
en cada sitio que lo usa, que es exactamente lo que se busca.
"""
from __future__ import annotations

import datetime as dt
from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator

class Peticion(BaseModel):
    """Strict payloads: no unknown fields or implicit scalar coercion."""

    model_config = ConfigDict(extra="forbid", strict=True)

    @field_validator("*", mode="before")
    @classmethod
    def fecha_iso(cls, value: object, info: ValidationInfo) -> object:
        annotation = cls.model_fields[info.field_name].annotation
        if annotation is dt.date or dt.date in get_args(annotation):
            if isinstance(value, str):
                if len(value) != 10 or value[4] != "-" or value[7] != "-":
                    raise ValueError("Usa una fecha ISO: AAAA-MM-DD")
                return dt.date.fromisoformat(value)
        return value


# ------------------------------------------------------------------ sesión

class Credenciales(Peticion):
    nc: str = Field(pattern=r"^\d{1,10}$", description="Número de control")
    pin: str = Field(pattern=r"^\d{4,12}$")


class CambioPin(Peticion):
    pin_actual: str = Field(pattern=r"^\d{4,12}$")
    pin_nuevo: str = Field(pattern=r"^\d{4,12}$")


class Usuario(BaseModel):
    nc: str
    nombre: str
    rol: Literal["GS", "GL", "FAL", "ADMIN"]
    alcance: list[str]
    pin_temporal: bool


class Mensaje(BaseModel):
    mensaje: str


# ---------------------------------------------------------------- tableros

class Tablero(BaseModel):
    tablero_id: str
    etiqueta: str
    grupo: str
    regla: str
    cc: str
    uo: str
    banda: str
    gl: str
    gs: str
    activo: bool


class Mes(BaseModel):
    anio: int
    mes: int
    nombre: str


class TableroDetalle(Tablero):
    gerente: str
    meses: list[Mes]
    # La fecha de la planta según el servidor: el candado decide con ella, no
    # con el reloj de la computadora que consulta.
    hoy: dt.date


class Persona(BaseModel):
    nc: str
    nombre: str
    rol: str


class PersonaDentro(Persona):
    antiguedad: str


class Presencia(BaseModel):
    solo_lectura: bool
    aviso: str
    tambien_dentro: list[PersonaDentro]


# ----------------------------------------------------------------- catálogos

class CuadranteTurno(BaseModel):
    cuadrante: int
    rango: str


class Turno(BaseModel):
    numero: int
    nombre: str
    horario: str
    comida: str
    cruza_medianoche: bool
    cuadrantes: list[CuadranteTurno]


class CodigoMarca(BaseModel):
    codigo: str
    tipo: str
    nombre: str
    explicacion: str


class NivelHabilidad(BaseModel):
    nivel: int
    corto: str
    largo: str


class Leyenda(BaseModel):
    marcas: list[CodigoMarca]
    niveles: list[NivelHabilidad]
    nivel_minimo_titular: int
    nivel_tutor: int


# ---------------------------------------------------------------- asistencia

class Marca(BaseModel):
    cuadrante: int
    codigo: str
    tipo: str
    descripcion: str
    # Si el usuario actual necesitaría autorización para cambiarla.
    requiere_autorizacion: bool
    capturado_por: str
    capturado_en: str
    autorizado_por: str


class NivelPuesto(BaseModel):
    puesto: int
    nivel: int


class ColaboradorDia(BaseModel):
    nc: str
    nombre: str
    letra: str
    es_gs: bool
    es_apoyo: bool
    origen: str
    marcas: list[Marca]
    niveles: list[NivelPuesto]


class Puesto(BaseModel):
    num: int
    descripcion: str


class Alerta(BaseModel):
    nivel: Literal["BLOQUEO", "ALERTA", "INFO"]
    titulo: str
    detalle: str
    accion: str
    nc: str
    cuadrante: int | None
    puesto: int | None


class Candado(BaseModel):
    """Si en ese día hay algo que quien consulta ya no puede tocar sin permiso."""
    bloqueado: bool
    dias: int
    # Días que un cuadrante vacío admite captura tardía sin permiso.
    dias_gracia: int


class DiaAsistencia(BaseModel):
    tablero: Tablero
    fecha: dt.date
    hoy: dt.date
    semana: int
    turno: Turno | None
    editable: bool
    motivo_no_editable: str
    solo_lectura: bool
    candado: Candado
    # Firma de quien ya autorizó corregir este día en esta sesión, o vacío.
    permiso: str
    hay_matriz: bool
    puestos: list[Puesto]
    colaboradores: list[ColaboradorDia]
    alertas: list[Alerta]
    capturados: int
    total: int


class CapturaMarca(Peticion):
    codigo: str = Field(max_length=8, pattern=r"^[A-Za-z0-9/]*$",
                        description="Lo que se escribiría en el papel: 5, E9, PV, P1120, /…")
    todo_el_dia: bool = False
    turno: Literal["1", "2", "3"] | None = None
    motivo: str = Field(default="", max_length=300)


class DiaNoLaborable(Peticion):
    motivo: str = Field(default="", max_length=300)


class Autorizacion(Peticion):
    nc: str = Field(pattern=r"^\d{1,10}$")
    pin: str = Field(pattern=r"^\d{4,12}$")


class Permiso(BaseModel):
    firma: str


# ----------------------------------------------------------- historial del mes

class DiaDelMes(BaseModel):
    fecha: dt.date
    dia: int
    dia_semana: str
    es_domingo: bool
    semana: int
    capturado: bool


class CeldaMes(BaseModel):
    fecha: dt.date
    # Los cuatro cuadrantes en orden C1…C4, tal como se escriben en el papel.
    marcas: list[str]
    # Cuadrantes con un hallazgo que se debe corregir.
    bloqueos: list[int]


class FilaMes(BaseModel):
    nc: str
    letra: str
    nombre: str
    es_gs: bool
    es_apoyo: bool
    origen: str
    celdas: list[CeldaMes]


class MesAsistencia(BaseModel):
    tablero: Tablero
    mes: Mes
    hoy: dt.date
    turno: Turno | None
    editable: bool
    motivo_no_editable: str
    solo_lectura: bool
    dias: list[DiaDelMes]
    semanas: list[int]
    filas: list[FilaMes]
    dias_capturados: int
    dias_con_bloqueo: list[dt.date]


# ------------------------------------------------------ matriz de habilidades

class FilaMatriz(BaseModel):
    nc: str
    letra: str
    nombre: str
    es_gs: bool
    es_apoyo: bool
    origen: str
    niveles: list[NivelPuesto]
    # Grupos de fuera a los que esta persona puede ir a cubrir.
    cubre: list[str]


class Externo(BaseModel):
    """Alguien de otro equipo calificado para cubrir aquí (renglones OE del formato)."""
    nc: str
    nombre: str
    grupo: str
    niveles: list[NivelPuesto]


class CoberturaLinea(BaseModel):
    sin_titular: list[int]
    un_solo: list[int]
    sin_tutor: list[int]


class MesConMatriz(Mes):
    calificaciones: int
    personas: int
    puestos: int
    externos: int


class Matriz(BaseModel):
    tablero: Tablero
    mes: Mes
    editable: bool
    motivo_no_editable: str
    solo_lectura: bool
    puestos: list[Puesto]
    equipo: list[FilaMatriz]
    externos: list[Externo]
    grupos_cobertura: list[str]
    cobertura: CoberturaLinea
    # El mes más reciente con matriz capturada, para poder traerla.
    anterior: MesConMatriz | None


class CapturaNivel(Peticion):
    """`nivel` vacío quita la calificación y la deja sin registrar."""
    nivel: int | None = Field(default=None, ge=0, le=4)
    motivo: str = Field(default="", max_length=300)


class TraerMatriz(Peticion):
    anio: int = Field(ge=2000, le=2100)
    mes: int = Field(ge=1, le=12)


class MatrizTraida(BaseModel):
    copiadas: int
    matriz: Matriz


class GruposCobertura(Peticion):
    grupos: list[str] = Field(default_factory=list, max_length=30)


class Cobertura(Peticion):
    puede: bool


# ------------------------------------------------------------------- metas

EstadoMeta = Literal["", "cumplida", "no_cumplida", "no_laborable"]


class DiaSemana(BaseModel):
    fecha: dt.date
    dia: int
    dia_semana: str
    # Las semanas ISO desbordan el mes: esos días se ven, pero no se capturan.
    del_mes: bool
    estado: EstadoMeta


class SemanaMetas(BaseModel):
    semana: int
    dias: list[DiaSemana]


class BloqueDiario(BaseModel):
    """Una meta o la seguridad: el mismo seguimiento día por día."""
    clave: str
    titulo: str
    descripcion: str
    semanas: list[SemanaMetas]
    cumplidos: int
    no_cumplidos: int
    no_laborables: int
    # Porcentaje sobre los días con registro real, o vacío si no hay ninguno.
    cumplimiento: float | None


class SemanaSeguimiento(BaseModel):
    semana: int
    estado: EstadoMeta


class BloqueSemanal(BaseModel):
    clave: str
    titulo: str
    semanas: list[SemanaSeguimiento]


class FormatoMetas(BaseModel):
    tablero: Tablero
    mes: Mes
    hoy: dt.date
    editable: bool
    motivo_no_editable: str
    solo_lectura: bool
    metas: list[BloqueDiario]
    seguridad: BloqueDiario
    semanales: list[BloqueSemanal]
    dias_sin_registrar: int


class DefinicionMeta(Peticion):
    descripcion: str = Field(default="", max_length=200)
    motivo: str = Field(default="", max_length=300)


class CapturaEstado(Peticion):
    estado: EstadoMeta
    motivo: str = Field(default="", max_length=300)


# ----------------------------------------------------------- contramedidas

class Contramedida(BaseModel):
    numero: int
    fecha: str
    descripcion: str
    hallado_por: str
    accion_correctiva: str
    responsable: str
    fecha_meta: str
    estatus: int
    estatus_texto: str
    abierta: bool
    vencida: bool
    origen: str
    # Lo que le falta para servir en una auditoría.
    falta: list[str]


class EstatusContramedida(BaseModel):
    numero: int
    texto: str


class ListaContramedidas(BaseModel):
    tablero: Tablero
    anio: int
    formato: str
    titulo: str
    editable: bool
    motivo_no_editable: str
    contramedidas: list[Contramedida]
    abiertas: int
    vencidas: int
    estatus: list[EstatusContramedida]


class DatosContramedida(Peticion):
    fecha: dt.date
    descripcion: str = Field(default="", max_length=1000)
    hallado_por: str = Field(default="", max_length=80)
    accion_correctiva: str = Field(default="", max_length=1000)
    responsable: str = Field(default="", max_length=80)
    fecha_meta: dt.date | None = None
    estatus: Literal[0, 1, 2, 3, 4] = 1
    motivo: str = Field(default="", max_length=300)


class DesdeMeta(Peticion):
    """Una meta no cumplida abre su contramedida, ligada a ese día."""
    fecha: dt.date
    bloque: str = Field(max_length=60)
    descripcion: str = Field(max_length=1000)


# -------------------------------------------------------------- plantilla

class Colaborador(BaseModel):
    nc: str
    letra: str
    nombre: str
    funcion: str
    es_gs: bool
    es_apoyo: bool
    origen: str
    procedencia: str
    grupo_origen: str
    tablero_origen: str
    vigente_desde: str
    vigente_hasta: str


class Procedencia(BaseModel):
    clave: str
    texto: str


class OpcionesPlantilla(BaseModel):
    """Lo que hace falta para el formulario de alta, resuelto por el servidor."""
    letra_sugerida: str
    letras_libres: list[str]
    grupos: list[str]
    procedencias: list[Procedencia]


class AltaColaborador(Peticion):
    nc: str = Field(pattern=r"^\d{4,6}$")
    nombre: str = Field(min_length=5, max_length=80)
    procedencia: Literal["grupo", "externo", "otro_grupo"] = "grupo"
    # Solo para la gente del grupo: al apoyo se le asigna sola (OE07, EXTERN03).
    letra: str = Field(default="", max_length=8, pattern=r"^[A-Za-z0-9]*$")
    grupo_origen: str = Field(default="", pattern=r"^\d{0,4}$")
    desde: dt.date
    hasta: dt.date | None = None
    # Además de la plantilla, en los renglones de la matriz.
    en_matriz: bool = False
    motivo: str = Field(default="", max_length=300)


# ------------------------------------------------------------ evaluación de rutina

EstadoRutina = Literal["", "conforme", "no_conforme", "no_aplica", "no_laborable",
                    "sin_portavoz"]


class PuntoRutina(BaseModel):
    """Uno de los ocho puntos de la lista de revisión, con su criterio."""
    numero: int
    titulo: str
    conforme: str
    no_conforme: str


class CeldaRutina(BaseModel):
    fecha: dt.date
    estado: EstadoRutina
    # El número escrito en la celda cuando el punto no se cumple, igual que en
    # el impreso: apunta a la lista de contramedidas de rutina.
    contramedida: int | None


class FilaRutina(BaseModel):
    punto: PuntoRutina
    celdas: list[CeldaRutina]


class DiaRutina(BaseModel):
    fecha: dt.date
    dia: int
    dia_semana: str
    semana: int
    es_domingo: bool
    colaborador_nc: str
    colaborador: str
    puesto: int | None
    puesto_descripcion: str
    evaluado: bool
    cerrado: bool
    # Total de puntos conformes: se calcula, nunca se captura.
    conformes: int | None
    total_texto: str


class OpcionEvaluado(BaseModel):
    """Quién puede ser evaluado ese mes: la plantilla vigente del tablero."""
    nc: str
    letra: str
    nombre: str


class SemanaRevision(BaseModel):
    semana: int
    revisado_por: str


class PuntoSinContramedida(BaseModel):
    fecha: dt.date
    dia: int
    punto: int
    titulo: str


class FormatoRutina(BaseModel):
    tablero: Tablero
    mes: Mes
    hoy: dt.date
    editable: bool
    motivo_no_editable: str
    solo_lectura: bool
    dias: list[DiaRutina]
    filas: list[FilaRutina]
    semanas: list[SemanaRevision]
    plantilla: list[OpcionEvaluado]
    puestos: list[Puesto]
    dias_evaluados: int
    promedio: float | None
    # Puntos no conformes a los que les falta la contramedida: el hallazgo de
    # auditoría más repetido del formato en papel.
    sin_contramedida: list[PuntoSinContramedida]


class CapturaPunto(Peticion):
    estado: EstadoRutina
    motivo: str = Field(default="", max_length=300)


class CapturaEvaluado(Peticion):
    """A quién se evaluó y en qué puesto. Vacío deja el día sin asignar."""
    nc: str = Field(default="", max_length=10)
    puesto: int | None = Field(default=None, ge=1, le=99)
    motivo: str = Field(default="", max_length=300)


class CapturaRevision(Peticion):
    revisado_por: str = Field(default="", max_length=80)
    motivo: str = Field(default="", max_length=300)


class DesdeRutina(Peticion):
    """Si no se escribe descripción, se usa el texto del punto no conforme."""
    descripcion: str = Field(default="", max_length=1000)


# ------------------------------------------------------------- evaluación 5S

EstadoCincoS = Literal["", "ok", "resuelto", "contramedida", "no_aplica",
                       "sin_portavoz", "no_laborable"]


class PuntoCincoS(BaseModel):
    """Uno de los 29 puntos, con la categoría a la que pertenece."""
    categoria: int
    categoria_nombre: str
    numero: int
    # Su lugar entre los 29, para numerar la hoja como el impreso.
    orden: int
    texto: str


class CeldaCincoS(BaseModel):
    fecha: dt.date
    estado: EstadoCincoS
    # «No cumple» con medida pendiente: el número va escrito en la casilla.
    contramedida: int | None


class FilaCincoS(BaseModel):
    punto: PuntoCincoS
    celdas: list[CeldaCincoS]


class DiaCincoS(BaseModel):
    fecha: dt.date
    dia: int
    dia_semana: str
    semana: int
    es_domingo: bool
    colaborador_nc: str
    colaborador: str
    puesto: int | None
    puesto_descripcion: str
    revisado: bool
    cerrado: bool
    ok: int
    aplicables: int
    # [puntos OK ÷ puntos aplicables] × 100. Un día sin revisar no es un 0 %,
    # es un hueco: por eso puede venir vacío.
    porcentaje: float | None
    total_texto: str


class SemanaCincoS(BaseModel):
    semana: int
    revisado_por: str
    promedio: float | None


class PuntoPendiente(BaseModel):
    fecha: dt.date
    dia: int
    categoria: int
    numero: int
    texto: str


class FormatoCincoS(BaseModel):
    tablero: Tablero
    mes: Mes
    hoy: dt.date
    editable: bool
    motivo_no_editable: str
    solo_lectura: bool
    dias: list[DiaCincoS]
    filas: list[FilaCincoS]
    semanas: list[SemanaCincoS]
    plantilla: list[OpcionEvaluado]
    puestos: list[Puesto]
    dias_revisados: int
    promedio: float | None
    sin_contramedida: list[PuntoPendiente]


class CapturaPuntoCincoS(Peticion):
    estado: EstadoCincoS
    # Solo para «no cumple con contramedida»: el número que ya tiene asignado.
    numero: int | None = Field(default=None, ge=1, le=9999)
    motivo: str = Field(default="", max_length=300)


class DesdeCincoS(Peticion):
    """Si no se escribe descripción, se usa el texto del punto."""
    descripcion: str = Field(default="", max_length=1000)


# ------------------------------------------------------- avisos de cambio

class AvisoCambio(BaseModel):
    numero: int
    fecha: str
    puesto: str
    descripcion: str
    informacion: str
    contacto: str
    estado: Literal["activo", "eliminado"]
    estado_texto: str
    vigente: bool
    motivo_baja: str
    # Lo que le falta para servir de aviso. Vacío significa que está listo.
    falta: list[str]
    # Un aviso se anuncia y la gente actúa: pasados unos días se congela.
    abierto: bool


class ListaAvisosCambio(BaseModel):
    tablero: Tablero
    anio: int
    editable: bool
    motivo_no_editable: str
    dias_abierto: int
    avisos: list[AvisoCambio]
    vigentes: int
    incompletos: int


class DatosAviso(Peticion):
    fecha: dt.date
    puesto: str = Field(default="", max_length=80)
    descripcion: str = Field(default="", max_length=1000)
    informacion: str = Field(default="", max_length=1000)
    contacto: str = Field(default="", max_length=80)
    motivo: str = Field(default="", max_length=300)


class EstadoAviso(Peticion):
    """Retirar o devolver a la lista. Nunca borra: el motivo queda firmado."""
    estado: Literal["activo", "eliminado"]
    motivo: str = Field(min_length=4, max_length=300)


# ---------------------------------------------------------------- auditoría

class MovimientoAuditoria(BaseModel):
    """Un cambio, ya traducido a algo que una persona pueda leer."""
    fecha: str
    hora: str
    usuario_nc: str
    usuario: str
    rol: str
    pc: str
    entidad: str
    entidad_nombre: str
    accion: str
    que: str
    antes: str
    despues: str
    motivo: str
    autorizado_por: str
    origen: str


class ConteoAuditoria(BaseModel):
    clave: str
    texto: str
    cantidad: int


class ResumenAuditoria(BaseModel):
    total: int
    usuarios: int
    equipos: int
    primero: str
    ultimo: str
    con_motivo: int
    por_entidad: list[ConteoAuditoria]


class Auditoria(BaseModel):
    tablero: Tablero
    anio: int
    # El mes reparte por CUÁNDO se hizo el cambio, no por qué mes tocó.
    mes: int | None
    resumen: ResumenAuditoria
    movimientos: list[MovimientoAuditoria]
    # Cuántos cumplen el filtro, aunque esta página traiga menos.
    encontrados: int
    desde: int
    limite: int
    entidades: list[ConteoAuditoria]
    usuarios: list[ConteoAuditoria]


# ------------------------------------------- asistencia actual (la línea)

class CasillaLinea(BaseModel):
    """Un puesto dentro de una columna, con quién lo está cubriendo."""
    fila: int
    lado: int
    lado_nombre: str
    puesto: int
    puesto_descripcion: str
    # La letra se JALA de la asistencia del día: desde aquí no se cambia.
    nc: str
    letra: str
    nombre: str
    codigo: str
    tipo: str
    cubierto: bool
    es_entrenamiento: bool


class HuecoLinea(BaseModel):
    """Una casilla libre de la columna, para poder colocar un puesto ahí."""
    fila: int
    lado: int
    lado_nombre: str


class ColumnaLinea(BaseModel):
    """Una columna es un coche: un ciclo arriba, otro abajo y sus puestos."""
    orden: int
    ciclo_arriba: str
    ciclo_abajo: str
    # Los identificadores hacen falta para renombrar o colocar un puesto.
    ciclo_arriba_id: str
    ciclo_abajo_id: str
    casillas: list[CasillaLinea]
    libres: list[HuecoLinea]


class ResumenLinea(BaseModel):
    posiciones: int
    cubiertas: int
    descubiertas: int
    aprendices: int


class Linea(BaseModel):
    tablero: Tablero
    fecha: dt.date
    hoy: dt.date
    cuadrante: int
    cuadrantes: list[CuadranteTurno]
    editable: bool
    motivo_no_editable: str
    columnas: list[ColumnaLinea]
    resumen: ResumenLinea
    # Puestos del catálogo que todavía no tienen sitio en la línea.
    sin_ubicar: list[int]
    # Cuántas columnas caben en un bloque del formato impreso.
    columnas_por_bloque: int


class SembrarLinea(Peticion):
    """Arranque rápido: una columna por cada dos puestos, ya colocados."""
    base: int = Field(default=201, ge=1, le=9999)
    motivo: str = Field(default="", max_length=300)


class NombreCiclo(Peticion):
    """Con fecha es un cambio real de la línea; sin fecha, un nombre mal escrito."""
    nombre: str = Field(min_length=1, max_length=20)
    desde: dt.date | None = None
    motivo: str = Field(default="", max_length=300)


class ColocarPuesto(Peticion):
    """Dónde se hace ese puesto: de qué ciclo cuelga y en qué casilla."""
    ciclo_id: str = Field(min_length=1, max_length=20)
    fila: int = Field(ge=1, le=3)
    lado: int = Field(ge=1, le=2)
    desde: dt.date | None = None
    motivo: str = Field(default="", max_length=300)


class RetiroLinea(Peticion):
    motivo: str = Field(min_length=4, max_length=300)
    desde: dt.date | None = None


# ------------------------------------------------------------------ ajustes

class ColaboradorAjustes(Colaborador):
    """La plantilla vista desde ajustes: también quien ya causó baja."""
    vigente: bool
    antiguedad: str
    # Si tiene marcas capturadas este mes; una baja no las borra.
    con_capturas: bool


class PlantillaAjustes(BaseModel):
    tablero: Tablero
    hoy: dt.date
    editable: bool
    motivo_no_editable: str
    colaboradores: list[ColaboradorAjustes]
    vigentes: int
    letras_libres: list[str]


class BajaColaborador(Peticion):
    """Baja lógica: lo capturado hasta esa fecha se queda donde está."""
    hasta: dt.date
    motivo: str = Field(min_length=4, max_length=300)


class ReactivarColaborador(Peticion):
    desde: dt.date
    motivo: str = Field(min_length=4, max_length=300)


class CorreccionColaborador(Peticion):
    """Corregir NO es cambiar: un nombre mal tecleado nunca fue el bueno."""
    nombre: str = Field(default="", max_length=80)
    desde: dt.date | None = None
    motivo: str = Field(default="", max_length=300)


class CambioLetra(Peticion):
    """Versión nueva desde esa fecha: los meses anteriores guardan la letra vieja."""
    letra: str = Field(min_length=1, max_length=8, pattern=r"^[A-Za-z0-9]+$")
    desde: dt.date
    motivo: str = Field(default="", max_length=300)


class PuestoAjustes(Puesto):
    vigente: bool
    vigente_desde: str
    vigente_hasta: str
    # Dónde está en la línea, si ya tiene sitio.
    ciclo: str


class PuestosAjustes(BaseModel):
    tablero: Tablero
    hoy: dt.date
    editable: bool
    motivo_no_editable: str
    puestos: list[PuestoAjustes]
    vigentes: int
    siguiente_numero: int


class AltaPuesto(Peticion):
    descripcion: str = Field(min_length=3, max_length=120)
    desde: dt.date
    motivo: str = Field(default="", max_length=300)


class CambioPuesto(Peticion):
    descripcion: str = Field(min_length=3, max_length=120)
    # Con fecha abre versión nueva (cambió de verdad); sin fecha es corrección
    # de captura y aplica también al pasado.
    desde: dt.date | None = None
    motivo: str = Field(default="", max_length=300)


class RetiroPuesto(Peticion):
    hasta: dt.date
    motivo: str = Field(min_length=4, max_length=300)


# ------------------------------------------------- configuración de planta

class CuadranteHorario(BaseModel):
    cuadrante: int
    inicio: str
    fin: str


class TurnoPlanta(BaseModel):
    numero: int
    nombre: str
    inicio: str
    fin: str
    comida_inicio: str
    comida_fin: str
    horario: str
    horario_comida: str
    cruza_medianoche: bool
    trabajo_minutos: int
    cuadrantes: list[CuadranteHorario]
    # Avisos de la pantalla: no impiden guardar, pero se ven.
    incoherencias: list[str]


class Planta(BaseModel):
    # Cambiar un horario afecta a los 154 tableros de ese turno: no es cosa de
    # un portavoz. Un GS lo consulta; un supervisor lo cambia.
    puede_editar: bool
    ksu: str
    turnos: list[TurnoPlanta]


class Hora(Peticion):
    inicio: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    fin: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")


class CambioTurno(Peticion):
    nombre: str = Field(default="", max_length=40)
    inicio: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    fin: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    comida_inicio: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    comida_fin: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    # Vacío: los cuatro cuadrantes se reparten solos.
    cuadrantes: list[Hora] = Field(default_factory=list, max_length=4)
    motivo: str = Field(default="", max_length=300)


# ------------------------------------------------------------ inicio del tablero

Tono = Literal["bien", "atencion", "urgente", "neutro"]
DestinoInicio = Literal["asistencia", "contramedidas", "matriz", "metas", "rutina", "cincos"]


class CifraInicio(BaseModel):
    """Una cifra grande con su lectura de una línea."""
    clave: Literal["asistencia", "contramedidas", "matriz", "metas", "rutina", "cincos"]
    titulo: str
    valor: str          # ya escrito: «3», «92 %», «—»
    nota: str
    # «neutro» es «todavía no hay con qué medir»: ni bien ni mal, y no se pinta.
    tono: Tono


class PendienteInicio(BaseModel):
    """Una cosa concreta que falta, con el sitio exacto donde se arregla."""
    # Qué clase de pendiente es. La pantalla agrupa por aquí: dieciséis días en
    # blanco se leen mejor como dieciséis fechas juntas que como dieciséis
    # renglones casi iguales.
    tipo: Literal["dia_vacio", "dia_a_medias", "cm_vencida", "cm_incompleta",
                  "puesto", "metas", "rutina", "cincos"]
    formato: str
    texto: str
    tono: Literal["atencion", "urgente"]
    destino: DestinoInicio
    # Según el destino: el día (AAAA-MM-DD) de la asistencia, el mes (AAAA-MM)
    # de un formato mensual o el año (AAAA) de las contramedidas.
    periodo: str
    # Solo para contramedidas: de qué formato es la lista.
    formato_cm: Literal["", "metas", "rutina", "cincos"] = ""
    # El día exacto: el de la asistencia, o el del hallazgo de rutina y 5S, que la
    # hoja abre ya seleccionado. Llevar al mes y dejar que se busque es media
    # ayuda.
    dia: dt.date | None = None
    # Solo en «dia_a_medias»: cuántos cuadrantes le faltan.
    faltan: int = 0


class HoyInicio(BaseModel):
    """El día de hoy en una línea: lo primero que se mira al abrir."""
    fecha: dt.date
    habil: bool
    turno: str
    colaboradores: int
    # «sin_capturar», «a_medias» o «capturado». En un día no hábil, «capturado».
    estado: Literal["sin_capturar", "a_medias", "capturado"]
    cuadrantes_vacios: int


class Inicio(BaseModel):
    tablero: Tablero
    mes: str
    mes_texto: str
    hoy: HoyInicio
    cifras: list[CifraInicio]
    pendientes: list[PendienteInicio]
    # Cuántos había antes de recortar la lista: la pantalla dice «y N más».
    pendientes_total: int


# ------------------------------------------------------- tablero de control

class SenalControl(BaseModel):
    """Un indicador con su lectura: el número y si pide atención."""
    clave: str
    texto: str
    valor: int
    # «bien», «atencion» o «urgente». Nunca solo color: la pantalla pone además
    # el número y el texto.
    tono: Literal["bien", "atencion", "urgente"]
    detalle: str


class FilaControl(BaseModel):
    tablero_id: str
    grupo: str
    regla: str
    # Lo que relaciona todo: el grupo, el centro de costos y la regla de
    # trabajo. Un GS tiene un tablero; un GL, los de sus grupos en un turno;
    # un gerente, los de sus centros de costo en los tres.
    cc: str
    uo: str
    gs: str
    turno: str
    # Asistencia del mes.
    dias_del_mes: int
    dias_capturados: int
    presencia: float | None
    ausencias: int
    # Riesgo de la línea.
    titulares_sin_calificacion: int
    puestos_sin_titular: int
    puestos_con_uno_solo: int
    # Formatos.
    contramedidas_abiertas: int
    contramedidas_vencidas: int
    hallazgos_sin_contramedida: int
    metas_sin_registrar: int
    avisos_incompletos: int
    # Lo que hay que mirar primero, ya ordenado.
    senales: list[SenalControl]


class OpcionFiltro(BaseModel):
    clave: str
    cantidad: int


class PuntoTendencia(BaseModel):
    """Un mes de la serie. Sin datos es hueco, nunca cero."""
    mes: str
    nombre: str
    presencia: float | None
    metas: float | None
    cinco_s: float | None
    dias_capturados: int
    dias_esperados: int


class Control(BaseModel):
    mes: Mes
    # Qué ve quien mira, dicho con sus propias palabras.
    alcance: str
    # Para filtrar cuando son muchos: es lo que relaciona los tableros.
    centros_de_costo: list[OpcionFiltro]
    grupos: list[OpcionFiltro]
    reglas: list[OpcionFiltro]
    # Los últimos meses de lo que se está viendo, del más antiguo al más nuevo.
    tendencia: list[PuntoTendencia]
    hoy: dt.date
    filas: list[FilaControl]
    # Totales de todo lo que el usuario puede ver.
    tableros: int
    dias_capturados: int
    dias_esperados: int
    presencia: float | None
    urgentes: int


# ----------------------------------------------------- administración

class CuentaAdministrada(BaseModel):
    """
    Una cuenta en el panel de administración.

    Nunca lleva el PIN ni su hash: esta lista se enseña, se filtra y se
    exporta, y un hash que circula es un hash que alguien acaba guardando.
    """
    nc: str
    nombre: str
    rol: str
    rol_texto: str
    alcance: list[str]
    uo: str
    # «semilla» (vino del maestro de RH), «app» o «incrustada» (del servidor).
    origen: str
    activo: bool
    motivo_baja: str
    fecha_baja: str
    # Si quien mira puede darla de baja o cambiarle el PIN.
    administrable: bool
    # Para la revisión de accesos: la última vez que entró por la web (vacío
    # si nunca), si todavía usa un PIN que le puso otra persona, y cuántos
    # tableros ve de verdad con su alcance.
    ultimo_acceso: dt.datetime | None = None
    # Calculado con el día de la planta, no con el reloj de quien mira.
    dias_sin_entrar: int | None = None
    pin_provisional: bool = False
    tableros_visibles: int = 0


class Cuentas(BaseModel):
    cuentas: list[CuentaAdministrada]
    activas: int
    roles: list[Procedencia]
    # Mi propio rol decide qué botones tienen sentido.
    puedo_crear: bool


class AltaCuenta(Peticion):
    nc: str = Field(pattern=r"^\d{4,6}$")
    nombre: str = Field(min_length=5, max_length=80)
    rol: Literal["GS", "GL", "FAL"]
    alcance: list[str] = Field(min_length=1, max_length=40)
    uo: str = Field(default="", max_length=20)
    cc: str = Field(default="", max_length=20)
    # Provisional: la persona lo cambia al entrar por primera vez.
    pin: str = Field(pattern=r"^\d{4,12}$")


class CambioAlcance(Peticion):
    alcance: list[str] = Field(min_length=1, max_length=40)
    motivo: str = Field(default="", max_length=300)


class BajaCuenta(Peticion):
    motivo: str = Field(min_length=4, max_length=300)


class ReinicioPin(Peticion):
    """El PIN nuevo es provisional: quien entra con él tiene que cambiarlo."""
    pin: str = Field(pattern=r"^\d{4,12}$")


class TableroAdministrado(BaseModel):
    tablero_id: str
    grupo: str
    regla: str
    cc: str
    uo: str
    banda: str
    gl: str
    gs: str
    gs_nc: str
    # El comodín es la letra A de la plantilla: quien cubre al portavoz cuando
    # falta. Viaja aquí para poder avisar a quién le tocaría dejarla.
    comodin: str = ""
    comodin_nc: str = ""
    activo: bool


class TablerosAdministrados(BaseModel):
    tableros: list[TableroAdministrado]
    activos: int
    reglas: list[str]
    centros_de_costo: list[str]
    # Tableros activos sin portavoz asignado: nadie captura ahí.
    huerfanos: list[str]


class AltaTablero(Peticion):
    grupo: str = Field(pattern=r"^\d{3,5}$")
    regla: str = Field(min_length=3, max_length=12)
    cc: str = Field(min_length=1, max_length=20)
    uo: str = Field(default="", max_length=20)
    banda: str = Field(default="", max_length=60)
    gl: str = Field(default="", max_length=80)


class AsignarPortavoz(Peticion):
    nc: str = Field(pattern=r"^\d{4,6}$")
    motivo: str = Field(default="", max_length=300)
    # Solo cuenta si el tablero ya tenía portavoz: dice si el que estaba pasa
    # a la letra A. No da de baja a nadie (ver `asignar_portavoz`).
    anterior_a_comodin: bool = False
