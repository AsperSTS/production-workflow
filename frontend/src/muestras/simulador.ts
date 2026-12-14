/**
 * Modo muestras: la interfaz entera contra una API simulada en el navegador.
 *
 * SOLO EN DESARROLLO. `main.tsx` lo carga detrás de `import.meta.env.DEV`, así
 * que ni este archivo ni `datos.json` llegan a la compilación de producción.
 *
 * Para qué: revisar pantallas y flujos (paleta, candado, hallazgos) sin sesión
 * real y sin teclear un PIN. Las respuestas de partida son las de la API de
 * verdad sobre la semilla sintética (`api/tests/muestras_frontend.py`); las
 * escrituras se aplican en memoria y se pierden al recargar.
 *
 *     http://127.0.0.1:5173/muestras        entra
 *     «Cerrar sesión» en el menú              sale
 */
import type { Middleware } from 'openapi-fetch'
import type {
  Auditoria,
  AvisoCambio,
  BloqueDiario,
  Colaborador,
  Contramedida,
  DiaAsistencia,
  FormatoCincoS,
  FormatoRutina,
  FormatoMetas,
  Linea,
  ListaAvisosCambio,
  ListaContramedidas,
  Matriz,
  MesAsistencia,
  Control,
  Cuentas,
  Planta,
  PlantillaAjustes,
  PuestosAjustes,
  TablerosAdministrados,
  NivelPuesto,
} from '@/api/cliente'
import { codigoDe, leerMarca } from '@/asistencia/marcas'
import datos from './datos.json'

const BANDERA = 'tableros:muestras'
const COMO = 'tableros:muestras:como'
const LATENCIA_MS = 180

export const modoMuestrasActivo = () => sessionStorage.getItem(BANDERA) === '1'

const dias = new Map<string, DiaAsistencia>(Object.entries(datos.dias as Record<string, DiaAsistencia>))
const plantilla = dias.get(datos.generado)
const matriz = structuredClone(datos.matriz) as Matriz
const historial = datos.mes as MesAsistencia
const metas = structuredClone(datos.metasFormato) as FormatoMetas
const listaMetas = structuredClone(datos.contramedidas) as ListaContramedidas
const rutina = structuredClone(datos.rutina) as FormatoRutina
const listaRutina = structuredClone(datos.contramedidasRutina) as ListaContramedidas
const cincos = structuredClone(datos.cincos) as FormatoCincoS
const listaCincos = structuredClone(datos.contramedidasCincos) as ListaContramedidas
const avisos = structuredClone(datos.avisos) as ListaAvisosCambio
const auditoria = datos.auditoria as Auditoria
const linea = datos.linea as Linea
const planta = structuredClone(datos.planta) as Planta
const control = datos.control as Control
const adminCuentas = structuredClone(datos.adminCuentas) as Cuentas
// La muestra pide el panel con la cuenta de líder, pero la sesión que se
// enseña es la del portavoz: sin esto, la lista diría que uno puede
// administrarse a sí mismo, cosa que la API real no deja nunca.
for (const c of adminCuentas.cuentas) {
  if (c.nc === datos.usuario.nc) c.administrable = false
}
const adminTableros = datos.adminTableros as TablerosAdministrados
const ajustesPlantilla = structuredClone(datos.ajustesPlantilla) as PlantillaAjustes
const ajustesPuestos = structuredClone(datos.ajustesPuestos) as PuestosAjustes

function diaDe(fecha: string): DiaAsistencia | null {
  const guardado = dias.get(fecha)
  if (guardado) return guardado
  if (!plantilla) return null
  // Un día sin muestra: la misma plantilla, en blanco.
  const nuevo: DiaAsistencia = {
    ...structuredClone(plantilla),
    fecha,
    alertas: [],
    capturados: 0,
    permiso: '',
    candado: { ...plantilla.candado, bloqueado: fecha < datos.generado, dias: diasEntre(fecha, datos.generado) },
  }
  for (const c of nuevo.colaboradores) {
    c.marcas = c.marcas.map((m) => ({ ...m, codigo: '', tipo: 'vacio', descripcion: '', capturado_por: '', capturado_en: '', autorizado_por: '', requiere_autorizacion: false }))
  }
  dias.set(fecha, nuevo)
  return nuevo
}

function diasEntre(desde: string, hasta: string): number {
  return Math.round((Date.parse(`${hasta}T12:00:00Z`) - Date.parse(`${desde}T12:00:00Z`)) / 86_400_000)
}

function json(cuerpo: unknown, estado = 200): Response {
  return new Response(estado === 204 ? null : JSON.stringify(cuerpo), {
    status: estado,
    headers: { 'Content-Type': 'application/json' },
  })
}

const error = (estado: number, detail: unknown) => json({ detail }, estado)

function recontar(dia: DiaAsistencia): void {
  dia.capturados = dia.colaboradores.reduce((n, c) => n + c.marcas.filter((m) => m.codigo).length, 0)
}

function ahora(): string {
  const d = new Date()
  const p = (n: number) => String(n).padStart(2, '0')
  return `${datos.generado}T${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`
}

