import { useSuspenseQuery } from '@tanstack/react-query'
import { getRouteApi, Link } from '@tanstack/react-router'
import { ArrowRight, CircleCheck } from 'lucide-react'
import type { Control as ControlApi, FilaControl, OpcionFiltro, PuntoTendencia, SenalControl } from '@/api/cliente'
import { consultaControl, consultaSesion } from '@/api/consultas'
import { cn } from '@/lib/cn'
import { nombreMes } from '@/lib/fechas'
import { plural } from '@/lib/texto'
import { MenuUsuario } from '@/sesion/MenuUsuario'
import { Boton } from '@/ui/boton'
import { estiloEntrada } from '@/ui/campo'
import { Insignia } from '@/ui/insignia'
import { MarcaApp } from '@/ui/marca-app'
import { Tarjeta } from '@/ui/tarjeta'

const ruta = getRouteApi('/control/$mes')

/**
 * Adónde lleva cada señal: la pantalla donde se arregla.
 *
 * Las rutas van escritas, no construidas: así el enrutador las comprueba al
 * compilar y una pantalla que se renombre rompe aquí y no en la cara de nadie.
 */
type RutaDelTablero =
  | '/t/$tableroId/mes'
  | '/t/$tableroId/contramedidas'
  | '/t/$tableroId/rutina'
  | '/t/$tableroId/matriz'
  | '/t/$tableroId/metas'
  | '/t/$tableroId/avisos'

const DESTINO: Record<string, { texto: string; a: RutaDelTablero }> = {
  dias: { texto: 'Abrir el historial del mes', a: '/t/$tableroId/mes' },
  vencidas: { texto: 'Abrir las contramedidas', a: '/t/$tableroId/contramedidas' },
  sin_medida: { texto: 'Abrir la evaluación de rutina', a: '/t/$tableroId/rutina' },
  sin_calificacion: { texto: 'Abrir la matriz', a: '/t/$tableroId/matriz' },
  sin_titular: { texto: 'Abrir la matriz', a: '/t/$tableroId/matriz' },
  un_solo: { texto: 'Abrir la matriz', a: '/t/$tableroId/matriz' },
  metas: { texto: 'Abrir las metas', a: '/t/$tableroId/metas' },
  avisos: { texto: 'Abrir los avisos', a: '/t/$tableroId/avisos' },
}

const TONO: Record<string, string> = {
  urgente: 'bg-danger-bg text-fg',
  atencion: 'bg-warning-bg text-fg',
  bien: 'bg-success-bg text-fg',
}

/**
 * Tablero de control: qué tablero necesita que lo mire hoy.
 *
 * No es el informe de Power BI traducido. Aquel era un archivo que alguien
 * abría el lunes; esto contesta la pregunta con la que se empieza el día, y
 * por eso cada renglón enseña solo las señales que piden una acción, con el
 * enlace a la pantalla donde se arregla.
 */
