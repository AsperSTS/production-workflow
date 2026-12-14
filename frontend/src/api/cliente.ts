/**
 * El cliente de la API.
 *
 * Los tipos salen de `esquema.d.ts`, que se genera del OpenAPI de FastAPI
 * (`pnpm api:tipos`). Si la API cambia un campo, el frontend deja de compilar
 * en cada sitio que lo usaba.
 */
import createClient from 'openapi-fetch'
import type { components, paths } from './esquema'
import { ErrorContrato, validarContrato } from './validacion'

type Esquemas = components['schemas']
export type Usuario = Esquemas['Usuario']
export type Tablero = Esquemas['Tablero']
export type TableroDetalle = Esquemas['TableroDetalle']
export type Presencia = Esquemas['Presencia']
export type Persona = Esquemas['Persona']
export type Turno = Esquemas['Turno']
export type Leyenda = Esquemas['Leyenda']
export type CodigoMarca = Esquemas['CodigoMarca']
export type DiaAsistencia = Esquemas['DiaAsistencia']
export type ColaboradorDia = Esquemas['ColaboradorDia']
export type Marca = Esquemas['Marca']
export type Alerta = Esquemas['Alerta']
export type Puesto = Esquemas['Puesto']
export type CapturaMarca = Esquemas['CapturaMarca']
export type Mes = Esquemas['Mes']
export type NivelPuesto = Esquemas['NivelPuesto']
export type MesAsistencia = Esquemas['MesAsistencia']
export type CeldaMes = Esquemas['CeldaMes']
export type DiaDelMes = Esquemas['DiaDelMes']
export type Matriz = Esquemas['Matriz']
export type FilaMatriz = Esquemas['FilaMatriz']
export type Externo = Esquemas['Externo']
export type Colaborador = Esquemas['Colaborador']
export type OpcionesPlantilla = Esquemas['OpcionesPlantilla']
export type FormatoMetas = Esquemas['FormatoMetas']
export type BloqueDiario = Esquemas['BloqueDiario']
export type BloqueSemanal = Esquemas['BloqueSemanal']
export type ListaContramedidas = Esquemas['ListaContramedidas']
export type Contramedida = Esquemas['Contramedida']
export type FormatoRutina = Esquemas['FormatoRutina']
export type FilaRutina = Esquemas['FilaRutina']
export type CeldaRutina = Esquemas['CeldaRutina']
export type DiaRutina = Esquemas['DiaRutina']
export type PuntoRutina = Esquemas['PuntoRutina']
export type FormatoCincoS = Esquemas['FormatoCincoS']
export type FilaCincoS = Esquemas['FilaCincoS']
export type CeldaCincoS = Esquemas['CeldaCincoS']
export type DiaCincoS = Esquemas['DiaCincoS']
export type PuntoCincoS = Esquemas['PuntoCincoS']
export type AvisoCambio = Esquemas['AvisoCambio']
export type ListaAvisosCambio = Esquemas['ListaAvisosCambio']
export type DatosAviso = Esquemas['DatosAviso']
export type Auditoria = Esquemas['Auditoria']
export type MovimientoAuditoria = Esquemas['MovimientoAuditoria']
export type ConteoAuditoria = Esquemas['ConteoAuditoria']
export type Linea = Esquemas['Linea']
export type ColumnaLinea = Esquemas['ColumnaLinea']
export type CasillaLinea = Esquemas['CasillaLinea']
export type PlantillaAjustes = Esquemas['PlantillaAjustes']
export type ColaboradorAjustes = Esquemas['ColaboradorAjustes']
export type PuestosAjustes = Esquemas['PuestosAjustes']
export type PuestoAjustes = Esquemas['PuestoAjustes']
export type Planta = Esquemas['Planta']
export type TurnoPlanta = Esquemas['TurnoPlanta']
export type HuecoLinea = Esquemas['HuecoLinea']
export type Inicio = Esquemas['Inicio']
export type CifraInicio = Esquemas['CifraInicio']
export type PendienteInicio = Esquemas['PendienteInicio']
export type HoyInicio = Esquemas['HoyInicio']
export type Control = Esquemas['Control']
export type FilaControl = Esquemas['FilaControl']
export type SenalControl = Esquemas['SenalControl']
export type PuntoTendencia = Esquemas['PuntoTendencia']
export type OpcionFiltro = Esquemas['OpcionFiltro']
export type Cuentas = Esquemas['Cuentas']
export type CuentaAdministrada = Esquemas['CuentaAdministrada']
export type TablerosAdministrados = Esquemas['TablerosAdministrados']
export type TableroAdministrado = Esquemas['TableroAdministrado']

export const api = createClient<paths>({
  credentials: 'same-origin',
  // Toda operación que escribe tiene que traerla (tableros/api/base.py): con
  // la cookie SameSite=Strict, otra página no puede capturar a nombre de nadie.
  headers: { 'X-Tableros': '1' },
})

api.use(validarContrato)

/** Un error de la API ya traducido a algo que se puede enseñar. */
export class ErrorApi extends Error {
  readonly estado: number
  /** `sin_sesion`, `pin_temporal`, `requiere_autorizacion`… o null. */
  readonly codigo: string | null

  constructor(estado: number, mensaje: string, codigo: string | null = null) {
    super(mensaje)
    this.name = 'ErrorApi'
    this.estado = estado
    this.codigo = codigo
  }
}

export const esErrorApi = (e: unknown): e is ErrorApi => e instanceof ErrorApi

const SIN_CONEXION = 'No hay conexión con el servidor. Revisa la red y vuelve a intentarlo.'

function traducir(estado: number, cuerpo: unknown): ErrorApi {
  const detalle = (cuerpo as { detail?: unknown } | null)?.detail
  if (typeof detalle === 'string') return new ErrorApi(estado, detalle)
  if (Array.isArray(detalle)) {
    // Validación de FastAPI: el frontend no debería mandar datos mal formados,
    // así que esto casi siempre es un campo que la persona dejó a medias.
    return new ErrorApi(estado, 'Revisa los datos: hay un campo con un formato que no es válido.')
  }
  if (detalle && typeof detalle === 'object') {
    const { codigo, mensaje } = detalle as { codigo?: unknown; mensaje?: unknown }
    return new ErrorApi(
      estado,
      typeof mensaje === 'string' ? mensaje : 'La operación no se pudo completar.',
      typeof codigo === 'string' ? codigo : null,
    )
  }
  if (estado >= 500) {
    return new ErrorApi(estado, 'El servidor tuvo un problema. Intenta de nuevo; si sigue pasando, avisa a TI.')
  }
  return new ErrorApi(estado, 'La operación no se pudo completar.')
}

type Respuesta = { data?: unknown; error?: unknown; response: Response }

/** Los datos de la rama de éxito de una respuesta de openapi-fetch. */
type Datos<R> = R extends { data: infer D } ? Exclude<D, undefined> : never

/**
 * Espera la respuesta y devuelve los datos, o lanza un `ErrorApi`.
 *
 *     const dia = await exigir(api.GET('/api/tableros/{tablero_id}/asistencia/{fecha}', …))
 */
export async function exigir<R extends Respuesta>(peticion: Promise<R>): Promise<Datos<R>> {
  let r: R
  try {
    r = await peticion
  } catch (e) {
    if (e instanceof DOMException && e.name === 'AbortError') throw e
    if (e instanceof ErrorContrato) throw new ErrorApi(502, e.message)
    throw new ErrorApi(0, SIN_CONEXION)
  }
  if (!r.response.ok) throw traducir(r.response.status, r.error ?? null)
  return r.data as Datos<R>
}