async function responder(request: Request): Promise<Response | undefined> {
  const url = new URL(request.url)
  const ruta = url.pathname
  const metodo = request.method
  const partes = ruta.split('/').filter(Boolean) // api, tableros, id, asistencia, fecha, nc, q

  if (ruta === '/api/sesion') {
    if (metodo === 'GET') return json(comoGerente() ? datos.usuarioGerente : datos.usuario)
    if (metodo === 'DELETE') {
      sessionStorage.removeItem(BANDERA)
      sessionStorage.removeItem(COMO)
      return json(null, 204)
    }
    return error(401, 'En modo muestras no se entra con PIN. Abre /muestras.')
  }
  if (ruta === '/api/tableros') return json(comoGerente() ? datos.tablerosGerente : [datos.tablero])
  if (ruta === '/api/leyenda') return json(datos.leyenda)
  if (ruta === '/api/grupos') return json(datos.grupos)
  if (ruta === '/api/turnos') return json(datos.turnos)
  if (ruta.startsWith('/api/planta')) return plantaResponde(ruta, metodo, await cuerpoDe(request))
  if (ruta.startsWith('/api/control')) return json(control)
  if (ruta.startsWith('/api/admin')) return adminResponde(ruta, metodo, await cuerpoDe(request))
  if (partes[1] !== 'tableros' || partes[2] !== datos.tablero.tablero_id) {
    return error(404, 'Ese tablero no existe o no es tuyo.')
  }
  if (partes.length === 3) return json(datos.tablero)
  if (partes[3] === 'presencia') {
    return metodo === 'DELETE' ? json(null, 204) : json({ solo_lectura: false, aviso: '', tambien_dentro: [] })
  }
  if (partes[3] === 'autorizadores') return json(datos.autorizadores)
  if (partes[3] === 'inicio') return json(datos.inicio)

  if (partes[3] === 'matriz') return matrizResponde(partes.slice(5), metodo, await cuerpoDe(request))
  if (partes[3] === 'metas') return metasResponde(partes.slice(5), await cuerpoDe(request))
  if (partes[3] === 'rutina') return rutinaResponde(partes.slice(5), await cuerpoDe(request))
  if (partes[3] === 'cincos') return cincosResponde(partes.slice(5), await cuerpoDe(request))
  if (partes[3] === 'avisos') return avisosResponde(partes.slice(5), metodo, await cuerpoDe(request))
  if (partes[3] === 'auditoria') return auditoriaResponde(url, partes.at(-1) === 'csv')
  if (partes[3] === 'linea') return lineaResponde(partes.slice(4), metodo, url)
  if (partes[3] === 'ajustes') return ajustesResponde(partes.slice(4), metodo, await cuerpoDe(request))
  if (partes[3] === 'contramedidas') {
    return contramedidasResponde(partes.slice(5), metodo, await cuerpoDe(request), url)
  }
  if (partes[3] === 'mes') return json(historial)
  if (partes[3] === 'plantilla') {
    if (partes[4] === 'opciones') return json(datos.opciones)
    if (metodo === 'POST') return json(agregarPersona(await cuerpoDe(request)), 201)
    return json(matriz.equipo.map(aColaborador))
  }

  const dia = partes[3] === 'asistencia' && partes[4] ? diaDe(partes[4]) : null
  if (!dia) return error(404, 'No hay muestra para esa ruta.')

  if (metodo === 'GET') return json(dia)

  if (partes[5] === 'autorizacion') {
    const firma = 'Lider De Grupo Prueba (GL)'
    dia.permiso = firma
    for (const c of dia.colaboradores) for (const m of c.marcas) m.requiere_autorizacion = false
    return json({ firma })
  }

  if (partes[5] === 'no-laborable') {
    if (dia.candado.bloqueado && !dia.permiso && dia.capturados) {
      return error(403, { codigo: 'requiere_autorizacion', mensaje: 'Este día ya tenía información y está cerrado.' })
    }
    for (const c of dia.colaboradores) {
      c.marcas = c.marcas.map((m) => ({ ...m, codigo: '/', tipo: 'no_laborable', descripcion: 'Día no laborable', capturado_por: 'COLABORADOR DEMO 01', capturado_en: ahora(), autorizado_por: dia.permiso }))
    }
    dia.alertas = []
    recontar(dia)
    return json(dia)
  }

  // PUT /api/tableros/{id}/asistencia/{fecha}/{nc}/{cuadrante}
  const persona = dia.colaboradores.find((c) => c.nc === partes[5])
  const q = Number(partes[6])
  if (!persona || !(q >= 1 && q <= 4)) return error(404, 'Esa persona no está en la plantilla de ese día.')
  const cuerpo = (await request.clone().json()) as { codigo: string; todo_el_dia: boolean }
  const leida = leerMarca(cuerpo.codigo)
  if (!leida) return error(422, `«${cuerpo.codigo}» no es un código del formato.`)
  const cuadrantes = cuerpo.todo_el_dia ? [1, 2, 3, 4] : [q]
  if (cuadrantes.some((x) => persona.marcas[x - 1]?.requiere_autorizacion)) {
    return error(403, {
      codigo: 'requiere_autorizacion',
      mensaje: 'Este cuadrante ya tenía información y se capturó hace un día.\n\nLo que ya se registró no se cambia solo.',
    })
  }
  const codigo = codigoDe(leida)
  const nombre = leyendaNombre(leida.tipo)
  persona.marcas = persona.marcas.map((m) =>
    cuadrantes.includes(m.cuadrante)
      ? {
          ...m,
          codigo,
          tipo: leida.tipo,
          descripcion:
            leida.tipo === 'puesto'
              ? `Puesto ${codigo}`
              : leida.tipo === 'entrenamiento'
                ? `Entrenamiento en puesto ${leida.puesto}`
                : leida.tipo === 'prestado'
                  ? `Prestado al grupo ${leida.grupo}`
                  : nombre,
          capturado_por: codigo ? 'COLABORADOR DEMO 01' : '',
          capturado_en: codigo ? ahora() : '',
          autorizado_por: codigo ? dia.permiso : '',
        }
      : m,
  )
  recontar(dia)
  return json(structuredClone(dia))
}

function leyendaNombre(tipo: string): string {
  return datos.leyenda.marcas.find((m) => m.tipo === tipo)?.nombre ?? ''
}

// ------------------------------------------------------------------ matriz

const cuerpoDe = async (request: Request): Promise<Record<string, never>> =>
  request.method === 'GET' || request.method === 'DELETE'
    ? ({} as Record<string, never>)
    : await request.clone().json()

