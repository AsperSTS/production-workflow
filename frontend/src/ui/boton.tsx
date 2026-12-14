import { cva, type VariantProps } from 'class-variance-authority'
import type { ComponentProps } from 'react'
import { cn } from '@/lib/cn'

/**
 * Un solo estilo de botón primario en toda la aplicación (similaridad): carbón
 * para la acción principal, blanco con borde para lo demás. El hover es neutro;
 * el rojo significa «no conforme» en la línea y no se gasta en un botón.
 */
export const estiloBoton = cva(
  [
    'inline-flex shrink-0 select-none items-center justify-center gap-2 whitespace-nowrap',
    'rounded-control font-medium transition-colors duration-150',
    'disabled:cursor-not-allowed [&_svg]:size-4 [&_svg]:shrink-0',
  ],
  {
    variants: {
      variante: {
        primario:
          'bg-primary text-on-primary hover:bg-primary-hover disabled:bg-surface-muted disabled:text-fg-muted',
        secundario:
          'border border-line-control bg-surface text-fg hover:bg-surface-muted disabled:border-line disabled:bg-surface disabled:text-fg-muted',
        fantasma: 'text-fg hover:bg-surface-muted disabled:bg-transparent disabled:text-fg-muted',
      },
      tamano: {
        sm: 'h-8 px-3 text-body',
        md: 'h-10 px-4 text-body',
        lg: 'h-12 px-5 text-body-lg',
        icono: 'size-10',
        'icono-sm': 'size-8',
      },
    },
    defaultVariants: { variante: 'secundario', tamano: 'md' },
  },
)

export type PropsBoton = ComponentProps<'button'> & VariantProps<typeof estiloBoton>

export function Boton({ className, variante, tamano, type = 'button', ...props }: PropsBoton) {
  return <button type={type} className={cn(estiloBoton({ variante, tamano }), className)} {...props} />
}
