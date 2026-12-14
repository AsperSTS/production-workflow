/**
 * Las marcas del formato M/G-4M42 del lado del navegador.
 *
 * El servidor decide qué se guarda (`dominio.parse_marca`); esto solo sirve
 * para pintar al instante lo que se acaba de elegir y para saber qué botón de
 * la paleta corresponde a la marca actual. Si difieren, gana lo que conteste
 * el servidor.
 */
import type { ColaboradorDia } from '@/api/cliente'

export type Tipo =
  | 'vacio'
  | 'puesto'
  | 'entrenamiento'
  | 'cap'
  | 'kvp'
  | 'soporte'
  | 'portavoz'
  | 'ausente'
  | 'ausencia_justificada'
  | 'vacaciones'
  | 'turno_libre'
  | 'prestado'
  | 'no_laborable'

export interface MarcaLeida {
  tipo: Tipo
  puesto: number | null
  grupo: string
}

const CODIGOS: Record<string, Tipo> = {
  PV: 'portavoz',
  CAP: 'cap',
  KVP: 'kvp',
  S: 'soporte',
  A: 'ausente',
  AJ: 'ausencia_justificada',
  V: 'vacaciones',
  TL: 'turno_libre',
  P: 'prestado',
  '/': 'no_laborable',
}

const RE_PUESTO = /^\d+$/
const RE_ENTRENAMIENTO = /^E(\d{1,2})$/
const RE_PRESTADO = /^P(\d{3,4})$/

export const VACIA: MarcaLeida = { tipo: 'vacio', puesto: null, grupo: '' }

/** «5», «e9 », «p1120», «AJ»… Devuelve null si no es un código del formato. */
export function leerMarca(texto: string): MarcaLeida | null {
  const t = texto.trim().toUpperCase()
  if (!t) return VACIA
  const tipo = CODIGOS[t]
  if (tipo) return { tipo, puesto: null, grupo: '' }
  if (RE_PUESTO.test(t)) return { tipo: 'puesto', puesto: Number(t), grupo: '' }
  const e = RE_ENTRENAMIENTO.exec(t)
  if (e) return { tipo: 'entrenamiento', puesto: Number(e[1]), grupo: '' }
  const p = RE_PRESTADO.exec(t)
  if (p) return { tipo: 'prestado', puesto: null, grupo: p[1] ?? '' }
  return null
}

/** Lo que se escribiría en el papel. */
export function codigoDe(m: MarcaLeida): string {
  switch (m.tipo) {
    case 'vacio':
      return ''
    case 'puesto':
      return String(m.puesto)
    case 'entrenamiento':
      return `E${m.puesto}`
    case 'prestado':
      return m.grupo ? `P${m.grupo}` : 'P'
    default:
      return Object.keys(CODIGOS).find((k) => CODIGOS[k] === m.tipo) ?? ''
  }
}

// ----------------------------------------------------------- señalética

/** Un color = un significado, igual que app/src/ui/simbologia.py. */
export const FONDO_TIPO: Record<string, string> = {
  vacio: 'bg-white',
  puesto: 'bg-white',
  entrenamiento: 'bg-m-entrenamiento',
  portavoz: 'bg-m-portavoz',
  cap: 'bg-m-fuera',
  kvp: 'bg-m-fuera',
  soporte: 'bg-m-fuera',
  ausente: 'bg-m-ausente',
  ausencia_justificada: 'bg-m-justificada',
  vacaciones: 'bg-m-vacaciones',
  turno_libre: 'bg-m-libre',
  prestado: 'bg-m-prestado',
  no_laborable: 'bg-m-no-laborable',
}

export const BORDE_TIPO: Record<string, string> = {
  entrenamiento: 'border-m-entrenamiento-borde',
  portavoz: 'border-m-portavoz-borde',
  ausente: 'border-m-ausente-borde',
  prestado: 'border-m-prestado-borde',
}

export const FONDO_NIVEL: Record<number, string> = {
  0: 'bg-nivel-0',
  1: 'bg-nivel-1',
  2: 'bg-nivel-2',
  3: 'bg-nivel-3',
  4: 'bg-nivel-4',
}

/** Los códigos sin puesto, agrupados como en la paleta del escritorio (ley de Hick). */
export const GRUPOS_PALETA = [
  { titulo: 'Presente, sin puesto de la línea', codigos: ['PV', 'CAP', 'KVP', 'S'] },
  { titulo: 'No se presentó', codigos: ['A', 'AJ', 'V', 'TL', 'P'] },
] as const

// ------------------------------------------------------------ del día

/** Posición de cada cuadrante en el cubo: en el sentido de las manecillas del reloj. */
export const POSICION: Record<number, { fila: 0 | 1; col: 0 | 1 }> = {
  1: { fila: 0, col: 0 },
  2: { fila: 0, col: 1 },
  3: { fila: 1, col: 1 },
  4: { fila: 1, col: 0 },
}

export function cuadranteEn(fila: number, col: number): number {
  return fila === 0 ? (col === 0 ? 1 : 2) : col === 0 ? 4 : 3
}

export interface Ocupante {
  nombre: string
  esApoyo: boolean
}

/**
 * Puesto → quién ya es titular en ese cuadrante, y si viene de fuera.
 *
 * Un puesto ocupado no siempre está cerrado: dos del grupo en el mismo puesto
 * es imposible, pero alguien del grupo con un refuerzo de fuera al lado es lo
 * que pasa cuando la línea va apretada.
 */
export function ocupados(colaboradores: ColaboradorDia[], cuadrante: number, exceptoNc: string): Map<number, Ocupante> {
  const out = new Map<number, Ocupante>()
  for (const c of colaboradores) {
    if (c.nc === exceptoNc) continue
    const m = c.marcas.find((x) => x.cuadrante === cuadrante)
    if (m?.tipo === 'puesto' && RE_PUESTO.test(m.codigo)) {
      out.set(Number(m.codigo), { nombre: c.nombre, esApoyo: c.es_apoyo })
    }
  }
  return out
}
