/**
 * Las rutas. La URL dice tablero y día para que un auditor pueda compartir el
 * enlace exacto de lo que está viendo:
 *
 *     /t/2110_RG3_3T/asistencia/2026-09-15
 */
import type { QueryClient } from '@tanstack/react-query'
import {
  createRootRouteWithContext,
  createRoute,
  createRouter,
  lazyRouteComponent,
  notFound,
  type ParsedLocation,
  redirect,
} from '@tanstack/react-router'
import {
  consultaAdminCuentas,
  consultaAdminTableros,
  consultaAjustesPlantilla,
  consultaAjustesPuestos,
  consultaAuditoria,
  consultaAvisos,
  consultaCincos,
  consultaContramedidas,
  consultaControl,
  consultaDia,
  consultaRutina,
  consultaInicio,
  consultaLeyenda,
  consultaLinea,
  consultaMatriz,
  consultaMes,
  consultaMetas,
  consultaPlanta,
  consultaSesion,
  consultaTablero,
  consultaTableros,
} from '@/api/consultas'
import { esFechaIso, esMesIso, mesDe } from '@/lib/fechas'
import { Cargando, ErrorDeRuta, NoEncontrada } from '@/pantallas/estados'
import { Raiz } from '@/pantallas/Raiz'

export interface Contexto {
  queryClient: QueryClient
}

/** Solo rutas de esta aplicación: un «volver» a otro sitio sería una redirección abierta. */
export function rutaInterna(valor: unknown): string | undefined {
  return typeof valor === 'string' && valor.startsWith('/') && !valor.startsWith('//') && !valor.includes('\\')
    ? valor
    : undefined
}

const buscarVolver = (s: Record<string, unknown>): { volver?: string } => ({ volver: rutaInterna(s.volver) })

async function exigirSesion(queryClient: QueryClient, location: ParsedLocation) {
  const usuario = await queryClient.ensureQueryData(consultaSesion)
  if (!usuario) throw redirect({ to: '/entrar', search: { volver: location.href } })
  if (usuario.pin_temporal && location.pathname !== '/cambiar-pin') {
    throw redirect({ to: '/cambiar-pin', search: { volver: location.href } })
  }
  return { usuario }
}

const raiz = createRootRouteWithContext<Contexto>()({
  component: Raiz,
  notFoundComponent: NoEncontrada,
})

/**
 * La entrada de la aplicación. Quien tiene un solo tablero —todo portavoz—
 * entra directo a él: elegir entre una opción es un clic de más cada mañana.
 * Con varios, la lista para elegir.
 */
const inicio = createRoute({
  getParentRoute: () => raiz,
  path: '/',
  beforeLoad: async ({ context, location }) => {
    await exigirSesion(context.queryClient, location)
    const tableros = await context.queryClient.ensureQueryData(consultaTableros)
    const unico = tableros.length === 1 ? tableros[0] : undefined
    if (unico) throw redirect({ to: '/t/$tableroId', params: { tableroId: unico.tablero_id }, replace: true })
    throw redirect({ to: '/tableros', replace: true })
  },
})

const entrar = createRoute({
  getParentRoute: () => raiz,
  path: 'entrar',
  validateSearch: buscarVolver,
  beforeLoad: async ({ context }) => {
    const usuario = await context.queryClient.ensureQueryData(consultaSesion)
    if (usuario) throw redirect({ to: usuario.pin_temporal ? '/cambiar-pin' : '/tableros' })
  },
  component: lazyRouteComponent(() => import('@/pantallas/Entrar'), 'Entrar'),
})

const cambiarPin = createRoute({
  getParentRoute: () => raiz,
  path: 'cambiar-pin',
  validateSearch: buscarVolver,
  beforeLoad: ({ context, location }) => exigirSesion(context.queryClient, location),
  component: lazyRouteComponent(() => import('@/pantallas/CambiarPin'), 'CambiarPin'),
})

