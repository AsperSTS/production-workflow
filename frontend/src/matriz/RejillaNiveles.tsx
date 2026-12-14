import type { Leyenda, NivelPuesto, Puesto } from '@/api/cliente'
import { FONDO_NIVEL } from '@/asistencia/marcas'
import { cn } from '@/lib/cn'
import { titulo } from '@/lib/texto'
import { PistaDesplazamiento } from '@/ui/pista-desplazamiento'

export type FilaNiveles = {
  nc: string
  etiqueta: string
  nombre: string
  destacada?: boolean
  niveles: NivelPuesto[]
}

type PropsRejilla = {
  puestos: Puesto[]
  filas: FilaNiveles[]
  leyenda: Leyenda
  editable: boolean
  encabezadoFila: string
  alTocar: (nc: string, puesto: number, boton: HTMLButtonElement) => void
  /** Se dibuja al final de cada renglón (por ejemplo, quitar un apoyo externo). */
  accionFila?: (fila: FilaNiveles) => React.ReactNode
}

/**
 * Personas por puestos, con el nivel de cada quien.
 *
 * Las dos primeras columnas se quedan fijas al desplazar: con diez puestos, sin
 * eso se pierde de vista de quién es el renglón que se está mirando.
 */
export function RejillaNiveles({
  puestos,
  filas,
  leyenda,
  editable,
  encabezadoFila,
  alTocar,
  accionFila,
}: PropsRejilla) {
  const corto = (n: number) => leyenda.niveles.find((x) => x.nivel === n)?.corto ?? ''

  return (
    <>
      <PistaDesplazamiento>Desliza a la derecha para ver los puestos</PistaDesplazamiento>
      <div className="overflow-x-auto">
        <table className="w-full border-collapse text-body">
          <thead>
            <tr>
              <th
                scope="col"
                className="md:sticky md:left-0 md:z-20 border-b border-line bg-surface px-3 py-2 text-left align-bottom text-label"
              >
                {encabezadoFila}
              </th>
              {puestos.map((p) => (
                <th
                  key={p.num}
                  scope="col"
                  title={`Puesto ${p.num}: ${p.descripcion}`}
                  className="w-24 border-b border-l border-line bg-surface px-2 py-2 align-bottom text-label font-medium"
                >
                  <span className="block text-subtitle tabular-nums">{p.num}</span>
                  <span className="mt-0.5 line-clamp-2 block font-normal text-fg-muted">{p.descripcion}</span>
                </th>
              ))}
              {accionFila ? <th scope="col" className="border-b border-line px-2" /> : null}
            </tr>
          </thead>
          <tbody>
            {filas.map((f) => (
              <tr key={f.nc} translate="no" className="group">
                <th
                  scope="row"
                  className="md:sticky md:left-0 md:z-10 border-b border-line bg-surface px-3 py-1.5 text-left font-normal"
                >
                  <span className="flex items-center gap-2.5">
                    <span
                      translate="no"
                      className={cn(
                        'flex h-7 min-w-9 shrink-0 items-center justify-center rounded-control px-1.5 text-body font-semibold',
                        f.destacada ? 'bg-m-portavoz' : 'bg-surface-muted',
                      )}
                    >
                      {f.etiqueta}
                    </span>
                    <span className="min-w-0" translate="no">
                      <span translate="no" className="block truncate font-medium">{titulo(f.nombre)}</span>
                      <span className="block text-label font-normal text-fg-muted tabular-nums">{f.nc}</span>
                    </span>
                  </span>
                </th>
                {puestos.map((p) => {
                  const nivel = f.niveles.find((n) => n.puesto === p.num)?.nivel
                  const lectura =
                    nivel === undefined
                      ? 'sin nivel registrado'
                      : `nivel ${nivel}, ${corto(nivel).toLocaleLowerCase('es-MX')}`
                  return (
                    <td key={p.num} className="border-b border-l border-line p-0">
                      <button
                        type="button"
                        disabled={!editable}
                        onClick={(e) => alTocar(f.nc, p.num, e.currentTarget)}
                        aria-label={`${titulo(f.nombre)}, puesto ${p.num}: ${lectura}`}
                        aria-haspopup="dialog"
                        className={cn(
                          'flex h-10 w-full items-center justify-center text-cell tabular-nums [outline-offset:-3px]',
                          nivel === undefined ? 'bg-surface' : FONDO_NIVEL[nivel],
                          editable && 'hover:shadow-[inset_0_0_0_2px_var(--color-primary)]',
                        )}
                      >
                        {nivel ?? ''}
                      </button>
                    </td>
                  )
                })}
                {accionFila ? (
                  <td className="border-b border-line px-2 text-right whitespace-nowrap">{accionFila(f)}</td>
                ) : null}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  )
}
