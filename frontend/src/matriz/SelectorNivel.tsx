import { Popover } from '@base-ui/react/popover'
import { Check, X } from 'lucide-react'
import { useRef } from 'react'
import type { Leyenda } from '@/api/cliente'
import { FONDO_NIVEL } from '@/asistencia/marcas'
import { cn } from '@/lib/cn'
import { titulo } from '@/lib/texto'
import { Boton, estiloBoton } from '@/ui/boton'

export type Celda = { nc: string; nombre: string; puesto: number; descripcion: string; nivel?: number }

type PropsSelector = {
  celda: (Celda & { ancla: HTMLElement }) | null
  leyenda: Leyenda
  alElegir: (nivel: number | null) => void
  alCerrar: () => void
}

/** Los cinco niveles, cada uno con su explicación completa: el número solo no dice nada. */
export function SelectorNivel({ celda, leyenda, alElegir, alCerrar }: PropsSelector) {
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
          <Popover.Popup className="max-h-[min(32rem,var(--available-height))] w-[min(calc(100vw-1.5rem),30rem)] origin-[var(--transform-origin)] overflow-y-auto rounded-card border border-line bg-surface p-4 shadow-pop outline-none transition-[opacity,scale] duration-150 data-[ending-style]:scale-95 data-[ending-style]:opacity-0 data-[starting-style]:scale-95 data-[starting-style]:opacity-0">
            {celda ? (
              <>
                <div className="flex items-start gap-3">
                  <div className="min-w-0 flex-1">
                    <Popover.Title className="text-subtitle">
                      {titulo(celda.nombre)} · puesto {celda.puesto}
                    </Popover.Title>
                    <Popover.Description className="text-body text-fg-muted">{celda.descripcion}</Popover.Description>
                  </div>
                  <Popover.Close aria-label="Cerrar" className={estiloBoton({ variante: 'fantasma', tamano: 'icono-sm' })}>
                    <X aria-hidden />
                  </Popover.Close>
                </div>

                <ul className="mt-3 flex flex-col gap-2">
                  {leyenda.niveles.map((n) => (
                    <li key={n.nivel}>
                      <button
                        type="button"
                        aria-pressed={celda.nivel === n.nivel}
                        onClick={() => alElegir(n.nivel)}
                        className={cn(
                          'flex w-full items-center gap-3 rounded-control border border-nivel-borde px-3 py-2 text-left text-body transition-colors duration-150 hover:border-primary',
                          FONDO_NIVEL[n.nivel],
                          celda.nivel === n.nivel && 'border-2 border-primary font-medium',
                        )}
                      >
                        <span className="w-4 shrink-0 text-cell tabular-nums">{n.nivel}</span>
                        <span className="min-w-0 flex-1">
                          <span className="block font-medium">{n.corto}</span>
                          <span className="block text-label font-normal">{n.largo}</span>
                        </span>
                        {celda.nivel === n.nivel ? <Check aria-hidden className="size-4 shrink-0" /> : null}
                      </button>
                    </li>
                  ))}
                </ul>

                <div className="mt-3 flex justify-end">
                  <Boton variante="fantasma" tamano="sm" disabled={celda.nivel === undefined} onClick={() => alElegir(null)}>
                    Quitar el nivel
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
