import { useBlocker } from '@tanstack/react-router'
import { useEffect } from 'react'
import { Boton } from './boton'
import { Dialogo } from './dialogo'

/** Conserva la pantalla y sus errores hasta que termine la petición. */
export function AvisoGuardado({ guardando }: { guardando: boolean }) {
  const bloqueo = useBlocker({
    // Salir o una sesión vencida deben poder ocultar los datos privados.
    shouldBlockFn: ({ next }) => guardando && next.pathname !== '/entrar',
    disabled: !guardando,
    enableBeforeUnload: guardando,
    withResolver: true,
  })
  useEffect(() => {
    // También al fallar: quedarse permite leer el error y reintentar.
    if (!guardando && bloqueo.status === 'blocked') bloqueo.reset()
  }, [guardando, bloqueo])
  return (
    <Dialogo.Raiz open={guardando && bloqueo.status === 'blocked'}
      onOpenChange={(abierto) => { if (!abierto) bloqueo.reset?.() }}>
      <Dialogo.Contenido>
        <Dialogo.Titulo>Guardado en curso</Dialogo.Titulo>
        <Dialogo.Descripcion>
          Hay cambios que todavía no se han sincronizado. Espera a que termine el guardado antes de salir.
        </Dialogo.Descripcion>
        <div className="mt-6 flex justify-end">
          <Boton variante="primario" onClick={() => bloqueo.reset?.()}>Seguir aquí</Boton>
        </div>
      </Dialogo.Contenido>
    </Dialogo.Raiz>
  )
}
