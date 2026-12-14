import { Popover } from '@base-ui/react/popover'
import { Check, X } from 'lucide-react'
import type { PuntoCincoS } from '@/api/cliente'
import { cn } from '@/lib/cn'
import { Boton, estiloBoton } from '@/ui/boton'
import { type EstadoCincoS, RESULTADOS } from './estados'

export type CasillaPunto = {
  punto: PuntoCincoS
  fecha: string
  fechaTexto: string
  estado: EstadoCincoS
  ancla: HTMLElement
}

type PropsSelector = {
  casilla: CasillaPunto | null
  alElegir: (estado: EstadoCincoS) => void
  alCerrar: () => void
}

/**
 * Los seis resultados de un punto de 5S.
 *
 * El número de la contramedida no se teclea, a diferencia del escritorio: lo
 * asigna el servidor al abrirla. Escribirlo a mano era copiar de una hoja a
 * otra, que es justo donde se pierde el rastro.
 */
export function SelectorPunto5S({ casilla, alElegir, alCerrar }: PropsSelector) {
  return (
    <Popover.Root
      open={Boolean(casilla)}
      onOpenChange={(abierto) => {
        if (!abierto) alCerrar()
      }}
    >
      <Popover.Portal>
        <Popover.Positioner
          anchor={casilla?.ancla ?? null}
          positionMethod="fixed"
          side="bottom"
          align="center"
          sideOffset={6}
          collisionPadding={12}
          className="z-40"
        >
          <Popover.Popup className="w-[min(calc(100vw-1.5rem),30rem)] origin-[var(--transform-origin)] rounded-card border border-line bg-surface p-4 shadow-pop outline-none transition-[opacity,scale] duration-150 data-[ending-style]:scale-95 data-[ending-style]:opacity-0 data-[starting-style]:scale-95 data-[starting-style]:opacity-0">
            {casilla ? (
              <>
                <div className="flex items-start gap-3">
                  <div className="min-w-0 flex-1">
                    <Popover.Title className="text-subtitle">
                      Punto {casilla.punto.orden} · {casilla.fechaTexto}
                    </Popover.Title>
                    <Popover.Description className="text-body text-fg-muted">
                      {casilla.punto.categoria_nombre}: {casilla.punto.texto}
                    </Popover.Description>
                  </div>
                  <Popover.Close
                    aria-label="Cerrar"
                    className={estiloBoton({ variante: 'fantasma', tamano: 'icono-sm' })}
                  >
                    <X aria-hidden />
                  </Popover.Close>
                </div>

                <ul className="mt-3 flex flex-col gap-2">
                  {RESULTADOS.map((r) => (
                    <li key={r.estado}>
                      <button
                        type="button"
                        aria-pressed={casilla.estado === r.estado}
                        onClick={() => alElegir(r.estado)}
                        className={cn(
                          'flex w-full items-start gap-3 rounded-control border border-line-control px-3 py-2 text-left transition-colors duration-150 hover:border-primary',
                          r.clase,
                          casilla.estado === r.estado && 'border-2 border-primary',
                        )}
                      >
                        <span aria-hidden className="w-5 shrink-0 pt-0.5 text-center text-cell">
                          {r.simbolo}
                        </span>
                        <span className="min-w-0 flex-1">
                          <span className={cn('block text-body', casilla.estado === r.estado && 'font-semibold')}>
                            {r.texto}
                          </span>
                          <span className="block text-label font-normal text-fg-muted">{r.detalle}</span>
                        </span>
                        {casilla.estado === r.estado ? <Check aria-hidden className="mt-0.5 size-4 shrink-0" /> : null}
                      </button>
                    </li>
                  ))}
                </ul>

                <div className="mt-3 flex justify-end">
                  <Boton variante="fantasma" tamano="sm" disabled={!casilla.estado} onClick={() => alElegir('')}>
                    Dejar sin revisar
                  </Boton>
                </div>
              </>
            ) : null}
          </Popover.Popup>
        </Popover.Positioner>
      </Popover.Portal>
    </Popover.Root>
  )
}
