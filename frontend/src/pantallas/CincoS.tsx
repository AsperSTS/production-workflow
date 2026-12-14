import { AvisoGuardado } from '@/ui/aviso-guardado'
import { Tabs } from '@base-ui/react/tabs'
import { useMutation, useQueryClient, useSuspenseQuery } from '@tanstack/react-query'
import { getRouteApi } from '@tanstack/react-router'
import { CircleCheck, LoaderCircle } from 'lucide-react'
import { type KeyboardEvent, useRef, useState } from 'react'
import type { DiaCincoS, FilaCincoS, FormatoCincoS } from '@/api/cliente'
import { api, esErrorApi, exigir } from '@/api/cliente'
import { claves, consultaCincos, consultaTablero } from '@/api/consultas'
import { DialogoContramedida5S, type Hallazgo5S } from '@/cincos/DialogoContramedida5S'
import {
  claseBarra,
  clase5S,
  clasePorcentaje,
  cierraDia5S,
  contenidoCasilla,
  type EstadoCincoS,
  lecturaCasilla,
  RESULTADOS,
} from '@/cincos/estados'
import { type CasillaPunto, SelectorPunto5S } from '@/cincos/SelectorPunto5S'
import { cn } from '@/lib/cn'
import { fechaLarga, horaActualPlanta } from '@/lib/fechas'
import { plural } from '@/lib/texto'
import { SelectorMes } from '@/tablero/SelectorMes'
import { Aviso } from '@/ui/aviso'
import { Boton } from '@/ui/boton'
import { estiloEntrada } from '@/ui/campo'
import { Insignia } from '@/ui/insignia'
import { Tarjeta } from '@/ui/tarjeta'
import { PistaDesplazamiento } from '@/ui/pista-desplazamiento'

const ruta = getRouteApi('/t/$tableroId/cincos/$mes')

const HOJAS = [
  { valor: 'verificacion', texto: 'Hoja de verificación' },
  { valor: 'resultados', texto: 'Hoja de resultados' },
]

/**
 * Evaluación 5S: la hoja de verificación (29 puntos por día) y la de
 * resultados (el porcentaje diario), que en el papel son dos hojas distintas.
 *
 * El porcentaje se calcula sobre los puntos que sí se revisaron, y un día sin
 * revisar queda como hueco: pintarlo como 0 % falsearía el mes.
 */
export function CincoS() {
  const { tableroId, mes } = ruta.useParams()
  return <Hoja key={`${tableroId}:${mes}`} tableroId={tableroId} mes={mes} />
}

