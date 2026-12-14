import { useSuspenseQuery } from '@tanstack/react-query'
import { getRouteApi, Link } from '@tanstack/react-router'
import { useState } from 'react'
import type { CeldaMes } from '@/api/cliente'
import { consultaLeyenda, consultaMes, consultaTablero } from '@/api/consultas'
import { BotonLeyenda } from '@/asistencia/Leyenda'
import { FONDO_TIPO, leerMarca } from '@/asistencia/marcas'
import { cn } from '@/lib/cn'
import { fechaLarga } from '@/lib/fechas'
import { plural, titulo } from '@/lib/texto'
import { SelectorMes } from '@/tablero/SelectorMes'
import { Aviso } from '@/ui/aviso'
import { estiloEntrada } from '@/ui/campo'
import { Tarjeta } from '@/ui/tarjeta'
import { TablaVentana } from '@/ui/tabla-ventana'

const ruta = getRouteApi('/t/$tableroId/mes/$mes')

const LUGAR = ['col-start-1 row-start-1', 'col-start-2 row-start-1', 'col-start-2 row-start-2', 'col-start-1 row-start-2']

/**
 * Historial del mes: cada día es un cubo, y el mes entero cabe en 31 columnas.
 *
 * Es la vista de revisión. Para corregir se entra al día, que es donde viven el
 * candado y la autorización.
 */
export function HistorialMes() {
  const { tableroId, mes } = ruta.useParams()
  return <Rejilla key={`${tableroId}:${mes}`} tableroId={tableroId} mes={mes} />
}

