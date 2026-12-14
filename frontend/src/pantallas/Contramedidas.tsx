import { AvisoGuardado } from '@/ui/aviso-guardado'
import { useMutation, useQueryClient, useSuspenseQuery } from '@tanstack/react-query'
import { getRouteApi, useNavigate } from '@tanstack/react-router'
import { CircleAlert, Plus } from 'lucide-react'
import { type FormEvent, useState } from 'react'
import { api, type Contramedida, type ListaContramedidas, exigir } from '@/api/cliente'
import { claves, consultaContramedidas, consultaTablero } from '@/api/consultas'
import { cn } from '@/lib/cn'
import { fechaCorta } from '@/lib/fechas'
import { plural } from '@/lib/texto'
import { SelectorAnio } from '@/tablero/SelectorAnio'
import { useAutoFoco } from '@/lib/medios'
import { Aviso } from '@/ui/aviso'
import { Boton } from '@/ui/boton'
import { Campo, estiloEntrada } from '@/ui/campo'
import { Dialogo } from '@/ui/dialogo'
import { DialogoFormulario, useBorradorFormulario } from '@/ui/dialogo-formulario'
import { Insignia } from '@/ui/insignia'
import { Tarjeta } from '@/ui/tarjeta'

const ruta = getRouteApi('/t/$tableroId/contramedidas/$anio')

const FORMATOS = [
  { clave: 'metas', texto: 'Del formato de metas' },
  { clave: 'rutina', texto: 'De la evaluación de rutina' },
  { clave: 'cincos', texto: 'De la evaluación 5S' },
] as const

const TONO_ESTATUS: Record<number, 'neutro' | 'advertencia' | 'exito' | 'peligro' | 'borde'> = {
  0: 'neutro',
  1: 'peligro',
  2: 'advertencia',
  3: 'borde',
  4: 'exito',
}

/**
 * Las contramedidas del año, una lista por formato.
 *
 * Nada se borra: cancelar es un estatus. Y una contramedida incompleta se
 * señala, porque es la que no sirve cuando llega la auditoría.
 */
export function Contramedidas() {
  const { tableroId, anio } = ruta.useParams()
  const { formato } = ruta.useSearch()
  return <Lista key={`${tableroId}:${anio}:${formato}`} tableroId={tableroId} anio={Number(anio)} formato={formato} />
}