function Hoja({ tableroId, mes }: { tableroId: string; mes: string }) {
  const queryClient = useQueryClient()
  const navegar = ruta.useNavigate()
  const { hoja, dia: diaEnUrl } = ruta.useSearch()
  const { data: formato } = useSuspenseQuery(consultaCincos(tableroId, mes))
  const { data: tablero } = useSuspenseQuery(consultaTablero(tableroId))

  const [casilla, setCasilla] = useState<CasillaPunto | null>(null)
  const [hallazgo, setHallazgo] = useState<Hallazgo5S | null>(null)
  const [error, setError] = useState('')
  const [nota, setNota] = useState('')
  const [guardadoA, setGuardadoA] = useState('')
  const [foco, setFoco] = useState({ fila: 0, col: 0 })
  const casillas = useRef(new Map<string, HTMLButtonElement>())

  const clave = claves.cincos(tableroId, mes)
  const editable = formato.editable
  const activo = diaActivo(formato, diaEnUrl)

  function irA(cambio: { hoja?: string; dia?: string }) {
    void navegar({ search: (s) => ({ ...s, ...cambio }), replace: true })
  }

  function recibir(nuevo: FormatoCincoS) {
    queryClient.setQueryData(clave, nuevo)
    setGuardadoA(horaActualPlanta())
    setError('')
  }

  function fallar(e: Error) {
    void queryClient.invalidateQueries({ queryKey: clave })
    if (!esErrorApi(e) || !e.codigo) setError(e.message)
  }

  const marcar = useMutation({
    mutationFn: (v: { fecha: string; categoria: number; numero: number; estado: EstadoCincoS }) =>
      exigir(
        api.PUT('/api/tableros/{tablero_id}/cincos/{mes}/{fecha}/punto/{categoria}/{numero}', {
          params: {
            path: { tablero_id: tableroId, mes, fecha: v.fecha, categoria: v.categoria, numero: v.numero },
          },
          body: { estado: v.estado, numero: null, motivo: '' },
        }),
      ),
    onSuccess: recibir,
    onError: fallar,
  })

  const cerrar = useMutation({
    mutationFn: (v: { fecha: string; estado: EstadoCincoS }) =>
      exigir(
        api.PUT('/api/tableros/{tablero_id}/cincos/{mes}/{fecha}/cerrar', {
          params: { path: { tablero_id: tableroId, mes, fecha: v.fecha } },
          body: { estado: v.estado, numero: null, motivo: '' },
        }),
      ),
    onSuccess: recibir,
    onError: fallar,
  })

  const evaluado = useMutation({
    mutationFn: (v: { fecha: string; nc: string; puesto: number | null }) =>
      exigir(
        api.PUT('/api/tableros/{tablero_id}/cincos/{mes}/{fecha}/evaluado', {
          params: { path: { tablero_id: tableroId, mes, fecha: v.fecha } },
          body: { nc: v.nc, puesto: v.puesto, motivo: '' },
        }),
      ),
    onSuccess: recibir,
    onError: fallar,
  })

  const revisar = useMutation({
    mutationFn: (v: { semana: number; quien: string }) =>
      exigir(
        api.PUT('/api/tableros/{tablero_id}/cincos/{mes}/revision/{semana}', {
          params: { path: { tablero_id: tableroId, mes, semana: v.semana } },
          body: { revisado_por: v.quien, motivo: '' },
        }),
      ),
    onSuccess: recibir,
    onError: fallar,
  })

  function elegir(estado: EstadoCincoS) {
    if (!casilla) return
    const elegida = casilla
    setCasilla(null)
    if (estado === elegida.estado) return
    if (cierraDia5S(estado)) {
      cerrar.mutate({ fecha: elegida.fecha, estado })
    } else {
      marcar.mutate({
        fecha: elegida.fecha,
        categoria: elegida.punto.categoria,
        numero: elegida.punto.numero,
        estado,
      })
    }
    irA({ dia: elegida.fecha })
    // Lo que no se corrigió en el momento tiene que decir qué se va a hacer.
    if (estado === 'contramedida') {
      setHallazgo({
        fecha: elegida.fecha,
        categoria: elegida.punto.categoria,
        categoriaNombre: elegida.punto.categoria_nombre,
        numero: elegida.punto.numero,
        texto: elegida.punto.texto,
      })
    }
  }

  function registrarCasilla(id: string, boton: HTMLButtonElement | null) {
    if (boton) casillas.current.set(id, boton)
    else casillas.current.delete(id)
  }

  /** Veintinueve filas por treinta y un días: dentro se anda con las flechas. */
  function alTecla(fila: number, col: number, e: KeyboardEvent<HTMLButtonElement>) {
    const ultimaFila = formato.filas.length - 1
    const ultimaCol = formato.dias.length - 1
    const destino = {
      ArrowUp: [Math.max(0, fila - 1), col],
      ArrowDown: [Math.min(ultimaFila, fila + 1), col],
      ArrowLeft: [fila, Math.max(0, col - 1)],
      ArrowRight: [fila, Math.min(ultimaCol, col + 1)],
      Home: [fila, 0],
      End: [fila, ultimaCol],
    }[e.key]
    if (!destino) return
    e.preventDefault()
    const [f, c] = destino as [number, number]
    setFoco({ fila: f, col: c })
    casillas.current.get(`${f}:${c}`)?.focus()
  }

  const guardando = marcar.isPending || cerrar.isPending || evaluado.isPending || revisar.isPending
  const pendientes = formato.sin_contramedida
  const categorias = porCategoria(formato)

  return (
    <main id="contenido" tabIndex={-1} className="flex flex-1 flex-col px-4 pt-4 pb-10 sm:px-6">
      <Tarjeta className="p-4 sm:p-5">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
          <div className="min-w-0">
            <h1 className="text-subtitle font-semibold sm:text-title">Evaluación 5S</h1>
            <p className="text-body text-fg-muted">
              Veintinueve puntos en ocho categorías. El porcentaje sale de los puntos que se revisaron.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-3 sm:ml-auto">
            <PromedioMes formato={formato} />
            <SelectorMes tableroId={tableroId} mes={mes} meses={tablero.meses} ruta="/t/$tableroId/cincos/$mes" />
          </div>
        </div>

        <div className="mt-3 flex flex-wrap items-center gap-x-6 gap-y-2 border-t border-line pt-3 text-body">
          <ul className="flex flex-wrap items-center gap-x-4 gap-y-2">
            {RESULTADOS.map((r) => (
              <li key={r.estado} className="flex items-center gap-2 text-fg-muted">
                <span
                  aria-hidden
                  className={cn(
                    // Ancho mínimo, no cuadrado fijo: el símbolo de «sin
                    // portavoz» son dos caracteres y se recortaba.
                    'flex h-6 min-w-6 items-center justify-center rounded-cell border border-nivel-borde px-1 text-cell',
                    r.clase,
                  )}
                >
                  {r.simbolo}
                </span>
                {r.texto}
              </li>
            ))}
          </ul>
          <p aria-live="polite" className="flex items-center gap-1.5 text-fg-muted sm:ml-auto">
            {guardando ? (
              <>
                <LoaderCircle aria-hidden className="size-4 animate-spin" />
                Guardando…
              </>
            ) : guardadoA ? (
              <>
                <CircleCheck aria-hidden className="size-4 text-success" />
                Guardado a las {guardadoA}
              </>
            ) : null}
          </p>
        </div>

        {formato.motivo_no_editable ? (
          <Aviso tono="info" className="mt-3">
            {formato.motivo_no_editable}
          </Aviso>
        ) : null}
        {pendientes.length ? (
          <Aviso tono="peligro" role="status" className="mt-3">
            <p className="font-semibold">
              {pendientes.length} {plural(pendientes.length, 'punto', 'puntos')} sin contramedida
            </p>
            <ul className="mt-1.5 flex flex-wrap gap-2">
              {pendientes.map((p) => {
                const fila = formato.filas.find(
                  (f) => f.punto.categoria === p.categoria && f.punto.numero === p.numero,
                )
                return (
                  <li key={`${p.fecha}:${p.categoria}:${p.numero}`}>
                    <Boton
                      variante="fantasma"
                      tamano="sm"
                      disabled={!editable}
                      onClick={() =>
                        setHallazgo({
                          fecha: p.fecha,
                          categoria: p.categoria,
                          categoriaNombre: fila?.punto.categoria_nombre ?? '',
                          numero: p.numero,
                          texto: p.texto,
                        })
                      }
                    >
                      Día {p.dia} · punto {fila?.punto.orden ?? p.numero}
                    </Boton>
                  </li>
                )
              })}
            </ul>
          </Aviso>
        ) : formato.dias_revisados ? (
          <Aviso tono="exito" className="mt-3">
            Todo lo que no cumple está resuelto o tiene su contramedida.
          </Aviso>
        ) : null}
        {nota ? (
          <Aviso tono="exito" role="status" className="mt-3">
            <div className="flex items-start justify-between gap-3">
              <p>{nota}</p>
              <button type="button" onClick={() => setNota('')} className="shrink-0 font-medium underline">
                Entendido
              </button>
            </div>
          </Aviso>
        ) : null}
        {error ? (
          <Aviso tono="peligro" role="alert" className="mt-3">
            <div className="flex items-start justify-between gap-3">
              <p className="whitespace-pre-line">{error}</p>
              <button type="button" onClick={() => setError('')} className="shrink-0 font-medium underline">
                Entendido
              </button>
            </div>
          </Aviso>
        ) : null}
      </Tarjeta>

      <Tabs.Root value={hoja} onValueChange={(v) => irA({ hoja: String(v) })} className="mt-4">
        <Tabs.List className="flex flex-wrap gap-1 rounded-[1.5rem] bg-surface-muted p-1">
          {HOJAS.map((h) => (
            <Tabs.Tab
              key={h.valor}
              value={h.valor}
              className="rounded-full px-4 py-2 text-body font-medium text-fg-muted transition-colors duration-150 hover:text-fg aria-selected:bg-primary aria-selected:text-on-primary"
            >
              {h.texto}
            </Tabs.Tab>
          ))}
        </Tabs.List>

        <Tabs.Panel value="verificacion" className="mt-4 flex flex-col gap-4 outline-none">
          <PanelDia
            formato={formato}
            dia={activo}
            editable={editable}
            alCambiarDia={(fecha) => irA({ dia: fecha })}
            alGuardar={(nc, puesto) => evaluado.mutate({ fecha: activo.fecha, nc, puesto })}
            alCerrarDia={(estado) => cerrar.mutate({ fecha: activo.fecha, estado })}
          />

          <Tarjeta className="overflow-hidden">
            <PistaDesplazamiento>Desliza a la derecha para ver los días</PistaDesplazamiento>
            <div className="overflow-x-auto">
              <table className="border-collapse text-body">
                <caption className="sr-only">
                  Hoja de verificación 5S de {formato.mes.nombre} {formato.mes.anio}: los 29 puntos, día por día.
                </caption>
                <thead>
                  <tr>
                    <th
                      scope="col"
                      className="md:sticky md:left-0 md:z-20 border-b border-line bg-surface px-3 py-2 text-left align-bottom text-label"
                    >
                      Punto a verificar
                    </th>
                    {formato.dias.map((d) => (
                      <th
                        key={d.fecha}
                        scope="col"
                        className={cn(
                          'border-b border-l border-line px-1 py-1.5 text-label font-medium tabular-nums',
                          d.es_domingo ? 'bg-m-libre' : 'bg-surface',
                          d.fecha === activo.fecha && 'bg-primary/10',
                        )}
                      >
                        <span className="block text-body">{d.dia}</span>
                        <span className="block font-normal text-fg-muted">{d.dia_semana}</span>
                      </th>
                    ))}
                  </tr>
                </thead>
                {categorias.map((grupo) => (
                  <tbody key={grupo.categoria}>
                    <tr>
                      <th
                        scope="colgroup"
                        colSpan={formato.dias.length + 1}
                        className="md:sticky md:left-0 border-y border-line bg-surface-muted px-3 py-1 text-left text-label font-semibold"
                      >
                        {grupo.categoria}. {grupo.nombre}
                      </th>
                    </tr>
                    {grupo.filas.map((fila) => {
                      const f = fila.punto.orden - 1
                      return (
                        <tr key={fila.punto.orden}>
                          <th
                            scope="row"
                            className="md:sticky md:left-0 md:z-10 border-b border-line bg-surface px-3 py-1 text-left font-normal"
                          >
                            <span className="flex items-start gap-2.5">
                              <span className="w-5 shrink-0 text-right text-label text-fg-muted tabular-nums">
                                {fila.punto.orden}
                              </span>
                              {/* Ancho fijo: si la columna se encoge, cada punto
                                  ocupa cinco renglones y la hoja no cabe. */}
                              <span className="block w-72 text-label font-normal">{fila.punto.texto}</span>
                            </span>
                          </th>
                          {fila.celdas.map((c, i) => {
                            const estado = c.estado as EstadoCincoS
                            const d = formato.dias[i]
                            return (
                              <td key={c.fecha} className="border-b border-l border-line p-0.5">
                                <button
                                  type="button"
                                  disabled={!editable}
                                  aria-haspopup="dialog"
                                  tabIndex={foco.fila === f && foco.col === i ? 0 : -1}
                                  ref={(el) => registrarCasilla(`${f}:${i}`, el)}
                                  onFocus={() => setFoco({ fila: f, col: i })}
                                  onKeyDown={(e) => alTecla(f, i, e)}
                                  aria-label={`Punto ${fila.punto.orden}, día ${d?.dia}: ${lecturaCasilla(estado, c.contramedida)}`}
                                  title={`${fechaLarga(c.fecha)} · punto ${fila.punto.orden}\n${fila.punto.texto}\n${lecturaCasilla(estado, c.contramedida)}`}
                                  onClick={(e) =>
                                    setCasilla({
                                      punto: fila.punto,
                                      fecha: c.fecha,
                                      fechaTexto: fechaLarga(c.fecha),
                                      estado,
                                      ancla: e.currentTarget,
                                    })
                                  }
                                  className={cn(
                                    'flex h-7 w-11 items-center justify-center rounded-cell border border-nivel-borde text-cell tabular-nums [outline-offset:-3px]',
                                    clase5S(estado),
                                    estado === 'contramedida' && !c.contramedida && 'font-bold text-danger',
                                    editable && 'hover:shadow-[inset_0_0_0_2px_var(--color-primary)]',
                                  )}
                                >
                                  {contenidoCasilla(estado, c.contramedida)}
                                </button>
                              </td>
                            )
                          })}
                        </tr>
                      )
                    })}
                  </tbody>
                ))}
                <tbody>
                  <tr>
                    <th
                      scope="row"
                      className="md:sticky md:left-0 md:z-10 border-b border-line bg-surface px-3 py-1.5 text-left text-label font-semibold"
                    >
                      Porcentaje del día (calculado)
                    </th>
                    {formato.dias.map((d) => (
                      <td
                        key={d.fecha}
                        className="border-b border-l border-line px-1 py-1.5 text-center text-label font-semibold tabular-nums"
                      >
                        <span className={clasePorcentaje(d.porcentaje)}>
                          {d.cerrado ? d.total_texto : d.porcentaje === null ? '' : `${Math.round(d.porcentaje)}%`}
                        </span>
                      </td>
                    ))}
                  </tr>
                </tbody>
              </table>
            </div>
          </Tarjeta>

          <Tarjeta className="p-4">
            <h2 className="text-body font-semibold">Revisión semanal del líder de grupo</h2>
            <p className="text-label font-normal text-fg-muted">
              En el formato impreso es una firma por semana. Aquí queda con nombre, hora y persona en la bitácora.
            </p>
            <ul className="mt-3 flex flex-wrap gap-3">
              {formato.semanas.map((s) => (
                <li key={s.semana}>
                  <Revision
                    semana={s.semana}
                    quien={s.revisado_por}
                    promedio={s.promedio}
                    editable={editable}
                    alGuardar={(quien) => revisar.mutate({ semana: s.semana, quien })}
                  />
                </li>
              ))}
            </ul>
          </Tarjeta>
        </Tabs.Panel>

        <Tabs.Panel value="resultados" className="mt-4 outline-none">
          <Resultados formato={formato} />
        </Tabs.Panel>
      </Tabs.Root>

      <SelectorPunto5S casilla={casilla} alElegir={elegir} alCerrar={() => setCasilla(null)} />

      <DialogoContramedida5S
        tableroId={tableroId}
        mes={mes}
        hallazgo={hallazgo}
        alCerrar={() => setHallazgo(null)}
        alAbrir={(numero) => {
          setHallazgo(null)
          setNota(`Se abrió la contramedida ${numero} en la lista de 5S. Complétala ahí.`)
        }}
      />
      <AvisoGuardado guardando={marcar.isPending || cerrar.isPending || evaluado.isPending || revisar.isPending} />
    </main>
  )
}

