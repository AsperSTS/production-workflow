import { CircleAlert, CircleCheck, Info, TriangleAlert } from 'lucide-react'
import type { ComponentProps } from 'react'
import { cn } from '@/lib/cn'

const tonos = {
  info: { clase: 'bg-info-bg text-fg', Icono: Info },
  advertencia: { clase: 'bg-warning-bg text-warning', Icono: TriangleAlert },
  peligro: { clase: 'bg-danger-bg text-danger', Icono: CircleAlert },
  exito: { clase: 'bg-success-bg text-success', Icono: CircleCheck },
} as const

type PropsAviso = ComponentProps<'div'> & { tono?: keyof typeof tonos }

/** Mensaje en línea. Siempre con icono y texto: nunca solo color. */
export function Aviso({ tono = 'info', className, children, ...props }: PropsAviso) {
  const { clase, Icono } = tonos[tono]
  return (
    <div className={cn('flex items-start gap-3 rounded-control px-4 py-3 text-body', clase, className)} {...props}>
      <Icono aria-hidden className="mt-0.5 size-4 shrink-0" />
      <div className="min-w-0 flex-1">{children}</div>
    </div>
  )
}
