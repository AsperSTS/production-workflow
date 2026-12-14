import { AvisoGuardado } from '@/ui/aviso-guardado'
import { useMutation, useQueryClient, useSuspenseQuery } from '@tanstack/react-query'
import { getRouteApi } from '@tanstack/react-router'
import { CircleAlert, Plus, RotateCcw, Trash2 } from 'lucide-react'
import { type FormEvent, useRef, useState } from 'react'
import { api, type AvisoCambio, type ListaAvisosCambio, exigir } from '@/api/cliente'
import { claves, consultaAvisos, consultaTablero } from '@/api/consultas'
import { cn } from '@/lib/cn'
import { fechaCorta } from '@/lib/fechas'
import { enfocarPrimerError } from '@/lib/formulario'
import { useAutoFoco } from '@/lib/medios'
import { plural } from '@/lib/texto'
import { SelectorAnio } from '@/tablero/SelectorAnio'
import { Aviso } from '@/ui/aviso'
import { Boton } from '@/ui/boton'
import { Campo, estiloEntrada } from '@/ui/campo'
import { Casilla } from '@/ui/casilla'
import { Dialogo } from '@/ui/dialogo'
import { DialogoFormulario, useBorradorFormulario } from '@/ui/dialogo-formulario'
import { Insignia } from '@/ui/insignia'
import { Tarjeta } from '@/ui/tarjeta'

const ruta = getRouteApi('/t/$tableroId/avisos/$anio')

type Edicion = { aviso: AvisoCambio | null }
type Baja = { aviso: AvisoCambio; retirar: boolean }

/**
 * Avisos de cambio del año: qué se modificó en la línea y a quién preguntarle.
 *
 * Eliminar no borra, retira. Y pasados unos días el aviso se congela: se
 * anunció y la gente actuó en consecuencia, así que reescribirlo cambiaría lo
 * anunciado sin que se note.
 */
export function Avisos() {
  const { tableroId, anio } = ruta.useParams()
  return <Lista key={`${tableroId}:${anio}`} tableroId={tableroId} anio={Number(anio)} />
}

