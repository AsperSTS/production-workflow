import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef } from 'react'
import { api, esErrorApi, exigir } from '@/api/cliente'
import { claves } from '@/api/consultas'

/** El servidor da el tablero por libre a los 150 s sin latido (core/sesiones.py). */
const LATIDO_MS = 30_000

const salidasPendientes = new Map<string, number>()

/**
 * Estar dentro del tablero.
 *
 * Mientras la pantalla está abierta se renueva la presencia cada 30 s: así el
 * portavoz tiene prioridad de captura y los demás entran en modo consulta. Si
 * la computadora se apaga de golpe, el latido deja de llegar y el tablero
 * queda libre solo, sin dejar a nadie bloqueado.
 */
export function usePresencia(tableroId: string) {
  const queryClient = useQueryClient()
  const consulta = useQuery({
    queryKey: claves.presencia(tableroId),
    queryFn: () =>
      exigir(api.POST('/api/tableros/{tablero_id}/presencia', { params: { path: { tablero_id: tableroId } } })),
    refetchInterval: LATIDO_MS,
    refetchIntervalInBackground: true,
    staleTime: 0,
    gcTime: 0,
    retry: false,
  })

  // Si cambia quién captura (entró o salió el portavoz), el día se vuelve a
  // pedir: el servidor es quien dice si esta sesión puede escribir.
  const conflicto = esErrorApi(consulta.error) && consulta.error.estado === 409
  const modo = consulta.data ? (consulta.data.solo_lectura ? 'consulta' : 'captura') : conflicto ? 'ocupado' : null
  const modoPrevio = useRef(modo)
  useEffect(() => {
    if (modoPrevio.current !== null && modo !== null && modoPrevio.current !== modo) {
      void queryClient.invalidateQueries({ queryKey: claves.dias(tableroId) })
    }
    if (modo !== null) modoPrevio.current = modo
  }, [modo, tableroId, queryClient])

  // Salir del tablero lo libera en el momento, también al cerrar la pestaña.
  useEffect(() => {
    clearTimeout(salidasPendientes.get(tableroId))
    const url = `/api/tableros/${encodeURIComponent(tableroId)}/presencia`
    const salir = () => {
      void fetch(url, {
        method: 'DELETE',
        keepalive: true,
        credentials: 'same-origin',
        headers: { 'X-Tableros': '1' },
      }).catch(() => undefined)
    }
    window.addEventListener('pagehide', salir)
    return () => {
      window.removeEventListener('pagehide', salir)
      // Diferido: si el mismo tablero se vuelve a montar enseguida (modo
      // estricto de React, o una recarga de la ruta), la salida se cancela.
      salidasPendientes.set(tableroId, window.setTimeout(salir, 0))
    }
  }, [tableroId])

  return { consulta, modo, conflicto }
}
