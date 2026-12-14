/**
 * «COLABORADOR DEMO 01» → «Colaborador Demo 01». Igual que `str.title()` en el
 * escritorio, para que un nombre se lea idéntico en las dos aplicaciones.
 */
export function titulo(texto: string): string {
  return texto
    .toLocaleLowerCase('es-MX')
    .replace(/(^|[^\p{L}])(\p{L})/gu, (_, antes: string, letra: string) => antes + letra.toLocaleUpperCase('es-MX'))
}

export function plural(n: number, uno: string, varios: string): string {
  return n === 1 ? uno : varios
}
