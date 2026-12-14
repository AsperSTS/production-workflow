import { useSuspenseQuery } from '@tanstack/react-query'
import { getRouteApi } from '@tanstack/react-router'
import { ChevronLeft, ChevronRight, Download, Search } from 'lucide-react'
import { type FormEvent, useState } from 'react'
import type { Auditoria as AuditoriaApi, ConteoAuditoria } from '@/api/cliente'
import { consultaAuditoria, consultaTablero, type FiltrosAuditoria } from '@/api/consultas'
import { cn } from '@/lib/cn'
import { soloMes } from '@/lib/fechas'
import { plural } from '@/lib/texto'
import { SelectorAnio } from '@/tablero/SelectorAnio'
import { Boton, estiloBoton } from '@/ui/boton'
import { estiloEntrada } from '@/ui/campo'
import { Insignia } from '@/ui/insignia'
import { Tarjeta } from '@/ui/tarjeta'
import { TablaVentana } from '@/ui/tabla-ventana'

const ruta = getRouteApi('/t/$tableroId/auditoria/$anio')

const MESES = Array.from({ length: 12 }, (_, i) => i + 1)

/**
 * Auditoría: quién tocó qué, cuándo y desde qué equipo.
 *
 * Los renglones vienen ya traducidos del servidor —«E9» se lee «Entrenamiento
 * en el puesto 9»—, porque una bitácora que hay que descifrar no sirve en una
 * revisión. El detalle crudo sigue en la tabla de eventos.
 */
export function Auditoria() {
  const { tableroId, anio } = ruta.useParams()
  const filtros = ruta.useSearch()
  return <Registro tableroId={tableroId} anio={Number(anio)} filtros={filtros} />
}

