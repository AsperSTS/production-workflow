import { useMutation, useQueryClient, useSuspenseQuery } from '@tanstack/react-query'
import { getRouteApi, Link } from '@tanstack/react-router'
import { CalendarDays, PencilRuler, Sprout } from 'lucide-react'
import type { CasillaLinea, ColumnaLinea, Linea } from '@/api/cliente'
import { api, exigir } from '@/api/cliente'
import { claves, consultaLinea } from '@/api/consultas'
import { FONDO_TIPO } from '@/asistencia/marcas'
import { DibujarLinea } from '@/linea/DibujarLinea'
import { cn } from '@/lib/cn'
import { fechaLarga } from '@/lib/fechas'
import { plural, titulo } from '@/lib/texto'
import { Aviso } from '@/ui/aviso'
import { Boton } from '@/ui/boton'
import { estiloEntrada } from '@/ui/campo'
import { Tarjeta } from '@/ui/tarjeta'

const ruta = getRouteApi('/t/$tableroId/linea/$fecha')

const FILAS = [1, 2, 3]

/**
 * Asistencia actual: la planta de la línea, ciclo por ciclo.
 *
 * Esto NO se captura: la letra de cada casilla se jala de la asistencia del
 * día y del cuadrante que se estén viendo. Para corregir a una persona se
 * entra a la asistencia diaria, que es donde vive el dato; tener dos sitios
 * donde escribir lo mismo acaba con dos verdades.
 */
export function AsistenciaActual() {
  const { tableroId, fecha } = ruta.useParams()
  const { cuadrante, modo } = ruta.useSearch()
  const q = cuadrante ?? 1
  return (
    <Planta
      key={`${tableroId}:${fecha}:${q}`}
      tableroId={tableroId}
      fecha={fecha}
      cuadrante={q}
      dibujando={modo === 'dibujar'}
    />
  )
}

