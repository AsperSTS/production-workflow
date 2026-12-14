import { useSyncExternalStore } from 'react'

/** Si la pantalla cumple una media query, y se actualiza al girar o redimensionar. */
export function useMedia(consulta: string): boolean {
  return useSyncExternalStore(
    (avisar) => {
      const lista = window.matchMedia(consulta)
      lista.addEventListener('change', avisar)
      return () => lista.removeEventListener('change', avisar)
    },
    () => window.matchMedia(consulta).matches,
    () => false,
  )
}

/**
 * Si conviene autoenfocar el primer campo: solo con ratón o teclado. En un
 * teléfono, el foco automático abre el teclado virtual y tapa la pantalla.
 */
export function useAutoFoco(): boolean {
  return useMedia('(pointer: fine)')
}
