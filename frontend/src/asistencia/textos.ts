/**
 * Los textos de la captura, con las mismas palabras que el escritorio
 * (app/src/ui/vista_dia.py y core/candado.py): quien usó una va a leer la otra.
 */
import type { DiaAsistencia, Leyenda, Marca } from '@/api/cliente'
import { plural } from '@/lib/texto'

export const ROL_LARGO: Record<string, string> = {
  GS: 'Portavoz',
  GL: 'Líder de grupo',
  FAL: 'Gerente',
  ADMIN: 'Administración',
}

/** Lo que significa una marca. Sirve también mientras llega la del servidor. */
export function describir(m: Pick<Marca, 'codigo' | 'tipo' | 'descripcion'>, leyenda: Leyenda): string {
  if (m.descripcion) return m.descripcion
  const codigo = m.codigo.toUpperCase()
  switch (m.tipo) {
    case 'vacio':
      return ''
    case 'puesto':
      return `Puesto ${codigo}`
    case 'entrenamiento':
      return `Entrenamiento en puesto ${codigo.slice(1)}`
    case 'prestado':
      return codigo.length > 1 ? `Prestado al grupo ${codigo.slice(1)}` : 'Prestado a otro grupo'
    default:
      return leyenda.marcas.find((x) => x.tipo === m.tipo)?.nombre ?? codigo
  }
}

export function explicacion(tipo: string, leyenda: Leyenda): string {
  return leyenda.marcas.find((x) => x.tipo === tipo)?.explicacion ?? ''
}

export type EstadoCandado = { tono: 'exito' | 'advertencia' | 'peligro'; texto: string } | null

/** Una línea que dice si el día sigue abierto, para no descubrirlo al chocar con el candado. */
export function estadoCandado(dia: DiaAsistencia): EstadoCandado {
  if (!dia.editable) return null
  if (dia.permiso) return { tono: 'exito', texto: `Corrección autorizada por ${dia.permiso}` }
  const { bloqueado, dias, dias_gracia } = dia.candado
  if (!bloqueado) return null
  if (dias <= dias_gracia) {
    return {
      tono: 'advertencia',
      texto: `Día cerrado hace ${dias} ${plural(dias, 'día', 'días')}: lo que quedó en blanco todavía se puede capturar; lo que ya tiene marca, no`,
    }
  }
  return { tono: 'peligro', texto: `Día cerrado hace ${dias} días: cualquier cambio necesita autorización` }
}

/** Por qué hace falta la firma de un supervisor (core/candado.py → evaluar). */
export function porQueAutorizar(dia: DiaAsistencia, ocupada: boolean): string {
  const { dias, dias_gracia } = dia.candado
  if (!ocupada) {
    return (
      `Este cuadrante quedó en blanco hace ${dias} días. La captura tardía se admite hasta ${dias_gracia} días ` +
      'después; pasado ese plazo hace falta que lo autorice un líder de grupo, el gerente o el administrador.'
    )
  }
  return (
    `Este cuadrante ya tenía información y se capturó hace ${dias === 1 ? 'un día' : `${dias} días`}.\n\n` +
    'Lo que ya se registró no se cambia solo: hace falta que lo autorice un líder de grupo, el gerente o el administrador.'
  )
}
