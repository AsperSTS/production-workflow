import assert from 'node:assert/strict'
import { test } from 'node:test'
import { plural, titulo } from './texto.ts'

test('titulo escribe los nombres como el escritorio', () => {
  assert.equal(titulo('COLABORADOR DEMO 01'), 'Colaborador Demo 01')
  assert.equal(titulo('colaborador prueba a'), 'Colaborador Prueba A')
  assert.equal(titulo('MARTÍNEZ ÁNGELES JOSÉ'), 'Martínez Ángeles José')
  assert.equal(titulo("O'NEIL DE LA CRUZ"), "O'Neil De La Cruz")
  assert.equal(titulo(''), '')
})

test('plural elige la forma según el número', () => {
  assert.equal(plural(1, 'día', 'días'), 'día')
  assert.equal(plural(0, 'día', 'días'), 'días')
  assert.equal(plural(2, 'día', 'días'), 'días')
})