function cambiarNivel(niveles: NivelPuesto[], puesto: number, nivel: number | null): NivelPuesto[] {
  const resto = niveles.filter((n) => n.puesto !== puesto)
  return nivel === null ? resto : [...resto, { puesto, nivel }].sort((a, b) => a.puesto - b.puesto)
}

/** La misma cuenta que el servidor: dónde está floja la línea. */
function recalcularCobertura(): void {
  const minimo = datos.leyenda.nivel_minimo_titular
  const tutor = datos.leyenda.nivel_tutor
  const sin_titular: number[] = []
  const un_solo: number[] = []
  const sin_tutor: number[] = []
  for (const p of matriz.puestos) {
    const nivelEn = (f: { niveles: NivelPuesto[] }) =>
      f.niveles.find((n) => n.puesto === p.num)?.nivel ?? -1
    const titulares = matriz.equipo.filter((f) => nivelEn(f) >= minimo).length
    const tutores = matriz.equipo.filter((f) => nivelEn(f) >= tutor).length
    if (!titulares) sin_titular.push(p.num)
    else if (titulares === 1) un_solo.push(p.num)
    if (!tutores) sin_tutor.push(p.num)
  }
  matriz.cobertura = { sin_titular, un_solo, sin_tutor }
}

const aColaborador = (f: Matriz['equipo'][number]): Colaborador => ({
  nc: f.nc, letra: f.letra, nombre: f.nombre, funcion: '', es_gs: f.es_gs,
  es_apoyo: f.es_apoyo, origen: f.origen, procedencia: f.es_apoyo ? 'otro_grupo' : 'grupo',
  grupo_origen: '', tablero_origen: '', vigente_desde: '', vigente_hasta: '',
})

/** Alta de muestra: entra en la matriz, en los apoyos y en la captura del día. */
function agregarPersona(cuerpo: Record<string, never>): Colaborador {
  const datosAlta = cuerpo as unknown as { nc: string; nombre: string; grupo_origen?: string }
  const letra = (datos.opciones as { letra_sugerida: string }).letra_sugerida
  const fila = {
    nc: datosAlta.nc, letra, nombre: datosAlta.nombre, es_gs: false, es_apoyo: true,
    origen: datosAlta.grupo_origen ? `Del grupo ${datosAlta.grupo_origen}` : 'Apoyo exterior',
    niveles: [], cubre: [],
  }
  matriz.equipo = [...matriz.equipo, fila]
  matriz.externos = [...matriz.externos, {
    nc: fila.nc, nombre: fila.nombre, grupo: datosAlta.grupo_origen ?? '', niveles: [],
  }]
  for (const dia of dias.values()) {
    dia.colaboradores = [...dia.colaboradores, {
      nc: fila.nc, nombre: fila.nombre, letra, es_gs: false, es_apoyo: true, origen: fila.origen,
      niveles: [],
      marcas: [1, 2, 3, 4].map((cuadrante) => ({
        cuadrante, codigo: '', tipo: 'vacio', descripcion: '', requiere_autorizacion: false,
        capturado_por: '', capturado_en: '', autorizado_por: '',
      })),
    }]
    dia.total = dia.colaboradores.length * 4
  }
  recalcularCobertura()
  return aColaborador(fila)
}

function matrizResponde(resto: string[], metodo: string, cuerpo: Record<string, never>): Response {
  const datosCuerpo = cuerpo as unknown as { nivel?: number | null; puede?: boolean; grupos?: string[] }
  if (!resto.length) {
    if (metodo === 'GET') return json(matriz)
    return error(405, 'En el modo muestras eso no está simulado.')
  }
  if (resto[0] === 'traer') return json({ copiadas: 0, matriz })
  if (resto[0] === 'colaboradores') return json(agregarPersona(cuerpo), 201)
  if (resto[0] === 'externos' && resto[1]) {
    matriz.externos = matriz.externos.filter((e) => e.nc !== resto[1])
    return json(matriz)
  }
  if (resto[0] === 'cobertura') {
    if (resto.length === 1) {
      matriz.grupos_cobertura = (datosCuerpo.grupos ?? []).map((g) => g.trim()).filter(Boolean)
      matriz.equipo = matriz.equipo.map((f) => ({
        ...f, cubre: f.cubre.filter((g) => matriz.grupos_cobertura.includes(g)),
      }))
      return json(matriz)
    }
    const [, nc, grupo] = resto
    matriz.equipo = matriz.equipo.map((f) =>
      f.nc !== nc
        ? f
        : { ...f, cubre: datosCuerpo.puede ? [...f.cubre, grupo as string] : f.cubre.filter((g) => g !== grupo) },
    )
    return json(matriz)
  }
  const [nc, puesto] = resto
  const nivel = datosCuerpo.nivel ?? null
  matriz.equipo = matriz.equipo.map((f) =>
    f.nc === nc ? { ...f, niveles: cambiarNivel(f.niveles, Number(puesto), nivel) } : f,
  )
  matriz.externos = matriz.externos.map((e) =>
    e.nc === nc ? { ...e, niveles: cambiarNivel(e.niveles, Number(puesto), nivel) } : e,
  )
  recalcularCobertura()
  return json(matriz)
}

// ------------------------------------------------------------------ metas

function recontarBloque(b: BloqueDiario): void {
  const dias = b.semanas.flatMap((s) => s.dias).filter((d) => d.del_mes)
  b.cumplidos = dias.filter((d) => d.estado === 'cumplida').length
  b.no_cumplidos = dias.filter((d) => d.estado === 'no_cumplida').length
  b.no_laborables = dias.filter((d) => d.estado === 'no_laborable').length
  if (b.clave !== 'seguridad') {
    const total = b.cumplidos + b.no_cumplidos
    b.cumplimiento = total ? (b.cumplidos / total) * 100 : null
  }
}

