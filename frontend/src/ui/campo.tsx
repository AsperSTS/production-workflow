import { Field } from '@base-ui/react/field'
import type { ComponentProps, ReactNode } from 'react'
import { cn } from '@/lib/cn'

export const estiloEntrada = cn(
  'h-11 w-full min-w-0 rounded-control border border-line-control bg-surface px-3',
  // 16 px en los campos: con menos, el navegador de una tablet hace zoom al tocar.
  'text-body-lg text-fg placeholder:text-fg-muted',
  'disabled:cursor-not-allowed disabled:bg-surface-muted disabled:text-fg-muted',
  'data-[invalid]:border-danger',
)

type PropsCampo = Omit<ComponentProps<typeof Field.Control>, 'className'> & {
  etiqueta: string
  ayuda?: ReactNode
  /** El error va junto al campo, con la causa y cómo corregirlo. */
  error?: string | null
  className?: string
}

/** Etiqueta visible, campo, ayuda y error ligados entre sí para el lector de pantalla. */
export function Campo({ etiqueta, ayuda, error, className, ...props }: PropsCampo) {
  return (
    <Field.Root invalid={Boolean(error)} className="flex flex-col gap-1.5">
      <Field.Label className="text-label text-fg">{etiqueta}</Field.Label>
      <Field.Control className={cn(estiloEntrada, className)} {...props} />
      {ayuda ? <Field.Description className="text-label font-normal text-fg-muted">{ayuda}</Field.Description> : null}
      <Field.Error match={Boolean(error)} className="text-body text-danger">
        {error}
      </Field.Error>
    </Field.Root>
  )
}
