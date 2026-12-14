/**
 * La señalética de la evaluación 5S.
 *
 * «No cumple» tiene dos sabores y esa es la diferencia con rutina: si se resolvió
 * en el momento ahí muere, y si no, la casilla lleva el número de la
 * contramedida que lo va a resolver. Mientras no lo tenga, la casilla dice que
 * falta: en el papel ese hueco es lo que una auditoría encuentra.
 */
export type EstadoCincoS =
  | ''
  | 'ok'
  | 'resuelto'
  | 'contramedida'
  | 'no_aplica'
  | 'sin_portavoz'
  | 'no_laborable'

export type ResultadoCincoS = {
  estado: EstadoCincoS
  simbolo: string
  texto: string
  detalle: string
  clase: string
  /** Marca los 29 puntos del día, no solo el que se tocó. */
  cierraDia: boolean
  /** Cuenta en el denominador del porcentaje. */
  aplicable: boolean
}

export const RESULTADOS: ResultadoCincoS[] = [
  {
    estado: 'ok',
    simbolo: '✓',
    texto: 'Cumple',
    detalle: 'El punto se revisó y está conforme',
    clase: 'bg-success-bg text-fg',
    cierraDia: false,
    aplicable: true,
  },
  {
    estado: 'contramedida',
    simbolo: '!',
    texto: 'No cumple, con contramedida',
    detalle: 'Se encontró mal y no se pudo corregir ahí. En la casilla va el número de la medida',
    clase: 'bg-danger-bg text-fg',
    cierraDia: false,
    aplicable: true,
  },
  {
    estado: 'resuelto',
    simbolo: '✗',
    texto: 'No cumple, resuelto en el momento',
    detalle: 'Se corrigió ahí mismo: no hace falta contramedida',
    clase: 'bg-warning-bg text-fg',
    cierraDia: false,
    aplicable: true,
  },
  {
    estado: 'no_aplica',
    simbolo: '—',
    texto: 'No aplica',
    detalle: 'El punto no aplica a este puesto de trabajo',
    clase: 'bg-surface-muted text-fg',
    cierraDia: false,
    aplicable: false,
  },
  {
    estado: 'no_laborable',
    simbolo: '/',
    texto: 'Día no laborable',
    detalle: 'Domingo, festivo o paro técnico: marca los 29 puntos',
    clase: 'bg-m-no-laborable text-fg',
    cierraDia: true,
    aplicable: false,
  },
  {
    estado: 'sin_portavoz',
    simbolo: '//',
    texto: 'Portavoz no disponible',
    detalle: 'No hubo portavoz para hacer la revisión: marca los 29 puntos',
    clase: 'bg-m-libre text-fg',
    cierraDia: true,
    aplicable: false,
  },
]

const POR_ESTADO = new Map(RESULTADOS.map((r) => [r.estado, r]))

export const simbolo5S = (estado: EstadoCincoS): string => POR_ESTADO.get(estado)?.simbolo ?? ''
export const clase5S = (estado: EstadoCincoS): string => POR_ESTADO.get(estado)?.clase ?? 'bg-surface'
export const texto5S = (estado: EstadoCincoS): string => POR_ESTADO.get(estado)?.texto ?? 'Sin revisar'
export const cierraDia5S = (estado: EstadoCincoS): boolean => POR_ESTADO.get(estado)?.cierraDia ?? false

/** Lo que se pinta en la casilla: el número de la medida en cuanto lo tiene. */
export function contenidoCasilla(estado: EstadoCincoS, contramedida: number | null): string {
  if (estado === 'contramedida' && contramedida) return String(contramedida)
  return simbolo5S(estado)
}

export function lecturaCasilla(estado: EstadoCincoS, contramedida: number | null): string {
  if (estado !== 'contramedida') return texto5S(estado)
  return contramedida ? `No cumple, contramedida ${contramedida}` : 'No cumple, falta abrir la contramedida'
}

/**
 * El color del porcentaje del día en la hoja de resultados.
 *
 * Los cortes son los del tablero de planta: 90 % es el objetivo y por debajo
 * de 80 % la hoja se revisa en la reunión.
 */
export function clasePorcentaje(pct: number | null): string {
  if (pct === null) return 'text-fg-muted'
  if (pct >= 90) return 'text-success'
  if (pct >= 80) return 'text-warning'
  return 'text-danger'
}

export function claseBarra(pct: number | null): string {
  if (pct === null) return 'bg-surface-muted'
  if (pct >= 90) return 'bg-success'
  if (pct >= 80) return 'bg-warning'
  return 'bg-danger'
}
