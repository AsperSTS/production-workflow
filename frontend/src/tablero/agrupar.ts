import type { Tablero } from '@/api/cliente'

export type GrupoDeTableros = { grupo: string; banda: string; gl: string; tableros: Tablero[] }
export type CentroDeCostos = { cc: string; uo: string; grupos: GrupoDeTableros[] }

const numerico = new Intl.Collator('es-MX', { numeric: true })

/**
 * Los tableros como se organizan en la planta: centro de costos → grupo →
 * regla de trabajo. Es lo que relaciona todo: un GL ve los turnos de sus
 * grupos juntos y un gerente sus centros de costos, en vez de una lista plana
 * donde el turno 1 y el 3 de un mismo grupo quedan separados.
 */
export function agruparTableros(tableros: Tablero[]): CentroDeCostos[] {
  const porCc = new Map<string, CentroDeCostos>()
  for (const t of tableros) {
    const cc = t.cc || 'Sin centro de costos'
    let centro = porCc.get(cc)
    if (!centro) {
      centro = { cc, uo: t.uo, grupos: [] }
      porCc.set(cc, centro)
    }
    let grupo = centro.grupos.find((g) => g.grupo === t.grupo)
    if (!grupo) {
      grupo = { grupo: t.grupo, banda: t.banda, gl: t.gl, tableros: [] }
      centro.grupos.push(grupo)
    }
    grupo.tableros.push(t)
    // El GL y la banda del grupo: los del primer tablero que los tenga.
    grupo.banda ||= t.banda
    grupo.gl ||= t.gl
  }
  const centros = [...porCc.values()].sort((a, b) => numerico.compare(a.cc, b.cc))
  for (const c of centros) {
    c.grupos.sort((a, b) => numerico.compare(a.grupo, b.grupo))
    for (const g of c.grupos) g.tableros.sort((a, b) => numerico.compare(a.regla, b.regla))
  }
  return centros
}