function fijarDia(b: BloqueDiario, fecha: string, estado: string): void {
  for (const s of b.semanas) {
    for (const d of s.dias) {
      if (d.fecha === fecha && d.del_mes) d.estado = estado as typeof d.estado
    }
  }
  recontarBloque(b)
}

function metasResponde(resto: string[], cuerpo: Record<string, never>): Response {
  const datosCuerpo = cuerpo as unknown as {
    estado?: string
    descripcion?: string
    fecha?: string
    bloque?: string
  }
  if (!resto.length) return json(metas)

  if (resto[0] === 'contramedida') {
    const nueva: Contramedida = {
      numero: Math.max(0, ...listaMetas.contramedidas.map((c) => c.numero)) + 1,
      fecha: datosCuerpo.fecha ?? '',
      descripcion: datosCuerpo.descripcion ?? '',
      hallado_por: 'COLABORADOR DEMO 01',
      accion_correctiva: '',
      responsable: '',
      fecha_meta: '',
      estatus: 1,
      estatus_texto: 'Problema notificado',
      abierta: true,
      vencida: false,
      origen: `Metas: ${datosCuerpo.bloque}, ${datosCuerpo.fecha}`,
      falta: [],
    }
    listaMetas.contramedidas = [...listaMetas.contramedidas, nueva]
    listaMetas.abiertas += 1
    return json(nueva, 201)
  }

  if (resto[0] === 'seguridad' && resto[1]) {
    fijarDia(metas.seguridad, resto[1], datosCuerpo.estado ?? '')
    return json(metas)
  }

  if (resto[0] === 'semanal' && resto[1] && resto[2]) {
    const bloque = metas.semanales.find((s) => s.clave === resto[1])
    const semana = bloque?.semanas.find((x) => x.semana === Number(resto[2]))
    if (semana) semana.estado = (datosCuerpo.estado ?? '') as typeof semana.estado
    return json(metas)
  }

  const meta = metas.metas.find((m) => m.clave === `meta|${resto[1]}`)
  if (!meta) return error(404, 'Esa meta no existe.')
  if (resto[2]) fijarDia(meta, resto[2], datosCuerpo.estado ?? '')
  else meta.descripcion = datosCuerpo.descripcion ?? ''
  return json(metas)
}

// -------------------------------------------------------------------- rutina

/** Las mismas cuentas que el servidor: el total nunca se captura, se suma. */
function recalcularRutina(): void {
  const cerrados = new Set(['no_laborable', 'sin_portavoz'])
  const pendientes: FormatoRutina['sin_contramedida'] = []
  const totales: number[] = []
  let evaluados = 0

  rutina.dias.forEach((dia, i) => {
    const celdas = rutina.filas.map((f) => f.celdas[i])
    const evaluado = celdas.some((c) => c?.estado)
    const cerrado = celdas.some((c) => c && cerrados.has(c.estado))
    const conformes = celdas.filter((c) => c?.estado === 'conforme').length
    dia.evaluado = evaluado
    dia.cerrado = cerrado
    dia.conformes = evaluado && !cerrado ? conformes : null
    dia.total_texto = cerrado ? '╱' : evaluado ? String(conformes) : ''
    if (evaluado) evaluados += 1
    if (evaluado && !cerrado) totales.push(conformes)
    for (const fila of rutina.filas) {
      const celda = fila.celdas[i]
      if (celda?.estado === 'no_conforme' && !celda.contramedida) {
        pendientes.push({ fecha: dia.fecha, dia: dia.dia, punto: fila.punto.numero, titulo: fila.punto.titulo })
      }
    }
  })

  rutina.dias_evaluados = evaluados
  rutina.promedio = totales.length ? totales.reduce((a, b) => a + b, 0) / totales.length : null
  rutina.sin_contramedida = pendientes
}

function fijarPuntoRutina(fecha: string, numero: number, estado: string): void {
  const fila = rutina.filas.find((f) => f.punto.numero === numero)
  const celda = fila?.celdas.find((c) => c.fecha === fecha)
  if (!celda) return
  celda.estado = estado as typeof celda.estado
  if (estado !== 'no_conforme') celda.contramedida = null
}

function rutinaResponde(resto: string[], cuerpo: Record<string, never>): Response {
  const datosCuerpo = cuerpo as unknown as {
    estado?: string
    nc?: string
    puesto?: number | null
    revisado_por?: string
    descripcion?: string
  }
  if (!resto.length) return json(rutina)

  if (resto[0] === 'revision' && resto[1]) {
    const semana = rutina.semanas.find((s) => s.semana === Number(resto[1]))
    if (semana) semana.revisado_por = datosCuerpo.revisado_por ?? ''
    return json(rutina)
  }

  const fecha = resto[0] as string
  const dia = rutina.dias.find((d) => d.fecha === fecha)
  if (!dia) return error(422, 'Ese día no pertenece al mes que se está capturando.')

  if (resto[1] === 'evaluado') {
    const persona = rutina.plantilla.find((p) => p.nc === datosCuerpo.nc)
    const puesto = rutina.puestos.find((p) => p.num === datosCuerpo.puesto)
    dia.colaborador_nc = persona?.nc ?? ''
    dia.colaborador = persona?.nombre ?? ''
    dia.puesto = puesto?.num ?? null
    dia.puesto_descripcion = puesto?.descripcion ?? ''
    return json(rutina)
  }

  if (resto[1] === 'cerrar') {
    for (const fila of rutina.filas) fijarPuntoRutina(fecha, fila.punto.numero, datosCuerpo.estado ?? '')
    recalcularRutina()
    return json(rutina)
  }

  if (resto[1] !== 'punto' || !resto[2]) return error(404, 'No hay muestra para esa ruta.')
  const numero = Number(resto[2])

  if (resto[3] === 'contramedida') {
    const fila = rutina.filas.find((f) => f.punto.numero === numero)
    const celda = fila?.celdas.find((c) => c.fecha === fecha)
    if (!celda || celda.estado !== 'no_conforme') {
      return error(422, 'Ese punto no está marcado como no conforme.')
    }
    if (celda.contramedida) return error(409, `Ese punto ya tiene la contramedida ${celda.contramedida}.`)
    const nueva: Contramedida = {
      numero: Math.max(0, ...listaRutina.contramedidas.map((c) => c.numero)) + 1,
      fecha,
      descripcion: datosCuerpo.descripcion ?? '',
      hallado_por: 'COLABORADOR DEMO 01',
      accion_correctiva: '',
      responsable: '',
      fecha_meta: '',
      estatus: 1,
      estatus_texto: 'Problema notificado',
      abierta: true,
      vencida: false,
      origen: `Evaluación de rutina del ${fecha}, punto ${numero}`,
      falta: [],
    }
    listaRutina.contramedidas = [...listaRutina.contramedidas, nueva]
    listaRutina.abiertas += 1
    celda.contramedida = nueva.numero
    recalcularRutina()
    return json(nueva, 201)
  }

  const estado = datosCuerpo.estado ?? ''
  if (estado === 'no_laborable' || estado === 'sin_portavoz') {
    for (const fila of rutina.filas) fijarPuntoRutina(fecha, fila.punto.numero, estado)
  } else {
    fijarPuntoRutina(fecha, numero, estado)
  }
  recalcularRutina()
  return json(rutina)
}

