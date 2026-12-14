/**
 * Los años que un tablero puede abrir, del más reciente al más antiguo.
 *
 * Salen de los meses capturables que ya manda el servidor: no hace falta otro
 * dato en el contrato, y así la lista de años nunca se separa de la de meses.
 */
export function aniosDisponibles(meses: { anio: number }[]): number[] {
  return [...new Set(meses.map((m) => m.anio))].sort((a, b) => b - a)
}

/** El año anterior y el siguiente dentro de lo que existe, o nada. */
export function vecinos(anios: number[], anio: number): { anterior?: number; siguiente?: number } {
  const i = anios.indexOf(anio)
  // La lista va del más reciente al más antiguo: el anterior está después.
  return { anterior: i >= 0 ? anios[i + 1] : undefined, siguiente: i > 0 ? anios[i - 1] : undefined }
}
