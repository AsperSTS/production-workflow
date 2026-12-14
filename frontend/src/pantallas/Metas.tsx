import { AvisoGuardado } from '@/ui/aviso-guardado'
import { useMutation, useQueryClient, useSuspenseQuery } from '@tanstack/react-query'
import { getRouteApi } from '@tanstack/react-router'
import { CircleCheck, LoaderCircle } from 'lucide-react'
import { useState } from 'react'
import { api, type BloqueDiario, esErrorApi, exigir, type FormatoMetas } from '@/api/cliente'
import { claves, consultaMetas, consultaTablero } from '@/api/consultas'
import { cn } from '@/lib/cn'
import { fechaLarga, horaActualPlanta } from '@/lib/fechas'
import { plural } from '@/lib/texto'
import { DialogoContramedida } from '@/metas/DialogoContramedida'
import { type EstadoMeta, ESTADOS, textoDe } from '@/metas/estados'
import { RejillaSemanas } from '@/metas/RejillaSemanas'
import { type CeldaMeta, SelectorEstadoMeta } from '@/metas/SelectorEstadoMeta'
import { SelectorMes } from '@/tablero/SelectorMes'
import { Aviso } from '@/ui/aviso'
import { estiloEntrada } from '@/ui/campo'
import { Insignia } from '@/ui/insignia'
import { Tarjeta } from '@/ui/tarjeta'

const ruta = getRouteApi('/t/$tableroId/metas/$mes')

/** Lo que se marcó como no cumplido y todavía no tiene contramedida. */
type Incumplimiento = { bloque: string; titulo: string; fecha: string }

/** La celda que se está marcando: de una meta, de seguridad o de una semana. */
type CeldaActiva = CeldaMeta & {
  clave: string
  bloqueNombre: string
  fecha?: string
  semana?: number
}

/**
 * Formato de metas: cuatro metas con seguimiento diario, seguridad y los dos
 * seguimientos semanales. Una meta no cumplida ofrece abrir su contramedida:
 * en el papel se marca el rojo y ahí queda, y eso es lo que no pasa auditoría.
 */
export function Metas() {
  const { tableroId, mes } = ruta.useParams()
  return <Hoja key={`${tableroId}:${mes}`} tableroId={tableroId} mes={mes} />
}

