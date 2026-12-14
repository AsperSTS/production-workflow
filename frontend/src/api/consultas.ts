/**
 * Qué se le pide a la API y cuánto tiempo se da por bueno.
 *
 * Las rutas precargan con `ensureQueryData` y los componentes leen lo mismo con
 * `useSuspenseQuery`: una sola llamada por dato, aunque lo usen varias piezas.
 */
import { queryOptions } from '@tanstack/react-query'
import { api, esErrorApi, exigir, type Usuario } from './cliente'

export const claves = {
  sesion: ['sesion'] as const,
  tableros: ['tableros'] as const,
  tablero: (id: string) => ['tableros', id] as const,
  inicio: (id: string) => ['inicio', id] as const,
  dias: (id: string) => ['dia', id] as const,
  dia: (id: string, fecha: string) => ['dia', id, fecha] as const,
  linea: (id: string, fecha: string, cuadrante: number) => ['linea', id, fecha, cuadrante] as const,
  mes: (id: string, mes: string) => ['mes', id, mes] as const,
  matriz: (id: string, mes: string) => ['matriz', id, mes] as const,
  metas: (id: string, mes: string) => ['metas', id, mes] as const,
  rutina: (id: string, mes: string) => ['rutina', id, mes] as const,
  cincos: (id: string, mes: string) => ['cincos', id, mes] as const,
  avisos: (id: string, anio: number) => ['avisos', id, anio] as const,
  auditoria: (id: string, anio: number, filtros: FiltrosAuditoria) =>
    ['auditoria', id, anio, filtros] as const,
  contramedidas: (id: string, anio: number, formato: string) =>
    ['contramedidas', id, anio, formato] as const,
  plantilla: (id: string) => ['plantilla', id] as const,
  ajustesPlantilla: (id: string) => ['ajustes', id, 'plantilla'] as const,
  ajustesPuestos: (id: string) => ['ajustes', id, 'puestos'] as const,
  presencia: (id: string) => ['presencia', id] as const,
  autorizadores: (id: string) => ['autorizadores', id] as const,
  leyenda: ['leyenda'] as const,
  grupos: ['grupos'] as const,
  planta: ['planta'] as const,
  control: (mes: string, filtros: FiltrosControl) => ['control', mes, filtros] as const,
  adminCuentas: ['admin', 'cuentas'] as const,
  adminTableros: ['admin', 'tableros'] as const,
}

const MINUTO = 60_000

/** Quién tiene la sesión abierta, o null. Un 401 aquí no es un error: es «nadie». */
export const consultaSesion = queryOptions({
  queryKey: claves.sesion,
  queryFn: async ({ signal }): Promise<Usuario | null> => {
    try {
      return await exigir(api.GET('/api/sesion', { signal }))
    } catch (e) {
      if (esErrorApi(e) && e.estado === 401) return null
      throw e
    }
  },
  staleTime: 5 * MINUTO,
})

export const consultaTableros = queryOptions({
  queryKey: claves.tableros,
  queryFn: ({ signal }) => exigir(api.GET('/api/tableros', { signal })),
  staleTime: MINUTO,
})

export const consultaTablero = (tableroId: string) =>
  queryOptions({
    queryKey: claves.tablero(tableroId),
    queryFn: ({ signal }) =>
      exigir(api.GET('/api/tableros/{tablero_id}', { params: { path: { tablero_id: tableroId } }, signal })),
    staleTime: MINUTO,
  })

export const consultaDia = (tableroId: string, fecha: string) =>
  queryOptions({
    queryKey: claves.dia(tableroId, fecha),
    queryFn: ({ signal }) =>
      exigir(
        api.GET('/api/tableros/{tablero_id}/asistencia/{fecha}', {
          params: { path: { tablero_id: tableroId, fecha } },
          signal,
        }),
      ),
    staleTime: 10_000,
  })

