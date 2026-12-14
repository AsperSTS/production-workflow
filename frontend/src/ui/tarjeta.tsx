import type { ComponentProps } from 'react'
import { cn } from '@/lib/cn'

/** Tarjeta blanca sobre el lienzo gris: radio 16, borde casi invisible, sin sombra pesada. */
export function Tarjeta({ className, ...props }: ComponentProps<'div'>) {
  return <div className={cn('rounded-card border border-line bg-surface shadow-card', className)} {...props} />
}
