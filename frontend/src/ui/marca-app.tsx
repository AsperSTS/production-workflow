import { cn } from '@/lib/cn'

const tonos = {
  oscuro: { cuadro: 'fill-primary', texto: 'text-fg' },
  claro: { cuadro: 'fill-white', texto: 'text-white' },
} as const

/**
 * El logotipo: el cubo de cuatro cuadrantes del formato, con el segundo en rojo
 * genérico. La marca no representa ninguna empresa.
 */
export function MarcaApp({ className, tono = 'oscuro' }: { className?: string; tono?: keyof typeof tonos }) {
  const t = tonos[tono]
  return (
    <span className={cn('inline-flex items-center gap-2.5', className)}>
      <svg aria-hidden viewBox="0 0 32 32" className="size-7 shrink-0">
        <rect x="3" y="3" width="12" height="12" rx="2.5" className={t.cuadro} />
        <rect x="17" y="3" width="12" height="12" rx="2.5" className="fill-brand" />
        <rect x="17" y="17" width="12" height="12" rx="2.5" className={t.cuadro} />
        <rect x="3" y="17" width="12" height="12" rx="2.5" className={t.cuadro} />
      </svg>
      <span className={cn('text-subtitle font-semibold tracking-tight', t.texto)}>Production Workflow</span>
    </span>
  )
}
