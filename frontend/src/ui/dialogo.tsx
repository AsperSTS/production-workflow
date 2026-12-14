import { Dialog } from '@base-ui/react/dialog'
import { X } from 'lucide-react'
import type { ComponentProps } from 'react'
import { cn } from '@/lib/cn'
import { estiloBoton } from './boton'

/** Las piezas de Base UI aceptan className como función; aquí solo hace falta texto. */
type ConClase<T> = Omit<T, 'className'> & { className?: string }

function Contenido({ className, children, ...props }: ConClase<ComponentProps<typeof Dialog.Popup>>) {
  return (
    <Dialog.Portal>
      <Dialog.Backdrop className="fixed inset-0 z-40 bg-black/40 transition-opacity duration-200 data-[ending-style]:opacity-0 data-[starting-style]:opacity-0" />
      <Dialog.Popup
        className={cn(
          'fixed top-1/2 left-1/2 z-50 max-h-[calc(100dvh-2rem)] w-[min(calc(100vw-2rem),34rem)] -translate-x-1/2 -translate-y-1/2 overflow-y-auto',
          'rounded-card bg-surface p-6 pb-[max(1.5rem,env(safe-area-inset-bottom))] shadow-pop outline-none overscroll-contain',
          'transition-[opacity,scale] duration-200 data-[ending-style]:scale-95 data-[ending-style]:opacity-0 data-[starting-style]:scale-95 data-[starting-style]:opacity-0',
          className,
        )}
        {...props}
      >
        {children}
        {/* Siempre hay una salida, también con lector de pantalla en táctil. */}
        <Dialog.Close
          aria-label="Cerrar"
          className={cn(estiloBoton({ variante: 'fantasma', tamano: 'icono-sm' }), 'absolute top-4 right-4')}
        >
          <X aria-hidden />
        </Dialog.Close>
      </Dialog.Popup>
    </Dialog.Portal>
  )
}

function Titulo({ className, ...props }: ConClase<ComponentProps<typeof Dialog.Title>>) {
  return <Dialog.Title className={cn('pr-10 text-title', className)} {...props} />
}

function Descripcion({ className, ...props }: ConClase<ComponentProps<typeof Dialog.Description>>) {
  return <Dialog.Description className={cn('mt-2 text-body-lg text-fg-muted', className)} {...props} />
}

export const Dialogo = {
  Raiz: Dialog.Root,
  Contenido,
  Titulo,
  Descripcion,
  Cerrar: Dialog.Close,
}
