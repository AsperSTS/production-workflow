import { MoveRight } from 'lucide-react'

/**
 * Aviso de que la rejilla sigue hacia la derecha, solo donde la columna de
 * etiquetas deja de ser fija (menos de 768 px). En un teléfono la barra de
 * desplazamiento no se ve, y una hoja que muestra solo su primera columna
 * parece vacía.
 */
export function PistaDesplazamiento({ children }: { children: string }) {
  return (
    <p className="flex items-center gap-1.5 px-3 pb-2 text-label font-normal text-fg-muted md:hidden">
      <MoveRight aria-hidden className="size-3.5" />
      {children}
    </p>
  )
}
