import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { PendienteInicio } from '@/api/cliente'
import { agrupar } from './pendientes.ts'

function pendiente(tipo: PendienteInicio['tipo'], periodo: string, tono: PendienteInicio['tono']): PendienteInicio {
  return {
    tipo,
    formato: 'x',
    texto: `${tipo} ${periodo}`,
    tono,
    destino: tipo.startsWith('dia') ? 'asistencia' : 'metas',
    periodo,
    formato_cm: '',
    dia: tipo.startsWith('dia') ? periodo : null,
    faltan: tipo === 'dia_a_medias' ? 3 : 0,
  }
}

test('los días van juntos y lo demás, un renglón por cosa', () => {
  const grupos = agrupar([
    pendiente('dia_vacio', '2026-09-01', 'urgente'),
    pendiente('dia_vacio', '2026-09-02', 'urgente'),
    pendiente('cm_vencida', '2026', 'urgente'),
    pendiente('dia_vacio', '2026-09-04', 'urgente'),
    pendiente('dia_a_medias', '2026-09-03', 'atencion'),
    pendiente('metas', '2026-09', 'atencion'),
  ])
  assert.deepEqual(
    grupos.map((g) => (g.clase === 'dias' ? `${g.tipo}:${g.items.length}` : g.item.tipo)),
    ['dia_vacio:3', 'cm_vencida', 'dia_a_medias:1', 'metas'],
    'cada grupo ocupa el sitio de su primer día: el orden del servidor se respeta',
  )
})

test('sin días no hay grupos vacíos', () => {
  const grupos = agrupar([pendiente('metas', '2026-09', 'atencion')])
  assert.equal(grupos.length, 1)
  assert.equal(grupos[0]?.clase, 'renglon')
  assert.deepEqual(agrupar([]), [])
})
