import assert from 'node:assert/strict'
import { test } from 'node:test'
import {
  esFechaIso,
  esMesIso,
  fechaConAnio,
  fechaCorta,
  fechaLarga,
  mesDe,
  momento,
  nombreMes,
  sumarDias,
  soloMes,
} from './fechas.ts'

test('esFechaIso solo acepta días que existen', () => {
  assert.ok(esFechaIso('2026-09-15'))
  assert.ok(esFechaIso('2024-02-29'))
  assert.ok(!esFechaIso('2026-02-30'))
  assert.ok(!esFechaIso('2026-13-01'))
  assert.ok(!esFechaIso('2026-9-1'))
  assert.ok(!esFechaIso('mañana'))
})

test('sumarDias cruza meses y años sin moverse de huso', () => {
  assert.equal(sumarDias('2026-09-15', 1), '2026-09-16')
  assert.equal(sumarDias('2026-09-01', -1), '2026-08-31')
  assert.equal(sumarDias('2026-12-31', 1), '2027-01-01')
  // Cambio de horario en México: el día siguiente sigue siendo el día siguiente.
  assert.equal(sumarDias('2026-10-25', 1), '2026-10-26')
})

test('los formatos largos son los del tablero de papel', () => {
  assert.equal(fechaLarga('2026-09-15'), 'Martes 15 de septiembre')
  assert.equal(fechaConAnio('2026-09-15'), '15 de septiembre de 2026')
  assert.equal(nombreMes('2026-09'), 'Septiembre 2026')
  assert.ok(fechaCorta('2026-09-15').startsWith('15'))
})

test('momento enseña la hora, y el día solo si es otro', () => {
  assert.equal(momento('2026-09-15T10:42:13.123456', '2026-09-15'), '10:42')
  assert.ok(momento('2026-09-15T10:42:13', '2026-09-14').includes('10:42'))
  assert.ok(momento('2026-09-15T10:42:13', '2026-09-14').startsWith('15'))
  assert.equal(momento('vaya cosa', '2026-09-15'), 'vaya cosa')
})

test('el mes se saca del día y se valida', () => {
  assert.equal(mesDe('2026-09-15'), '2026-09')
  assert.ok(esMesIso('2026-09'))
  assert.ok(!esMesIso('2026-00'))
  assert.ok(!esMesIso('2026-13'))
  assert.ok(!esMesIso('2026-9'))
})

test('soloMes da el nombre sin el año, para cuando el año ya está dicho', () => {
  assert.equal(soloMes(1), 'Enero')
  assert.equal(soloMes(9), 'Septiembre')
  assert.equal(soloMes(12), 'Diciembre')
})
