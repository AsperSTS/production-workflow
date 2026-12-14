import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { ColaboradorDia } from '@/api/cliente'
import { codigoDe, cuadranteEn, leerMarca, ocupados, POSICION } from './marcas.ts'

// Lo mismo que hace `dominio.parse_marca` en el servidor. Si esto se separa,
// la celda se pinta de un color y se guarda de otro.
test('leerMarca acepta lo que se escribe en el papel', () => {
  assert.deepEqual(leerMarca('5'), { tipo: 'puesto', puesto: 5, grupo: '' })
  assert.deepEqual(leerMarca('10'), { tipo: 'puesto', puesto: 10, grupo: '' })
  assert.deepEqual(leerMarca('e9'), { tipo: 'entrenamiento', puesto: 9, grupo: '' })
  assert.deepEqual(leerMarca(' E9 '), { tipo: 'entrenamiento', puesto: 9, grupo: '' })
  assert.deepEqual(leerMarca('p1120'), { tipo: 'prestado', puesto: null, grupo: '1120' })
  assert.equal(leerMarca('PV')?.tipo, 'portavoz')
  assert.equal(leerMarca('aj')?.tipo, 'ausencia_justificada')
  assert.equal(leerMarca('/')?.tipo, 'no_laborable')
  assert.equal(leerMarca('P')?.tipo, 'prestado')
  assert.equal(leerMarca('P')?.grupo, '', 'un préstamo sin grupo se completa después')
  assert.equal(leerMarca('')?.tipo, 'vacio')
})

test('leerMarca rechaza lo que no es del formato', () => {
  for (const basura of ['XYZ', 'E', 'E123', 'P12', 'P12345', '5A', '-1']) {
    assert.equal(leerMarca(basura), null, basura)
  }
})

test('codigoDe devuelve lo que se guarda', () => {
  for (const codigo of ['5', 'E9', 'P1120', 'PV', 'AJ', '/', '']) {
    assert.equal(codigoDe(leerMarca(codigo)!), codigo, codigo)
  }
})

test('el cubo gira en el sentido de las manecillas del reloj', () => {
  assert.deepEqual(POSICION[1], { fila: 0, col: 0 })
  assert.deepEqual(POSICION[2], { fila: 0, col: 1 })
  assert.deepEqual(POSICION[3], { fila: 1, col: 1 })
  assert.deepEqual(POSICION[4], { fila: 1, col: 0 })
  for (const q of [1, 2, 3, 4]) {
    const p = POSICION[q]!
    assert.equal(cuadranteEn(p.fila, p.col), q)
  }
})

function persona(nc: string, codigos: string[], esApoyo = false): ColaboradorDia {
  return {
    nc,
    nombre: `PRUEBA ${nc}`,
    letra: 'A',
    es_gs: false,
    es_apoyo: esApoyo,
    origen: '',
    niveles: [],
    marcas: codigos.map((codigo, i) => ({
      cuadrante: i + 1,
      codigo,
      tipo: leerMarca(codigo)?.tipo ?? 'vacio',
      descripcion: '',
      requiere_autorizacion: false,
      capturado_por: '',
      capturado_en: '',
      autorizado_por: '',
    })),
  }
}

test('ocupados dice quién es titular de cada puesto en ese cuadrante', () => {
  const gente = [
    persona('1', ['5', '5', '1', '1']),
    persona('2', ['E5', 'E5', 'E5', 'E5']),
    persona('3', ['7', '7', '7', '7'], true),
  ]
  const enC1 = ocupados(gente, 1, '9')
  assert.equal(enC1.get(5)?.nombre, 'PRUEBA 1')
  assert.equal(enC1.get(7)?.esApoyo, true)
  assert.ok(!enC1.has(1), 'en C1 nadie tiene el puesto 1')
  assert.ok(!ocupados(gente, 1, '1').has(5), 'a uno mismo no se cuenta')
  assert.equal(ocupados(gente, 3, '9').get(1)?.nombre, 'PRUEBA 1')
})
