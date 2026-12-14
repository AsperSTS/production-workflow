/**
 * Que el foco no quede debajo de la columna fija de una tabla (WCAG 2.4.11).
 *
 * Las rejillas anchas —matriz, 5S, rutina, historial— dejan su primera columna
 * pegada a la izquierda mientras el resto se desplaza. Al llegar con el
 * teclado a una celda que está detrás, el navegador la trae «a la vista» pero
 * no sabe que esa columna la tapa: el foco existe y no se ve. Aquí se corrige
 * la posición: el desplazamiento horizontal que falta para que la celda
 * quede justo a la derecha de la columna fija.
 */

/** Píxeles que hay que mover el contenedor hacia la izquierda; 0 si ya se ve. */
export function desplazamientoNecesario(celdaIzq: number, contenedorIzq: number, fijaAncho: number, margen = 8): number {
  const limite = contenedorIzq + fijaAncho + margen
  return celdaIzq < limite ? limite - celdaIzq : 0
}

function corregir(el: HTMLElement): void {
  const contenedor = el.closest<HTMLElement>('.overflow-x-auto')
  if (!contenedor || el.closest('th') || document.activeElement !== el) return
  // La columna es fija solo desde `md`; debajo de eso no tapa nada.
  const fija = contenedor.querySelector<HTMLElement>('th')
  if (!fija || getComputedStyle(fija).position !== 'sticky') return
  const falta = desplazamientoNecesario(
    el.getBoundingClientRect().left,
    contenedor.getBoundingClientRect().left,
    fija.getBoundingClientRect().width,
  )
  if (falta > 0) contenedor.scrollLeft -= falta
}

export function instalarFocoSobreColumnaFija(): () => void {
  const alEnfocar = (evento: FocusEvent) => {
    const el = evento.target
    if (!(el instanceof HTMLElement)) return
    // El navegador trae el elemento a la vista DESPUÉS de lanzar `focusin`: si
    // se corrige aquí mismo, su desplazamiento deshace el nuestro.
    window.setTimeout(() => corregir(el), 0)
  }
  document.addEventListener('focusin', alEnfocar)
  return () => document.removeEventListener('focusin', alEnfocar)
}