// -------------------------------------------------------------------- 5S

const CIERRAN_5S = new Set(['no_laborable', 'sin_portavoz'])
const APLICABLES_5S = new Set(['ok', 'resuelto', 'contramedida'])
const SIMBOLO_CERRADO: Record<string, string> = { no_laborable: '/', sin_portavoz: '//' }

/** El porcentaje sale de los puntos revisados, igual que en el servidor. */
function recalcularCincos(): void {
  const pendientes: FormatoCincoS['sin_contramedida'] = []
  const porDia = new Map<string, number[]>()
  let revisados = 0

  cincos.dias.forEach((dia, i) => {
    const celdas = cincos.filas.map((f) => f.celdas[i])
    const revisado = celdas.some((c) => c?.estado)
    const cerrado = celdas.some((c) => c && CIERRAN_5S.has(c.estado))
    const ok = celdas.filter((c) => c?.estado === 'ok').length
    const aplicables = celdas.filter((c) => c && APLICABLES_5S.has(c.estado)).length
    dia.revisado = revisado
    dia.cerrado = cerrado
    dia.ok = ok
    dia.aplicables = aplicables
    dia.porcentaje = aplicables ? Math.round((ok * 1000) / aplicables) / 10 : null
    const cierre = celdas.find((c) => c && CIERRAN_5S.has(c.estado))
    dia.total_texto = cerrado ? (SIMBOLO_CERRADO[cierre?.estado ?? ''] ?? '/') : revisado ? String(ok) : ''
    if (revisado) revisados += 1
    if (dia.porcentaje !== null) {
      const semana = String(dia.semana)
      porDia.set(semana, [...(porDia.get(semana) ?? []), dia.porcentaje])
    }
    for (const fila of cincos.filas) {
      const celda = fila.celdas[i]
      if (celda?.estado === 'contramedida' && !celda.contramedida) {
        pendientes.push({
          fecha: dia.fecha, dia: dia.dia,
          categoria: fila.punto.categoria, numero: fila.punto.numero, texto: fila.punto.texto,
        })
      }
    }
  })

  const media = (xs: number[]) => Math.round((xs.reduce((a, b) => a + b, 0) / xs.length) * 10) / 10
  const todos = cincos.dias.map((d) => d.porcentaje).filter((p): p is number => p !== null)
  cincos.dias_revisados = revisados
  cincos.promedio = todos.length ? media(todos) : null
  cincos.sin_contramedida = pendientes
  for (const semana of cincos.semanas) {
    const vals = porDia.get(String(semana.semana)) ?? []
    semana.promedio = vals.length ? media(vals) : null
  }
}

function fijarPunto5S(fecha: string, categoria: number, numero: number, estado: string): void {
  const fila = cincos.filas.find((f) => f.punto.categoria === categoria && f.punto.numero === numero)
  const celda = fila?.celdas.find((c) => c.fecha === fecha)
  if (!celda) return
  celda.estado = estado as typeof celda.estado
  if (estado !== 'contramedida') celda.contramedida = null
}

