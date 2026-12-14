import { Checkbox } from '@base-ui/react/checkbox'
import { Check } from 'lucide-react'
import type { ReactNode } from 'react'
import { cn } from '@/lib/cn'

type PropsCasilla = {
  marcada: boolean
  alCambiar: (marcada: boolean) => void
  children: ReactNode
  className?: string
  disabled?: boolean
}

/** Casilla con su texto: toda la fila responde al clic, no solo el cuadrito. */
export function Casilla({ marcada, alCambiar, children, className, disabled }: PropsCasilla) {
  return (
    <label
      className={cn(
        'flex min-h-10 items-center gap-3 rounded-control px-3 text-body text-fg select-none has-[:disabled]:text-fg-muted',
        disabled ? 'cursor-not-allowed' : 'cursor-pointer hover:bg-surface-muted',
        className,
      )}
    >
      <Checkbox.Root
        checked={marcada}
        onCheckedChange={(v) => alCambiar(v)}
        disabled={disabled}
        className="flex size-5 shrink-0 items-center justify-center rounded-cell border-2 border-fg bg-surface data-[checked]:border-primary data-[checked]:bg-primary data-[disabled]:border-line-control"
      >
        <Checkbox.Indicator className="text-on-primary">
          <Check aria-hidden className="size-3.5" strokeWidth={3} />
        </Checkbox.Indicator>
      </Checkbox.Root>
      <span>{children}</span>
    </label>
  )
}
