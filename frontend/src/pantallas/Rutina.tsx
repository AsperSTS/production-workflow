import { AvisoGuardado } from '@/ui/aviso-guardado'
import { useMutation, useQueryClient, useSuspenseQuery } from '@tanstack/react-query'
import { getRouteApi } from '@tanstack/react-router'
import { CircleCheck, LoaderCircle } from 'lucide-react'
import { type KeyboardEvent, useRef, useState } from 'react'
import type { DiaRutina, FormatoRutina } from '@/api/cliente'
import { api, esErrorApi, exigir } from '@/api/cliente'
import { claves, consultaRutina, consultaTablero } from '@/api/consultas'
import { DialogoContramedidaRutina, type Hallazgo } from '@/rutina/DialogoContramedidaRutina'
import {
  claseRutina,
  claseTotal,
  cierraDia,
  contenidoCelda,
  type EstadoRutina,
  lecturaCelda,
  RESULTADOS,
} from '@/rutina/estados'
import { type CeldaPunto, SelectorPunto } from '@/rutina/SelectorPunto'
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

const ruta = getRouteApi('/t/$tableroId/rutina/$mes')

/**
 * Evaluación de rutina: los ocho puntos de la lista de revisión, día por día.
 *
 * El total de puntos conformes lo calcula el servidor —en el papel se suma a
 * mano y se equivoca—, y un punto no conforme queda señalado hasta que se le
 * abre la contramedida.
 */
export function Rutina() {
  const { tableroId, mes } = ruta.useParams()
  return <Hoja key={`${tableroId}:${mes}`} tableroId={tableroId} mes={mes} />
}

