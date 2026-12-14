import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import { cierraDia, claseTotal, contenidoCelda, lecturaCelda, RESULTADOS, simboloRutina } from './estados.ts'

describe('señalética de rutina', () => {
  it('cada resultado tiene símbolo propio', () => {
    const simbolos = RESULTADOS.map((r) => r.simbolo)
    assert.equal(new Set(simbolos).size, simbolos.length, 'en blanco y negro se distinguen por el símbolo')
    assert.equal(simboloRutina(''), '', 'sin evaluar no pinta nada')
  })

  it('solo el día no laborable y el portavoz ausente cierran el día', () => {
    assert.deepEqual(
      RESULTADOS.filter((r) => r.cierraDia).map((r) => r.estado),
      ['no_laborable', 'sin_portavoz'],
    )
    assert.equal(cierraDia('no_conforme'), false)
    assert.equal(cierraDia(''), false)
  })
})

describe('celda de un punto', () => {
  it('el número de la contramedida sustituye al símbolo', () => {
    assert.equal(contenidoCelda('no_conforme', 12), '12')
    assert.equal(contenidoCelda('no_conforme', null), '!', 'sin número, el aviso de que falta')
    assert.equal(contenidoCelda('conforme', 12), '✓', 'un punto conforme no arrastra números viejos')
  })

  it('se lee lo que falta, no solo el estado', () => {
    assert.equal(lecturaCelda('no_conforme', null), 'No conforme, falta abrir la contramedida')
    assert.equal(lecturaCelda('no_conforme', 3), 'No conforme, contramedida 3')
    assert.equal(lecturaCelda('', null), 'Sin evaluar')
  })
})

describe('total del día', () => {
  it('siete de ocho es el mínimo que se da por bueno', () => {
    assert.equal(claseTotal(8), 'bg-success-bg')
    assert.equal(claseTotal(7), 'bg-success-bg')
    assert.equal(claseTotal(6), 'bg-warning-bg')
    assert.equal(claseTotal(5), 'bg-danger-bg')
    assert.equal(claseTotal(null), '', 'un día cerrado o sin evaluar no se pinta')
  })
})