function Registro({
  tableroId,
  anio,
  filtros,
}: {
  tableroId: string
  anio: number
  filtros: FiltrosAuditoria
}) {
  const navegar = ruta.useNavigate()
  const { data } = useSuspenseQuery(consultaAuditoria(tableroId, anio, filtros))
  const { data: tablero } = useSuspenseQuery(consultaTablero(tableroId))
  const [busqueda, setBusqueda] = useState(filtros.texto ?? '')

  /** Cambiar un filtro vuelve a la primera página: si no, se mira el vacío. */
  function filtrar(cambio: Partial<FiltrosAuditoria>) {
    void navegar({ search: (s) => ({ ...s, ...cambio, desde: undefined }) })
  }

  function buscar(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    filtrar({ texto: busqueda.trim() || undefined })
  }

  const desde = filtros.desde ?? 0
  const hasta = Math.min(desde + data.limite, data.encontrados)
  const csv = `/api/tableros/${tableroId}/auditoria/${anio}/csv${filtros.mes ? `?mes=${filtros.mes}` : ''}`

  return (
    <main id="contenido" tabIndex={-1} className="flex flex-1 flex-col px-4 pt-4 pb-10 sm:px-6">
      <Tarjeta className="p-4 sm:p-5">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
          <div className="min-w-0">
            <h1 className="text-subtitle font-semibold sm:text-title">Auditoría {anio}</h1>
            <p className="text-body text-fg-muted">
              Todo lo que se capturó y se corrigió, con quién lo hizo y desde qué equipo.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-3 sm:ml-auto">
            <SelectorAnio
              tableroId={tableroId}
              anio={anio}
              meses={tablero.meses}
              ruta="/t/$tableroId/auditoria/$anio"
            />
            <a href={csv} className={estiloBoton({ variante: 'secundario' })}>
              <Download aria-hidden />
              Descargar {filtros.mes ? 'el mes' : 'el año'} en CSV
            </a>
          </div>
        </div>

        <Resumen datos={data} />

        <div className="mt-3 flex flex-wrap items-end gap-3 border-t border-line pt-3">
          <label>
            <span className="block text-label font-normal text-fg-muted">Cuándo se hizo</span>
            <select
              value={filtros.mes ?? ''}
              onChange={(e) => filtrar({ mes: e.currentTarget.value ? Number(e.currentTarget.value) : undefined })}
              className={cn(estiloEntrada, 'mt-1 h-10 w-auto text-body')}
            >
              <option value="">Todo el año</option>
              {MESES.map((m) => (
                <option key={m} value={m}>
                  {soloMes(m)}
                </option>
              ))}
            </select>
          </label>

          <label>
            <span className="block text-label font-normal text-fg-muted">Formato</span>
            <select
              value={filtros.entidad ?? ''}
              onChange={(e) => filtrar({ entidad: e.currentTarget.value || undefined })}
              className={cn(estiloEntrada, 'mt-1 h-10 w-auto text-body')}
            >
              <option value="">Todos</option>
              {data.entidades.map((x) => (
                <option key={x.clave} value={x.clave}>
                  {x.texto} ({x.cantidad})
                </option>
              ))}
            </select>
          </label>

          <label>
            <span className="block text-label font-normal text-fg-muted">Quién</span>
            <select
              value={filtros.usuario ?? ''}
              onChange={(e) => filtrar({ usuario: e.currentTarget.value || undefined })}
              className={cn(estiloEntrada, 'mt-1 h-10 w-auto text-body')}
            >
              <option value="">Cualquiera</option>
              {data.usuarios.map((x) => (
                <option key={x.clave} value={x.clave} translate="no">
                  {x.texto} ({x.cantidad})
                </option>
              ))}
            </select>
          </label>

          <form onSubmit={buscar} className="flex w-full items-end gap-2 sm:w-auto">
            <label className="relative min-w-0 flex-1 sm:flex-none">
              <span className="block text-label font-normal text-fg-muted">Buscar</span>
              <Search
                aria-hidden
                className="pointer-events-none absolute bottom-3 left-3 size-4 text-fg-muted"
              />
              <input
                type="search"
                value={busqueda}
                onChange={(e) => setBusqueda(e.currentTarget.value)}
                placeholder="Entrenamiento, vacaciones, un número…"
                autoComplete="off"
                spellCheck={false}
                className={cn(estiloEntrada, 'mt-1 pl-9 sm:w-64')}
              />
            </label>
            <Boton type="submit" variante="secundario">
              Buscar
            </Boton>
          </form>
        </div>
      </Tarjeta>

      <Tarjeta className="mt-4 overflow-hidden">
        {data.movimientos.length ? (
          <TablaVentana key={JSON.stringify([tableroId, anio, filtros])}
            cantidad={data.movimientos.length} columnas={6} nombre="Movimientos de auditoría: desplazamiento">
            {({ desde: primera, hasta: ultima, antes, despues }) => (
            <table className="w-full border-collapse text-body" aria-rowcount={data.movimientos.length + 1}>
              <caption className="sr-only">
                Movimientos de {anio}
                {filtros.mes ? `, ${soloMes(filtros.mes)}` : ''}
              </caption>
              <thead className="sticky top-0 z-10 bg-surface">
                <tr className="text-label text-fg-muted">
                  <th scope="col" className="border-b border-line px-3 py-2 text-left">
                    Cuándo
                  </th>
                  <th scope="col" className="border-b border-line px-3 py-2 text-left">
                    Quién
                  </th>
                  <th scope="col" className="border-b border-line px-3 py-2 text-left">
                    Formato
                  </th>
                  <th scope="col" className="border-b border-line px-3 py-2 text-left">
                    Qué cambió
                  </th>
                  <th scope="col" className="border-b border-line px-3 py-2 text-left">
                    De qué a qué
                  </th>
                  <th scope="col" className="border-b border-line px-3 py-2 text-left">
                    Motivo
                  </th>
                </tr>
              </thead>
              <tbody>
                {antes}
                {data.movimientos.slice(primera, ultima).map((m, i) => (
                  <tr key={`${m.fecha}${m.hora}${m.que}${primera + i}`} data-fila={primera + i}
                    aria-rowindex={primera + i + 2} className="align-top">
                    <td className="border-b border-line px-3 py-2 whitespace-nowrap tabular-nums">
                      {m.fecha}
                      <span className="block text-label font-normal text-fg-muted">{m.hora}</span>
                    </td>
                    <td className="border-b border-line px-3 py-2">
                      <span className="block max-w-56 min-w-36" translate="no">
                        {m.usuario}
                        <span className="block text-label font-normal text-fg-muted">
                          {m.rol}
                          {m.pc ? ` · ${m.pc}` : ''}
                        </span>
                      </span>
                    </td>
                    <td className="border-b border-line px-3 py-2">
                      <span className="block max-w-40 min-w-28">
                        {m.entidad_nombre}
                        <span className="block text-label font-normal text-fg-muted">{m.origen}</span>
                      </span>
                    </td>
                    <td className="border-b border-line px-3 py-2">
                      <span className="flex max-w-64 min-w-44 items-start gap-2">
                        <Insignia tono={m.accion === 'Alta' ? 'exito' : m.accion === 'Borrado' ? 'advertencia' : 'borde'}>
                          {m.accion}
                        </Insignia>
                        <span className="min-w-0" translate="no">{m.que}</span>
                      </span>
                    </td>
                    <td className="border-b border-line px-3 py-2">
                      <span className="block max-w-72 min-w-48" translate="no">
                        <span className="text-fg-muted">{m.antes || '(vacío)'}</span>
                        <span aria-hidden> → </span>
                        <span className="sr-only">cambió a</span>
                        <span className="font-medium">{m.despues || '(vacío)'}</span>
                      </span>
                    </td>
                    <td className="border-b border-line px-3 py-2">
                      <span className="block max-w-64 min-w-32 text-fg-muted">
                        {m.motivo || '—'}
                        {m.autorizado_por ? (
                          <span className="block text-label font-normal">Autorizó <span translate="no">{m.autorizado_por}</span></span>
                        ) : null}
                      </span>
                    </td>
                  </tr>
                ))}
                {despues}
              </tbody>
            </table>
            )}
          </TablaVentana>
        ) : (
          <p className="p-6 text-center text-body-lg text-fg-muted">
            {data.resumen.total || filtros.texto || filtros.entidad || filtros.usuario || filtros.mes
              ? 'Ningún movimiento coincide con esos filtros.'
              : `Todavía no hay movimientos registrados en ${anio}.`}
          </p>
        )}
      </Tarjeta>

      {data.encontrados > data.limite ? (
        <nav aria-label="Páginas de movimientos" className="mt-4 flex flex-wrap items-center justify-between gap-3">
          <p className="text-body text-fg-muted" aria-live="polite">
            {desde + 1}–{hasta} de {data.encontrados} {plural(data.encontrados, 'movimiento', 'movimientos')}
          </p>
          <div className="flex gap-2">
            <Boton
              variante="secundario"
              disabled={desde === 0}
              onClick={() =>
                void navegar({
                  search: (s) => ({ ...s, desde: desde - data.limite > 0 ? desde - data.limite : undefined }),
                })
              }
            >
              <ChevronLeft aria-hidden />
              Anteriores
            </Boton>
            <Boton
              variante="secundario"
              disabled={hasta >= data.encontrados}
              onClick={() => void navegar({ search: (s) => ({ ...s, desde: desde + data.limite }) })}
            >
              Siguientes
              <ChevronRight aria-hidden />
            </Boton>
          </div>
        </nav>
      ) : null}
    </main>
  )
}

