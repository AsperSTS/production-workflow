import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { Tablero } from '@/api/cliente'
import { agruparTableros } from './agrupar.ts'

function tablero(grupo: string, regla: string, cc: string, gl = ''): Tablero {
  return {
    tablero_id: `${grupo}_${regla}`,
    etiqueta: '',
    grupo,
    regla,
    cc,
    uo: '',
    banda: '',
    gl,
    gs: '',
    activo: true,
  }
}

test('centro de costos, grupo y regla, en ese orden', () => {
  const centros = agruparTableros([
    tablero('4020', 'RG2_3T', '6332620'),
    tablero('2110', 'RG3_3T', '6332600'),
    tablero('1110', 'RG1_3T', '6332600'),
    tablero('2110', 'RG1_3T', '6332600', 'COLABORADOR DEMO 02'),
  ])
  assert.deepEqual(
    centros.map((c) => [c.cc, c.grupos.map((g) => [g.grupo, g.tableros.map((t) => t.regla)])]),
    [
      ['6332600', [['1110', ['RG1_3T']], ['2110', ['RG1_3T', 'RG3_3T']]]],
      ['6332620', [['4020', ['RG2_3T']]]],
    ],
    'los turnos de un mismo grupo quedan juntos y en orden',
  )
  assert.equal(centros[0]?.grupos[1]?.gl, 'COLABORADOR DEMO 02', 'el GL del grupo aunque falte en un turno')
})

test('los grupos se ordenan como números', () => {
  const centros = agruparTableros([tablero('990', 'RG1_3T', '1'), tablero('1110', 'RG1_3T', '1')])
  assert.deepEqual(
    centros[0]?.grupos.map((g) => g.grupo),
    ['990', '1110'],
  )
})