const tableros = createRoute({
  getParentRoute: () => raiz,
  path: 'tableros',
  beforeLoad: ({ context, location }) => exigirSesion(context.queryClient, location),
  loader: ({ context }) => context.queryClient.ensureQueryData(consultaTableros),
  component: lazyRouteComponent(() => import('@/pantallas/MisTableros'), 'MisTableros'),
})

/**
 * Configuración de planta: fuera del tablero a propósito.
 *
 * Es global —el horario del turno 1 es el mismo en los 154 tableros— y se toca
 * dos veces al año, así que no vive dentro de la pantalla de un grupo.
 */
const planta = createRoute({
  getParentRoute: () => raiz,
  path: 'planta',
  beforeLoad: ({ context, location }) => exigirSesion(context.queryClient, location),
  loader: ({ context }) => context.queryClient.ensureQueryData(consultaPlanta),
  component: lazyRouteComponent(() => import('@/pantallas/Planta'), 'Planta'),
})

/** Sin mes en la URL: el mes en curso según el servidor. */
const controlActual = createRoute({
  getParentRoute: () => raiz,
  path: 'control',
  beforeLoad: async ({ context, location }) => {
    await exigirSesion(context.queryClient, location)
    // «Hoy» sale del servidor, nunca del reloj de esta computadora: el mes que
    // se abre tiene que ser el mismo que el de la planta.
    const tableros = await context.queryClient.ensureQueryData(consultaTableros)
    const primero = tableros[0]
    if (!primero) throw redirect({ to: '/tableros', replace: true })
    const t = await context.queryClient.ensureQueryData(consultaTablero(primero.tablero_id))
    throw redirect({
      to: '/control/$mes',
      params: { mes: mesDe(t.hoy) },
      search: { cc: undefined, grupo: undefined, regla: undefined },
      replace: true,
    })
  },
})

const textoCorto = (v: unknown): string | undefined =>
  typeof v === 'string' && v.trim() ? v.trim().slice(0, 40) : undefined

const control = createRoute({
  getParentRoute: () => raiz,
  path: 'control/$mes',
  // Los filtros van en la URL: un gerente comparte «el centro 1120 en
  // septiembre» y le llega exactamente eso.
  validateSearch: (s: Record<string, unknown>): { cc?: string; grupo?: string; regla?: string } => ({
    cc: textoCorto(s.cc),
    grupo: textoCorto(s.grupo),
    regla: textoCorto(s.regla),
  }),
  beforeLoad: ({ context, location, params }) => {
    if (!esMesIso(params.mes)) throw notFound()
    return exigirSesion(context.queryClient, location)
  },
  loaderDeps: ({ search }) => search,
  loader: ({ context, params, deps }) => context.queryClient.ensureQueryData(consultaControl(params.mes, deps)),
  component: lazyRouteComponent(() => import('@/pantallas/Control'), 'Control'),
})

// `planta` solo la ve un ADMIN, pero la dirección tiene que aceptarla igual:
// si no, la pestaña se elige y la URL la rebota a `cuentas` al instante.
// Quién puede verla lo decide la pantalla, no el validador de la búsqueda.
const SECCIONES_ADMIN = new Set(['cuentas', 'tableros', 'planta'])

/**
 * Panel de administración: cuentas y tableros de toda la planta.
 *
 * Vive fuera del tablero porque no es de ninguno en concreto, y la API lo
 * cierra a supervisores. Si un portavoz llega por la dirección, el 403 de la
 * carga lo lleva a la pantalla de error con su explicación.
 */
const admin = createRoute({
  getParentRoute: () => raiz,
  path: 'administracion',
  validateSearch: (s: Record<string, unknown>): { seccion: string } => ({
    seccion: SECCIONES_ADMIN.has(String(s.seccion)) ? String(s.seccion) : 'cuentas',
  }),
  beforeLoad: ({ context, location }) => exigirSesion(context.queryClient, location),
  loader: ({ context }) =>
    Promise.all([
      context.queryClient.ensureQueryData(consultaAdminCuentas),
      context.queryClient.ensureQueryData(consultaAdminTableros),
    ]),
  component: lazyRouteComponent(() => import('@/pantallas/Administracion'), 'Administracion'),
})