/** Las ocho categorías con sus puntos, como los bloques del impreso. */
function porCategoria(formato: FormatoCincoS) {
  const grupos: { categoria: number; nombre: string; filas: FilaCincoS[] }[] = []
  for (const fila of formato.filas) {
    const ultimo = grupos.at(-1)
    if (ultimo && ultimo.categoria === fila.punto.categoria) ultimo.filas.push(fila)
    else grupos.push({ categoria: fila.punto.categoria, nombre: fila.punto.categoria_nombre, filas: [fila] })
  }
  return grupos
}

function diaActivo(formato: FormatoCincoS, enUrl: string | undefined): DiaCincoS {
  const primero = formato.dias[0] as DiaCincoS
  return formato.dias.find((d) => d.fecha === enUrl) ?? formato.dias.find((d) => d.fecha === formato.hoy) ?? primero
}

function PromedioMes({ formato }: { formato: FormatoCincoS }) {
  const prom = formato.promedio
  if (prom === null) return <Insignia tono="borde">Sin revisiones</Insignia>
  return (
    <p className="text-right">
      <span className={cn('text-subtitle font-semibold tabular-nums', clasePorcentaje(prom))}>{prom}%</span>
      <span className="block text-label font-normal text-fg-muted">
        promedio · {formato.dias_revisados} {plural(formato.dias_revisados, 'día revisado', 'días revisados')}
      </span>
    </p>
  )
}

