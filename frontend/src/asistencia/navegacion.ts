import { cuadranteEn, POSICION } from '@/asistencia/marcas'

/** Navegación por filas visuales C1-C2 / C4-C3, sin salir de la plantilla. */
export function moverFoco(
  indice: number, q: number, tecla: string, personas: number, control = false,
): [number, number] | null {
  const posicion = POSICION[q]
  if (indice < 0 || indice >= personas || !posicion) return null
  const { fila, col } = posicion
  switch (tecla) {
    case 'Home':
      return control ? [0, 1] : [indice, cuadranteEn(fila, 0)]
    case 'End':
      return control ? [personas - 1, 3] : [indice, cuadranteEn(fila, 1)]
    case 'ArrowRight':
      return col === 0 ? [indice, cuadranteEn(fila, 1)] : null
    case 'ArrowLeft':
      return col === 1 ? [indice, cuadranteEn(fila, 0)] : null
    case 'ArrowDown':
      return fila === 0 ? [indice, cuadranteEn(1, col)]
        : indice + 1 < personas ? [indice + 1, cuadranteEn(0, col)] : null
    case 'ArrowUp':
      return fila === 1 ? [indice, cuadranteEn(0, col)]
        : indice > 0 ? [indice - 1, cuadranteEn(1, col)] : null
    default:
      return null
  }
}