const tablero = createRoute({
  getParentRoute: () => raiz,
  path: 't/$tableroId',
  beforeLoad: ({ context, location }) => exigirSesion(context.queryClient, location),
  loader: ({ context, params }) => context.queryClient.ensureQueryData(consultaTablero(params.tableroId)),
  component: lazyRouteComponent(() => import('@/pantallas/MarcoTablero'), 'MarcoTablero'),
})

/**
 * Al abrir un tablero se llega a su inicio —«qué me falta»—, como en el
 * escritorio. La captura de hoy queda a un botón, el primero de la pantalla.
 */
const tableroInicio = createRoute({
  getParentRoute: () => tablero,
  path: '/',
  loader: ({ context, params }) => context.queryClient.ensureQueryData(consultaInicio(params.tableroId)),
  component: lazyRouteComponent(() => import('@/pantallas/Inicio'), 'Inicio'),
})

/** Sin día en la URL: el de hoy según el servidor, no según esta computadora. */
const asistenciaHoy = createRoute({
  getParentRoute: () => tablero,
  path: 'asistencia',
  beforeLoad: async ({ context, params }) => {
    const t = await context.queryClient.ensureQueryData(consultaTablero(params.tableroId))
    throw redirect({
      to: '/t/$tableroId/asistencia/$fecha',
      params: { tableroId: params.tableroId, fecha: t.hoy },
      replace: true,
    })
  },
})

const asistenciaDia = createRoute({
  getParentRoute: () => tablero,
  path: 'asistencia/$fecha',
  beforeLoad: ({ params }) => {
    if (!esFechaIso(params.fecha)) throw notFound()
  },
  loader: ({ context, params }) =>
    Promise.all([
      context.queryClient.ensureQueryData(consultaDia(params.tableroId, params.fecha)),
      context.queryClient.ensureQueryData(consultaLeyenda),
    ]),
  component: lazyRouteComponent(() => import('@/pantallas/AsistenciaDia'), 'AsistenciaDia'),
})

/** Sin día en la URL: el de hoy, igual que la asistencia. */
const lineaHoy = createRoute({
  getParentRoute: () => tablero,
  path: 'linea',
  beforeLoad: async ({ context, params, search }) => {
    const t = await context.queryClient.ensureQueryData(consultaTablero(params.tableroId))
    throw redirect({
      to: '/t/$tableroId/linea/$fecha',
      params: { tableroId: params.tableroId, fecha: t.hoy },
      // Lo que traía la dirección se conserva, como en el resto de redirecciones.
      search: search as { cuadrante?: number; modo?: 'dibujar' },
      replace: true,
    })
  },
})

const linea = createRoute({
  getParentRoute: () => tablero,
  path: 'linea/$fecha',
  // El cuadrante va en la URL: la línea de las 8 y la de las 12 no son la misma.
  validateSearch: (s: Record<string, unknown>): { cuadrante?: number; modo?: 'dibujar' } => {
    const n = Number(s.cuadrante)
    return {
      cuadrante: Number.isInteger(n) && n >= 1 && n <= 4 ? n : undefined,
      // Dibujar la línea es otra tarea que mirarla: se dice en la dirección.
      modo: s.modo === 'dibujar' ? 'dibujar' : undefined,
    }
  },
  beforeLoad: ({ params }) => {
    if (!esFechaIso(params.fecha)) throw notFound()
  },
  loaderDeps: ({ search }) => ({ cuadrante: search.cuadrante ?? 1 }),
  loader: ({ context, params, deps }) =>
    context.queryClient.ensureQueryData(consultaLinea(params.tableroId, params.fecha, deps.cuadrante)),
  component: lazyRouteComponent(() => import('@/pantallas/AsistenciaActual'), 'AsistenciaActual'),
})