function Rejilla({ tableroId, mes }: { tableroId: string; mes: string }) {
  const { data: historial } = useSuspenseQuery(consultaMes(tableroId, mes))
  const { data: leyenda } = useSuspenseQuery(consultaLeyenda)
  const { data: tablero } = useSuspenseQuery(consultaTablero(tableroId))
  const [filtro, setFiltro] = useState('')

  const filas = historial.filas.filter((f) =>
    filtro === ''
      ? true
      : filtro === '@grupo'
        ? !f.es_apoyo
        : filtro === '@apoyo'
          ? f.es_apoyo
          : f.nc === filtro,
  )
  const diasConBloqueo = historial.dias_con_bloqueo

  return (
    <main id="contenido" tabIndex={-1} className="flex flex-1 flex-col px-4 pt-4 pb-10 sm:px-6">
      <Tarjeta className="p-4 sm:p-5">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
          <div className="min-w-0">
            <h1 className="text-subtitle font-semibold sm:text-title">
              Historial de {historial.mes.nombre.toLocaleLowerCase('es-MX')} {historial.mes.anio}
            </h1>
            <p className="text-body text-fg-muted">
              {historial.dias_capturados} de {historial.dias.length} días capturados · semanas{' '}
              {historial.semanas.join(', ')}
              {historial.turno ? ` · ${historial.turno.nombre} · ${historial.turno.horario}` : ' · turno sin definir'}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 sm:ml-auto">
            <label>
              <span className="sr-only">Ver</span>
              <select
                value={filtro}
                onChange={(e) => setFiltro(e.currentTarget.value)}
                className={cn(estiloEntrada, 'h-10 w-auto text-body')}
              >
                <option value="">Todos</option>
                <option value="@grupo">Solo los del grupo</option>
                <option value="@apoyo">Solo el apoyo</option>
                {historial.filas.map((f) => (
                  <option key={f.nc} value={f.nc} translate="no">
                    {f.letra} · {titulo(f.nombre)}
                  </option>
                ))}
              </select>
            </label>
            <SelectorMes tableroId={tableroId} mes={mes} meses={tablero.meses} ruta="/t/$tableroId/mes/$mes" />
            <BotonLeyenda leyenda={leyenda} />
          </div>
        </div>

        <p className="mt-3 border-t border-line pt-3 text-body">
          {diasConBloqueo.length ? (
            <span className="text-danger">
              <span className="font-semibold">
                {diasConBloqueo.length} {plural(diasConBloqueo.length, 'día', 'días')} con algo que corregir
              </span>{' '}
              (días {diasConBloqueo.map((d) => Number(d.slice(8))).join(', ')})
            </span>
          ) : (
            <span className="text-success">Ningún día tiene hallazgos graves</span>
          )}
          <span className="text-fg-muted"> · toca un día para abrirlo y corregirlo.</span>
        </p>
        {historial.motivo_no_editable ? (
          <Aviso tono="info" className="mt-3">
            {historial.motivo_no_editable}
          </Aviso>
        ) : null}
      </Tarjeta>

      <Tarjeta className="mt-4 overflow-hidden">
        <TablaVentana key={`${tableroId}:${mes}:${filtro}`} cantidad={filas.length}
          columnas={historial.dias.length + 1} nombre="Historial de asistencia: desplazamiento">
          {({ desde, hasta, antes, despues }) => (
          <table className="border-collapse text-body" aria-rowcount={filas.length + 1}>
            <caption className="sr-only">
              Asistencia de {historial.mes.nombre} {historial.mes.anio}: cada día, los cuatro cuadrantes de cada
              colaborador.
            </caption>
            <thead className="sticky top-0 z-20 bg-surface">
              <tr>
                <th
                  scope="col"
                  className="md:sticky md:left-0 md:z-20 border-b border-line bg-surface px-3 py-2 text-left align-bottom text-label"
                >
                  Colaborador
                </th>
                {historial.dias.map((d) => (
                  <th
                    key={d.fecha}
                    scope="col"
                    className={cn(
                      'w-px border-b border-l border-line px-1 py-1.5 text-label font-medium tabular-nums',
                      d.es_domingo ? 'bg-m-libre' : 'bg-surface',
                    )}
                  >
                    <span className="block text-body">{d.dia}</span>
                    <span className="block font-normal text-fg-muted">{d.dia_semana}</span>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {antes}
              {filas.slice(desde, hasta).map((f, i) => (
                <tr key={f.nc} data-fila={desde + i} aria-rowindex={desde + i + 2} translate="no">
                  <th
                    scope="row"
                    className="md:sticky md:left-0 md:z-10 border-b border-line bg-surface px-3 py-1.5 text-left font-normal"
                  >
                    <span className="flex items-center gap-2.5">
                      <span
                        translate="no"
                        className={cn(
                          'flex h-7 min-w-9 shrink-0 items-center justify-center rounded-control px-1.5 font-semibold',
                          f.es_gs ? 'bg-m-portavoz' : 'bg-surface-muted',
                        )}
                      >
                        {f.letra}
                      </span>
                      <span className="min-w-0" translate="no">
                        <span className="block max-w-44 truncate font-medium">{titulo(f.nombre)}</span>
                        <span className="block text-label font-normal text-fg-muted tabular-nums">{f.nc}</span>
                      </span>
                    </span>
                  </th>
                  {f.celdas.map((celda, i) => (
                    <td
                      key={celda.fecha}
                      className={cn(
                        'w-px border-b border-l border-line p-0.5',
                        historial.dias[i]?.es_domingo && 'bg-m-libre',
                      )}
                    >
                      <CuboDelDia tableroId={tableroId} celda={celda} nombre={titulo(f.nombre)} />
                    </td>
                  ))}
                </tr>
              ))}
              {despues}
            </tbody>
          </table>
          )}
        </TablaVentana>
        {filas.length ? null : (
          <p className="p-6 text-center text-body-lg text-fg-muted">Nadie coincide con ese filtro.</p>
        )}
      </Tarjeta>
    </main>
  )
}

function CuboDelDia({ tableroId, celda, nombre }: { tableroId: string; celda: CeldaMes; nombre: string }) {
  const marcadas = celda.marcas.filter(Boolean).length
  const lectura = marcadas
    ? celda.marcas.map((m, i) => `C${i + 1} ${m || 'sin marcar'}`).join(', ')
    : 'sin capturar'
  // El nombre accesible empieza por lo que se ve escrito en el cubo: quien
  // maneja la pantalla por voz dice «PV PV PV PV», y un nombre que no lo
  // contiene no responde (WCAG 2.5.3, etiqueta en el nombre).
  const visible = celda.marcas.filter(Boolean).join(' ')
  return (
    <Link
      to="/t/$tableroId/asistencia/$fecha"
      params={{ tableroId, fecha: celda.fecha }}
      aria-label={`${visible ? `${visible}: ` : ''}${nombre}, ${fechaLarga(celda.fecha).toLocaleLowerCase('es-MX')}. ${lectura}`}
      title={`${fechaLarga(celda.fecha)} — ${lectura}`}
      // Pistas fijas de 36 px: una rejilla de `1fr` se encoge por debajo de su
      // contenido y el código de la marca se recortaba a media palabra.
      className="grid grid-cols-[repeat(2,2rem)] grid-rows-2 gap-px rounded-cell border border-line-control bg-line-control/50 [outline-offset:2px] hover:border-primary"
    >
      {celda.marcas.map((codigo, i) => {
        const tipo = leerMarca(codigo)?.tipo ?? 'vacio'
        const conHallazgo = celda.bloqueos.includes(i + 1)
        return (
          <span
            key={codigo + String(i)}
            translate="no"
            className={cn(
              // `shrink-0`: sin esto la rejilla aprieta los cuadrantes hasta 13 px
            // y un código de cinco letras como «P1120» se recorta. Un código a
            // medias es un dato equivocado en pantalla; que la tabla se
            // desplace es solo un mes de 31 días, que es lo que es.
            'flex h-5 w-8 shrink-0 items-center justify-center px-0.5 text-[10px] leading-none font-semibold text-fg',
              LUGAR[i],
              FONDO_TIPO[tipo] ?? 'bg-white',
              conHallazgo && 'shadow-[inset_0_0_0_2px_var(--color-danger)]',
            )}
          >
            {codigo}
          </span>
        )
      })}
    </Link>
  )
}