function Hoja({ tableroId, mes }: { tableroId: string; mes: string }) {
  const queryClient = useQueryClient()
  const { data: formato } = useSuspenseQuery(consultaMetas(tableroId, mes))
  const { data: tablero } = useSuspenseQuery(consultaTablero(tableroId))

  const [celda, setCelda] = useState<CeldaActiva | null>(null)
  const [incumplimiento, setIncumplimiento] = useState<Incumplimiento | null>(null)
  const [error, setError] = useState('')
  const [nota, setNota] = useState('')
  const [guardadoA, setGuardadoA] = useState('')

  const clave = claves.metas(tableroId, mes)
  const editable = formato.editable

  function recibir(nuevo: FormatoMetas) {
    queryClient.setQueryData(clave, nuevo)
    setGuardadoA(horaActualPlanta())
    setError('')
  }

  function fallar(e: Error) {
    void queryClient.invalidateQueries({ queryKey: clave })
    if (!esErrorApi(e) || !e.codigo) setError(e.message)
  }

  const marcar = useMutation({
    mutationFn: (v: { clave: string; fecha?: string; semana?: number; estado: EstadoMeta }) => {
      const cuerpo = { estado: v.estado, motivo: '' }
      if (v.semana !== undefined) {
        return exigir(
          api.PUT('/api/tableros/{tablero_id}/metas/{mes}/semanal/{clave}/{semana}', {
            params: { path: { tablero_id: tableroId, mes, clave: v.clave, semana: v.semana } },
            body: cuerpo,
          }),
        )
      }
      if (v.clave === 'seguridad') {
        return exigir(
          api.PUT('/api/tableros/{tablero_id}/metas/{mes}/seguridad/{fecha}', {
            params: { path: { tablero_id: tableroId, mes, fecha: v.fecha ?? '' } },
            body: cuerpo,
          }),
        )
      }
      return exigir(
        api.PUT('/api/tableros/{tablero_id}/metas/{mes}/meta/{numero}/{fecha}', {
          params: {
            path: { tablero_id: tableroId, mes, numero: Number(v.clave.split('|')[1]), fecha: v.fecha ?? '' },
          },
          body: cuerpo,
        }),
      )
    },
    onSuccess: recibir,
    onError: fallar,
  })

  const describir = useMutation({
    mutationFn: (v: { numero: number; descripcion: string }) =>
      exigir(
        api.PUT('/api/tableros/{tablero_id}/metas/{mes}/meta/{numero}', {
          params: { path: { tablero_id: tableroId, mes, numero: v.numero } },
          body: { descripcion: v.descripcion, motivo: '' },
        }),
      ),
    onSuccess: recibir,
    onError: fallar,
  })

  function elegir(estado: EstadoMeta) {
    if (!celda) return
    const elegida = celda
    setCelda(null)
    if (estado === elegida.estado) return
    marcar.mutate({
      clave: elegida.clave,
      fecha: elegida.fecha,
      semana: elegida.semana,
      estado,
    })
    // Una meta no cumplida obliga a decir qué se va a hacer.
    if (estado === 'no_cumplida' && elegida.fecha) {
      setIncumplimiento({
        bloque: elegida.bloqueNombre,
        // «Meta 3: cero retrabajos», sin repetir la fecha: la pone el diálogo.
        titulo: elegida.detalle.startsWith('Meta sin')
          ? elegida.bloqueNombre
          : `${elegida.bloqueNombre}: ${elegida.detalle}`,
        fecha: elegida.fecha,
      })
    }
  }

  const guardando = marcar.isPending || describir.isPending

  return (
    <main id="contenido" tabIndex={-1} className="flex flex-1 flex-col px-4 pt-4 pb-10 sm:px-6">
      <Tarjeta className="p-4 sm:p-5">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
          <div className="min-w-0">
            <h1 className="text-subtitle font-semibold sm:text-title">Metas del grupo</h1>
            <p className="text-body text-fg-muted">
              Cuatro metas con seguimiento diario, seguridad y los dos seguimientos semanales del formato.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-3 sm:ml-auto">
            {formato.dias_sin_registrar ? (
              <Insignia tono="advertencia">
                {formato.dias_sin_registrar} {plural(formato.dias_sin_registrar, 'día', 'días')} sin registrar
              </Insignia>
            ) : (
              <Insignia tono="exito">Al día</Insignia>
            )}
            <SelectorMes tableroId={tableroId} mes={mes} meses={tablero.meses} ruta="/t/$tableroId/metas/$mes" />
          </div>
        </div>

        <div className="mt-3 flex flex-wrap items-center gap-x-6 gap-y-2 border-t border-line pt-3 text-body">
          <ul className="flex flex-wrap items-center gap-x-4 gap-y-2">
            {ESTADOS.map((e) => (
              <li key={e.estado} className="flex items-center gap-2 text-fg-muted">
                <span
                  aria-hidden
                  className={cn(
                    'flex size-6 items-center justify-center rounded-cell border border-nivel-borde text-cell',
                    e.clase,
                  )}
                >
                  {e.simbolo}
                </span>
                {e.texto}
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

      {/* La columna se declara `minmax(0,1fr)`: una columna `auto` se ajusta al
          contenido mínimo de la tarjeta, y en un teléfono la rejilla de semanas
          empujaba la tarjeta fuera de la pantalla. */}
      <div className="mt-4 grid grid-cols-[minmax(0,1fr)] gap-4 xl:grid-cols-2">
        {formato.metas.map((m) => (
          <PanelMeta
            key={m.clave}
            bloque={m}
            editable={editable}
            alDescribir={(descripcion) =>
              describir.mutate({ numero: Number(m.clave.split('|')[1]), descripcion })
            }
            alTocar={(fecha, estado, boton) =>
              setCelda({
                clave: m.clave,
                bloqueNombre: m.titulo,
                titulo: `${m.titulo} · ${fechaLarga(fecha)}`,
                detalle: m.descripcion || 'Meta sin descripción',
                estado,
                fecha,
                ancla: boton,
              })
            }
          />
        ))}

        <PanelSeguridad
          bloque={formato.seguridad}
          editable={editable}
          alTocar={(fecha, estado, boton) =>
            setCelda({
              clave: 'seguridad',
              bloqueNombre: 'Seguridad',
              titulo: `Seguridad · ${fechaLarga(fecha)}`,
              detalle: 'Visita al servicio médico por causa del proceso',
              estado,
              fecha,
              ancla: boton,
            })
          }
        />

        <div className="flex flex-col gap-4">
          {formato.semanales.map((s) => (
            <Tarjeta key={s.clave} className="p-4">
              <h2 className="text-body font-semibold">{s.titulo}</h2>
              <p className="text-label font-normal text-fg-muted">Frecuencia de medición: semanal</p>
              <ul className="mt-3 flex flex-wrap gap-2">
                {s.semanas.map((semana) => (
                  <li key={semana.semana}>
                    <button
                      type="button"
                      disabled={!editable}
                      aria-haspopup="dialog"
                      aria-label={`${s.titulo}, semana ${semana.semana}: ${textoDe(semana.estado as EstadoMeta)}`}
                      onClick={(e) =>
                        setCelda({
                          clave: s.clave,
                          bloqueNombre: s.titulo,
                          titulo: `Semana ${semana.semana}`,
                          detalle: s.titulo,
                          estado: semana.estado as EstadoMeta,
                          semana: semana.semana,
                          ancla: e.currentTarget,
                        })
                      }
                      className={cn(
                        'flex h-9 w-20 items-center justify-center gap-1.5 rounded-cell border border-nivel-borde text-body [outline-offset:-3px]',
                        ESTADOS.find((e) => e.estado === semana.estado)?.clase ?? 'bg-surface',
                        editable && 'hover:shadow-[inset_0_0_0_2px_var(--color-primary)]',
                      )}
                    >
                      <span className="tabular-nums">{semana.semana}</span>
                      <span aria-hidden className="text-cell">
                        {ESTADOS.find((e) => e.estado === semana.estado)?.simbolo ?? ''}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            </Tarjeta>
          ))}
        </div>
      </div>

      <SelectorEstadoMeta celda={celda} alElegir={elegir} alCerrar={() => setCelda(null)} />

      <DialogoContramedida
        tableroId={tableroId}
        mes={mes}
        incumplimiento={incumplimiento}
        alCerrar={() => setIncumplimiento(null)}
        alAbrir={(numero) => {
          setIncumplimiento(null)
          setNota(`Se abrió la contramedida ${numero} en la lista del formato de metas. Complétala ahí.`)
        }}
      />
      <AvisoGuardado guardando={marcar.isPending || describir.isPending} />
    </main>
  )
}

type PropsPanel = {
  bloque: BloqueDiario
  editable: boolean
  alTocar: (fecha: string, estado: EstadoMeta, boton: HTMLButtonElement) => void
}

function PanelMeta({ bloque, editable, alDescribir, alTocar }: PropsPanel & { alDescribir: (d: string) => void }) {
  const [texto, setTexto] = useState(bloque.descripcion)
  const numero = bloque.clave.split('|')[1]
  const pct = bloque.cumplimiento

  return (
    <Tarjeta className="flex flex-col gap-3 p-4">
      <div className="flex items-center gap-3">
        <span className="text-subtitle font-semibold tabular-nums">{numero}.</span>
        <label className="min-w-0 flex-1">
          <span className="sr-only">Descripción de la meta {numero}</span>
          <input
            value={texto}
            disabled={!editable}
            maxLength={200}
            onChange={(e) => setTexto(e.currentTarget.value)}
            onBlur={() => texto !== bloque.descripcion && alDescribir(texto)}
            onKeyDown={(e) => {
              // Enter guarda sin tener que salir del campo.
              if (e.key === 'Enter') e.currentTarget.blur()
            }}
            autoComplete="off"
            placeholder="Descripción de la meta. Ejemplo: Calidad — máximo 1 falla a la semana"
            className={cn(estiloEntrada, 'h-9 text-body')}
          />
        </label>
        <span className="hidden text-label font-normal text-fg-muted sm:block">Seguimiento diario</span>
      </div>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <RejillaSemanas bloque={bloque} editable={editable} alTocar={alTocar} />
        <div className="text-body">
          {pct === null ? (
            <p className="text-fg-muted">Sin registros</p>
          ) : (
            <p
              className={cn(
                'text-display tabular-nums',
                pct >= 90 ? 'text-success' : pct >= 70 ? 'text-warning' : 'text-meta-no-cumplida',
              )}
            >
              {Math.round(pct)}%
            </p>
          )}
          <p className="text-label font-normal text-fg-muted">
            {bloque.cumplidos} cumplidos
            <br />
            {bloque.no_cumplidos} no cumplidos
            <br />
            {bloque.no_laborables} no laborables
          </p>
        </div>
      </div>
    </Tarjeta>
  )
}

function PanelSeguridad({ bloque, editable, alTocar }: PropsPanel) {
  return (
    <Tarjeta className="flex flex-col gap-3 p-4">
      <div>
        <h2 className="text-subtitle">Seguridad</h2>
        <p className="text-label font-normal text-fg-muted">Frecuencia de medición: diaria. {bloque.descripcion}</p>
      </div>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <RejillaSemanas bloque={bloque} editable={editable} alTocar={alTocar} />
        <div className="text-body">
          <p className={cn('text-display tabular-nums', bloque.no_cumplidos ? 'text-meta-no-cumplida' : 'text-success')}>
            {bloque.no_cumplidos}
          </p>
          <p className="text-label font-normal text-fg-muted">
            {plural(bloque.no_cumplidos, 'día con evento', 'días con evento')}
            <br />
            {bloque.cumplidos} sin evento
            <br />
            {bloque.no_laborables} no laborables
          </p>
        </div>
      </div>
    </Tarjeta>
  )
}