function Hoja({ tableroId, mes }: { tableroId: string; mes: string }) {
  const queryClient = useQueryClient()
  const navegar = ruta.useNavigate()
  const { dia: diaEnUrl } = ruta.useSearch()
  const { data: formato } = useSuspenseQuery(consultaRutina(tableroId, mes))
  const { data: tablero } = useSuspenseQuery(consultaTablero(tableroId))

  const [celda, setCelda] = useState<CeldaPunto | null>(null)
  const [hallazgo, setHallazgo] = useState<Hallazgo | null>(null)
  const [error, setError] = useState('')
  const [nota, setNota] = useState('')
  const [guardadoA, setGuardadoA] = useState('')
  const [foco, setFoco] = useState({ fila: 0, col: 0 })
  const celdas = useRef(new Map<string, HTMLButtonElement>())

  const clave = claves.rutina(tableroId, mes)
  const editable = formato.editable
  const activo = diaActivo(formato, diaEnUrl)

  function irAlDia(fecha: string) {
    void navegar({ search: { dia: fecha }, replace: true })
  }

  function recibir(nuevo: FormatoRutina) {
    queryClient.setQueryData(clave, nuevo)
    setGuardadoA(horaActualPlanta())
    setError('')
  }

  function fallar(e: Error) {
    void queryClient.invalidateQueries({ queryKey: clave })
    if (!esErrorApi(e) || !e.codigo) setError(e.message)
  }

  const marcar = useMutation({
    mutationFn: (v: { fecha: string; punto: number; estado: EstadoRutina }) =>
      exigir(
        api.PUT('/api/tableros/{tablero_id}/rutina/{mes}/{fecha}/punto/{numero}', {
          params: { path: { tablero_id: tableroId, mes, fecha: v.fecha, numero: v.punto } },
          body: { estado: v.estado, motivo: '' },
        }),
      ),
    onSuccess: recibir,
    onError: fallar,
  })

  const cerrar = useMutation({
    mutationFn: (v: { fecha: string; estado: EstadoRutina }) =>
      exigir(
        api.PUT('/api/tableros/{tablero_id}/rutina/{mes}/{fecha}/cerrar', {
          params: { path: { tablero_id: tableroId, mes, fecha: v.fecha } },
          body: { estado: v.estado, motivo: '' },
        }),
      ),
    onSuccess: recibir,
    onError: fallar,
  })

  const evaluado = useMutation({
    mutationFn: (v: { fecha: string; nc: string; puesto: number | null }) =>
      exigir(
        api.PUT('/api/tableros/{tablero_id}/rutina/{mes}/{fecha}/evaluado', {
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
        api.PUT('/api/tableros/{tablero_id}/rutina/{mes}/revision/{semana}', {
          params: { path: { tablero_id: tableroId, mes, semana: v.semana } },
          body: { revisado_por: v.quien, motivo: '' },
        }),
      ),
    onSuccess: recibir,
    onError: fallar,
  })

  function elegir(estado: EstadoRutina) {
    if (!celda) return
    const elegida = celda
    setCelda(null)
    if (estado === elegida.estado) return
    if (cierraDia(estado)) {
      cerrar.mutate({ fecha: elegida.fecha, estado })
    } else {
      marcar.mutate({ fecha: elegida.fecha, punto: elegida.punto.numero, estado })
    }
    irAlDia(elegida.fecha)
    // Un punto no conforme obliga a decir qué se va a hacer.
    if (estado === 'no_conforme') {
      setHallazgo({ fecha: elegida.fecha, punto: elegida.punto.numero, titulo: elegida.punto.titulo })
    }
  }

  const guardando = marcar.isPending || cerrar.isPending || evaluado.isPending || revisar.isPending
  const pendientes = formato.sin_contramedida

  function registrarCelda(clave: string, boton: HTMLButtonElement | null) {
    if (boton) celdas.current.set(clave, boton)
    else celdas.current.delete(clave)
  }

  /** Dentro de la rejilla se anda con las flechas, como en el cubo del día. */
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
    celdas.current.get(`${f}:${c}`)?.focus()
  }

  return (
    <main id="contenido" tabIndex={-1} className="flex flex-1 flex-col px-4 pt-4 pb-10 sm:px-6">
      <Tarjeta className="p-4 sm:p-5">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
          <div className="min-w-0">
            <h1 className="text-subtitle font-semibold sm:text-title">Evaluación de rutina</h1>
            <p className="text-body text-fg-muted">
              Ocho puntos de la lista de revisión, un colaborador al día. El total se calcula.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-3 sm:ml-auto">
            <Promedio formato={formato} />
            <SelectorMes tableroId={tableroId} mes={mes} meses={tablero.meses} ruta="/t/$tableroId/rutina/$mes" />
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
              {pendientes.length} {plural(pendientes.length, 'punto no conforme', 'puntos no conformes')} sin
              contramedida
            </p>
            <ul className="mt-1.5 flex flex-wrap gap-2">
              {pendientes.map((p) => (
                <li key={`${p.fecha}:${p.punto}`}>
                  <Boton
                    variante="fantasma"
                    tamano="sm"
                    disabled={!editable}
                    onClick={() => setHallazgo({ fecha: p.fecha, punto: p.punto, titulo: p.titulo })}
                  >
                    Día {p.dia} · punto {p.punto}
                  </Boton>
                </li>
              ))}
            </ul>
          </Aviso>
        ) : formato.dias_evaluados ? (
          <Aviso tono="exito" className="mt-3">
            Todos los puntos no conformes tienen su contramedida.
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

      <PanelDia
        formato={formato}
        dia={activo}
        editable={editable}
        alCambiarDia={irAlDia}
        alGuardar={(nc, puesto) => evaluado.mutate({ fecha: activo.fecha, nc, puesto })}
        alCerrarDia={(estado) => cerrar.mutate({ fecha: activo.fecha, estado })}
      />

      <Tarjeta className="mt-4 overflow-hidden">
        <PistaDesplazamiento>Desliza a la derecha para ver los días</PistaDesplazamiento>
        <div className="overflow-x-auto">
          <table className="border-collapse text-body">
            <caption className="sr-only">
              Evaluación de rutina de {formato.mes.nombre} {formato.mes.anio}: los ocho puntos de la lista de revisión, día
              por día.
            </caption>
            <thead>
              <tr>
                <th
                  scope="col"
                  className="md:sticky md:left-0 md:z-20 border-b border-line bg-surface px-3 py-2 text-left align-bottom text-label"
                >
                  Punto de la lista de revisión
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
            <tbody>
              {formato.filas.map((fila) => (
                <tr key={fila.punto.numero}>
                  <th
                    scope="row"
                    className="md:sticky md:left-0 md:z-10 border-b border-line bg-surface px-3 py-1.5 text-left font-normal"
                  >
                    <span className="flex items-start gap-2.5">
                      <span className="flex size-6 shrink-0 items-center justify-center rounded-control bg-surface-muted font-semibold tabular-nums">
                        {fila.punto.numero}
                      </span>
                      <span className="block max-w-72 text-label font-normal">{fila.punto.titulo}</span>
                    </span>
                  </th>
                  {fila.celdas.map((c, i) => {
                    const estado = c.estado as EstadoRutina
                    const dia = formato.dias[i]
                    const f = fila.punto.numero - 1
                    return (
                      <td key={c.fecha} className="border-b border-l border-line p-0.5">
                        <button
                          type="button"
                          disabled={!editable}
                          aria-haspopup="dialog"
                          // Ocho puntos por treinta y un días son 248 celdas: con
                          // una parada de tabulador cada una, llegar al pie de la
                          // página con el teclado sería imposible. Se entra una
                          // vez y dentro se anda con las flechas.
                          tabIndex={foco.fila === f && foco.col === i ? 0 : -1}
                          ref={(el) => registrarCelda(`${f}:${i}`, el)}
                          onFocus={() => setFoco({ fila: f, col: i })}
                          onKeyDown={(e) => alTecla(f, i, e)}
                          aria-label={`Punto ${fila.punto.numero}, día ${dia?.dia}: ${lecturaCelda(estado, c.contramedida)}`}
                          title={`${fechaLarga(c.fecha)} · punto ${fila.punto.numero}\n${fila.punto.titulo}\n${lecturaCelda(estado, c.contramedida)}`}
                          onClick={(e) =>
                            setCelda({
                              punto: fila.punto,
                              fecha: c.fecha,
                              fechaTexto: fechaLarga(c.fecha),
                              estado,
                              ancla: e.currentTarget,
                            })
                          }
                          className={cn(
                            'flex h-8 w-11 items-center justify-center rounded-cell border border-nivel-borde text-cell tabular-nums [outline-offset:-3px]',
                            claseRutina(estado),
                            estado === 'no_conforme' && !c.contramedida && 'font-bold text-danger',
                            editable && 'hover:shadow-[inset_0_0_0_2px_var(--color-primary)]',
                          )}
                        >
                          {contenidoCelda(estado, c.contramedida)}
                        </button>
                      </td>
                    )
                  })}
                </tr>
              ))}
              <tr>
                <th
                  scope="row"
                  className="md:sticky md:left-0 md:z-10 border-b border-line bg-surface px-3 py-1.5 text-left text-label font-semibold"
                >
                  Total de puntos conformes (calculado)
                </th>
                {formato.dias.map((d) => (
                  <td
                    key={d.fecha}
                    className={cn(
                      'border-b border-l border-line px-1 py-1.5 text-center text-body font-semibold tabular-nums',
                      claseTotal(d.conformes),
                    )}
                  >
                    {d.total_texto}
                  </td>
                ))}
              </tr>
            </tbody>
          </table>
        </div>
      </Tarjeta>

      <Tarjeta className="mt-4 p-4">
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
                editable={editable}
                alGuardar={(quien) => revisar.mutate({ semana: s.semana, quien })}
              />
            </li>
          ))}
        </ul>
      </Tarjeta>

      <SelectorPunto celda={celda} alElegir={elegir} alCerrar={() => setCelda(null)} />

      <DialogoContramedidaRutina
        tableroId={tableroId}
        mes={mes}
        hallazgo={hallazgo}
        alCerrar={() => setHallazgo(null)}
        alAbrir={(numero) => {
          setHallazgo(null)
          setNota(`Se abrió la contramedida ${numero} en la lista de rutina. Complétala ahí.`)
        }}
      />
      <AvisoGuardado guardando={marcar.isPending || cerrar.isPending || evaluado.isPending || revisar.isPending} />
    </main>
  )
}