export function Control() {
  const { mes } = ruta.useParams()
  const filtros = ruta.useSearch()
  const navegar = ruta.useNavigate()
  const { data } = useSuspenseQuery(consultaControl(mes, filtros))
  const { data: usuario } = useSuspenseQuery(consultaSesion)

  const filtrar = (cambio: Partial<typeof filtros>) =>
    void navegar({ search: (s) => ({ ...s, ...cambio }) })

  return (
    <div className="min-h-dvh">
      <header className="border-b border-line bg-surface">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
          <Link to="/tableros" className="rounded-control" aria-label="Production Workflow: ir a mis tableros">
            <MarcaApp />
          </Link>
          {usuario ? <MenuUsuario usuario={usuario} /> : null}
        </div>
      </header>

      <main id="contenido" tabIndex={-1} className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1 className="text-title">Tablero de control</h1>
            <p className="mt-1 text-body-lg text-fg-muted">
              {nombreMes(mes)} · {data.alcance}
            </p>
            <p className="mt-0.5 text-body text-fg-muted">
              {data.dias_capturados} de {data.dias_esperados} días capturados
              {data.presencia === null ? '' : ` · ${data.presencia}% de presencia`}
            </p>
          </div>
          {data.urgentes ? (
            <Insignia tono="peligro">
              {data.urgentes} {plural(data.urgentes, 'tablero', 'tableros')} con algo urgente
            </Insignia>
          ) : (
            <Insignia tono="exito">Nada urgente hoy</Insignia>
          )}
        </div>

        <Filtros datos={data} filtros={filtros} alFiltrar={filtrar} />
        <Tendencia puntos={data.tendencia} />

        {data.filas.length ? (
          <div className="mt-6 flex flex-col gap-6">
            {agrupar(data.filas).map((g) => (
              <section key={g.clave}>
                {/* El grupo y el centro de costos son lo que relaciona todo:
                    con un solo tablero sobra el encabezado, con varios es lo
                    que ordena la pantalla. */}
                {agrupar(data.filas).length > 1 || g.filas.length > 1 ? (
                  <h2 className="flex flex-wrap items-baseline gap-x-3 pb-2 text-subtitle">
                    Grupo {g.grupo}
                    <span className="text-body font-normal text-fg-muted">
                      {g.cc ? `Centro de costos ${g.cc}` : 'Sin centro de costos'} · {g.filas.length}{' '}
                      {plural(g.filas.length, 'turno', 'turnos')}
                    </span>
                  </h2>
                ) : null}
                {g.filas.length > 1 ? <ComparacionTurnos filas={g.filas} /> : null}
                <ul className="flex flex-col gap-4">
                  {g.filas.map((f) => (
                    <li key={f.tablero_id}>
                      <FilaTablero fila={f} />
                    </li>
                  ))}
                </ul>
              </section>
            ))}
          </div>
        ) : (
          <p className="mt-10 text-center text-body-lg text-fg-muted">
            {filtros.cc || filtros.grupo || filtros.regla
              ? 'Ningún tablero coincide con esos filtros.'
              : 'No tienes tableros a la vista. Avisa a tu líder de grupo.'}
          </p>
        )}
      </main>
    </div>
  )
}

/**
 * Filtrar por lo que relaciona los tableros entre sí.
 *
 * Un portavoz tiene un tablero y no los necesita, así que solo aparece el
 * filtro que de verdad reparte lo que se está viendo.
 */
function Filtros({
  datos,
  filtros,
  alFiltrar,
}: {
  datos: ControlApi
  filtros: { cc?: string; grupo?: string; regla?: string }
  alFiltrar: (cambio: { cc?: string; grupo?: string; regla?: string }) => void
}) {
  const campos: { clave: 'cc' | 'grupo' | 'regla'; etiqueta: string; todas: string; opciones: OpcionFiltro[] }[] = [
    { clave: 'cc', etiqueta: 'Centro de costos', todas: 'Todos', opciones: datos.centros_de_costo },
    { clave: 'grupo', etiqueta: 'Grupo', todas: 'Todos', opciones: datos.grupos },
    { clave: 'regla', etiqueta: 'Regla de trabajo', todas: 'Todas', opciones: datos.reglas },
  ]
  const utiles = campos.filter((c) => c.opciones.length > 1)
  if (!utiles.length) return null

  return (
    <div className="mt-4 flex flex-wrap items-end gap-3">
      {utiles.map((c) => (
        <label key={c.clave}>
          <span className="block text-label font-normal text-fg-muted">{c.etiqueta}</span>
          <select
            value={filtros[c.clave] ?? ''}
            onChange={(e) => alFiltrar({ [c.clave]: e.currentTarget.value || undefined })}
            className={cn(estiloEntrada, 'mt-1 h-10 w-auto text-body')}
          >
            <option value="">{c.todas}</option>
            {c.opciones.map((o) => (
              <option key={o.clave} value={o.clave}>
                {o.clave} ({o.cantidad})
              </option>
            ))}
          </select>
        </label>
      ))}
      {filtros.cc || filtros.grupo || filtros.regla ? (
        <Boton
          variante="fantasma"
          onClick={() => alFiltrar({ cc: undefined, grupo: undefined, regla: undefined })}
        >
          Quitar filtros
        </Boton>
      ) : null}
    </div>
  )
}

/**
 * Los últimos seis meses de lo que se está viendo.
 *
 * Un mes sin datos deja hueco, no una barra a cero: una línea que cae porque
 * nadie capturó cuenta una historia que no pasó. Cada serie lleva su número
 * encima, así que la gráfica se lee también en blanco y negro.
 */
