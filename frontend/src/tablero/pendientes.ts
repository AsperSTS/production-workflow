import type { PendienteInicio } from '@/api/cliente'

type TipoDia = 'dia_vacio' | 'dia_a_medias'
export type Grupo =
  | { clase: 'dias'; tipo: TipoDia; tono: PendienteInicio['tono']; items: PendienteInicio[] }
  | { clase: 'renglon'; item: PendienteInicio }

const esDia = (t: PendienteInicio['tipo']): t is TipoDia => t === 'dia_vacio' || t === 'dia_a_medias'

/**
 * Los días de asistencia van juntos, como fechas; lo demás, un renglón por
 * cosa. Dieciséis renglones de «El 3/09 no tiene ninguna marca» esconden lo
 * único que importa, que son dieciséis. El orden del servidor (lo urgente
 * arriba) se conserva: cada grupo ocupa el sitio de su primer día.
 */
export function agrupar(pendientes: PendienteInicio[]): Grupo[] {
  const grupos: Grupo[] = []
  const porTipo = new Map<TipoDia, PendienteInicio[]>()
  for (const p of pendientes) {
    if (!esDia(p.tipo)) {
      grupos.push({ clase: 'renglon', item: p })
      continue
    }
    const lista = porTipo.get(p.tipo)
    if (lista) {
      lista.push(p)
      continue
    }
    const nueva = [p]
    porTipo.set(p.tipo, nueva)
    grupos.push({ clase: 'dias', tipo: p.tipo, tono: p.tono, items: nueva })
  }
  return grupos
}