type PropsPanel = {
  formato: FormatoCincoS
  dia: DiaCincoS
  editable: boolean
  alCambiarDia: (fecha: string) => void
  alGuardar: (nc: string, puesto: number | null) => void
  alCerrarDia: (estado: EstadoCincoS) => void
}

function PanelDia({ formato, dia, editable, alCambiarDia, alGuardar, alCerrarDia }: PropsPanel) {
  return (
    <Tarjeta className="p-4">
      <div className="grid gap-x-4 gap-y-3 sm:grid-cols-2 xl:grid-cols-[auto_minmax(12rem,1fr)_minmax(12rem,1fr)]">
        <label className="min-w-0">
          <span className="block text-label font-normal text-fg-muted">Día revisado</span>
          <select
            value={dia.fecha}
            onChange={(e) => alCambiarDia(e.currentTarget.value)}
            className={cn(estiloEntrada, 'mt-1 h-10 text-body')}
          >
            {formato.dias.map((d) => (
              <option key={d.fecha} value={d.fecha}>
                {d.dia} {d.dia_semana} · semana {d.semana}
                {d.cerrado ? ' · cerrado' : d.porcentaje === null ? '' : ` · ${Math.round(d.porcentaje)}%`}
              </option>
            ))}
          </select>
        </label>

        <label className="min-w-0">
          <span className="block text-label font-normal text-fg-muted">Quién revisó</span>
          <select
            value={dia.colaborador_nc}
            disabled={!editable}
            onChange={(e) => alGuardar(e.currentTarget.value, dia.puesto)}
            className={cn(estiloEntrada, 'mt-1 h-10 text-body')}
          >
            <option value="">Sin definir</option>
            {formato.plantilla.map((p) => (
              <option key={p.nc} value={p.nc} translate="no">
                {p.letra} · {p.nombre}
              </option>
            ))}
          </select>
        </label>

        <label className="min-w-0">
          <span className="block text-label font-normal text-fg-muted">Puesto revisado</span>
          <select
            value={dia.puesto ?? ''}
            disabled={!editable}
            onChange={(e) => alGuardar(dia.colaborador_nc, e.currentTarget.value ? Number(e.currentTarget.value) : null)}
            className={cn(estiloEntrada, 'mt-1 h-10 text-body')}
          >
            <option value="">Sin definir</option>
            {formato.puestos.map((p) => (
              <option key={p.num} value={p.num}>
                {p.num} · {p.descripcion}
              </option>
            ))}
          </select>
        </label>
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-2">
        {RESULTADOS.filter((r) => r.cierraDia).map((r) => (
          <Boton key={r.estado} variante="secundario" disabled={!editable} onClick={() => alCerrarDia(r.estado)}>
            {r.texto}
          </Boton>
        ))}
        {dia.cerrado ? (
          <Boton variante="fantasma" disabled={!editable} onClick={() => alCerrarDia('')}>
            Reabrir el día
          </Boton>
        ) : null}
      </div>
      <p className="mt-2 text-label font-normal text-fg-muted">
        {dia.cerrado
          ? 'Día cerrado: los 29 puntos llevan la misma marca y no cuenta en el porcentaje del mes.'
          : dia.revisado
            ? `${dia.ok} de ${dia.aplicables} puntos aplicables cumplen.`
            : 'Sin revisar. Toca una casilla de la columna de este día para empezar.'}
      </p>
    </Tarjeta>
  )
}