/** Sin mes en la URL: el mes en curso según el servidor. */
function alMesEnCurso(
  ruta:
    | '/t/$tableroId/mes/$mes'
    | '/t/$tableroId/matriz/$mes'
    | '/t/$tableroId/metas/$mes'
    | '/t/$tableroId/rutina/$mes'
    | '/t/$tableroId/cincos/$mes',
) {
  return async ({
    context,
    params,
    search,
  }: {
    context: Contexto
    params: { tableroId: string }
    search: Record<string, unknown>
  }) => {
    const t = await context.queryClient.ensureQueryData(consultaTablero(params.tableroId))
    throw redirect({
      to: ruta,
      params: { tableroId: params.tableroId, mes: mesDe(t.hoy) },
      // Lo que traía la dirección se conserva: un enlace a la hoja de
      // resultados sin mes tiene que seguir abriendo esa hoja.
      search,
      replace: true,
    })
  }
}

const mesActual = createRoute({
  getParentRoute: () => tablero,
  path: 'mes',
  beforeLoad: alMesEnCurso('/t/$tableroId/mes/$mes'),
})

const historialMes = createRoute({
  getParentRoute: () => tablero,
  path: 'mes/$mes',
  beforeLoad: ({ params }) => {
    if (!esMesIso(params.mes)) throw notFound()
  },
  loader: ({ context, params }) =>
    Promise.all([
      context.queryClient.ensureQueryData(consultaMes(params.tableroId, params.mes)),
      context.queryClient.ensureQueryData(consultaLeyenda),
    ]),
  component: lazyRouteComponent(() => import('@/pantallas/HistorialMes'), 'HistorialMes'),
})

const matrizActual = createRoute({
  getParentRoute: () => tablero,
  path: 'matriz',
  beforeLoad: alMesEnCurso('/t/$tableroId/matriz/$mes'),
})

const SECCIONES_MATRIZ = new Set(['equipo', 'externos', 'fuera'])

const matriz = createRoute({
  getParentRoute: () => tablero,
  path: 'matriz/$mes',
  // La sección abierta va en la URL: así se comparte el enlace de lo que se ve.
  validateSearch: (s: Record<string, unknown>): { seccion: string } => ({
    seccion: SECCIONES_MATRIZ.has(String(s.seccion)) ? String(s.seccion) : 'equipo',
  }),
  beforeLoad: ({ params }) => {
    if (!esMesIso(params.mes)) throw notFound()
  },
  loader: ({ context, params }) =>
    Promise.all([
      context.queryClient.ensureQueryData(consultaMatriz(params.tableroId, params.mes)),
      context.queryClient.ensureQueryData(consultaLeyenda),
    ]),
  component: lazyRouteComponent(() => import('@/pantallas/Matriz'), 'Matriz'),
})

const metasActual = createRoute({
  getParentRoute: () => tablero,
  path: 'metas',
  beforeLoad: alMesEnCurso('/t/$tableroId/metas/$mes'),
})

const metas = createRoute({
  getParentRoute: () => tablero,
  path: 'metas/$mes',
  beforeLoad: ({ params }) => {
    if (!esMesIso(params.mes)) throw notFound()
  },
  loader: ({ context, params }) => context.queryClient.ensureQueryData(consultaMetas(params.tableroId, params.mes)),
  component: lazyRouteComponent(() => import('@/pantallas/Metas'), 'Metas'),
})

const rutinaActual = createRoute({
  getParentRoute: () => tablero,
  path: 'rutina',
  beforeLoad: alMesEnCurso('/t/$tableroId/rutina/$mes'),
})