/** El día que se está evaluando: el de la URL, el de hoy, o el primero del mes. */
function diaActivo(formato: FormatoRutina, enUrl: string | undefined): DiaRutina {
  const primero = formato.dias[0] as DiaRutina
  return (
    formato.dias.find((d) => d.fecha === enUrl) ?? formato.dias.find((d) => d.fecha === formato.hoy) ?? primero
  )
}

function Promedio({ formato }: { formato: FormatoRutina }) {
  const prom = formato.promedio
  if (prom === null) return <Insignia tono="borde">Sin evaluaciones</Insignia>
  return (
    <p className="text-right">
      <span
        className={cn(
          'text-subtitle font-semibold tabular-nums',
          prom >= 7 ? 'text-success' : prom >= 6 ? 'text-warning' : 'text-danger',
        )}
      >
        {prom.toFixed(1)} de 8
      </span>
      <span className="block text-label font-normal text-fg-muted">
        promedio · {formato.dias_evaluados} {plural(formato.dias_evaluados, 'día evaluado', 'días evaluados')}
      </span>
    </p>
  )
}

type PropsPanel = {
  formato: FormatoRutina
  dia: DiaRutina
  editable: boolean
  alCambiarDia: (fecha: string) => void
  alGuardar: (nc: string, puesto: number | null) => void
  alCerrarDia: (estado: EstadoRutina) => void
}