function Planta({
  tableroId,
  fecha,
  cuadrante,
  dibujando,
}: {
  tableroId: string
  fecha: string
  cuadrante: number
  dibujando: boolean
}) {
  const navegar = ruta.useNavigate()
  const queryClient = useQueryClient()
  const { data: linea } = useSuspenseQuery(consultaLinea(tableroId, fecha, cuadrante))

  const sembrar = useMutation({
    mutationFn: () =>
      exigir(
        api.POST('/api/tableros/{tablero_id}/linea/{fecha}/sembrar', {
          params: { path: { tablero_id: tableroId, fecha }, query: { cuadrante } },
          body: { base: 201, motivo: '' },
        }),
      ),
    onSuccess: (nueva: Linea) => queryClient.setQueryData(claves.linea(tableroId, fecha, cuadrante), nueva),
  })

  const r = linea.resumen
  const rango = linea.cuadrantes.find((c) => c.cuadrante === cuadrante)?.rango ?? ''
  const bloques: ColumnaLinea[][] = []
  for (let i = 0; i < linea.columnas.length; i += linea.columnas_por_bloque) {
    bloques.push(linea.columnas.slice(i, i + linea.columnas_por_bloque))
  }

  return (
    <main id="contenido" tabIndex={-1} className="flex flex-1 flex-col px-4 pt-4 pb-10 sm:px-6">
      <Tarjeta className="p-4 sm:p-5">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
          <div className="min-w-0">
            <h1 className="text-subtitle font-semibold sm:text-title">Asistencia actual</h1>
            <p className="text-body text-fg-muted">
              La línea del {fechaLarga(fecha).toLocaleLowerCase('es-MX')}
              {rango ? `, cuadrante ${cuadrante} (${rango})` : `, cuadrante ${cuadrante}`}.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 sm:ml-auto">
            <label>
              <span className="sr-only">Día</span>
              <input
                type="date"
                value={fecha}
                max={linea.hoy}
                onChange={(e) =>
                  e.currentTarget.value &&
                  void navegar({ to: '/t/$tableroId/linea/$fecha', params: { tableroId, fecha: e.currentTarget.value } })
                }
                className={cn(estiloEntrada, 'h-10 w-auto text-body')}
              />
            </label>
            {linea.editable && linea.columnas.length ? (
              <Boton
                variante={dibujando ? 'primario' : 'secundario'}
                onClick={() => void navegar({ search: (s) => ({ ...s, modo: dibujando ? undefined : 'dibujar' }) })}
              >
                <PencilRuler aria-hidden />
                {dibujando ? 'Terminar de dibujar' : 'Dibujar la línea'}
              </Boton>
            ) : null}
            <label>
              <span className="sr-only">Cuadrante</span>
              <select
                value={cuadrante}
                onChange={(e) => void navegar({ search: { cuadrante: Number(e.currentTarget.value) } })}
                className={cn(estiloEntrada, 'h-10 w-auto text-body')}
              >
                {linea.cuadrantes.map((c) => (
                  <option key={c.cuadrante} value={c.cuadrante}>
                    Cuadrante {c.cuadrante}
                    {c.rango ? ` · ${c.rango}` : ''}
                  </option>
                ))}
              </select>
            </label>
          </div>
        </div>

        <div className="mt-3 flex flex-wrap items-center gap-x-8 gap-y-3 border-t border-line pt-3">
          <dl className="flex flex-wrap gap-x-8 gap-y-3">
            <div>
              <dt className="text-label font-normal text-fg-muted">Puestos en la línea</dt>
              <dd className="text-subtitle font-semibold tabular-nums">{r.posiciones}</dd>
            </div>
            <div>
              <dt className="text-label font-normal text-fg-muted">Cubiertos</dt>
              <dd className="text-subtitle font-semibold tabular-nums text-success">{r.cubiertas}</dd>
            </div>
            <div>
              <dt className="text-label font-normal text-fg-muted">Sin cubrir</dt>
              <dd
                className={cn(
                  'text-subtitle font-semibold tabular-nums',
                  r.descubiertas ? 'text-danger' : 'text-fg-muted',
                )}
              >
                {r.descubiertas}
              </dd>
            </div>
            <div>
              <dt className="text-label font-normal text-fg-muted">Con aprendiz</dt>
              <dd className="text-subtitle font-semibold tabular-nums">{r.aprendices}</dd>
            </div>
          </dl>
          <p className="text-body text-fg-muted sm:ml-auto">
            Aquí no se captura.{' '}
            <Link
              to="/t/$tableroId/asistencia/$fecha"
              params={{ tableroId, fecha }}
              // `py-1` sin mover el renglón: es el camino de salida de esta
              // pantalla y a dedo, 20 px de alto se fallan.
              className="-my-1 inline-flex items-center gap-1.5 py-1 font-medium text-fg underline"
            >
              <CalendarDays aria-hidden className="size-4" />
              Corregir en la asistencia del día
            </Link>
          </p>
        </div>

        {linea.motivo_no_editable ? (
          <Aviso tono="info" className="mt-3">
            {linea.motivo_no_editable}
          </Aviso>
        ) : null}
        {linea.sin_ubicar.length && linea.columnas.length ? (
          <Aviso tono="advertencia" className="mt-3">
            {linea.sin_ubicar.length} {plural(linea.sin_ubicar.length, 'puesto', 'puestos')} del tablero todavía sin
            sitio en la línea: {linea.sin_ubicar.join(', ')}.
          </Aviso>
        ) : null}
        {sembrar.error ? (
          <Aviso tono="peligro" role="alert" className="mt-3">
            {sembrar.error.message}
          </Aviso>
        ) : null}
      </Tarjeta>

      {dibujando && linea.columnas.length ? (
        <div className="mt-4">
          <DibujarLinea tableroId={tableroId} fecha={fecha} cuadrante={cuadrante} linea={linea} />
        </div>
      ) : linea.columnas.length ? (
        <div className="mt-4 flex flex-col gap-4">
          {bloques.map((bloque) => (
            <Tarjeta key={bloque[0]?.orden} className="overflow-hidden">
              <div className="min-w-0 overflow-x-auto p-4">
                <ul className="flex min-w-max gap-3">
                  {bloque.map((c) => (
                    <li key={c.orden}>
                      <Columna columna={c} />
                    </li>
                  ))}
                </ul>
              </div>
            </Tarjeta>
          ))}
        </div>
      ) : (
        <Tarjeta className="mt-4 p-6 text-center">
          <p className="text-body-lg text-fg-muted">
            Este tablero todavía no tiene la línea dibujada. Se puede empezar con una columna por cada dos puestos y
            ajustar los nombres después.
          </p>
          <div className="mt-4">
            <Boton
              variante="primario"
              disabled={!linea.editable || sembrar.isPending || !linea.sin_ubicar.length}
              onClick={() => sembrar.mutate()}
            >
              <Sprout aria-hidden />
              {sembrar.isPending ? 'Dibujando…' : 'Dibujar la línea desde los puestos'}
            </Boton>
          </div>
          {linea.sin_ubicar.length ? null : (
            <p className="mt-3 text-body text-fg-muted">
              Este tablero no tiene puestos en el catálogo: primero se dan de alta en Ajustes.
            </p>
          )}
        </Tarjeta>
      )}
    </main>
  )
}

