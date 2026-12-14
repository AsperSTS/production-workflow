import { useNavigate } from '@tanstack/react-router'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import type { Mes } from '@/api/cliente'
import { cn } from '@/lib/cn'
import { Boton } from '@/ui/boton'
import { estiloEntrada } from '@/ui/campo'

export type RutaConMes =
  | '/t/$tableroId/matriz/$mes'
  | '/t/$tableroId/mes/$mes'
  | '/t/$tableroId/metas/$mes'
  | '/t/$tableroId/rutina/$mes'
  | '/t/$tableroId/cincos/$mes'

type PropsSelector = {
  tableroId: string
  mes: string
  /** Los meses que se pueden abrir, del más reciente al más antiguo. */
  meses: Mes[]
  ruta: RutaConMes
}

const clave = (m: Mes) => `${m.anio}-${String(m.mes).padStart(2, '0')}`

/** Moverse de mes sin salir de la pantalla, solo entre los meses que existen. */
export function SelectorMes({ tableroId, mes, meses, ruta }: PropsSelector) {
  const navigate = useNavigate()
  const i = meses.findIndex((m) => clave(m) === mes)
  const ir = (destino: string) => void navigate({ to: ruta, params: { tableroId, mes: destino } })
  // La lista va del más reciente al más antiguo: el anterior está después.
  const anterior = i >= 0 ? meses[i + 1] : undefined
  const siguiente = i > 0 ? meses[i - 1] : undefined

  return (
    <div className="flex items-center gap-2">
      <Boton
        tamano="icono"
        aria-label="Mes anterior"
        disabled={!anterior}
        onClick={() => anterior && ir(clave(anterior))}
      >
        <ChevronLeft aria-hidden />
      </Boton>
      <label>
        <span className="sr-only">Mes</span>
        <select
          value={mes}
          onChange={(e) => ir(e.currentTarget.value)}
          className={cn(estiloEntrada, 'h-10 w-auto text-body')}
        >
          {i < 0 ? <option value={mes}>{mes}</option> : null}
          {meses.map((m) => (
            <option key={clave(m)} value={clave(m)}>
              {m.nombre} {m.anio}
            </option>
          ))}
        </select>
      </label>
      <Boton
        tamano="icono"
        aria-label="Mes siguiente"
        disabled={!siguiente}
        onClick={() => siguiente && ir(clave(siguiente))}
      >
        <ChevronRight aria-hidden />
      </Boton>
    </div>
  )
}