/** A quién se evaluó ese día y en qué puesto: en el papel, el encabezado de la hoja. */
function PanelDia({ formato, dia, editable, alCambiarDia, alGuardar, alCerrarDia }: PropsPanel) {
  return (
    <Tarjeta className="mt-4 p-4">
      {/* Tres desplegables y dos botones no caben en una línea ni en 1366 px:
          se apilan por sí solos antes de estrujarse hasta ser ilegibles. La
          primera columna es `auto`: con 13rem fijos, «23 Mi · semana 39 · 7 de 8»
          se cortaba y lo que se perdía era justo el resultado del día. */}
      <div className="grid gap-x-4 gap-y-3 sm:grid-cols-2 xl:grid-cols-[auto_minmax(12rem,1fr)_minmax(12rem,1fr)]">
        <label className="min-w-0">
          <span className="block text-label font-normal text-fg-muted">Día evaluado</span>
          <select
            value={dia.fecha}
            onChange={(e) => alCambiarDia(e.currentTarget.value)}
            className={cn(estiloEntrada, 'mt-1 h-10 text-body')}
          >
            {formato.dias.map((d) => (
              <option key={d.fecha} value={d.fecha}>
                {d.dia} {d.dia_semana} · semana {d.semana}
                {d.cerrado ? ' · cerrado' : d.evaluado ? ` · ${d.total_texto} de 8` : ''}
              </option>
            ))}
          </select>
        </label>

        <label className="min-w-0">
          <span className="block text-label font-normal text-fg-muted">Colaborador evaluado</span>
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
          <span className="block text-label font-normal text-fg-muted">En el puesto</span>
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
          ? 'Día cerrado: los ocho puntos llevan la misma marca y no cuenta para el promedio.'
          : dia.evaluado
            ? `${dia.conformes} de 8 puntos conformes.`
            : 'Sin evaluar. Toca una celda de la columna de este día para empezar.'}
      </p>
    </Tarjeta>
  )
}

function Revision({
  semana,
  quien,
  editable,
  alGuardar,
}: {
  semana: number
  quien: string
  editable: boolean
  alGuardar: (quien: string) => void
}) {
  const [texto, setTexto] = useState(quien)
  return (
    <label className="block">
      <span className="block text-label font-normal text-fg-muted">Semana {semana}</span>
      <input
        value={texto}
        disabled={!editable}
        maxLength={80}
        onChange={(e) => setTexto(e.currentTarget.value)}
        onBlur={() => texto !== quien && alGuardar(texto)}
        onKeyDown={(e) => {
          // Enter guarda sin tener que salir del campo.
          if (e.key === 'Enter') e.currentTarget.blur()
        }}
        autoComplete="off"
        placeholder="Quién revisó"
        className={cn(estiloEntrada, 'mt-1 h-9 w-44 text-body')}
      />
    </label>
  )
}
