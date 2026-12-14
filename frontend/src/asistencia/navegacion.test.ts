import assert from 'node:assert/strict'
import { test } from 'node:test'
import { moverFoco } from './navegacion.ts'

test('las flechas respetan los extremos y cruzan entre colaboradores', () => {
  assert.equal(moverFoco(0, 1, 'ArrowUp', 2), null)
  assert.equal(moverFoco(1, 3, 'ArrowDown', 2), null)
  assert.equal(moverFoco(0, 1, 'ArrowLeft', 2), null)
  assert.equal(moverFoco(0, 2, 'ArrowRight', 2), null)
  assert.deepEqual(moverFoco(0, 4, 'ArrowDown', 2), [1, 1])
  assert.deepEqual(moverFoco(1, 2, 'ArrowUp', 2), [0, 3])
})

test('Inicio y Fin usan la fila visual; Control recorre toda la rejilla', () => {
  assert.deepEqual(moverFoco(1, 2, 'Home', 3), [1, 1])
  assert.deepEqual(moverFoco(1, 4, 'End', 3), [1, 3])
  assert.deepEqual(moverFoco(1, 3, 'Home', 3, true), [0, 1])
  assert.deepEqual(moverFoco(1, 1, 'End', 3, true), [2, 3])
})

test('plantillas vacías, celdas inválidas y teclas ajenas no producen destinos', () => {
  assert.equal(moverFoco(0, 1, 'Home', 0), null)
  assert.equal(moverFoco(-1, 1, 'Home', 2), null)
  assert.equal(moverFoco(2, 1, 'End', 2), null)
  assert.equal(moverFoco(0, 5, 'End', 2), null)
  assert.equal(moverFoco(0, 1, 'Tab', 2), null)
  assert.deepEqual(moverFoco(0, 1, 'End', 1, true), [0, 3])
})
