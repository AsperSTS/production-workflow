import assert from 'node:assert/strict'
import { test } from 'node:test'
import { claseDe, ESTADOS, simboloDe, textoDe } from './estados.ts'

test('cada estado del formato de metas lleva símbolo, no solo color', () => {
  assert.deepEqual(
    ESTADOS.map((e) => e.simbolo),
    ['✓', '✗', '╱'],
  )
  assert.equal(simboloDe('cumplida'), '✓')
  assert.equal(simboloDe('no_cumplida'), '✗')
  assert.equal(simboloDe('no_laborable'), '╱')
  assert.equal(simboloDe(''), '', 'sin registrar no dibuja nada')
})

test('los colores salen de los tokens, no de valores sueltos', () => {
  assert.ok(claseDe('cumplida').includes('bg-meta-cumplida'))
  assert.ok(claseDe('no_cumplida').includes('bg-meta-no-cumplida'))
  assert.ok(claseDe('').includes('bg-surface'))
  assert.equal(textoDe(''), 'Sin registrar')
  assert.equal(textoDe('cumplida'), 'Meta cumplida')
})