function Tendencia({ puntos }: { puntos: PuntoTendencia[] }) {
  const series = [
    { clave: 'presencia' as const, texto: 'Presencia', color: 'bg-success' },
    { clave: 'metas' as const, texto: 'Metas cumplidas', color: 'bg-primary' },
    { clave: 'cinco_s' as const, texto: '5S', color: 'bg-warning' },
  ]
  const conDato = puntos.some((p) => series.some((s) => p[s.clave] !== null))
  if (!puntos.length) return null

  return (
    <Tarjeta className="mt-4 p-4 sm:p-5">
      <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
        <h2 className="text-subtitle">Cómo viene el semestre</h2>
        <ul className="flex flex-wrap gap-x-4 gap-y-1 text-body text-fg-muted">
          {series.map((s) => (
            <li key={s.clave} className="flex items-center gap-1.5">
              <span aria-hidden className={cn('size-3 rounded-cell', s.color)} />
              {s.texto}
            </li>
          ))}
        </ul>
      </div>

      {conDato ? (
        <div className="mt-4 overflow-x-auto">
          <ul className="flex min-w-max items-end gap-4">
            {puntos.map((p) => (
              <li key={p.mes} className="flex w-24 flex-col items-center gap-1">
                <div className="flex h-32 items-end gap-1">
                  {series.map((s) => {
                    const valor = p[s.clave]
                    return (
                      <span
                        key={s.clave}
                        role="img"
                        aria-label={
                          valor === null
                            ? `${p.nombre}, ${s.texto.toLocaleLowerCase('es-MX')}: sin datos`
                            : `${p.nombre}, ${s.texto.toLocaleLowerCase('es-MX')}: ${valor}%`
                        }
                        title={valor === null ? 'Sin datos' : `${valor}%`}
                        className={cn(
                          'w-5 rounded-t-cell',
                          valor === null ? 'border border-dashed border-line-control' : s.color,
                        )}
                        style={{ height: valor === null ? '6px' : `${Math.max(valor, 2)}%` }}
                      />
                    )
                  })}
                </div>
                <span className="text-label font-normal text-fg-muted">{p.nombre.slice(0, 3)}</span>
                <span className="text-label font-normal text-fg-muted tabular-nums">
                  {p.dias_capturados}/{p.dias_esperados} días
                </span>
              </li>
            ))}
          </ul>
        </div>
      ) : (
        <p className="mt-3 text-body text-fg-muted">
          Todavía no hay meses con datos suficientes para dibujar la tendencia.
        </p>
      )}
    </Tarjeta>
  )
}

/**
 * Los tableros por grupo y centro de costos.
 *
 * Un GS tiene uno; un GL, los de sus grupos en un turno; un gerente, los de
 * sus centros de costo en las tres reglas de trabajo. Agrupar por lo que los
 * relaciona hace que las tres vistas sean la misma pantalla.
 */
function agrupar(filas: FilaControl[]) {
  const grupos = new Map<string, { clave: string; grupo: string; cc: string; filas: FilaControl[] }>()
  for (const f of filas) {
    const clave = `${f.cc}:${f.grupo}`
    const previo = grupos.get(clave)
    if (previo) previo.filas.push(f)
    else grupos.set(clave, { clave, grupo: f.grupo, cc: f.cc, filas: [f] })
  }
  return [...grupos.values()]
}

/**
 * Los turnos de un grupo, lado a lado.
 *
 * Es la pregunta que se hace un gerente antes de entrar a ningún tablero:
 * de los tres turnos del mismo grupo, cuál se está quedando atrás.
 */