/** Una columna es un coche: el ciclo de arriba, los puestos a los dos lados y el de abajo. */
function Columna({ columna }: { columna: ColumnaLinea }) {
  const casillaEn = (fila: number, lado: number) =>
    columna.casillas.find((c) => c.fila === fila && c.lado === lado)
  const usadas = new Set(columna.casillas.map((c) => c.fila))
  const filas = FILAS.filter((f) => usadas.has(f) || f === 1)

  return (
    <section aria-label={`Columna ${columna.ciclo_arriba || columna.orden}`} className="w-fit">
      <p className="rounded-t-cell bg-ciclo px-2 py-1 text-center text-label font-semibold text-white tabular-nums">
        {columna.ciclo_arriba || '—'}
      </p>
      <div className="flex flex-col gap-px border-x border-line-control bg-line-control/40 p-px">
        {filas.map((fila) => (
          <div key={fila} className="flex gap-px">
            <Casilla casilla={casillaEn(fila, 1)} />
            {/* El coche va en medio: sin la banda, los dos lados se leen como
                una sola fila de cuatro cajas y se pierde de qué lado está cada
                puesto, que es justo lo que este formato enseña. */}
            <span aria-hidden className="w-6 border-x border-dashed border-line-control bg-surface-muted" />
            <Casilla casilla={casillaEn(fila, 2)} />
          </div>
        ))}
      </div>
      <p className="rounded-b-cell bg-ciclo px-2 py-1 text-center text-label font-semibold text-white tabular-nums">
        {columna.ciclo_abajo || '—'}
      </p>
    </section>
  )
}

function Casilla({ casilla }: { casilla: CasillaLinea | undefined }) {
  if (!casilla) return <span aria-hidden className="h-9 w-20 bg-surface" />
  const lectura = casilla.cubierto
    ? `${titulo(casilla.nombre)}${casilla.es_entrenamiento ? ', en entrenamiento' : ''}`
    : 'sin cubrir'
  return (
    <span
      title={`Puesto ${casilla.puesto} · ${casilla.puesto_descripcion}\n${lectura}`}
      className="flex h-9 w-20 items-stretch gap-px bg-surface"
    >
      <span className="sr-only">
        Puesto {casilla.puesto}, {casilla.puesto_descripcion}: {lectura}
      </span>
      <span
        aria-hidden
        className="flex w-9 items-center justify-center bg-puesto-linea text-cell font-semibold text-fg tabular-nums"
      >
        {casilla.puesto}
      </span>
      <span
        aria-hidden
        className={cn(
          'flex flex-1 items-center justify-center border text-cell font-semibold',
          casilla.cubierto
            ? cn('border-letra-linea-borde', FONDO_TIPO[casilla.tipo] ?? 'bg-letra-linea')
            : 'border-dashed border-line-control bg-surface text-fg-muted',
        )}
      >
        {casilla.letra || '·'}
      </span>
    </span>
  )
}
