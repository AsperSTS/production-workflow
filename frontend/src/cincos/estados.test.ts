import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import {
  cierraDia5S,
  claseBarra,
  clasePorcentaje,
  contenidoCasilla,
  lecturaCasilla,
  RESULTADOS,
  simbolo5S,
} from './estados.ts'

describe('señalética de 5S', () => {
  it('cada resultado tiene símbolo propio', () => {
    const simbolos = RESULTADOS.map((r) => r.simbolo)
    assert.equal(new Set(simbolos).size, simbolos.length, 'en blanco y negro se distinguen por el símbolo')
    assert.equal(simbolo5S(''), '', 'sin revisar no pinta nada')
  })

  it('solo el día no laborable y el portavoz ausente cierran el día', () => {
    assert.deepEqual(
      RESULTADOS.filter((r) => r.cierraDia).map((r) => r.estado),
      ['no_laborable', 'sin_portavoz'],
    )
    assert.equal(cierraDia5S('contramedida'), false)
  })

  it('los tres sabores de revisado cuentan en el porcentaje, los demás no', () => {
    assert.deepEqual(
      RESULTADOS.filter((r) => r.aplicable).map((r) => r.estado),
      ['ok', 'contramedida', 'resuelto'],
      'el denominador son los puntos que sí se revisaron',
    )
  })
})

describe('casilla de un punto', () => {
  it('el número de la contramedida sustituye al símbolo', () => {
    assert.equal(contenidoCasilla('contramedida', 7), '7')
    assert.equal(contenidoCasilla('contramedida', null), '!', 'sin número, el aviso de que falta')
    assert.equal(contenidoCasilla('resuelto', 7), '✗', 'lo resuelto en el momento no arrastra números')
  })

  it('se lee lo que falta, no solo el estado', () => {
    assert.equal(lecturaCasilla('contramedida', null), 'No cumple, falta abrir la contramedida')
    assert.equal(lecturaCasilla('contramedida', 4), 'No cumple, contramedida 4')
    assert.equal(lecturaCasilla('', null), 'Sin revisar')
  })
})

describe('hoja de resultados', () => {
  it('90 % es el objetivo y por debajo de 80 % se revisa', () => {
    assert.equal(clasePorcentaje(100), 'text-success')
    assert.equal(clasePorcentaje(90), 'text-success')
    assert.equal(clasePorcentaje(89.9), 'text-warning')
    assert.equal(clasePorcentaje(79.9), 'text-danger')
    assert.equal(claseBarra(95), 'bg-success')
  })

  it('un día sin revisar no es un cero', () => {
    assert.equal(clasePorcentaje(null), 'text-fg-muted')
    assert.equal(claseBarra(null), 'bg-surface-muted')
    assert.notEqual(clasePorcentaje(null), clasePorcentaje(0), 'un hueco no se pinta como un mal día')
  })
})