/**
 * La hoja de resultados: el porcentaje de cada día, como la gráfica del papel.
 *
 * Los días sin revisar se ven como hueco, no como cero: un día sin revisión no
 * es un mal día, es un dato que falta, y pintarlo abajo movería el promedio en
 * la cabeza de quien lo mira.
 */
function Resultados({ formato }: { formato: FormatoCincoS }) {
  const conDato = formato.dias.filter((d) => d.porcentaje !== null)
  return (
    <div className="flex flex-col gap-4">
      <Tarjeta className="p-4 sm:p-5">
        <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
          <h2 className="text-subtitle">Porcentaje por día</h2>
          <p className="text-body text-fg-muted">[puntos que cumplen ÷ puntos aplicables] × 100</p>
        </div>

        {conDato.length ? (
          <div className="mt-4 overflow-x-auto">
            <ul className="flex min-w-max items-end gap-1.5" style={{ height: '12rem' }}>
              {formato.dias.map((d) => (
                <li key={d.fecha} className="flex h-full w-8 flex-col items-center justify-end gap-1">
                  <span className={cn('text-label font-medium tabular-nums', clasePorcentaje(d.porcentaje))}>
                    {d.porcentaje === null ? '' : Math.round(d.porcentaje)}
                  </span>
                  <span
                    className={cn('w-full rounded-t-cell', claseBarra(d.porcentaje))}
                    style={{ height: `${d.porcentaje ?? 2}%` }}
                    role="img"
                    aria-label={
                      d.porcentaje === null
                        ? `Día ${d.dia}: ${d.cerrado ? 'cerrado' : 'sin revisar'}`
                        : `Día ${d.dia}: ${d.porcentaje}% (${d.ok} de ${d.aplicables})`
                    }
                  />
                  <span className="text-label font-normal text-fg-muted tabular-nums">{d.dia}</span>
                </li>
              ))}
            </ul>
          </div>
        ) : (
          <p className="mt-6 text-body-lg text-fg-muted">
            Todavía no hay ningún día revisado este mes. En cuanto se capture uno, aparece aquí su porcentaje.
          </p>
        )}
      </Tarjeta>

      <Tarjeta className="p-4">
        <h2 className="text-body font-semibold">Promedio por semana</h2>
        <ul className="mt-3 flex flex-wrap gap-4">
          {formato.semanas.map((s) => (
            <li key={s.semana} className="min-w-28">
              <p className="text-label font-normal text-fg-muted">Semana {s.semana}</p>
              <p className={cn('text-title tabular-nums', clasePorcentaje(s.promedio))}>
                {s.promedio === null ? '—' : `${s.promedio}%`}
              </p>
              {s.revisado_por ? (
                <p className="text-label font-normal text-fg-muted">Revisó {s.revisado_por}</p>
              ) : (
                <p className="text-label font-normal text-fg-muted">Sin firmar</p>
              )}
            </li>
          ))}
        </ul>
      </Tarjeta>
    </div>
  )
}

function Revision({
  semana,
  quien,
  promedio,
  editable,
  alGuardar,
}: {
  semana: number
  quien: string
  promedio: number | null
  editable: boolean
  alGuardar: (quien: string) => void
}) {
  const [texto, setTexto] = useState(quien)
  return (
    <label className="block">
      <span className="block text-label font-normal text-fg-muted">
        Semana {semana}
        {promedio === null ? '' : ` · ${promedio}%`}
      </span>
      <input
        value={texto}
        disabled={!editable}
        maxLength={80}
        onChange={(e) => setTexto(e.currentTarget.value)}
        onBlur={() => texto !== quien && alGuardar(texto)}
        onKeyDown={(e) => {
          if (e.key === 'Enter') e.currentTarget.blur()
        }}
        autoComplete="off"
        placeholder="Quién revisó"
        className={cn(estiloEntrada, 'mt-1 h-9 w-44 text-body')}
      />
    </label>
  )
}
