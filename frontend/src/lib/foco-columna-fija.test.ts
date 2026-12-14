import assert from 'node:assert/strict'
import { test } from 'node:test'
import { desplazamientoNecesario } from './foco-columna-fija.ts'

test('una celda tapada por la columna fija pide desplazamiento', () => {
  // Contenedor en x=0, columna fija de 190 px: la celda en x=120 queda debajo.
  assert.equal(desplazamientoNecesario(120, 0, 190), 78)
})

test('una celda ya visible no se mueve', () => {
  assert.equal(desplazamientoNecesario(200, 0, 190), 0)
  assert.equal(desplazamientoNecesario(198, 0, 190), 0, 'justo en el margen')
})

test('cuenta el origen del contenedor', () => {
  assert.equal(desplazamientoNecesario(300, 216, 190), 114)
})
