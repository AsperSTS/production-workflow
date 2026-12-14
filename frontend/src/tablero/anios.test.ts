import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import { aniosDisponibles, vecinos } from './anios.ts'

const meses = (...pares: [number, number][]) => pares.map(([anio, mes]) => ({ anio, mes }))

describe('años de un tablero', () => {
  it('salen de los meses, sin repetir y del más reciente al más antiguo', () => {
    assert.deepEqual(
      aniosDisponibles(meses([2027, 2], [2027, 1], [2026, 12], [2026, 11])),
      [2027, 2026],
    )
    assert.deepEqual(aniosDisponibles(meses([2026, 9], [2026, 8])), [2026], 'un solo año no se duplica')
    assert.deepEqual(aniosDisponibles([]), [])
  })
})

describe('moverse de año', () => {
  it('no se sale de lo que existe', () => {
    const anios = [2028, 2027, 2026]
    assert.deepEqual(vecinos(anios, 2027), { anterior: 2026, siguiente: 2028 })
    assert.deepEqual(vecinos(anios, 2028), { anterior: 2027, siguiente: undefined }, 'no hay años por venir')
    assert.deepEqual(vecinos(anios, 2026), { anterior: undefined, siguiente: 2027 }, 'ni antes del calendario')
  })

  it('un año que no está en la lista no ofrece vecinos', () => {
    assert.deepEqual(vecinos([2026], 2030), { anterior: undefined, siguiente: undefined })
  })
})
