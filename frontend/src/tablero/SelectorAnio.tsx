import { useNavigate } from '@tanstack/react-router'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import type { Mes } from '@/api/cliente'
import { cn } from '@/lib/cn'
import { Boton } from '@/ui/boton'
import { estiloEntrada } from '@/ui/campo'
import { aniosDisponibles, vecinos } from './anios'

export type RutaConAnio =
  | '/t/$tableroId/contramedidas/$anio'
  | '/t/$tableroId/avisos/$anio'
  | '/t/$tableroId/auditoria/$anio'

type PropsSelector = {
  tableroId: string
  anio: number
  /** Los meses que el tablero puede abrir; de ahí salen los años que existen. */
  meses: Mes[]
  ruta: RutaConAnio
}

/**
 * Moverse de año en las listas anuales.
 *
 * Contramedidas, avisos y auditoría corren por año, y sin esto la única forma
 * de ver el año pasado era escribirlo en la dirección. Una contramedida
 * abierta en diciembre se cierra en enero, y una auditoría casi siempre
 * empieza preguntando por lo anterior.
 */
export function SelectorAnio({ tableroId, anio, meses, ruta }: PropsSelector) {
  const navigate = useNavigate()
  const anios = aniosDisponibles(meses)
  const { anterior, siguiente } = vecinos(anios, anio)
  const ir = (destino: number) =>
    void navigate({ to: ruta, params: { tableroId, anio: String(destino) }, search: (s) => s })

  if (anios.length < 2) return null

  return (
    <div className="flex items-center gap-2">
      <Boton
        tamano="icono"
        aria-label="Año anterior"
        disabled={anterior === undefined}
        onClick={() => anterior !== undefined && ir(anterior)}
      >
        <ChevronLeft aria-hidden />
      </Boton>
      <label>
        <span className="sr-only">Año</span>
        <select
          value={anio}
          onChange={(e) => ir(Number(e.currentTarget.value))}
          className={cn(estiloEntrada, 'h-10 w-auto text-body tabular-nums')}
        >
          {anios.includes(anio) ? null : <option value={anio}>{anio}</option>}
          {anios.map((a) => (
            <option key={a} value={a}>
              {a}
            </option>
          ))}
        </select>
      </label>
      <Boton
        tamano="icono"
        aria-label="Año siguiente"
        disabled={siguiente === undefined}
        onClick={() => siguiente !== undefined && ir(siguiente)}
      >
        <ChevronRight aria-hidden />
      </Boton>
    </div>
  )
}
