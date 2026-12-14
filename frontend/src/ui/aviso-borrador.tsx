import { useBlocker } from '@tanstack/react-router'
import { useEffect } from 'react'
import { Boton } from './boton'
import { Dialogo } from './dialogo'

/** No persiste datos privados: conserva el formulario hasta decidir salir. */
export function AvisoBorrador({ cambios, cierreSolicitado, alCancelarCierre, alDescartar }: {
  cambios: boolean
  cierreSolicitado: boolean
  alCancelarCierre: () => void
  alDescartar: () => void
}) {
  const bloqueo = useBlocker({
    shouldBlockFn: ({ next }) => cambios && next.pathname !== '/entrar',
    disabled: !cambios,
    enableBeforeUnload: cambios,
    withResolver: true,
  })
  useEffect(() => {
    if (!cambios && bloqueo.status === 'blocked') bloqueo.reset()
  }, [cambios, bloqueo])

  function seguirEditando() {
    bloqueo.reset?.()
    alCancelarCierre()
  }

  return (
    <Dialogo.Raiz open={cambios && (cierreSolicitado || bloqueo.status === 'blocked')}
      onOpenChange={(abierto) => { if (!abierto) seguirEditando() }}>
      <Dialogo.Contenido>
        <Dialogo.Titulo>Cambios sin guardar</Dialogo.Titulo>
        <Dialogo.Descripcion>
          Los cambios de este formulario todavía no se han guardado. Puedes seguir editando o descartarlos para salir.
        </Dialogo.Descripcion>
        <div className="mt-6 flex flex-col gap-3 sm:flex-row sm:justify-end">
          <Boton variante="primario" onClick={seguirEditando}>Seguir editando</Boton>
          <Boton variante="fantasma" onClick={() => {
            bloqueo.proceed?.()
            alDescartar()
          }}>Descartar cambios</Boton>
        </div>
      </Dialogo.Contenido>
    </Dialogo.Raiz>
  )
}
