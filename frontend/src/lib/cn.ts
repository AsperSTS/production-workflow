import { clsx, type ClassValue } from 'clsx'
import { extendTailwindMerge } from 'tailwind-merge'

// tailwind-merge no conoce la escala propia de estilos.css: sin esto leería
// «text-title text-fg» como dos colores y se quedaría solo con el último.
const combinar = extendTailwindMerge({
  extend: {
    theme: {
      text: ['display', 'title', 'subtitle', 'body-lg', 'body', 'label', 'cell'],
      radius: ['card', 'control', 'cell'],
      shadow: ['card', 'pop'],
    },
  },
})

export function cn(...clases: ClassValue[]): string {
  return combinar(clsx(clases))
}