function Lista({ tableroId, anio }: { tableroId: string; anio: number }) {
  const queryClient = useQueryClient()
  const { data: lista } = useSuspenseQuery(consultaAvisos(tableroId, anio))
  const { data: tablero } = useSuspenseQuery(consultaTablero(tableroId))
  const [edicion, setEdicion] = useState<Edicion | null>(null)
  const [baja, setBaja] = useState<Baja | null>(null)
  const [verRetirados, setVerRetirados] = useState(false)
  const [error, setError] = useState('')

  const clave = claves.avisos(tableroId, anio)
  const visibles = verRetirados ? lista.avisos : lista.avisos.filter((a) => a.vigente)
  const retirados = lista.avisos.length - lista.vigentes

  function recibir(nueva: ListaAvisosCambio) {
    queryClient.setQueryData(clave, nueva)
    setEdicion(null)
    setBaja(null)
    setError('')
  }

  const guardar = useMutation({
    mutationFn: (v: { numero: number | null; datos: Record<string, unknown> }) =>
      v.numero === null
        ? exigir(
            api.POST('/api/tableros/{tablero_id}/avisos/{anio}', {
              params: { path: { tablero_id: tableroId, anio } },
              body: v.datos as never,
            }),
          )
        : exigir(
            api.PUT('/api/tableros/{tablero_id}/avisos/{anio}/{numero}', {
              params: { path: { tablero_id: tableroId, anio, numero: v.numero } },
              body: v.datos as never,
            }),
          ),
    onSuccess: recibir,
    onError: (e: Error) => setError(e.message),
  })

  const cambiarEstado = useMutation({
    mutationFn: (v: { numero: number; estado: 'activo' | 'eliminado'; motivo: string }) =>
      exigir(
        api.PUT('/api/tableros/{tablero_id}/avisos/{anio}/{numero}/estado', {
          params: { path: { tablero_id: tableroId, anio, numero: v.numero } },
          body: { estado: v.estado, motivo: v.motivo },
        }),
      ),
    onSuccess: recibir,
    onError: (e: Error) => setError(e.message),
  })

  return (
    <main id="contenido" tabIndex={-1} className="flex flex-1 flex-col px-4 pt-4 pb-10 sm:px-6">
      <Tarjeta className="p-4 sm:p-5">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
          <div className="min-w-0">
            <h1 className="text-subtitle font-semibold sm:text-title">Avisos de cambio {anio}</h1>
            <p className="text-body text-fg-muted">
              {lista.vigentes} {plural(lista.vigentes, 'vigente', 'vigentes')}
              {lista.incompletos ? ` · ${lista.incompletos} a medias` : ''} · qué cambió en la línea y a quién
              preguntarle.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-3 sm:ml-auto">
            <SelectorAnio tableroId={tableroId} anio={anio} meses={tablero.meses} ruta="/t/$tableroId/avisos/$anio" />
            {retirados ? (
              <Casilla marcada={verRetirados} alCambiar={setVerRetirados}>
                {retirados === 1 ? 'Ver el retirado' : `Ver los ${retirados} retirados`}
              </Casilla>
            ) : null}
            <Boton variante="primario" disabled={!lista.editable} onClick={() => setEdicion({ aviso: null })}>
              <Plus aria-hidden />
              Nuevo aviso
            </Boton>
          </div>
        </div>
        {lista.motivo_no_editable ? (
          <Aviso tono="info" className="mt-3">
            {lista.motivo_no_editable}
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

      <Tarjeta className="mt-4 overflow-hidden">
        {visibles.length ? (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-body">
              <caption className="sr-only">Avisos de cambio de {anio}</caption>
              <thead>
                <tr className="text-label text-fg-muted">
                  <th scope="col" className="border-b border-line px-3 py-2 text-left">
                    N.º
                  </th>
                  <th scope="col" className="border-b border-line px-3 py-2 text-left">
                    Fecha
                  </th>
                  <th scope="col" className="border-b border-line px-3 py-2 text-left">
                    Puesto afectado
                  </th>
                  <th scope="col" className="border-b border-line px-3 py-2 text-left">
                    Descripción de la modificación
                  </th>
                  <th scope="col" className="border-b border-line px-3 py-2 text-left">
                    Información adicional
                  </th>
                  <th scope="col" className="border-b border-line px-3 py-2 text-left">
                    Persona de contacto
                  </th>
                  <th scope="col" className="border-b border-line px-3 py-2" />
                </tr>
              </thead>
              <tbody>
                {visibles.map((a) => (
                  <tr key={a.numero} className={cn('align-top', !a.vigente && 'bg-surface-muted')}>
                    <td className="border-b border-line px-3 py-2 text-cell tabular-nums">{a.numero}</td>
                    <td className="border-b border-line px-3 py-2 whitespace-nowrap tabular-nums">
                      {a.fecha ? fechaCorta(a.fecha) : '—'}
                    </td>
                    <td className="border-b border-line px-3 py-2">
                      <span className="block max-w-48 min-w-32">{a.puesto || '—'}</span>
                    </td>
                    <td className="border-b border-line px-3 py-2">
                      <span className="block max-w-80 min-w-56">
                        {a.descripcion || <span className="text-fg-muted">Sin descripción</span>}
                        {a.vigente ? null : (
                          <span className="mt-1 block text-label font-normal text-fg-muted">
                            Retirado: {a.motivo_baja}
                          </span>
                        )}
                        {a.vigente && a.falta.length ? (
                          <span className="mt-1 flex items-start gap-1.5 text-label font-normal text-warning">
                            <CircleAlert aria-hidden className="mt-0.5 size-3.5 shrink-0" />
                            Falta {a.falta.join(', ')}
                          </span>
                        ) : null}
                      </span>
                    </td>
                    <td className="border-b border-line px-3 py-2">
                      <span className="block max-w-64 min-w-40">{a.informacion || '—'}</span>
                    </td>
                    <td className="border-b border-line px-3 py-2">
                      <span className="block max-w-48 min-w-32">{a.contacto || '—'}</span>
                    </td>
                    <td className="border-b border-line px-3 py-2">
                      <div className="flex items-center justify-end gap-2">
                        {a.vigente ? null : <Insignia tono="neutro">Eliminado</Insignia>}
                        {a.vigente && !a.abierto ? (
                          <Insignia tono="borde" title={`Pasados ${lista.dias_abierto} días ya no se corrige`}>
                            Cerrado
                          </Insignia>
                        ) : null}
                        {a.vigente ? (
                          <>
                            <Boton
                              variante="secundario"
                              tamano="sm"
                              disabled={!lista.editable || !a.abierto}
                              onClick={() => setEdicion({ aviso: a })}
                            >
                              Editar
                            </Boton>
                            <Boton
                              variante="fantasma"
                              tamano="sm"
                              disabled={!lista.editable}
                              onClick={() => setBaja({ aviso: a, retirar: true })}
                            >
                              <Trash2 aria-hidden />
                              Retirar
                            </Boton>
                          </>
                        ) : (
                          <Boton
                            variante="fantasma"
                            tamano="sm"
                            disabled={!lista.editable}
                            onClick={() => setBaja({ aviso: a, retirar: false })}
                          >
                            <RotateCcw aria-hidden />
                            Devolver
                          </Boton>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="p-6 text-center text-body-lg text-fg-muted">
            {lista.avisos.length
              ? 'Todos los avisos de este año están retirados.'
              : `Todavía no hay avisos de cambio en ${anio}.`}
          </p>
        )}
      </Tarjeta>

      <DialogoAviso
        errorDeGuardado={error}
        edicion={edicion}
        anio={anio}
        guardando={guardar.isPending}
        alCerrar={() => setEdicion(null)}
        alGuardar={(numero, datos) => guardar.mutate({ numero, datos })}
      />

      <DialogoBaja
        tableroId={tableroId}
        errorDeGuardado={error}
        baja={baja}
        guardando={cambiarEstado.isPending}
        dias={lista.dias_abierto}
        alCerrar={() => setBaja(null)}
        alConfirmar={(numero, estado, motivo) => cambiarEstado.mutate({ numero, estado, motivo })}
      />
      <AvisoGuardado guardando={guardar.isPending || cambiarEstado.isPending} />
    </main>
  )
}

type PropsDialogo = {
  errorDeGuardado: string
  edicion: Edicion | null
  anio: number
  guardando: boolean
  alCerrar: () => void
  alGuardar: (numero: number | null, datos: Record<string, unknown>) => void
}

function DialogoAviso(props: PropsDialogo) {
  return (
    <DialogoFormulario abierto={props.edicion !== null} alCerrar={props.alCerrar}>
      {(alCerrar) => <Formulario {...props} alCerrar={alCerrar} />}
    </DialogoFormulario>
  )
}

function Formulario({ edicion, anio, guardando, errorDeGuardado, alCerrar, alGuardar }: PropsDialogo) {
  const formulario = useRef<HTMLFormElement>(null)
  const actual = (edicion as Edicion).aviso
  const nuevo = actual === null
  const autoFoco = useAutoFoco()
  const [datos, setDatos] = useState({
    fecha: actual?.fecha || `${anio}-01-01`,
    puesto: actual?.puesto ?? '',
    descripcion: actual?.descripcion ?? '',
    informacion: actual?.informacion ?? '',
    contacto: actual?.contacto ?? '',
    motivo: '',
  })
  useBorradorFormulario(datos)
  const [error, setError] = useState('')

  const poner = (campo: keyof typeof datos, valor: string) => {
    setDatos((d) => ({ ...d, [campo]: valor }))
    setError('')
  }

  function enviar(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    if (!datos.fecha) {
      setError('Pon la fecha del cambio: es lo que ordena la lista.')
      enfocarPrimerError(formulario.current)
      return
    }
    alGuardar(actual?.numero ?? null, datos)
  }

  return (
    <>
      <Dialogo.Titulo>{nuevo ? 'Nuevo aviso de cambio' : `Aviso ${actual?.numero}`}</Dialogo.Titulo>
      <Dialogo.Descripcion>
        Lo que cambia en la línea, desde cuándo y a quién preguntarle. Se puede guardar a medias: lo que falte queda
        señalado en la lista.
      </Dialogo.Descripcion>
      <form ref={formulario} noValidate onSubmit={enviar} className="mt-6 flex flex-col gap-5">
        <div className="grid gap-5 sm:grid-cols-2">
          <label className="flex flex-col gap-1.5">
            <span className="text-label font-normal text-fg-muted">Fecha del cambio</span>
            <input
              type="date"
              value={datos.fecha}
              min={`${anio}-01-01`}
              max={`${anio}-12-31`}
              onChange={(e) => poner('fecha', e.currentTarget.value)}
              className={estiloEntrada}
            />
          </label>
          <Campo
            etiqueta="Puesto de trabajo afectado"
            autoComplete="off"
            autoFocus={nuevo && autoFoco}
            maxLength={80}
            value={datos.puesto}
            onChange={(e) => poner('puesto', e.currentTarget.value)}
          />
        </div>
        <Campo
          etiqueta="Descripción de la modificación"
          autoComplete="off"
          maxLength={300}
          value={datos.descripcion}
          onChange={(e) => poner('descripcion', e.currentTarget.value)}
        />
        <Campo
          etiqueta="Información adicional"
          autoComplete="off"
          maxLength={300}
          value={datos.informacion}
          onChange={(e) => poner('informacion', e.currentTarget.value)}
          ayuda="Documentos que respaldan el cambio: instrucción de trabajo, plano, orden."
        />
        <Campo
          etiqueta="Persona de contacto"
          autoComplete="off"
          maxLength={80}
          value={datos.contacto}
          onChange={(e) => poner('contacto', e.currentTarget.value)}
          ayuda="A quién preguntarle si algo no cuadra en la línea."
        />
        {nuevo ? null : (
          <Campo
            etiqueta="Motivo del cambio"
            autoComplete="off"
            maxLength={300}
            value={datos.motivo}
            onChange={(e) => poner('motivo', e.currentTarget.value)}
            ayuda="Queda en la bitácora junto a lo que se corrigió."
          />
        )}
        {error ? (
          <Aviso tono="peligro" role="alert">
            {error}
          </Aviso>
        ) : null}
        {errorDeGuardado ? <Aviso tono="peligro" role="alert">{errorDeGuardado}</Aviso> : null}
        <div className="flex flex-col-reverse gap-3 sm:flex-row sm:justify-end">
          <Boton variante="fantasma" onClick={alCerrar}>
            Cancelar
          </Boton>
          <Boton type="submit" variante="primario" disabled={guardando}>
            {guardando ? 'Guardando…' : nuevo ? 'Anunciar el cambio' : 'Guardar'}
          </Boton>
        </div>
      </form>
    </>
  )
}

type PropsBaja = {
  tableroId: string
  errorDeGuardado: string
  baja: Baja | null
  guardando: boolean
  dias: number
  alCerrar: () => void
  alConfirmar: (numero: number, estado: 'activo' | 'eliminado', motivo: string) => void
}

/** Retirar y devolver piden motivo: lo que se quita de la lista queda firmado. */
function DialogoBaja(props: PropsBaja) {
  return (
    <DialogoFormulario abierto={props.baja !== null} alCerrar={props.alCerrar}>
      {(alCerrar) => <CuerpoBaja {...props} alCerrar={alCerrar} />}
    </DialogoFormulario>
  )
}

function CuerpoBaja({ tableroId, baja, guardando, errorDeGuardado, alCerrar, alConfirmar }: PropsBaja) {
  const formulario = useRef<HTMLFormElement>(null)
  const { aviso, retirar } = baja as Baja
  const [motivo, setMotivo] = useState('')
  const [confirmacion, setConfirmacion] = useState('')
  const [errorConfirmacion, setErrorConfirmacion] = useState('')
  useBorradorFormulario({ motivo, confirmacion })
  const [error, setError] = useState('')
  const autoFoco = useAutoFoco()

  function enviar(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    if (retirar && confirmacion !== tableroId) {
      setErrorConfirmacion(`Escribe exactamente ${tableroId} para confirmar el retiro.`)
      enfocarPrimerError(formulario.current)
      return
    }
    if (motivo.trim().length < 4) {
      setError('Escribe el motivo: queda en la bitácora, con tu nombre y la hora.')
      enfocarPrimerError(formulario.current)
      return
    }
    alConfirmar(aviso.numero, retirar ? 'eliminado' : 'activo', motivo.trim())
  }

  return (
    <>
      <Dialogo.Titulo>
        {retirar ? `Retirar el aviso ${aviso.numero}` : `Devolver el aviso ${aviso.numero}`}
      </Dialogo.Titulo>
      <Dialogo.Descripcion>
        {retirar
          ? 'No se borra: sale de la lista de trabajo y queda en el histórico marcado como eliminado. Un cambio que se anunció y luego se canceló también es historia de la línea.'
          : 'Vuelve a la lista de trabajo como vigente.'}
      </Dialogo.Descripcion>
      <form ref={formulario} noValidate onSubmit={enviar} className="mt-6 flex flex-col gap-5">
        {retirar ? <Campo etiqueta="Confirma el tablero" autoComplete="off" value={confirmacion}
          onChange={(e) => { setConfirmacion(e.currentTarget.value); setErrorConfirmacion('') }}
          ayuda={<span>Escribe <span translate="no">{tableroId}</span> para retirar este aviso.</span>}
          error={errorConfirmacion || null} /> : null}
        <Campo
          etiqueta="Motivo"
          autoComplete="off"
          autoFocus={autoFoco}
          maxLength={300}
          value={motivo}
          onChange={(e) => {
            setMotivo(e.currentTarget.value)
            setError('')
          }}
          placeholder={retirar ? 'Por ejemplo: el cambio se canceló en planta' : 'Por ejemplo: se retoma el cambio'}
          error={error || null}
        />
        {errorDeGuardado ? <Aviso tono="peligro" role="alert">{errorDeGuardado}</Aviso> : null}
        <div className="flex flex-col-reverse gap-3 sm:flex-row sm:justify-end">
          <Boton variante="fantasma" onClick={alCerrar}>
            Cancelar
          </Boton>
          {/* Sin botón rojo: el rojo es señalética de línea, no decoración de
              un botón. Lo que avisa aquí es el texto. */}
          <Boton type="submit" variante="primario" disabled={guardando}>
            {guardando ? 'Guardando…' : retirar ? 'Retirar el aviso' : 'Devolver a la lista'}
          </Boton>
        </div>
      </form>
    </>
  )
}