function ComparacionTurnos({ filas }: { filas: FilaControl[] }) {
  return (
    <div className="mb-3 overflow-x-auto">
      <table className="w-full border-collapse text-body">
        <caption className="sr-only">Comparación de los turnos del grupo</caption>
        <thead>
          <tr className="text-label text-fg-muted">
            <th scope="col" className="border-b border-line px-3 py-2 text-left">
              Turno
            </th>
            <th scope="col" className="border-b border-line px-3 py-2 text-left">
              Días capturados
            </th>
            <th scope="col" className="border-b border-line px-3 py-2 text-left">
              Presencia
            </th>
            <th scope="col" className="border-b border-line px-3 py-2 text-left">
              Sin cubrir
            </th>
            <th scope="col" className="border-b border-line px-3 py-2 text-left">
              Urgente
            </th>
          </tr>
        </thead>
        <tbody>
          {filas.map((f) => {
            const urgentes = f.senales.filter((s) => s.tono === 'urgente').length
            return (
              <tr key={f.tablero_id} className="align-top">
                <td className="border-b border-line px-3 py-2">
                  <span className="block min-w-32">
                    {f.turno ? `Turno ${f.turno}` : 'Sin turno'}
                    <span className="mt-0.5 block text-label font-normal text-fg-muted" translate="no">
                      {f.regla}
                    </span>
                  </span>
                </td>
                <td className="border-b border-line px-3 py-2 tabular-nums">
                  {f.dias_capturados} de {f.dias_del_mes}
                </td>
                <td className="border-b border-line px-3 py-2 tabular-nums">
                  {f.presencia === null ? '—' : `${f.presencia}%`}
                </td>
                <td className="border-b border-line px-3 py-2 tabular-nums">{f.puestos_sin_titular}</td>
                <td className="border-b border-line px-3 py-2">
                  {urgentes ? (
                    <Insignia tono="peligro">{urgentes}</Insignia>
                  ) : (
                    <span className="text-fg-muted">—</span>
                  )}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

function FilaTablero({ fila }: { fila: FilaControl }) {
  const urgentes = fila.senales.filter((s) => s.tono === 'urgente').length

  return (
    <Tarjeta className={cn('p-4 sm:p-5', urgentes && 'border-danger')}>
      <div className="flex flex-wrap items-start gap-x-6 gap-y-3">
        <div className="min-w-0">
          <h2 className="flex flex-wrap items-center gap-2 text-subtitle">
            Grupo {fila.grupo}
            <Insignia tono="borde" translate="no">
              {fila.regla}
            </Insignia>
          </h2>
          <p className="text-body text-fg-muted">
            {fila.gs || 'Sin portavoz'}
            {fila.turno ? ` · turno ${fila.turno}` : ''}
            {fila.cc ? ` · CC ${fila.cc}` : ''}
          </p>
        </div>

        <dl className="flex flex-wrap gap-x-6 gap-y-2 text-body">
          <div>
            <dt className="text-label font-normal text-fg-muted">Días capturados</dt>
            <dd className="font-semibold tabular-nums">
              {fila.dias_capturados} de {fila.dias_del_mes}
            </dd>
          </div>
          <div>
            <dt className="text-label font-normal text-fg-muted">Presencia</dt>
            <dd className="font-semibold tabular-nums">
              {fila.presencia === null ? '—' : `${fila.presencia}%`}
            </dd>
          </div>
          <div>
            <dt className="text-label font-normal text-fg-muted">Contramedidas abiertas</dt>
            <dd className="font-semibold tabular-nums">{fila.contramedidas_abiertas}</dd>
          </div>
        </dl>

        <Link
          to="/t/$tableroId"
          params={{ tableroId: fila.tablero_id }}
          className="ml-auto flex items-center gap-1.5 text-body font-medium underline"
        >
          Abrir el tablero
          <ArrowRight aria-hidden className="size-4" />
        </Link>
      </div>

      {fila.senales.length ? (
        <ul className="mt-4 flex flex-col gap-2 border-t border-line pt-3">
          {fila.senales.map((s) => (
            <li key={s.clave}>
              <Senal senal={s} tableroId={fila.tablero_id} />
            </li>
          ))}
        </ul>
      ) : (
        <p className="mt-4 flex items-center gap-2 border-t border-line pt-3 text-body text-success">
          <CircleCheck aria-hidden className="size-4" />
          Nada pendiente en este tablero.
        </p>
      )}
    </Tarjeta>
  )
}

function Senal({ senal, tableroId }: { senal: SenalControl; tableroId: string }) {
  const destino = DESTINO[senal.clave]
  return (
    <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
      {/* El número va dentro de la pastilla, no solo el color: en blanco y
          negro y con daltonismo, el color no dice nada. */}
      <span className={cn('rounded-control px-2 py-0.5 text-body font-semibold tabular-nums', TONO[senal.tono])}>
        {senal.valor}
      </span>
      <span className="text-body">{senal.texto}</span>
      <span className="min-w-0 flex-1 text-label font-normal text-fg-muted">{senal.detalle}</span>
      {destino ? (
        <Link to={destino.a} params={{ tableroId }} className="text-label font-medium underline">
          {destino.texto}
        </Link>
      ) : null}
    </div>
  )
}