function cincosResponde(resto: string[], cuerpo: Record<string, never>): Response {
  const datosCuerpo = cuerpo as unknown as {
    estado?: string
    nc?: string
    puesto?: number | null
    revisado_por?: string
    descripcion?: string
  }
  if (!resto.length) return json(cincos)

  if (resto[0] === 'revision' && resto[1]) {
    const semana = cincos.semanas.find((s) => s.semana === Number(resto[1]))
    if (semana) semana.revisado_por = datosCuerpo.revisado_por ?? ''
    return json(cincos)
  }

  const fecha = resto[0] as string
  const dia = cincos.dias.find((d) => d.fecha === fecha)
  if (!dia) return error(422, 'Ese día no pertenece al mes que se está capturando.')

  if (resto[1] === 'evaluado') {
    const persona = cincos.plantilla.find((p) => p.nc === datosCuerpo.nc)
    const puesto = cincos.puestos.find((p) => p.num === datosCuerpo.puesto)
    dia.colaborador_nc = persona?.nc ?? ''
    dia.colaborador = persona?.nombre ?? ''
    dia.puesto = puesto?.num ?? null
    dia.puesto_descripcion = puesto?.descripcion ?? ''
    return json(cincos)
  }

  if (resto[1] === 'cerrar') {
    for (const fila of cincos.filas) {
      fijarPunto5S(fecha, fila.punto.categoria, fila.punto.numero, datosCuerpo.estado ?? '')
    }
    recalcularCincos()
    return json(cincos)
  }

  if (resto[1] !== 'punto' || !resto[2] || !resto[3]) return error(404, 'No hay muestra para esa ruta.')
  const categoria = Number(resto[2])
  const numero = Number(resto[3])

  if (resto[4] === 'contramedida') {
    const fila = cincos.filas.find((f) => f.punto.categoria === categoria && f.punto.numero === numero)
    const celda = fila?.celdas.find((c) => c.fecha === fecha)
    if (!celda || celda.estado !== 'contramedida') {
      return error(422, 'Ese punto no está marcado como pendiente de contramedida.')
    }
    if (celda.contramedida) return error(409, `Ese punto ya tiene la contramedida ${celda.contramedida}.`)
    const nueva: Contramedida = {
      numero: Math.max(0, ...listaCincos.contramedidas.map((c) => c.numero)) + 1,
      fecha,
      descripcion: datosCuerpo.descripcion ?? '',
      hallado_por: 'COLABORADOR DEMO 01',
      accion_correctiva: '',
      responsable: '',
      fecha_meta: '',
      estatus: 1,
      estatus_texto: 'Problema notificado',
      abierta: true,
      vencida: false,
      origen: `5S · categoría ${categoria}, punto ${numero} del ${fecha}`,
      falta: [],
    }
    listaCincos.contramedidas = [...listaCincos.contramedidas, nueva]
    listaCincos.abiertas += 1
    celda.contramedida = nueva.numero
    recalcularCincos()
    return json(nueva, 201)
  }

  const estado = datosCuerpo.estado ?? ''
  if (CIERRAN_5S.has(estado)) {
    for (const fila of cincos.filas) fijarPunto5S(fecha, fila.punto.categoria, fila.punto.numero, estado)
  } else {
    fijarPunto5S(fecha, categoria, numero, estado)
  }
  recalcularCincos()
  return json(cincos)
}

// --------------------------------------------------------- administración

/**
 * El panel en la muestra. Las bajas y reactivaciones se aplican en memoria;
 * lo que toca cuentas de verdad —alta y PIN— se contesta explicando por qué
 * no: crear credenciales no es algo que un modo de muestra deba imitar.
 */
function adminResponde(ruta: string, metodo: string, cuerpo: Record<string, never>): Response {
  if (metodo === 'GET') {
    if (ruta.endsWith('/tableros')) return json(adminTableros)
    if (ruta.endsWith('/grupos')) return json(datos.grupos)
    return json(adminCuentas)
  }
  if (ruta.includes('/cuentas/') && (ruta.endsWith('/pin') || metodo === 'POST')) {
    return error(409, 'En el modo muestras no se crean cuentas ni se reinician PIN.')
  }
  if (metodo === 'POST') {
    return error(409, 'En el modo muestras no se dan de alta tableros.')
  }

  const partes = ruta.split('/').filter(Boolean)
  const accion = partes.at(-1)
  const clave = partes.at(-2)
  if (partes.includes('cuentas')) {
    const c = adminCuentas.cuentas.find((x) => x.nc === clave)
    if (!c) return error(404, 'Esa cuenta no existe.')
    if (accion === 'baja') c.activo = false
    else if (accion === 'alta') c.activo = true
    else if (accion === 'alcance') {
      c.alcance = (cuerpo as unknown as { alcance?: string[] }).alcance ?? c.alcance
    }
    adminCuentas.activas = adminCuentas.cuentas.filter((x) => x.activo).length
    return json(adminCuentas)
  }
  return error(409, 'En el modo muestras los tableros no se administran.')
}

// ------------------------------------------------- configuración de planta

/** Los horarios en la muestra. El portavoz consulta; no cambia. */
function plantaResponde(ruta: string, metodo: string, cuerpo: Record<string, never>): Response {
  if (metodo === 'GET') return json(planta)
  const numero = Number(ruta.split('/').at(-1))
  const turno = planta.turnos.find((t) => t.numero === numero)
  if (!turno) return json({ detail: `No existe el turno ${numero}.` }, 404)
  if (!planta.puede_editar) {
    return error(403, 'Cambiar el horario afecta a todos los grupos de ese turno.')
  }
  const d = cuerpo as unknown as { inicio?: string; fin?: string; comida_inicio?: string; comida_fin?: string }
  turno.inicio = d.inicio ?? turno.inicio
  turno.fin = d.fin ?? turno.fin
  turno.comida_inicio = d.comida_inicio ?? turno.comida_inicio
  turno.comida_fin = d.comida_fin ?? turno.comida_fin
  turno.horario = `${turno.inicio} a ${turno.fin}`
  turno.horario_comida = `${turno.comida_inicio} a ${turno.comida_fin}`
  return json(planta)
}

// -------------------------------------------------------------------- ajustes

/**
 * Plantilla y puestos en la muestra. Se aplican los cambios en memoria con la
 * misma regla que el servidor: la baja apaga el renglón, nunca lo quita.
 */
