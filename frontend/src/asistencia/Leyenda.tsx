import { Popover } from '@base-ui/react/popover'
import { BookOpen } from 'lucide-react'
import type { Leyenda } from '@/api/cliente'
import { cn } from '@/lib/cn'
import { estiloBoton } from '@/ui/boton'
import { BORDE_TIPO, FONDO_NIVEL, FONDO_TIPO } from './marcas'

/** La leyenda vive detrás de un botón: se consulta una vez y luego solo quitaría sitio. */
export function BotonLeyenda({ leyenda }: { leyenda: Leyenda }) {
  return (
    <Popover.Root>
      <Popover.Trigger className={estiloBoton({ variante: 'secundario', tamano: 'sm' })}>
        <BookOpen aria-hidden />
        Leyenda
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Positioner
          positionMethod="fixed"
          side="bottom"
          align="end"
          sideOffset={6}
          collisionPadding={12}
          className="z-40"
        >
          <Popover.Popup className="max-h-[min(36rem,var(--available-height))] w-[min(calc(100vw-1.5rem),32rem)] origin-[var(--transform-origin)] overflow-y-auto rounded-card border border-line bg-surface p-5 shadow-pop outline-none transition-[opacity,scale] duration-150 data-[ending-style]:scale-95 data-[ending-style]:opacity-0 data-[starting-style]:scale-95 data-[starting-style]:opacity-0">
            <Popover.Title className="text-subtitle">Leyenda del formato M/G-4M42</Popover.Title>

            <h3 className="mt-4 text-label text-fg-muted">Marcas</h3>
            <ul className="mt-2 flex flex-col gap-2.5">
              {leyenda.marcas.map((m) => (
                <li key={m.codigo} className="flex items-start gap-3">
                  <span
                    translate="no"
                    className={cn(
                      'flex h-8 w-12 shrink-0 items-center justify-center rounded-cell border border-line-control text-cell',
                      FONDO_TIPO[m.tipo],
                      BORDE_TIPO[m.tipo],
                    )}
                  >
                    {m.codigo}
                  </span>
                  <span className="text-body">
                    <span className="font-medium">{m.nombre}</span>
                    {m.explicacion ? <span className="block text-fg-muted">{m.explicacion}</span> : null}
                  </span>
                </li>
              ))}
            </ul>

            <h3 className="mt-5 text-label text-fg-muted">Niveles de la matriz de habilidades</h3>
            <ul className="mt-2 flex flex-col gap-2.5">
              {leyenda.niveles.map((n) => (
                <li key={n.nivel} className="flex items-start gap-3">
                  <span
                    className={cn(
                      'flex h-8 w-12 shrink-0 items-center justify-center rounded-cell border border-nivel-borde text-cell',
                      FONDO_NIVEL[n.nivel],
                    )}
                  >
                    {n.nivel}
                  </span>
                  <span className="text-body">
                    <span className="font-medium">{n.corto}</span>
                    <span className="block text-fg-muted">{n.largo}</span>
                  </span>
                </li>
              ))}
            </ul>
            <p className="mt-4 text-body text-fg-muted">
              Para ser titular de un puesto se requiere nivel {leyenda.nivel_minimo_titular} o más; para capacitar a un
              aprendiz, nivel {leyenda.nivel_tutor}.
            </p>
          </Popover.Popup>
        </Popover.Positioner>
      </Popover.Portal>
    </Popover.Root>
  )
}
