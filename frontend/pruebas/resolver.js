const RAIZ = new URL('../src/', import.meta.url)
const EXTENSIONES = ['.ts', '.tsx', '.js', '.json']

/** Traduce el alias «@/» de Vite a una ruta que Node sepa cargar. */
export function resolve(especificador, contexto, siguiente) {
  if (!especificador.startsWith('@/')) return siguiente(especificador, contexto)
  const destino = new URL(especificador.slice(2), RAIZ).href
  const conExtension = EXTENSIONES.some((e) => destino.endsWith(e)) ? destino : `${destino}.ts`
  return siguiente(conExtension, contexto)
}
