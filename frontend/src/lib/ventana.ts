/** Rango de filas con alturas variables; los extremos son [desde, hasta). */
export function ventanaFilas(alturas: readonly number[], arriba: number, alto: number, margen = 4, foco?: number) {
  const posiciones = [0]
  for (const altura of alturas) {
    posiciones.push(posiciones.at(-1)! + (Number.isFinite(altura) && altura > 0 ? altura : 80))
  }
  const cantidad = alturas.length
  const total = posiciones[cantidad]!
  if (!cantidad) return { desde: 0, hasta: 0, antes: 0, despues: 0, total }
  const inicio = Math.max(0, Math.min(total - 1, Number.isFinite(arriba) ? arriba : 0))
  const fin = inicio + (Number.isFinite(alto) && alto > 0 ? alto : 1)
  const extra = Number.isFinite(margen) ? Math.max(0, Math.floor(margen)) : 4
  // Primera fila que termina después del inicio; primera que empieza al final.
  let desde = 0
  while (desde < cantidad - 1 && posiciones[desde + 1]! <= inicio) desde++
  let hasta = desde + 1
  while (hasta < cantidad && posiciones[hasta]! < fin) hasta++
  desde = Math.max(0, desde - extra)
  hasta = Math.min(cantidad, hasta + extra)
  // Nunca desmontar el enlace donde una persona tiene el foco del teclado.
  if (foco !== undefined && Number.isInteger(foco) && foco >= 0 && foco < cantidad) {
    desde = Math.min(desde, foco)
    hasta = Math.max(hasta, foco + 1)
  }
  return { desde, hasta, antes: posiciones[desde]!, despues: total - posiciones[hasta]!, total }
}
