/**
 * Fechas de captura.
 *
 * Un día del tablero es un día de calendario («2026-09-15»), no un instante. Se
 * maneja como texto ISO y solo se convierte a Date para darle formato, a
 * mediodía UTC, para que ningún huso horario lo mueva al día anterior.
 *
 * «Hoy» nunca sale del reloj de esta computadora: lo dice el servidor, que es
 * quien decide el candado con la hora de la planta.
 */

const RE_ISO = /^(\d{4})-(\d{2})-(\d{2})$/

function partes(iso: string): [number, number, number] | null {
  const m = RE_ISO.exec(iso)
  if (!m) return null
  return [Number(m[1]), Number(m[2]), Number(m[3])]
}

export function esFechaIso(texto: string): boolean {
  const p = partes(texto)
  if (!p) return false
  const [a, m, d] = p
  const f = new Date(Date.UTC(a, m - 1, d, 12))
  return f.getUTCFullYear() === a && f.getUTCMonth() === m - 1 && f.getUTCDate() === d
}

function aFecha(iso: string): Date {
  const p = partes(iso)
  if (!p) throw new RangeError(`Fecha inválida: ${iso}`)
  return new Date(Date.UTC(p[0], p[1] - 1, p[2], 12))
}

export function sumarDias(iso: string, dias: number): string {
  const f = aFecha(iso)
  f.setUTCDate(f.getUTCDate() + dias)
  return f.toISOString().slice(0, 10)
}

const fmtPartes = new Intl.DateTimeFormat('es-MX', {
  weekday: 'long',
  day: 'numeric',
  month: 'long',
  timeZone: 'UTC',
})
const fmtConAnio = new Intl.DateTimeFormat('es-MX', {
  day: 'numeric',
  month: 'long',
  year: 'numeric',
  timeZone: 'UTC',
})
const fmtCorta = new Intl.DateTimeFormat('es-MX', {
  day: 'numeric',
  month: 'short',
  timeZone: 'UTC',
})

function mayuscula(texto: string): string {
  return texto.charAt(0).toLocaleUpperCase('es-MX') + texto.slice(1)
}

/** «Martes 15 de septiembre», como lo escribe el tablero de escritorio. */
export function fechaLarga(iso: string): string {
  const p = Object.fromEntries(fmtPartes.formatToParts(aFecha(iso)).map((x) => [x.type, x.value]))
  return `${mayuscula(p.weekday ?? '')} ${p.day} de ${p.month}`
}

/** «15 de septiembre de 2026». */
export function fechaConAnio(iso: string): string {
  return fmtConAnio.format(aFecha(iso))
}

/** «15 sept». */
export function fechaCorta(iso: string): string {
  return fmtCorta.format(aFecha(iso))
}

const RE_MES = /^(\d{4})-(\d{2})$/

export function esMesIso(texto: string): boolean {
  const m = RE_MES.exec(texto)
  return Boolean(m) && Number(m?.[2]) >= 1 && Number(m?.[2]) <= 12
}

/** «2026-09-15» → «2026-09». */
export const mesDe = (iso: string): string => iso.slice(0, 7)

const fmtMes = new Intl.DateTimeFormat('es-MX', { month: 'long', year: 'numeric', timeZone: 'UTC' })

/** «Septiembre 2026», para el encabezado de un mes. */
export function nombreMes(mes: string): string {
  const p = RE_MES.exec(mes)
  if (!p) return mes
  const texto = fmtMes.format(new Date(Date.UTC(Number(p[1]), Number(p[2]) - 1, 15, 12)))
  return mayuscula(texto.replace(' de ', ' '))
}

const fmtSoloMes = new Intl.DateTimeFormat('es-MX', { month: 'long', timeZone: 'UTC' })

/** «Septiembre», cuando el año ya está dicho en otro sitio. */
export function soloMes(mes: number): string {
  return mayuscula(fmtSoloMes.format(new Date(Date.UTC(2000, mes - 1, 15, 12))))
}

const fmtHoraPlanta = new Intl.DateTimeFormat('es-MX', {
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
  timeZone: 'America/Mexico_City',
})

/** «10:42» en la hora de la planta, para decir cuándo se guardó algo. */
export function horaActualPlanta(): string {
  return fmtHoraPlanta.format(new Date())
}

/**
 * La hora de una marca de tiempo de la bitácora («2026-09-15T10:42:13.123456»,
 * ya en hora de la planta), y el día si no es el mismo que se está viendo.
 */
export function momento(ts: string, diaVisto: string): string {
  const dia = ts.slice(0, 10)
  const hora = ts.slice(11, 16)
  if (!esFechaIso(dia) || !/^\d{2}:\d{2}$/.test(hora)) return ts
  return dia === diaVisto ? hora : `${fechaCorta(dia)} ${hora}`
}