export const consultaLinea = (tableroId: string, fecha: string, cuadrante: number) =>
  queryOptions({
    queryKey: claves.linea(tableroId, fecha, cuadrante),
    queryFn: ({ signal }) =>
      exigir(
        api.GET('/api/tableros/{tablero_id}/linea/{fecha}', {
          params: { path: { tablero_id: tableroId, fecha }, query: { cuadrante } },
          signal,
        }),
      ),
    staleTime: 10_000,
  })

export const consultaMatriz = (tableroId: string, mes: string) =>
  queryOptions({
    queryKey: claves.matriz(tableroId, mes),
    queryFn: ({ signal }) =>
      exigir(
        api.GET('/api/tableros/{tablero_id}/matriz/{mes}', {
          params: { path: { tablero_id: tableroId, mes } },
          signal,
        }),
      ),
    staleTime: 15_000,
  })

export const consultaMes = (tableroId: string, mes: string) =>
  queryOptions({
    queryKey: claves.mes(tableroId, mes),
    queryFn: ({ signal }) =>
      exigir(
        api.GET('/api/tableros/{tablero_id}/mes/{mes}', {
          params: { path: { tablero_id: tableroId, mes } },
          signal,
        }),
      ),
    staleTime: 15_000,
  })

export const consultaMetas = (tableroId: string, mes: string) =>
  queryOptions({
    queryKey: claves.metas(tableroId, mes),
    queryFn: ({ signal }) =>
      exigir(
        api.GET('/api/tableros/{tablero_id}/metas/{mes}', {
          params: { path: { tablero_id: tableroId, mes } },
          signal,
        }),
      ),
    staleTime: 15_000,
  })

export const consultaRutina = (tableroId: string, mes: string) =>
  queryOptions({
    queryKey: claves.rutina(tableroId, mes),
    queryFn: ({ signal }) =>
      exigir(
        api.GET('/api/tableros/{tablero_id}/rutina/{mes}', {
          params: { path: { tablero_id: tableroId, mes } },
          signal,
        }),
      ),
    staleTime: 15_000,
  })

export const consultaCincos = (tableroId: string, mes: string) =>
  queryOptions({
    queryKey: claves.cincos(tableroId, mes),
    queryFn: ({ signal }) =>
      exigir(
        api.GET('/api/tableros/{tablero_id}/cincos/{mes}', {
          params: { path: { tablero_id: tableroId, mes } },
          signal,
        }),
      ),
    staleTime: 15_000,
  })

export const consultaContramedidas = (tableroId: string, anio: number, formato: string) =>
  queryOptions({
    queryKey: claves.contramedidas(tableroId, anio, formato),
    queryFn: ({ signal }) =>
      exigir(
        api.GET('/api/tableros/{tablero_id}/contramedidas/{anio}', {
          params: { path: { tablero_id: tableroId, anio }, query: { formato } },
          signal,
        }),
      ),
    staleTime: 15_000,
  })

export const consultaAvisos = (tableroId: string, anio: number) =>
  queryOptions({
    queryKey: claves.avisos(tableroId, anio),
    queryFn: ({ signal }) =>
      exigir(
        api.GET('/api/tableros/{tablero_id}/avisos/{anio}', {
          params: { path: { tablero_id: tableroId, anio } },
          signal,
        }),
      ),
    staleTime: 15_000,
  })

export type FiltrosAuditoria = {
  mes?: number
  entidad?: string
  usuario?: string
  texto?: string
  desde?: number
}

export const consultaAuditoria = (tableroId: string, anio: number, filtros: FiltrosAuditoria) =>
  queryOptions({
    queryKey: claves.auditoria(tableroId, anio, filtros),
    queryFn: ({ signal }) =>
      exigir(
        api.GET('/api/tableros/{tablero_id}/auditoria/{anio}', {
          params: { path: { tablero_id: tableroId, anio }, query: filtros },
          signal,
        }),
      ),
    staleTime: 15_000,
  })

