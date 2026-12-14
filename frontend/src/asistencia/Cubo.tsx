import { type KeyboardEvent, memo } from 'react'
import type { Leyenda, Marca } from '@/api/cliente'
import { cn } from '@/lib/cn'
import { FONDO_TIPO } from './marcas'
import { describir } from './textos'

/**
 * El cubo: los cuatro cuadrantes de un día.
 *
 *     ┌─────┬─────┐
 *     │ C1  │ C2  │   en el sentido de las manecillas del reloj,
 *     ├─────┼─────┤   igual que la rotación real del turno
 *     │ C4  │ C3  │
 *     └─────┴─────┘
 *
 * Las filas accesibles siguen la disposición visual C1-C2 / C4-C3.
 * La tabla alternativa presenta los cuatro cuadrantes en orden del turno.
 */

const LUGAR: Record<number, string> = {
  1: 'rounded-tl-[3px]',
  2: 'rounded-tr-[3px]',
  3: 'rounded-br-[3px]',
  4: 'rounded-bl-[3px]',
}

const SIN_RESALTES: readonly number[] = []

type PropsCubo = {
  nc: string
  nombre: string
  filaInicio: number
  marcas: Marca[]
  leyenda: Leyenda
  rangos: readonly string[] | null
  /** Cuadrante tocado en este cubo: se ve marcado en carbón. */
  seleccionado: number | null
  /** El único cuadrante de la rejilla al que llega el tabulador. */
  enfocable: number | null
  /** Cuadrantes con algo que se debe corregir. */
  resaltes?: readonly number[]
  registrar: (clave: string, boton: HTMLButtonElement | null) => void
  alActivar: (nc: string, cuadrante: number, boton: HTMLButtonElement) => void
  alTecla: (nc: string, cuadrante: number, e: KeyboardEvent<HTMLButtonElement>) => void
}

export const Cubo = memo(function Cubo({
  nc,
  nombre,
  filaInicio,
  marcas,
  leyenda,
  rangos,
  seleccionado,
  enfocable,
  resaltes = SIN_RESALTES,
  registrar,
  alActivar,
  alTecla,
}: PropsCubo) {
  return (
    <div role="presentation" translate="no" className="flex shrink-0 flex-col gap-px rounded-cell border border-line-control bg-line-control/50">
      {[[1, 2], [4, 3]].map((cuadrantes, fila) => (
        <div key={fila} role="row" aria-rowindex={filaInicio + fila} aria-label={nombre} className="grid grid-cols-2 gap-px">
          {cuadrantes.map((q, col) => {
            const m = marcas.find((marca) => marca.cuadrante === q)
            if (!m) return null
            const rango = rangos?.[q - 1]
            const conHallazgo = resaltes.includes(q)
            const lectura = m.codigo ? `${m.codigo}, ${describir(m, leyenda)}` : 'sin marcar'
            const clave = `${nc}:${q}`
            return (
              <div key={q} role="gridcell" aria-colindex={col + 1}>
                <button
                  ref={(boton) => {
                    registrar(clave, boton)
                    return () => registrar(clave, null)
                  }}
                  type="button"
                  tabIndex={enfocable === q ? 0 : -1}
                  aria-label={`${nombre}, cuadrante ${q}${rango ? ` (${rango})` : ''}: ${lectura}${conHallazgo ? ', con hallazgo por corregir' : ''}`}
                  aria-haspopup="dialog"
                  onClick={(e) => alActivar(nc, q, e.currentTarget)}
                  onKeyDown={(e) => alTecla(nc, q, e)}
                  className={cn(
                    // 28 px con ratón (WCAG pide 24); 44 px con el dedo, en tablet.
                    'relative flex h-7 w-16 items-center justify-center text-cell text-fg transition-shadow duration-150 [outline-offset:-3px] pointer-coarse:h-11',
                    LUGAR[q],
                    FONDO_TIPO[m.tipo] ?? 'bg-white',
                    conHallazgo && 'shadow-[inset_0_0_0_2px_var(--color-danger)]',
                    seleccionado === q && 'shadow-[inset_0_0_0_3px_var(--color-primary)]',
                  )}
                >
                  <span translate="no">{m.codigo}</span>
                  {conHallazgo ? <span aria-hidden className="absolute top-1 right-1 size-1.5 rounded-full bg-danger" /> : null}
                </button>
              </div>
            )
          })}
        </div>
      ))}
    </div>
  )
})
