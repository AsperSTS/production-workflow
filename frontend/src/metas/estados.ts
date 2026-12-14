/**
 * La señalética del formato de metas.
 *
 * Cada estado lleva su símbolo además del color: en el formato impreso ya se
 * escriben así, y sin ellos la hoja no se puede leer en blanco y negro ni con
 * daltonismo.
 */
export type EstadoMeta = '' | 'cumplida' | 'no_cumplida' | 'no_laborable'

export const ESTADOS: { estado: EstadoMeta; simbolo: string; texto: string; clase: string }[] = [
  {
    estado: 'cumplida',
    simbolo: '✓',
    texto: 'Meta cumplida',
    clase: 'bg-meta-cumplida text-fg',
  },
  {
    estado: 'no_cumplida',
    simbolo: '✗',
    texto: 'Meta no cumplida',
    clase: 'bg-meta-no-cumplida text-white',
  },
  {
    estado: 'no_laborable',
    simbolo: '╱',
    texto: 'Día o semana no laborable, sin producción o no planeado',
    clase: 'bg-surface text-fg',
  },
]

const POR_ESTADO = new Map(ESTADOS.map((e) => [e.estado, e]))

export const simboloDe = (estado: EstadoMeta): string => POR_ESTADO.get(estado)?.simbolo ?? ''
export const claseDe = (estado: EstadoMeta): string => POR_ESTADO.get(estado)?.clase ?? 'bg-surface'
export const textoDe = (estado: EstadoMeta): string => POR_ESTADO.get(estado)?.texto ?? 'Sin registrar'
