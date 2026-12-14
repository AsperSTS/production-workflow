import assert from 'node:assert/strict'
import { test } from 'node:test'
import { ventanaFilas } from './ventana.ts'

test('ventana vacía no genera filas ni espacios', () => {
  assert.deepEqual(ventanaFilas([], 100, 300), { desde: 0, hasta: 0, antes: 0, despues: 0, total: 0 })
})
test('solo monta las filas visibles y el margen, sin incluir una fila que empieza fuera', () => {
  const v = ventanaFilas(Array(100).fill(80), 640, 320, 2)
  assert.deepEqual(v, { desde: 6, hasta: 14, antes: 480, despues: 6880, total: 8000 })
})
test('las alturas variables conservan las posiciones y el último borde', () => {
  assert.deepEqual(ventanaFilas([20, 40, 100, 40], 70, 10, 0),
    { desde: 2, hasta: 3, antes: 60, despues: 40, total: 200 })
  assert.equal(ventanaFilas([20, 40, 100, 40], 200, 100, 0).hasta, 4)
})
test('desplazamientos extremos y dimensiones inválidas mantienen un rango válido', () => {
  const alturas = [0, Number.NaN, -20, 40]
  const v = ventanaFilas(alturas, Number.NaN, -1, 0)
  assert.equal(v.total, 280)
  assert.equal(v.desde, 0)
  assert.equal(v.hasta, 1)
  assert.equal(ventanaFilas(alturas, 9999, 0, 0).desde, 3)
  assert.equal(ventanaFilas([40], -99, 500).hasta, 1)
})
test('el foco distante sigue montado al desplazar la ventana', () => {
  const alturas = Array(100).fill(80)
  assert.equal(ventanaFilas(alturas, 6400, 320, 2, 4).desde, 4)
  assert.equal(ventanaFilas(alturas, 0, 320, 2, 99).hasta, 100)
  assert.equal(ventanaFilas(alturas, 6400, 320, 2, -1).desde, 78)
})
