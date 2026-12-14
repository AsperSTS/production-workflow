import { useMutation, useQueryClient, useSuspenseQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { CircleCheck, LoaderCircle, TriangleAlert } from 'lucide-react'
import { type FormEvent, useState } from 'react'
import type { Planta as PlantaApi, TurnoPlanta } from '@/api/cliente'
import { api, exigir } from '@/api/cliente'
import { claves, consultaPlanta, consultaSesion } from '@/api/consultas'
import { cn } from '@/lib/cn'
import { horaActualPlanta } from '@/lib/fechas'
import { MenuUsuario } from '@/sesion/MenuUsuario'
import { Aviso } from '@/ui/aviso'
import { Boton } from '@/ui/boton'
import { estiloEntrada } from '@/ui/campo'
import { Casilla } from '@/ui/casilla'
import { Insignia } from '@/ui/insignia'
import { MarcaApp } from '@/ui/marca-app'
import { Tarjeta } from '@/ui/tarjeta'

/**
 * Configuración de planta: los horarios de los tres turnos.
 *
 * Es global —si el turno 1 come de 10 a 11, come de 10 a 11 en los 154
 * tableros—, así que no vive dentro de la pantalla de un grupo. Y cambiarlo no
 * es cosa de un portavoz: un GS lo consulta, un supervisor lo cambia.
 */
export function Planta() {
  const { data: planta } = useSuspenseQuery(consultaPlanta)
  const { data: usuario } = useSuspenseQuery(consultaSesion)
  const [guardadoA, setGuardadoA] = useState('')

  return (
    <div className="min-h-dvh">
      <header className="border-b border-line bg-surface">
        <div className="mx-auto flex h-16 max-w-4xl items-center justify-between px-4 sm:px-6">
          <Link to="/tableros" className="rounded-control" aria-label="Production Workflow: ir a mis tableros">
            <MarcaApp />
          </Link>
          {usuario ? <MenuUsuario usuario={usuario} /> : null}
        </div>
      </header>

      <main id="contenido" tabIndex={-1} className="mx-auto max-w-4xl px-4 py-8 sm:px-6">
        <div className="flex flex-wrap items-start gap-x-4 gap-y-3">
          <div className="min-w-0">
            <h1 className="text-title">Horarios de turno</h1>
            <p className="mt-1 text-body-lg text-fg-muted">
              Valen para toda la planta: el horario del turno 1 es el mismo en todos los tableros. De aquí salen los
              cuatro cuadrantes con los que se captura la asistencia.
            </p>
          </div>
          <p className="text-body text-fg-muted sm:ml-auto">
            Versión del estándar
            <span className="mt-0.5 block">
              <Insignia tono="borde" translate="no">
                {planta.ksu}
              </Insignia>
            </span>
          </p>
        </div>

        {planta.puede_editar ? null : (
          <Aviso tono="info" className="mt-4">
            Cambiar un horario afecta a todos los grupos de ese turno, así que lo hace un líder de grupo, un gerente o
            administración. Aquí puedes consultarlo.
          </Aviso>
        )}
        {guardadoA ? (
          <Aviso tono="exito" role="status" className="mt-4">
            <span className="flex items-center gap-1.5">
              <CircleCheck aria-hidden className="size-4" />
              Guardado a las {guardadoA}. El cambio queda en la bitácora con tu nombre.
            </span>
          </Aviso>
        ) : null}

        <div className="mt-4 flex flex-col gap-4">
          {planta.turnos.map((t) => (
            <PanelTurno key={t.numero} turno={t} editable={planta.puede_editar} alGuardar={setGuardadoA} />
          ))}
        </div>
      </main>
    </div>
  )
}

function PanelTurno({
  turno,
  editable,
  alGuardar,
}: {
  turno: TurnoPlanta
  editable: boolean
  alGuardar: (hora: string) => void
}) {
  const queryClient = useQueryClient()
  const [inicio, setInicio] = useState(turno.inicio)
  const [fin, setFin] = useState(turno.fin)
  const [comidaInicio, setComidaInicio] = useState(turno.comida_inicio)
  const [comidaFin, setComidaFin] = useState(turno.comida_fin)
  const [aMano, setAMano] = useState(false)
  const [cuadrantes, setCuadrantes] = useState(turno.cuadrantes)
  const [motivo, setMotivo] = useState('')
  const [error, setError] = useState('')

  const guardar = useMutation({
    mutationFn: () =>
      exigir(
        api.PUT('/api/planta/turnos/{numero}', {
          params: { path: { numero: turno.numero } },
          body: {
            nombre: turno.nombre,
            inicio,
            fin,
            comida_inicio: comidaInicio,
            comida_fin: comidaFin,
            cuadrantes: aMano ? cuadrantes.map((q) => ({ inicio: q.inicio, fin: q.fin })) : [],
            motivo: motivo.trim(),
          },
        }),
      ),
    onSuccess: (nueva: PlantaApi) => {
      queryClient.setQueryData(claves.planta, nueva)
      // El turno del día se lee del horario: si cambia, la captura también.
      void queryClient.invalidateQueries({ queryKey: ['turnos'] })
      setMotivo('')
      setError('')
      alGuardar(horaActualPlanta())
    },
    onError: (e: Error) => setError(e.message),
  })

  function enviar(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    guardar.mutate()
  }

  const cambiado =
    inicio !== turno.inicio ||
    fin !== turno.fin ||
    comidaInicio !== turno.comida_inicio ||
    comidaFin !== turno.comida_fin ||
    aMano

  return (
    <Tarjeta className="p-4 sm:p-5">
      <form onSubmit={enviar}>
        <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
          <h2 className="text-subtitle">{turno.nombre}</h2>
          <p className="text-body text-fg-muted">
            {turno.horario} · comida {turno.horario_comida}
            {turno.cruza_medianoche ? ' · cruza la medianoche' : ''}
          </p>
        </div>

        <div className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <CampoHora etiqueta="Entrada" valor={inicio} editable={editable} alCambiar={setInicio} />
          <CampoHora etiqueta="Salida" valor={fin} editable={editable} alCambiar={setFin} />
          <CampoHora etiqueta="Comida desde" valor={comidaInicio} editable={editable} alCambiar={setComidaInicio} />
          <CampoHora etiqueta="Comida hasta" valor={comidaFin} editable={editable} alCambiar={setComidaFin} />
        </div>

        <div className="mt-4 border-t border-line pt-3">
          <Casilla marcada={aMano} alCambiar={setAMano} disabled={!editable}>
            Repartir los cuatro cuadrantes a mano
          </Casilla>
          <p className="mt-1 px-3 text-label font-normal text-fg-muted">
            Sin marcar, se reparten solos en bloques de dos horas saltando la comida, y el último absorbe lo que sobra.
          </p>

          <ul className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {(aMano ? cuadrantes : turno.cuadrantes).map((q, i) => (
              <li key={q.cuadrante}>
                <p className="text-label font-normal text-fg-muted">Cuadrante {q.cuadrante}</p>
                {aMano ? (
                  <div className="mt-1 flex items-center gap-2">
                    <input
                      type="time"
                      value={q.inicio}
                      aria-label={`Cuadrante ${q.cuadrante}, desde`}
                      onChange={(e) =>
                        setCuadrantes((prev) =>
                          prev.map((x, j) => (j === i ? { ...x, inicio: e.currentTarget.value } : x)),
                        )
                      }
                      className={cn(estiloEntrada, 'w-auto')}
                    />
                    <span aria-hidden className="text-fg-muted">
                      a
                    </span>
                    <input
                      type="time"
                      value={q.fin}
                      aria-label={`Cuadrante ${q.cuadrante}, hasta`}
                      onChange={(e) =>
                        setCuadrantes((prev) => prev.map((x, j) => (j === i ? { ...x, fin: e.currentTarget.value } : x)))
                      }
                      className={cn(estiloEntrada, 'w-auto')}
                    />
                  </div>
                ) : (
                  <p className="mt-1 text-body tabular-nums">
                    {q.inicio} a {q.fin}
                  </p>
                )}
              </li>
            ))}
          </ul>
        </div>

        {turno.incoherencias.length ? (
          <Aviso tono="advertencia" className="mt-4">
            <ul className="flex flex-col gap-1">
              {turno.incoherencias.map((x) => (
                <li key={x} className="flex items-start gap-2">
                  <TriangleAlert aria-hidden className="mt-0.5 size-4 shrink-0" />
                  {x}
                </li>
              ))}
            </ul>
          </Aviso>
        ) : null}
        {error ? (
          <Aviso tono="peligro" role="alert" className="mt-4">
            {error}
          </Aviso>
        ) : null}

        {editable ? (
          <div className="mt-4 flex flex-wrap items-end justify-end gap-3 border-t border-line pt-3">
            <label className="min-w-0 flex-1">
              <span className="block text-label font-normal text-fg-muted">Motivo del cambio</span>
              <input
                value={motivo}
                maxLength={300}
                onChange={(e) => setMotivo(e.currentTarget.value)}
                placeholder="Por ejemplo: ajuste del calendario de planta"
                autoComplete="off"
                className={cn(estiloEntrada, 'mt-1')}
              />
            </label>
            <Boton type="submit" variante="primario" disabled={!cambiado || guardar.isPending}>
              {guardar.isPending ? (
                <>
                  <LoaderCircle aria-hidden className="animate-spin" />
                  Guardando…
                </>
              ) : (
                `Guardar el ${turno.nombre.toLocaleLowerCase('es-MX')}`
              )}
            </Boton>
          </div>
        ) : null}
      </form>
    </Tarjeta>
  )
}

function CampoHora({
  etiqueta,
  valor,
  editable,
  alCambiar,
}: {
  etiqueta: string
  valor: string
  editable: boolean
  alCambiar: (v: string) => void
}) {
  return (
    <label className="flex flex-col gap-1.5">
      <span className="text-label font-normal text-fg-muted">{etiqueta}</span>
      <input
        type="time"
        value={valor}
        disabled={!editable}
        onChange={(e) => e.currentTarget.value && alCambiar(e.currentTarget.value)}
        className={estiloEntrada}
      />
    </label>
  )
}
