import type { BloqueDiario } from '@/api/cliente'
import { cn } from '@/lib/cn'
import { fechaLarga } from '@/lib/fechas'
import { claseDe, type EstadoMeta, simboloDe, textoDe } from './estados'

const DIAS = ['Lu', 'Ma', 'Mi', 'Ju', 'Vi', 'Sa', 'Do']

type PropsRejilla = {
  bloque: BloqueDiario
  editable: boolean
  alTocar: (fecha: string, estado: EstadoMeta, boton: HTMLButtonElement) => void
}

/**
 * Filas = semanas del mes, columnas = lunes a domingo, igual que el formato
 * impreso. Los días de la semana que caen fuera del mes se ven, pero no se
 * capturan: el mes es el mes.
 *
 * Ocho columnas de celdas tocables no caben en un teléfono de 320 px: la
 * rejilla se desplaza dentro de su tarjeta en vez de empujar la tarjeta fuera
 * de la pantalla, que dejaba el último día sin forma de alcanzarlo.
 */
export function RejillaSemanas({ bloque, editable, alTocar }: PropsRejilla) {
  // `min-w-0` es lo que hace efectivo el desplazamiento: un hijo de flex no
  // baja de su contenido sin esto, y la tarjeta volvía a salirse.
  return (
    <div className="-mx-1 min-w-0 max-w-full overflow-x-auto px-1">
      <table className="border-collapse">
        <caption className="sr-only">{`Seguimiento diario de ${bloque.titulo}`}</caption>
        <thead>
          <tr>
            <th scope="col" className="px-2 pb-1 text-left text-label font-normal text-fg-muted">
              Semana
            </th>
            {DIAS.map((d) => (
              <th key={d} scope="col" className="w-9 pb-1 text-label font-normal text-fg-muted">
                {d}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {bloque.semanas.map((s) => (
            <tr key={s.semana}>
              <th scope="row" className="px-2 text-right text-label font-normal text-fg-muted tabular-nums">
                {s.semana}
              </th>
              {s.dias.map((d) => {
                const estado = d.estado as EstadoMeta
                if (!d.del_mes) {
                  return (
                    <td key={d.fecha} className="p-px">
                      <span
                        aria-hidden
                        className="flex h-7 w-9 items-center justify-center rounded-cell border border-line bg-surface-muted"
                      />
                    </td>
                  )
                }
                return (
                  <td key={d.fecha} className="p-px">
                    <button
                      type="button"
                      disabled={!editable}
                      onClick={(e) => alTocar(d.fecha, estado, e.currentTarget)}
                      aria-haspopup="dialog"
                      aria-label={`${bloque.titulo}, ${fechaLarga(d.fecha).toLocaleLowerCase('es-MX')}: ${textoDe(estado)}`}
                      className={cn(
                        'flex h-7 w-9 items-center justify-center rounded-cell border border-nivel-borde text-cell [outline-offset:-3px]',
                        claseDe(estado),
                        editable && 'hover:shadow-[inset_0_0_0_2px_var(--color-primary)]',
                      )}
                    >
                      <span aria-hidden>{simboloDe(estado)}</span>
                    </button>
                  </td>
                )
              })}
            </tr>
          ))}
          </tbody>
        </table>
    </div>
  )
}