const rutina = createRoute({
  getParentRoute: () => tablero,
  path: 'rutina/$mes',
  // El día que se está evaluando va en la URL, como la fecha en asistencia.
  validateSearch: (s: Record<string, unknown>): { dia?: string } => ({
    dia: esFechaIso(String(s.dia)) ? String(s.dia) : undefined,
  }),
  beforeLoad: ({ params }) => {
    if (!esMesIso(params.mes)) throw notFound()
  },
  loader: ({ context, params }) => context.queryClient.ensureQueryData(consultaRutina(params.tableroId, params.mes)),
  component: lazyRouteComponent(() => import('@/pantallas/Rutina'), 'Rutina'),
})

const cincosActual = createRoute({
  getParentRoute: () => tablero,
  path: 'cincos',
  beforeLoad: alMesEnCurso('/t/$tableroId/cincos/$mes'),
})

const HOJAS_5S = new Set(['verificacion', 'resultados'])

const cincos = createRoute({
  getParentRoute: () => tablero,
  path: 'cincos/$mes',
  // Las dos hojas del formato, y el día que se revisa, van en la URL.
  validateSearch: (s: Record<string, unknown>): { hoja: string; dia?: string } => ({
    hoja: HOJAS_5S.has(String(s.hoja)) ? String(s.hoja) : 'verificacion',
    dia: esFechaIso(String(s.dia)) ? String(s.dia) : undefined,
  }),
  beforeLoad: ({ params }) => {
    if (!esMesIso(params.mes)) throw notFound()
  },
  loader: ({ context, params }) => context.queryClient.ensureQueryData(consultaCincos(params.tableroId, params.mes)),
  component: lazyRouteComponent(() => import('@/pantallas/CincoS'), 'CincoS'),
})

const avisosActual = createRoute({
  getParentRoute: () => tablero,
  path: 'avisos',
  beforeLoad: async ({ context, params }) => {
    const t = await context.queryClient.ensureQueryData(consultaTablero(params.tableroId))
    throw redirect({
      to: '/t/$tableroId/avisos/$anio',
      params: { tableroId: params.tableroId, anio: t.hoy.slice(0, 4) },
      replace: true,
    })
  },
})

const avisos = createRoute({
  getParentRoute: () => tablero,
  path: 'avisos/$anio',
  beforeLoad: ({ params }) => {
    if (!/^\d{4}$/.test(params.anio)) throw notFound()
  },
  loader: ({ context, params }) =>
    context.queryClient.ensureQueryData(consultaAvisos(params.tableroId, Number(params.anio))),
  component: lazyRouteComponent(() => import('@/pantallas/Avisos'), 'Avisos'),
})

const auditoriaActual = createRoute({
  getParentRoute: () => tablero,
  path: 'auditoria',
  beforeLoad: async ({ context, params }) => {
    const t = await context.queryClient.ensureQueryData(consultaTablero(params.tableroId))
    throw redirect({
      to: '/t/$tableroId/auditoria/$anio',
      params: { tableroId: params.tableroId, anio: t.hoy.slice(0, 4) },
      // Sin filtros: se entra al año entero.
      search: { mes: undefined, entidad: undefined, usuario: undefined, texto: undefined, desde: undefined },
      replace: true,
    })
  },
})

const numeroEntre = (valor: unknown, min: number, max: number): number | undefined => {
  const n = Number(valor)
  return Number.isInteger(n) && n >= min && n <= max ? n : undefined
}

const auditoria = createRoute({
  getParentRoute: () => tablero,
  path: 'auditoria/$anio',
  // Los filtros van en la URL: lo que se está mirando se puede compartir tal cual.
  validateSearch: (s: Record<string, unknown>) => ({
    mes: numeroEntre(s.mes, 1, 12),
    entidad: typeof s.entidad === 'string' ? s.entidad.slice(0, 40) : undefined,
    usuario: typeof s.usuario === 'string' ? s.usuario.slice(0, 40) : undefined,
    texto: typeof s.texto === 'string' ? s.texto.slice(0, 80) : undefined,
    desde: numeroEntre(s.desde, 1, 100_000),
  }),
  beforeLoad: ({ params }) => {
    if (!/^\d{4}$/.test(params.anio)) throw notFound()
  },
  loaderDeps: ({ search }) => search,
  loader: ({ context, params, deps }) =>
    context.queryClient.ensureQueryData(consultaAuditoria(params.tableroId, Number(params.anio), deps)),
  component: lazyRouteComponent(() => import('@/pantallas/Auditoria'), 'Auditoria'),
})