function Lista({ tableroId, anio, formato }: { tableroId: string; anio: number; formato: string }) {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { data: lista } = useSuspenseQuery(consultaContramedidas(tableroId, anio, formato))
  const { data: tablero } = useSuspenseQuery(consultaTablero(tableroId))
  const [edicion, setEdicion] = useState<Contramedida | 'nueva' | null>(null)
  const [error, setError] = useState('')

  const clave = claves.contramedidas(tableroId, anio, formato)

  const guardar = useMutation({
    mutationFn: (v: { numero: number | null; datos: Record<string, unknown> }) =>
      v.numero === null
        ? exigir(
            api.POST('/api/tableros/{tablero_id}/contramedidas/{anio}', {
              params: { path: { tablero_id: tableroId, anio }, query: { formato } },
              body: v.datos as never,
            }),
          )
        : exigir(
            api.PUT('/api/tableros/{tablero_id}/contramedidas/{anio}/{numero}', {
              params: { path: { tablero_id: tableroId, anio, numero: v.numero }, query: { formato } },
              body: v.datos as never,
            }),
          ),
    onSuccess: (nueva: ListaContramedidas) => {
      queryClient.setQueryData(clave, nueva)
      setEdicion(null)
      setError('')
    },
    onError: (e: Error) => setError(e.message),
  })

  return (
    <main id="contenido" tabIndex={-1} className="flex flex-1 flex-col px-4 pt-4 pb-10 sm:px-6">
      <Tarjeta className="p-4 sm:p-5">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
          <div className="min-w-0">
            <h1 className="text-subtitle font-semibold sm:text-title">Contramedidas {anio}</h1>
            <p className="text-body text-fg-muted">
              {lista.abiertas} {plural(lista.abiertas, 'abierta', 'abiertas')}
              {lista.vencidas ? ` · ${lista.vencidas} ${plural(lista.vencidas, 'vencida', 'vencidas')}` : ''} · la
              numeración corre todo el año.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 sm:ml-auto">
            <SelectorAnio
              tableroId={tableroId}
              anio={anio}
              meses={tablero.meses}
              ruta="/t/$tableroId/contramedidas/$anio"
            />
            <label>
              <span className="sr-only">Formato</span>
              <select
                value={formato}
                onChange={(e) =>
                  void navigate({
                    to: '/t/$tableroId/contramedidas/$anio',
                    params: { tableroId, anio: String(anio) },
                    search: { formato: e.currentTarget.value },
                  })
                }
                className={cn(estiloEntrada, 'h-10 w-auto text-body')}
              >
                {FORMATOS.map((f) => (
                  <option key={f.clave} value={f.clave}>
                    {f.texto}
                  </option>
                ))}
              </select>
            </label>
            <Boton variante="primario" disabled={!lista.editable} onClick={() => setEdicion('nueva')}>
              <Plus aria-hidden />
              Nueva contramedida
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
            {error}
          </Aviso>
        ) : null}
      </Tarjeta>

      <Tarjeta className="mt-4 overflow-hidden">
        {lista.contramedidas.length ? (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-body">
              <caption className="sr-only">{lista.titulo}</caption>
              <thead>
                <tr className="text-label text-fg-muted">
                  <th scope="col" className="border-b border-line px-3 py-2 text-left">
                    N.º
                  </th>
                  <th scope="col" className="border-b border-line px-3 py-2 text-left">
                    Detectada
                  </th>
                  <th scope="col" className="border-b border-line px-3 py-2 text-left">
                    Descripción y causa
                  </th>
                  <th scope="col" className="border-b border-line px-3 py-2 text-left">
                    Acción correctiva
                  </th>
                  <th scope="col" className="border-b border-line px-3 py-2 text-left">
                    Responsable
                  </th>
                  <th scope="col" className="border-b border-line px-3 py-2 text-left">
                    Fecha meta
                  </th>
                  <th scope="col" className="border-b border-line px-3 py-2 text-left">
                    Estatus
                  </th>
                  <th scope="col" className="border-b border-line px-3 py-2" />
                </tr>
              </thead>
              <tbody>
                {lista.contramedidas.map((c) => (
                  <tr key={c.numero} className="align-top">
                    <td className="border-b border-line px-3 py-2 text-cell tabular-nums">{c.numero}</td>
                    <td className="border-b border-line px-3 py-2 whitespace-nowrap tabular-nums">
                      {c.fecha ? fechaCorta(c.fecha) : '—'}
                    </td>
                    {/* Un ancho mínimo, no solo un máximo: en una tabla, la
                        columna se encoge hasta dejar una palabra por renglón. */}
                    <td className="border-b border-line px-3 py-2">
                      <span className="block max-w-80 min-w-56">
                        {c.descripcion || <span className="text-fg-muted">Sin descripción</span>}
                        <span className="mt-1 block text-label font-normal text-fg-muted">{c.origen}</span>
                        {c.falta.length ? (
                          <span className="mt-1 flex items-start gap-1.5 text-label font-normal text-warning">
                            <CircleAlert aria-hidden className="mt-0.5 size-3.5 shrink-0" />
                            Falta {c.falta.join(', ')}
                          </span>
                        ) : null}
                      </span>
                    </td>
                    <td className="border-b border-line px-3 py-2">
                      <span className="block max-w-72 min-w-44">{c.accion_correctiva || '—'}</span>
                    </td>
                    <td className="border-b border-line px-3 py-2">{c.responsable || '—'}</td>
                    <td className="border-b border-line px-3 py-2 whitespace-nowrap tabular-nums">
                      {c.fecha_meta ? fechaCorta(c.fecha_meta) : '—'}
                      {c.vencida ? <span className="block text-label font-normal text-danger">Vencida</span> : null}
                    </td>
                    <td className="border-b border-line px-3 py-2">
                      <Insignia tono={TONO_ESTATUS[c.estatus] ?? 'neutro'}>
                        {c.estatus} · {c.estatus_texto}
                      </Insignia>
                    </td>
                    <td className="border-b border-line px-3 py-2 text-right">
                      <Boton variante="secundario" tamano="sm" disabled={!lista.editable} onClick={() => setEdicion(c)}>
                        Editar
                      </Boton>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="p-6 text-center text-body-lg text-fg-muted">
            No hay contramedidas de este formato en {anio}. Se abren solas cuando algo no se cumple, o con «Nueva
            contramedida».
          </p>
        )}
      </Tarjeta>

      <DialogoEdicion
        hoy={tablero.hoy}
        errorDeGuardado={error}
        contramedida={edicion}
        estatus={lista.estatus}
        guardando={guardar.isPending}
        alGuardar={(numero, datos) => guardar.mutate({ numero, datos })}
        alCerrar={() => {
          setEdicion(null)
          setError('')
        }}
      />
      <AvisoGuardado guardando={guardar.isPending} />
    </main>
  )
}

type PropsEdicion = {
  hoy: string
  errorDeGuardado: string
  contramedida: Contramedida | 'nueva' | null
  estatus: { numero: number; texto: string }[]
  guardando: boolean
  alGuardar: (numero: number | null, datos: Record<string, unknown>) => void
  alCerrar: () => void
}

function DialogoEdicion(props: PropsEdicion) {
  return (
    <DialogoFormulario abierto={props.contramedida !== null} alCerrar={props.alCerrar} className="w-[min(calc(100vw-2rem),42rem)]">
      {(alCerrar) => <Formulario {...props} alCerrar={alCerrar} />}
    </DialogoFormulario>
  )
}

function Formulario({ contramedida, hoy, estatus, guardando, errorDeGuardado, alGuardar, alCerrar }: PropsEdicion) {
  const nueva = contramedida === 'nueva'
  const c = nueva ? null : (contramedida as Contramedida)
  const autoFoco = useAutoFoco()
  const [datos, setDatos] = useState({
    fecha: c?.fecha || hoy,
    descripcion: c?.descripcion ?? '',
    hallado_por: c?.hallado_por ?? '',
    accion_correctiva: c?.accion_correctiva ?? '',
    responsable: c?.responsable ?? '',
    fecha_meta: c?.fecha_meta ?? '',
    estatus: c?.estatus ?? 1,
  })
  useBorradorFormulario(datos)
  const poner = (campo: string, valor: string | number) => setDatos((d) => ({ ...d, [campo]: valor }))

  function enviar(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    alGuardar(c?.numero ?? null, { ...datos, fecha_meta: datos.fecha_meta || null, motivo: '' })
  }

  return (
    <>
      <Dialogo.Titulo>{nueva ? 'Nueva contramedida' : `Contramedida ${c?.numero}`}</Dialogo.Titulo>
      <Dialogo.Descripcion>
        {nueva
          ? 'Para lo que no salió de un formato. Se numera sola en la lista del año.'
          : c?.origen ?? ''}
      </Dialogo.Descripcion>
      <form noValidate onSubmit={enviar} className="mt-6 flex flex-col gap-5">
        <div className="grid gap-5 sm:grid-cols-2">
          <Campo
            etiqueta="Fecha en que se detectó"
            type="date"
            value={datos.fecha}
            onChange={(e) => poner('fecha', e.currentTarget.value)}
          />
          <label className="flex flex-col gap-1.5">
            <span className="text-label">Estatus</span>
            <select
              value={datos.estatus}
              onChange={(e) => poner('estatus', Number(e.currentTarget.value))}
              className={estiloEntrada}
            >
              {estatus.map((e) => (
                <option key={e.numero} value={e.numero}>
                  {e.numero} · {e.texto}
                </option>
              ))}
            </select>
          </label>
        </div>
        <Campo
          etiqueta="Descripción y causa de la no conformidad"
          autoFocus={nueva && autoFoco}
          autoComplete="off"
          maxLength={300}
          value={datos.descripcion}
          onChange={(e) => poner('descripcion', e.currentTarget.value)}
        />
        <Campo
          etiqueta="Acción correctiva"
          autoComplete="off"
          maxLength={300}
          value={datos.accion_correctiva}
          onChange={(e) => poner('accion_correctiva', e.currentTarget.value)}
          ayuda="Hace falta desde el estatus 2."
        />
        <div className="grid gap-5 sm:grid-cols-2">
          <Campo
            etiqueta="Responsable"
            autoComplete="off"
            maxLength={80}
            value={datos.responsable}
            onChange={(e) => poner('responsable', e.currentTarget.value)}
          />
          <Campo
            etiqueta="Fecha meta"
            type="date"
            value={datos.fecha_meta}
            onChange={(e) => poner('fecha_meta', e.currentTarget.value)}
          />
        </div>
        <Campo
          etiqueta="La encontró"
          autoComplete="off"
          maxLength={80}
          value={datos.hallado_por}
          onChange={(e) => poner('hallado_por', e.currentTarget.value)}
        />
        {errorDeGuardado ? <Aviso tono="peligro" role="alert">{errorDeGuardado}</Aviso> : null}
        <div className="flex flex-col-reverse gap-3 sm:flex-row sm:justify-end">
          <Boton variante="fantasma" onClick={alCerrar}>
            Cancelar
          </Boton>
          <Boton type="submit" variante="primario" disabled={guardando}>
            {guardando ? 'Guardando…' : 'Guardar'}
          </Boton>
        </div>
      </form>
    </>
  )
}
