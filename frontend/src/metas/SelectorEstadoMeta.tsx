import { Popover } from '@base-ui/react/popover'
import { Check, X } from 'lucide-react'
import { useRef } from 'react'
import { cn } from '@/lib/cn'
import { Boton, estiloBoton } from '@/ui/boton'
import { type EstadoMeta, ESTADOS } from './estados'

export type CeldaMeta = {
  /** Qué se está marcando: «Meta 1», «Seguridad», «Semana 37»… */
  titulo: string
  detalle: string
  estado: EstadoMeta
  ancla: HTMLElement
}

type PropsSelector = {
  celda: CeldaMeta | null
  alElegir: (estado: EstadoMeta) => void
  alCerrar: () => void
}

/** Los tres estados del formato, cada uno con su nombre completo y su símbolo. */
export function SelectorEstadoMeta({ celda, alElegir, alCerrar }: PropsSelector) {
  const anclaRef = useRef<HTMLElement | null>(celda?.ancla ?? null)
  anclaRef.current = celda?.ancla ?? null

  return (
    <Popover.Root
      open={Boolean(celda)}
      onOpenChange={(abierto) => {
        if (!abierto) alCerrar()
      }}
    >
      <Popover.Portal>
        <Popover.Positioner
          anchor={celda?.ancla ?? null}
          positionMethod="fixed"
          side="bottom"
          align="center"
          sideOffset={6}
          collisionPadding={12}
          className="z-40"
        >
          <Popover.Popup className="w-[min(calc(100vw-1.5rem),26rem)] origin-[var(--transform-origin)] rounded-card border border-line bg-surface p-4 shadow-pop outline-none transition-[opacity,scale] duration-150 data-[ending-style]:scale-95 data-[ending-style]:opacity-0 data-[starting-style]:scale-95 data-[starting-style]:opacity-0">
            {celda ? (
              <>
                <div className="flex items-start gap-3">
                  <div className="min-w-0 flex-1">
                    <Popover.Title className="text-subtitle">{celda.titulo}</Popover.Title>
                    <Popover.Description className="text-body text-fg-muted">{celda.detalle}</Popover.Description>
                  </div>
                  <Popover.Close aria-label="Cerrar" className={estiloBoton({ variante: 'fantasma', tamano: 'icono-sm' })}>
                    <X aria-hidden />
                  </Popover.Close>
                </div>

                <ul className="mt-3 flex flex-col gap-2">
                  {ESTADOS.map((e) => (
                    <li key={e.estado}>
                      <button
                        type="button"
                        aria-pressed={celda.estado === e.estado}
                        onClick={() => alElegir(e.estado)}
                        className={cn(
                          'flex w-full items-center gap-3 rounded-control border border-line-control px-3 py-2 text-left text-body transition-colors duration-150 hover:border-primary',
                          e.clase,
                          celda.estado === e.estado && 'border-2 border-primary font-semibold',
                        )}
                      >
                        <span aria-hidden className="w-4 shrink-0 text-center text-cell">
                          {e.simbolo}
                        </span>
                        <span className="min-w-0 flex-1">{e.texto}</span>
                        {celda.estado === e.estado ? <Check aria-hidden className="size-4 shrink-0" /> : null}
                      </button>
                    </li>
                  ))}
                </ul>

                <div className="mt-3 flex justify-end">
                  <Boton variante="fantasma" tamano="sm" disabled={!celda.estado} onClick={() => alElegir('')}>
                    Dejar en blanco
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
