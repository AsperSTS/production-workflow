/**
 * Al enviar con errores, el foco va al primer campo que falta.
 *
 * Sin esto, en un formulario largo el mensaje aparece fuera de la vista y
 * quien usa teclado o lector de pantalla no se entera de qué pasó.
 */

/** Lo que de verdad recibe foco. */
const CONTROLES = 'input, textarea, select, [contenteditable="true"]'

export function enfocarPrimerError(formulario: HTMLFormElement | null): void {
  // El estado de React todavía no se pintó: se espera al siguiente ciclo.
  setTimeout(() => {
    const marcados = formulario?.querySelectorAll<HTMLElement>('[data-invalid], [aria-invalid="true"]')
    for (const marcado of marcados ?? []) {
      // Base UI marca el campo entero: el contenedor, la etiqueta y el
      // mensaje de error llevan `data-invalid` igual que la entrada. Enfocar
      // el primero que aparece deja el foco donde estaba, porque un div no lo
      // recibe; hay que bajar hasta el control.
      const control = marcado.matches(CONTROLES) ? marcado : marcado.querySelector<HTMLElement>(CONTROLES)
      if (control) {
        control.focus()
        return
      }
    }
  }, 0)
}
