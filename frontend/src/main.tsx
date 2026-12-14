import './estilos.css'
import { MutationCache, QueryCache, QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { RouterProvider } from '@tanstack/react-router'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { api, esErrorApi } from '@/api/cliente'
import { claves } from '@/api/consultas'
import { crearEnrutador } from '@/enrutador'

let reubicando = false

/**
 * Si la sesión se acaba a media captura (pasaron las 12 h, o alguien reinició
 * el PIN), cualquier llamada lo detecta. Aquí solo se olvida al usuario: la
 * ruta decide a dónde mandarlo, y guarda en «volver» dónde estaba.
 */
function alFallar(error: unknown) {
  if (!esErrorApi(error) || reubicando || !enrutador) return
  if (error.codigo === 'sin_sesion') {
    queryClient.setQueryData(claves.sesion, null)
  } else if (error.codigo === 'pin_temporal') {
    queryClient.removeQueries({ queryKey: claves.sesion })
  } else {
    return
  }
  reubicando = true
  void enrutador.invalidate().finally(() => {
    reubicando = false
  })
}

const queryClient = new QueryClient({
  queryCache: new QueryCache({ onError: alFallar }),
  mutationCache: new MutationCache({ onError: alFallar }),
  defaultOptions: {
    queries: {
      // Solo se reintenta si no hubo red: un 403 o un 404 no cambian por insistir.
      retry: (intentos, error) => esErrorApi(error) && error.estado === 0 && intentos < 2,
    },
    mutations: { retry: false },
  },
})

let enrutador: ReturnType<typeof crearEnrutador> | undefined

async function arrancar() {
  const raiz = document.getElementById('raiz')
  if (!raiz) throw new Error('Falta el elemento #raiz en index.html')

  // Solo en desarrollo: la interfaz contra una API simulada (src/muestras).
  // En la compilación de producción este bloque no existe.
  if (import.meta.env.DEV) {
    const { activarSiSePide, simulador } = await import('./muestras/simulador')
    const destino = activarSiSePide()
    if (destino) window.history.replaceState(null, '', destino)
    api.use(simulador)
  }

  enrutador = crearEnrutador(queryClient)
  createRoot(raiz).render(
    <StrictMode>
      <QueryClientProvider client={queryClient}>
        <RouterProvider router={enrutador} />
      </QueryClientProvider>
    </StrictMode>,
  )
}

void arrancar()
