import { cva, type VariantProps } from 'class-variance-authority'
import type { ComponentProps } from 'react'
import { cn } from '@/lib/cn'

const estiloInsignia = cva('inline-flex h-6 shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full px-2.5 text-label', {
  variants: {
    tono: {
      neutro: 'bg-surface-muted text-fg',
      carbon: 'bg-primary text-on-primary',
      borde: 'border border-line-control bg-surface text-fg',
      advertencia: 'bg-warning-bg text-warning',
      peligro: 'bg-danger-bg text-danger',
      exito: 'bg-success-bg text-success',
    },
  },
  defaultVariants: { tono: 'neutro' },
})

export function Insignia({ className, tono, ...props }: ComponentProps<'span'> & VariantProps<typeof estiloInsignia>) {
  return <span className={cn(estiloInsignia({ tono }), className)} {...props} />
}