export const consultaOpcionesPlantilla = (tableroId: string, procedencia: string) =>
  queryOptions({
    queryKey: [...claves.plantilla(tableroId), 'opciones', procedencia] as const,
    queryFn: ({ signal }) =>
      exigir(
        api.GET('/api/tableros/{tablero_id}/plantilla/opciones', {
          params: { path: { tablero_id: tableroId }, query: { procedencia } },
          signal,
        }),
      ),
    staleTime: 30_000,
  })

export const consultaAjustesPlantilla = (tableroId: string) =>
  queryOptions({
    queryKey: claves.ajustesPlantilla(tableroId),
    queryFn: ({ signal }) =>
      exigir(
        api.GET('/api/tableros/{tablero_id}/ajustes/plantilla', {
          params: { path: { tablero_id: tableroId } },
          signal,
        }),
      ),
    staleTime: 15_000,
  })

export const consultaAjustesPuestos = (tableroId: string) =>
  queryOptions({
    queryKey: claves.ajustesPuestos(tableroId),
    queryFn: ({ signal }) =>
      exigir(
        api.GET('/api/tableros/{tablero_id}/ajustes/puestos', {
          params: { path: { tablero_id: tableroId } },
          signal,
        }),
      ),
    staleTime: 15_000,
  })

export const consultaAutorizadores = (tableroId: string) =>
  queryOptions({
    queryKey: claves.autorizadores(tableroId),
    queryFn: ({ signal }) =>
      exigir(api.GET('/api/tableros/{tablero_id}/autorizadores', { params: { path: { tablero_id: tableroId } }, signal })),
    staleTime: MINUTO,
  })

export const consultaTurnos = queryOptions({
  queryKey: ['turnos'] as const,
  queryFn: ({ signal }) => exigir(api.GET('/api/turnos', { signal })),
  staleTime: 10 * MINUTO,
})

export const consultaLeyenda = queryOptions({
  queryKey: claves.leyenda,
  queryFn: ({ signal }) => exigir(api.GET('/api/leyenda', { signal })),
  staleTime: Number.POSITIVE_INFINITY,
})

export type FiltrosControl = { cc?: string; grupo?: string; regla?: string }

/**
 * Inicio del tablero. Resume todo lo demás, así que se da por viejo pronto:
 * al volver de capturar se pide otra vez y lo capturado ya no sale como
 * pendiente.
 */
export const consultaInicio = (tableroId: string) =>
  queryOptions({
    queryKey: claves.inicio(tableroId),
    queryFn: ({ signal }) =>
      exigir(api.GET('/api/tableros/{tablero_id}/inicio', { params: { path: { tablero_id: tableroId } }, signal })),
    staleTime: 10_000,
  })

export const consultaControl = (mes: string, filtros: FiltrosControl = {}) =>
  queryOptions({
    queryKey: claves.control(mes, filtros),
    queryFn: ({ signal }) =>
      exigir(api.GET('/api/control/{mes}', { params: { path: { mes }, query: filtros }, signal })),
    staleTime: 30_000,
  })

export const consultaAdminCuentas = queryOptions({
  queryKey: claves.adminCuentas,
  queryFn: ({ signal }) => exigir(api.GET('/api/admin/cuentas', { signal })),
  staleTime: 15_000,
})

export const consultaAdminTableros = queryOptions({
  queryKey: claves.adminTableros,
  queryFn: ({ signal }) => exigir(api.GET('/api/admin/tableros', { signal })),
  staleTime: 15_000,
})

export const consultaPlanta = queryOptions({
  queryKey: claves.planta,
  queryFn: ({ signal }) => exigir(api.GET('/api/planta', { signal })),
  staleTime: 5 * MINUTO,
})

export const consultaGrupos = queryOptions({
  queryKey: claves.grupos,
  queryFn: ({ signal }) => exigir(api.GET('/api/grupos', { signal })),
  staleTime: 60 * MINUTO,
})
