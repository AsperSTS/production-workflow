/**
 * La señalética de la evaluación de rutina.
 *
 * Mismo criterio que en metas: cada resultado lleva su símbolo además del
 * color, porque la hoja se imprime en blanco y negro y se lee de pie.
 *
 * «No laborable» y «sin portavoz» cierran el día entero —en el formato no se
 * evalúa medio día—, y eso lo decide el servidor: aquí solo se avisa antes.
 */
export type EstadoRutina = '' | 'conforme' | 'no_conforme' | 'no_aplica' | 'no_laborable' | 'sin_portavoz'

export type ResultadoRutina = {
  estado: EstadoRutina
  simbolo: string
  texto: string
  /** Qué significa elegirlo, con las palabras del formato. */
  detalle: string
  clase: string
  /** Marca los ocho puntos del día, no solo el que se tocó. */
  cierraDia: boolean
}

export const RESULTADOS: ResultadoRutina[] = [
  {
    estado: 'conforme',
    simbolo: '✓',
    texto: 'Conforme',
    detalle: 'El punto de la lista de revisión se cumple',
    clase: 'bg-success-bg text-fg',
    cierraDia: false,
  },
  {
    estado: 'no_conforme',
    simbolo: '!',
    texto: 'No conforme',
    detalle: 'No se cumple. Abre una contramedida, y en la celda queda su número',
    clase: 'bg-danger-bg text-fg',
    cierraDia: false,
  },
  {
    estado: 'no_aplica',
    simbolo: '—',
    texto: 'No aplica',
    detalle: 'Ese punto no aplica ese día',
    clase: 'bg-surface-muted text-fg',
    cierraDia: false,
  },
  {
    estado: 'no_laborable',
    simbolo: '╱',
    texto: 'Día no laborable',
    detalle: 'Día sin producción: marca los ocho puntos',
    clase: 'bg-m-no-laborable text-fg',
    cierraDia: true,
  },
  {
    estado: 'sin_portavoz',
    simbolo: '╱╱',
    texto: 'Portavoz no disponible',
    detalle: 'El portavoz no estuvo ese día: marca los ocho puntos',
    clase: 'bg-warning-bg text-fg',
    cierraDia: true,
  },
]

const POR_ESTADO = new Map(RESULTADOS.map((r) => [r.estado, r]))

export const resultadoDe = (estado: EstadoRutina): ResultadoRutina | undefined => POR_ESTADO.get(estado)
export const simboloRutina = (estado: EstadoRutina): string => POR_ESTADO.get(estado)?.simbolo ?? ''
export const claseRutina = (estado: EstadoRutina): string => POR_ESTADO.get(estado)?.clase ?? 'bg-surface'
export const textoRutina = (estado: EstadoRutina): string => POR_ESTADO.get(estado)?.texto ?? 'Sin evaluar'
export const cierraDia = (estado: EstadoRutina): boolean => POR_ESTADO.get(estado)?.cierraDia ?? false

/**
 * Lo que se pinta dentro de la celda.
 *
 * Un punto no conforme enseña el número de su contramedida en cuanto la tiene,
 * igual que el impreso; mientras no la tenga, el «!» dice que falta.
 */
export function contenidoCelda(estado: EstadoRutina, contramedida: number | null): string {
  if (estado === 'no_conforme' && contramedida) return String(contramedida)
  return simboloRutina(estado)
}

/** Cómo se lee la celda en voz alta y en el tooltip. */
export function lecturaCelda(estado: EstadoRutina, contramedida: number | null): string {
  if (estado !== 'no_conforme') return textoRutina(estado)
  return contramedida ? `No conforme, contramedida ${contramedida}` : 'No conforme, falta abrir la contramedida'
}

/** El color del total del día: siete de ocho es el mínimo que se da por bueno. */
export function claseTotal(conformes: number | null): string {
  if (conformes === null) return ''
  if (conformes >= 7) return 'bg-success-bg'
  if (conformes >= 6) return 'bg-warning-bg'
  return 'bg-danger-bg'
}