function ajustesResponde(resto: string[], metodo: string, cuerpo: Record<string, never>): Response {
  const datosCuerpo = cuerpo as unknown as {
    nombre?: string
    letra?: string
    descripcion?: string
    motivo?: string
  }

  if (resto[0] === 'plantilla') {
    if (metodo === 'GET') return json(ajustesPlantilla)
    const persona = ajustesPlantilla.colaboradores.find((c) => c.nc === resto[1])
    if (!persona) return error(404, 'Esa persona no está en la plantilla de este tablero.')
    if (resto[2] === 'baja') persona.vigente = false
    else if (resto[2] === 'alta') persona.vigente = true
    else if (resto[2] === 'letra') persona.letra = (datosCuerpo.letra ?? persona.letra).toUpperCase()
    else persona.nombre = (datosCuerpo.nombre ?? persona.nombre).toUpperCase()
    ajustesPlantilla.vigentes = ajustesPlantilla.colaboradores.filter((c) => c.vigente).length
    return json(ajustesPlantilla)
  }

  if (metodo === 'GET') return json(ajustesPuestos)

  if (metodo === 'POST') {
    const num = ajustesPuestos.siguiente_numero
    ajustesPuestos.puestos = [
      ...ajustesPuestos.puestos,
      {
        num, descripcion: datosCuerpo.descripcion ?? '', vigente: true,
        vigente_desde: datos.generado, vigente_hasta: '', ciclo: '',
      },
    ]
    recontarPuestos()
    return json(ajustesPuestos, 201)
  }

  const puesto = ajustesPuestos.puestos.find((p) => p.num === Number(resto[1]))
  if (!puesto) return error(404, `No existe el puesto ${resto[1]} en este tablero.`)
  if (resto[2] === 'retiro') puesto.vigente = false
  else if (resto[2] === 'reactivar') puesto.vigente = true
  else puesto.descripcion = datosCuerpo.descripcion ?? puesto.descripcion
  recontarPuestos()
  return json(ajustesPuestos)
}

function recontarPuestos(): void {
  ajustesPuestos.vigentes = ajustesPuestos.puestos.filter((p) => p.vigente).length
  ajustesPuestos.siguiente_numero = ajustesPuestos.vigentes + 1
}

// ------------------------------------------------- asistencia actual (línea)

/**
 * La muestra trae el cuadrante 1 del día generado. Otro cuadrante u otro día
 * se enseñan sin letras: es lo que contestaría el servidor, porque la línea
 * solo dibuja lo que diga la asistencia de ese momento.
 */
function lineaResponde(resto: string[], metodo: string, url: URL): Response {
  const fecha = resto[0] ?? ''
  const cuadrante = Number(url.searchParams.get('cuadrante') ?? 1)
  if (metodo !== 'GET') {
    // Dibujar la línea toca la estructura del tablero, que la muestra no
    // reproduce: se contesta con lo que hay y se dice por qué.
    return error(409, 'En el modo muestras la línea no se puede redibujar: es estructura del tablero.')
  }
  if (fecha === datos.generado && cuadrante === linea.cuadrante) return json(linea)
  const columnas = linea.columnas.map((c) => ({
    ...c,
    casillas: c.casillas.map((x) => ({
      ...x, nc: '', letra: '', nombre: '', codigo: '', tipo: 'vacio',
      cubierto: false, es_entrenamiento: false,
    })),
  }))
  const posiciones = columnas.reduce((n, c) => n + c.casillas.length, 0)
  return json({
    ...linea, fecha, cuadrante, columnas,
    resumen: { posiciones, cubiertas: 0, descubiertas: posiciones, aprendices: 0 },
  })
}

// ---------------------------------------------------------------- auditoría

