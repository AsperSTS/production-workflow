import { useIsMutating } from '@tanstack/react-query'
import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import { AvisoBorrador } from './aviso-borrador'
import { Dialogo } from './dialogo'

const ContextoBorrador = createContext<(cambios: boolean) => void>(() => {})

/** Compara valores de formulario, sin guardar el borrador en almacenamiento. */
export function useBorradorFormulario(datos: Record<string, unknown>) {
  const informar = useContext(ContextoBorrador)
  const actual = JSON.stringify(datos)
  const inicial = useRef(actual)
  useEffect(() => { informar(actual !== inicial.current) }, [actual, informar])
}

/** Una misma salida para Cancelar, Escape, cierre y navegación. */
export function DialogoFormulario({ abierto, alCerrar, children, className }: {
  abierto: boolean
  alCerrar: () => void
  children: (solicitarCerrar: () => void) => ReactNode
  className?: string
}) {
  const guardando = useIsMutating() > 0
  const [borrador, setBorrador] = useState(false)
  const [cierreSolicitado, setCierreSolicitado] = useState(false)
  useEffect(() => {
    if (!abierto) { setBorrador(false); setCierreSolicitado(false) }
  }, [abierto])
  function solicitarCerrar() {
    if (guardando) return
    if (borrador) setCierreSolicitado(true)
    else alCerrar()
  }
  return (
    <Dialogo.Raiz open={abierto} onOpenChange={(valor) => { if (!valor) solicitarCerrar() }}>
      <Dialogo.Contenido className={className}>
        <ContextoBorrador.Provider value={setBorrador}>
          {abierto ? children(solicitarCerrar) : null}
        </ContextoBorrador.Provider>
        <AvisoBorrador cambios={abierto && borrador && !guardando} cierreSolicitado={cierreSolicitado}
          alCancelarCierre={() => setCierreSolicitado(false)}
          alDescartar={() => { setBorrador(false); setCierreSolicitado(false); alCerrar() }} />
      </Dialogo.Contenido>
    </Dialogo.Raiz>
  )
}