function Resumen({ datos }: { datos: AuditoriaApi }) {
  const r = datos.resumen
  const cifras: [string, string][] = [
    ['Movimientos', String(r.total)],
    ['Personas', String(r.usuarios)],
    ['Equipos', String(r.equipos)],
    ['Con motivo escrito', String(r.con_motivo)],
  ]
  return (
    <div className="mt-3 flex flex-wrap items-start gap-x-8 gap-y-3 border-t border-line pt-3">
      <dl className="flex flex-wrap gap-x-8 gap-y-3">
        {cifras.map(([etiqueta, valor]) => (
          <div key={etiqueta}>
            <dt className="text-label font-normal text-fg-muted">{etiqueta}</dt>
            <dd className="text-subtitle font-semibold tabular-nums">{valor}</dd>
          </div>
        ))}
      </dl>
      {r.total ? (
        <p className="text-label font-normal text-fg-muted">
          Del {r.primero} al {r.ultimo}
          <span className="mt-1 block">
            <PorFormato entidades={r.por_entidad} />
          </span>
        </p>
      ) : null}
    </div>
  )
}

function PorFormato({ entidades }: { entidades: ConteoAuditoria[] }) {
  return (
    <>
      {entidades.slice(0, 5).map((e, i) => (
        <span key={e.clave}>
          {i ? ' · ' : ''}
          {e.texto} {e.cantidad}
        </span>
      ))}
    </>
  )
}