/** Sin año en la URL: el del mes en curso según el servidor. */
const contramedidasActual = createRoute({
  getParentRoute: () => tablero,
  path: 'contramedidas',
  beforeLoad: async ({ context, params }) => {
    const t = await context.queryClient.ensureQueryData(consultaTablero(params.tableroId))
    throw redirect({
      to: '/t/$tableroId/contramedidas/$anio',
      params: { tableroId: params.tableroId, anio: t.hoy.slice(0, 4) },
      search: { formato: 'metas' },
      replace: true,
    })
  },
})

const FORMATOS_CONTRAMEDIDAS = new Set(['metas', 'rutina', 'cincos'])

const contramedidas = createRoute({
  getParentRoute: () => tablero,
  path: 'contramedidas/$anio',
  validateSearch: (s: Record<string, unknown>): { formato: string } => ({
    formato: FORMATOS_CONTRAMEDIDAS.has(String(s.formato)) ? String(s.formato) : 'metas',
  }),
  beforeLoad: ({ params }) => {
    if (!/^\d{4}$/.test(params.anio)) throw notFound()
  },
  loaderDeps: ({ search }) => ({ formato: search.formato }),
  loader: ({ context, params, deps }) =>
    context.queryClient.ensureQueryData(
      consultaContramedidas(params.tableroId, Number(params.anio), deps.formato),
    ),
  component: lazyRouteComponent(() => import('@/pantallas/Contramedidas'), 'Contramedidas'),
})

const SECCIONES_AJUSTES = new Set(['plantilla', 'puestos'])

const ajustes = createRoute({
  getParentRoute: () => tablero,
  path: 'ajustes',
  validateSearch: (s: Record<string, unknown>): { seccion: string } => ({
    seccion: SECCIONES_AJUSTES.has(String(s.seccion)) ? String(s.seccion) : 'plantilla',
  }),
  loader: ({ context, params }) =>
    Promise.all([
      context.queryClient.ensureQueryData(consultaAjustesPlantilla(params.tableroId)),
      context.queryClient.ensureQueryData(consultaAjustesPuestos(params.tableroId)),
    ]),
  component: lazyRouteComponent(() => import('@/pantallas/Ajustes'), 'Ajustes'),
})

const arbol = raiz.addChildren([
  inicio,
  entrar,
  cambiarPin,
  tableros,
  planta,
  controlActual,
  control,
  admin,
  tablero.addChildren([
    tableroInicio,
    asistenciaHoy,
    asistenciaDia,
    lineaHoy,
    linea,
    mesActual,
    historialMes,
    matrizActual,
    matriz,
    metasActual,
    metas,
    rutinaActual,
    rutina,
    cincosActual,
    cincos,
    avisosActual,
    avisos,
    auditoriaActual,
    auditoria,
    ajustes,
    contramedidasActual,
    contramedidas,
  ]),
])

export function crearEnrutador(queryClient: QueryClient) {
  return createRouter({
    routeTree: arbol,
    context: { queryClient },
    // Al pasar sobre un enlace se precarga su día: moverse por la semana es instantáneo.
    defaultPreload: 'intent',
    // La caché la lleva TanStack Query; el enrutador siempre le pregunta.
    defaultPreloadStaleTime: 0,
    defaultPendingMs: 300,
    defaultPendingComponent: Cargando,
    defaultErrorComponent: ErrorDeRuta,
    scrollRestoration: true,
  })
}

declare module '@tanstack/react-router' {
  interface Register {
    router: ReturnType<typeof crearEnrutador>
  }
}
