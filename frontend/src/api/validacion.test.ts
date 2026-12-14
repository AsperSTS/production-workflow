import assert from 'node:assert/strict'
import test from 'node:test'
import createClient from 'openapi-fetch'
import datos from '../muestras/datos.json' with { type: 'json' }
import { ErrorContrato, validarContrato, validarDatos } from '@/api/validacion'
import type { paths } from '@/api/esquema'

test('los formatos sintéticos de la API cumplen el contrato runtime', () => {
  const muestras: [string, unknown][] = [
    ['/api/sesion', datos.usuario],
    ['/api/planta', datos.planta],
    ['/api/control/{mes}', datos.control],
    ['/api/admin/cuentas', datos.adminCuentas],
    ['/api/admin/tableros', datos.adminTableros],
    ['/api/tableros/{tablero_id}', datos.tablero],
    ['/api/tableros/{tablero_id}/inicio', datos.inicio],
    ['/api/tableros/{tablero_id}/matriz/{mes}', datos.matriz],
    ['/api/tableros/{tablero_id}/metas/{mes}', datos.metasFormato],
    ['/api/tableros/{tablero_id}/rutina/{mes}', datos.rutina],
    ['/api/tableros/{tablero_id}/cincos/{mes}', datos.cincos],
    ['/api/tableros/{tablero_id}/avisos/{anio}', datos.avisos],
    ['/api/tableros/{tablero_id}/auditoria/{anio}', datos.auditoria],
    ['/api/tableros/{tablero_id}/linea/{fecha}', datos.linea],
    ['/api/tableros/{tablero_id}/ajustes/plantilla', datos.ajustesPlantilla],
    ['/api/tableros/{tablero_id}/ajustes/puestos', datos.ajustesPuestos],
    ['/api/tableros/{tablero_id}/mes/{mes}', datos.mes],
  ]
  for (const [ruta, valor] of muestras) validarDatos(ruta, 'get', valor, 200)
  for (const dia of Object.values(datos.dias)) {
    validarDatos('/api/tableros/{tablero_id}/asistencia/{fecha}', 'get', dia, 200)
  }
})

test('la validación rechaza campos extra y tipos falsos antes de capturar', () => {
  const ruta = '/api/tableros/{tablero_id}/asistencia/{fecha}/{nc}/{cuadrante}'
  validarDatos(ruta, 'put', { codigo: '5', todo_el_dia: true })
  for (const valor of [
    { codigo: '5', todo_el_dia: 'false' },
    { codigo: '5', autorizado_por: '000001' },
    { codigo: '5', todo_el_dia: 1 },
  ]) assert.throws(() => validarDatos(ruta, 'put', valor), ErrorContrato)
})

test('una respuesta corrupta no llega al estado de la pantalla', () => {
  const ruta = '/api/tableros/{tablero_id}/inicio'
  assert.throws(() => validarDatos(ruta, 'get', { ...datos.inicio, extra: true }, 200), ErrorContrato)
  assert.throws(() => validarDatos(ruta, 'get', null, 200), ErrorContrato)
  assert.throws(() => validarDatos('/ruta-no-declarada', 'get', {}, 200), ErrorContrato)
})

test('fechas imposibles o escalares coercibles se rechazan', () => {
  const ruta = '/api/tableros/{tablero_id}/plantilla'
  const base = { nc: '410099', nombre: 'PERSONA PRUEBA', desde: '2026-10-09' }
  validarDatos(ruta, 'post', base)
  for (const desde of ['2026-02-30', '20261009', 20261009]) {
    assert.throws(() => validarDatos(ruta, 'post', { ...base, desde }), ErrorContrato)
  }
})

test('el middleware impide enviar una captura inválida', async () => {
  let llamadas = 0
  const cliente = createClient<paths>({ baseUrl: 'https://concept.invalid', fetch: async () => {
    llamadas += 1
    return new Response('{}')
  } })
  cliente.use(validarContrato)
  const cuerpo = { nc: '403069', pin: '3069', rol: 'ADMIN' }
  await assert.rejects(cliente.POST('/api/sesion', { body: cuerpo }), ErrorContrato)
  assert.equal(llamadas, 0)
})

test('el middleware acepta respuestas vacías y oculta datos corruptos', async () => {
  const cliente = createClient<paths>({ baseUrl: 'https://concept.invalid', fetch: async () =>
    new Response(null, { status: 204 }) })
  cliente.use(validarContrato)
  assert.equal((await cliente.DELETE('/api/sesion')).response.status, 204)
  const corrupto = createClient<paths>({ baseUrl: 'https://concept.invalid', fetch: async () =>
    new Response('{"pin":"123456","nc":17}', { headers: { 'Content-Type': 'application/json' } }) })
  corrupto.use(validarContrato)
  await assert.rejects(corrupto.GET('/api/sesion'), (error: unknown) => {
    assert.ok(error instanceof ErrorContrato)
    assert.equal(error.message.includes('123456'), false)
    return true
  })
})

test('las descargas CSV declaradas conservan su cuerpo', async () => {
  const cliente = createClient<paths>({ baseUrl: 'https://concept.invalid', fetch: async () =>
    new Response('NC;Nombre\n410099;PRUEBA', { headers: { 'Content-Type': 'text/csv' } }) })
  cliente.use(validarContrato)
  const respuesta = await cliente.GET('/api/admin/inventario.csv', { parseAs: 'text' })
  assert.equal(respuesta.data, 'NC;Nombre\n410099;PRUEBA')
})
