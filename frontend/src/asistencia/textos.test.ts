import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { DiaAsistencia, Leyenda } from '@/api/cliente'
import { describir, estadoCandado, porQueAutorizar } from './textos.ts'

const leyenda = {
  marcas: [
    { codigo: 'A', tipo: 'ausente', nombre: 'Ausente', explicacion: 'No se presentó' },
    { codigo: 'PV', tipo: 'portavoz', nombre: 'Portavoz', explicacion: '' },
  ],
  niveles: [],
  nivel_minimo_titular: 2,
  nivel_tutor: 3,
} as unknown as Leyenda

test('describir usa lo del servidor y, si no hay, lo deduce', () => {
  assert.equal(describir({ codigo: '5', tipo: 'puesto', descripcion: 'Puesto 5' }, leyenda), 'Puesto 5')
  assert.equal(describir({ codigo: '5', tipo: 'puesto', descripcion: '' }, leyenda), 'Puesto 5')
  assert.equal(describir({ codigo: 'E9', tipo: 'entrenamiento', descripcion: '' }, leyenda), 'Entrenamiento en puesto 9')
  assert.equal(describir({ codigo: 'P1120', tipo: 'prestado', descripcion: '' }, leyenda), 'Prestado al grupo 1120')
  assert.equal(describir({ codigo: 'A', tipo: 'ausente', descripcion: '' }, leyenda), 'Ausente')
  assert.equal(describir({ codigo: '', tipo: 'vacio', descripcion: '' }, leyenda), '')
})

const dia = (extra: Partial<DiaAsistencia>): DiaAsistencia =>
  ({
    editable: true,
    permiso: '',
    candado: { bloqueado: false, dias: 0, dias_gracia: 7 },
    ...extra,
  }) as DiaAsistencia

test('el candado se explica antes de chocar con él', () => {
  assert.equal(estadoCandado(dia({})), null, 'el día en curso no avisa nada')
  assert.equal(estadoCandado(dia({ editable: false, candado: { bloqueado: true, dias: 9, dias_gracia: 7 } })), null)

  const enGracia = estadoCandado(dia({ candado: { bloqueado: true, dias: 1, dias_gracia: 7 } }))
  assert.equal(enGracia?.tono, 'advertencia')
  assert.ok(enGracia?.texto.includes('lo que ya tiene marca, no'))

  const cerrado = estadoCandado(dia({ candado: { bloqueado: true, dias: 9, dias_gracia: 7 } }))
  assert.equal(cerrado?.tono, 'peligro')
  assert.ok(cerrado?.texto.includes('autorización'))

  const autorizado = estadoCandado(
    dia({ permiso: 'Lider De Grupo (GL)', candado: { bloqueado: true, dias: 9, dias_gracia: 7 } }),
  )
  assert.equal(autorizado?.tono, 'exito')
  assert.ok(autorizado?.texto.includes('Lider De Grupo (GL)'))
})

test('porQueAutorizar distingue el hueco tardío del cambio de lo escrito', () => {
  const vacia = porQueAutorizar(dia({ candado: { bloqueado: true, dias: 9, dias_gracia: 7 } }), false)
  assert.ok(vacia.includes('quedó en blanco hace 9 días'))
  assert.ok(vacia.includes('7 días'))

  const ocupada = porQueAutorizar(dia({ candado: { bloqueado: true, dias: 1, dias_gracia: 7 } }), true)
  assert.ok(ocupada.includes('se capturó hace un día'))
  assert.ok(ocupada.includes('no se cambia solo'))
})
