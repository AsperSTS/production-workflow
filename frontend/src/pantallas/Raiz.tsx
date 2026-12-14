import { Outlet, useRouter } from '@tanstack/react-router'
import { useEffect } from 'react'
import { instalarFocoSobreColumnaFija } from '@/lib/foco-columna-fija'

export function Raiz() {
  const enrutador = useRouter()
  useEffect(
    () => enrutador.subscribe('onRendered', ({ fromLocation, pathChanged }) => {
      // Solo una navegación entre pantallas: filtrar o actualizar datos no
      // debe quitar el foco al campo ni alterar el desplazamiento del historial.
      if (!fromLocation || !pathChanged) return
      document.getElementById('contenido')?.focus({ preventScroll: true })
    }),
    [enrutador],
  )

  // El foco de teclado no puede quedar debajo de la columna fija de una rejilla.
  useEffect(() => instalarFocoSobreColumnaFija(), [])

  return (
    <>
      <a
        href="#contenido"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-[60] focus:rounded-control focus:bg-primary focus:px-4 focus:py-2 focus:text-on-primary"
      >
        Saltar al contenido
      </a>
      <Outlet />
    </>
  )
}