/** Los mismos filtros que el servidor, sobre la muestra ya traducida. */
function auditoriaResponde(url: URL, csv: boolean): Response {
  const q = url.searchParams
  const texto = (q.get('texto') ?? '').trim().toLowerCase()
  const entidad = q.get('entidad') ?? ''
  const usuario = q.get('usuario') ?? ''
  const mes = q.get('mes') ? Number(q.get('mes')) : null
  const desde = Number(q.get('desde') ?? 0)

  const filtrados = auditoria.movimientos.filter((m: Auditoria['movimientos'][number]) => {
    if (entidad && m.entidad !== entidad) return false
    if (usuario && m.usuario_nc !== usuario) return false
    if (mes && Number(m.fecha.slice(5, 7)) !== mes) return false
    if (!texto) return true
    return [m.que, m.despues, m.antes, m.motivo, m.usuario].some((x) => x.toLowerCase().includes(texto))
  })

  if (csv) {
    // Con BOM y punto y coma, igual que el servidor: así se ve en la muestra
    // lo mismo que se va a descargar en la planta.
    const columnas = ['fecha', 'hora', 'formato', 'accion', 'que_cambio', 'antes', 'despues', 'motivo', 'usuario', 'rol']
    const escapar = (v: string) => (/[";\r\n]/.test(v) ? `"${v.replaceAll('"', '""')}"` : v)
    const lineas = filtrados.map((m) =>
      [m.fecha, m.hora, m.entidad_nombre, m.accion, m.que, m.antes, m.despues, m.motivo, m.usuario, m.rol]
        .map((v) => escapar(String(v ?? '')))
        .join(';'),
    )
    return new Response(`\ufeff${columnas.join(';')}\r\n${lineas.join('\r\n')}\r\n`, {
      headers: {
        'Content-Type': 'text/csv; charset=utf-8',
        'Content-Disposition': 'attachment; filename="auditoria-muestra.csv"',
      },
    })
  }

  return json({
    ...auditoria,
    mes,
    movimientos: filtrados.slice(desde, desde + auditoria.limite),
    encontrados: filtrados.length,
    desde,
    resumen: { ...auditoria.resumen, total: filtrados.length },
  })
}

// -------------------------------------------------------- avisos de cambio

/** Lo mismo que comprueba el servidor: qué le falta al aviso para servir. */
function faltaDe(a: AvisoCambio): string[] {
  const falta: string[] = []
  if (!a.fecha) falta.push('la fecha')
  if (!a.puesto.trim()) falta.push('el puesto de trabajo afectado')
  if (a.descripcion.trim().length < 5) falta.push('la descripción de la modificación')
  if (!a.contacto.trim()) falta.push('la persona de contacto')
  return falta
}

function recontarAvisos(): void {
  for (const a of avisos.avisos) {
    a.falta = faltaDe(a)
    a.vigente = a.estado === 'activo'
    a.estado_texto = a.vigente ? 'Vigente' : 'Eliminado'
  }
  avisos.vigentes = avisos.avisos.filter((a) => a.vigente).length
  avisos.incompletos = avisos.avisos.filter((a) => a.vigente && a.falta.length).length
}

function avisosResponde(resto: string[], metodo: string, cuerpo: Record<string, never>): Response {
  const datosCuerpo = cuerpo as unknown as Partial<AvisoCambio> & { motivo?: string }
  if (metodo === 'GET') return json(avisos)

  if (metodo === 'POST') {
    const nuevo: AvisoCambio = {
      numero: Math.max(0, ...avisos.avisos.map((a) => a.numero)) + 1,
      fecha: datosCuerpo.fecha ?? '',
      puesto: datosCuerpo.puesto ?? '',
      descripcion: datosCuerpo.descripcion ?? '',
      informacion: datosCuerpo.informacion ?? '',
      contacto: datosCuerpo.contacto ?? '',
      estado: 'activo',
      estado_texto: 'Vigente',
      vigente: true,
      motivo_baja: '',
      falta: [],
      abierto: true,
    }
    avisos.avisos = [...avisos.avisos, nuevo]
    recontarAvisos()
    return json(avisos, 201)
  }

  const numero = Number(resto[0])
  const aviso = avisos.avisos.find((a) => a.numero === numero)
  if (!aviso) return error(404, `No existe el aviso ${numero}.`)

  if (resto[1] === 'estado') {
    const retirar = datosCuerpo.estado === 'eliminado'
    if (retirar && !aviso.vigente) return error(409, `El aviso ${numero} ya estaba eliminado.`)
    aviso.estado = retirar ? 'eliminado' : 'activo'
    aviso.motivo_baja = retirar ? (datosCuerpo.motivo ?? '') : ''
    recontarAvisos()
    return json(avisos)
  }

  if (!aviso.abierto) {
    return error(409, `El aviso ${numero} es del ${aviso.fecha} y ya pasaron más de ${avisos.dias_abierto} días.`)
  }
  aviso.fecha = datosCuerpo.fecha ?? aviso.fecha
  aviso.puesto = datosCuerpo.puesto ?? aviso.puesto
  aviso.descripcion = datosCuerpo.descripcion ?? aviso.descripcion
  aviso.informacion = datosCuerpo.informacion ?? aviso.informacion
  aviso.contacto = datosCuerpo.contacto ?? aviso.contacto
  recontarAvisos()
  return json(avisos)
}

// ---------------------------------------------------------- contramedidas

function contramedidasResponde(
  resto: string[],
  metodo: string,
  cuerpo: Record<string, never>,
  url: URL,
): Response {
  // Cada formato lleva su lista y su numeración, igual que en el servidor.
  const formato = url.searchParams.get('formato') ?? 'metas'
  const lista = formato === 'rutina' ? listaRutina : formato === 'cincos' ? listaCincos : listaMetas
  const datosCuerpo = cuerpo as unknown as Partial<Contramedida> & { fecha_meta?: string | null }
  const aplicar = (c: Contramedida): Contramedida => ({
    ...c,
    fecha: datosCuerpo.fecha ?? c.fecha,
    descripcion: datosCuerpo.descripcion ?? c.descripcion,
    hallado_por: datosCuerpo.hallado_por || c.hallado_por,
    accion_correctiva: datosCuerpo.accion_correctiva ?? c.accion_correctiva,
    responsable: datosCuerpo.responsable ?? c.responsable,
    fecha_meta: datosCuerpo.fecha_meta ?? '',
    estatus: datosCuerpo.estatus ?? c.estatus,
    estatus_texto:
      lista.estatus.find((e) => e.numero === (datosCuerpo.estatus ?? c.estatus))?.texto ?? c.estatus_texto,
    abierta: [1, 2, 3].includes(datosCuerpo.estatus ?? c.estatus),
  })

  if (metodo === 'POST') {
    const nueva = aplicar({
      numero: Math.max(0, ...lista.contramedidas.map((c) => c.numero)) + 1,
      fecha: '', descripcion: '', hallado_por: 'COLABORADOR DEMO 01', accion_correctiva: '',
      responsable: '', fecha_meta: '', estatus: 1, estatus_texto: 'Problema notificado',
      abierta: true, vencida: false, origen: 'Registro manual', falta: [],
    })
    lista.contramedidas = [...lista.contramedidas, nueva]
  } else if (metodo === 'PUT' && resto[0]) {
    lista.contramedidas = lista.contramedidas.map((c) => (c.numero === Number(resto[0]) ? aplicar(c) : c))
  }
  lista.abiertas = lista.contramedidas.filter((c) => c.abierta).length
  return json(lista)
}

export const simulador: Middleware = {
  async onRequest({ request }) {
    if (!modoMuestrasActivo()) return undefined
    await new Promise((r) => setTimeout(r, LATENCIA_MS))
    return responder(request)
  },
}

/** Entra al modo muestras si la dirección lo pide. Devuelve a dónde ir. */
/**
 * `/muestras` entra como el portavoz de la semilla; `/muestras?como=gerente`,
 * como un gerente que ve dos centros de costos y un grupo en sus tres turnos.
 * Así se revisa lo que cambia con el rol (mis tableros, administración) sin
 * teclear el PIN de nadie.
 */
export function activarSiSePide(): string | null {
  if (window.location.pathname !== '/muestras') return null
  sessionStorage.setItem(BANDERA, '1')
  if (new URLSearchParams(window.location.search).get('como') === 'gerente') {
    sessionStorage.setItem(COMO, 'gerente')
    return '/tableros'
  }
  sessionStorage.removeItem(COMO)
  return `/t/${datos.tablero.tablero_id}/asistencia/${datos.generado}`
}

const comoGerente = () => sessionStorage.getItem(COMO) === 'gerente'
