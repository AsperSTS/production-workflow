import { Popover } from '@base-ui/react/popover'
import { Check, X } from 'lucide-react'
import type { PuntoRutina } from '@/api/cliente'
import { cn } from '@/lib/cn'
import { Boton, estiloBoton } from '@/ui/boton'
import { type EstadoRutina, RESULTADOS } from './estados'

export type CeldaPunto = {
  punto: PuntoRutina
  fecha: string
  fechaTexto: string
  estado: EstadoRutina
  ancla: HTMLElement
}

type PropsSelector = {
  celda: CeldaPunto | null
  alElegir: (estado: EstadoRutina) => void
  alCerrar: () => void
}

/**
 * Los cinco resultados de un punto, cada uno con el criterio del formato.
 *
 * El criterio va escrito junto a la opción a propósito: en el papel está en una
 * hoja aparte que nadie saca, y por eso «conforme» acaba significando cosas
 * distintas según quién evalúe.
 */
export function SelectorPunto({ celda, alElegir, alCerrar }: PropsSelector) {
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
          <Popover.Popup className="w-[min(calc(100vw-1.5rem),30rem)] origin-[var(--transform-origin)] rounded-card border border-line bg-surface p-4 shadow-pop outline-none transition-[opacity,scale] duration-150 data-[ending-style]:scale-95 data-[ending-style]:opacity-0 data-[starting-style]:scale-95 data-[starting-style]:opacity-0">
            {celda ? (
              <>
                <div className="flex items-start gap-3">
                  <div className="min-w-0 flex-1">
                    <Popover.Title className="text-subtitle">
                      Punto {celda.punto.numero} · {celda.fechaTexto}
                    </Popover.Title>
                    <Popover.Description className="text-body text-fg-muted">{celda.punto.titulo}</Popover.Description>
                  </div>
                  <Popover.Close
                    aria-label="Cerrar"
                    className={estiloBoton({ variante: 'fantasma', tamano: 'icono-sm' })}
                  >
                    <X aria-hidden />
                  </Popover.Close>
                </div>

                <ul className="mt-3 flex flex-col gap-2">
                  {RESULTADOS.map((r) => {
                    const criterio =
                      r.estado === 'conforme'
                        ? celda.punto.conforme
                        : r.estado === 'no_conforme'
                          ? celda.punto.no_conforme
                          : r.detalle
                    return (
                      <li key={r.estado}>
                        <button
                          type="button"
                          aria-pressed={celda.estado === r.estado}
                          onClick={() => alElegir(r.estado)}
                          className={cn(
                            'flex w-full items-start gap-3 rounded-control border border-line-control px-3 py-2 text-left transition-colors duration-150 hover:border-primary',
                            r.clase,
                            celda.estado === r.estado && 'border-2 border-primary',
                          )}
                        >
                          <span aria-hidden className="w-5 shrink-0 pt-0.5 text-center text-cell">
                            {r.simbolo}
                          </span>
                          <span className="min-w-0 flex-1">
                            <span className={cn('block text-body', celda.estado === r.estado && 'font-semibold')}>
                              {r.texto}
                            </span>
                            <span className="block text-label font-normal text-fg-muted">{criterio}</span>
                          </span>
                          {celda.estado === r.estado ? <Check aria-hidden className="mt-0.5 size-4 shrink-0" /> : null}
                        </button>
                      </li>
                    )
                  })}
                </ul>

                <div className="mt-3 flex justify-end">
                  <Boton variante="fantasma" tamano="sm" disabled={!celda.estado} onClick={() => alElegir('')}>
                    Dejar sin evaluar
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
