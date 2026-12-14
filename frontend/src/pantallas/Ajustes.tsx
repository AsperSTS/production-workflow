import { Tabs } from '@base-ui/react/tabs'
import { useMutation, useQueryClient, useSuspenseQuery } from '@tanstack/react-query'
import { getRouteApi } from '@tanstack/react-router'
import { Plus, RotateCcw, UserMinus } from 'lucide-react'
import { type FormEvent, useRef, useState } from 'react'
import type { ColaboradorAjustes, PlantillaAjustes, PuestoAjustes, PuestosAjustes } from '@/api/cliente'
import { api, exigir } from '@/api/cliente'
import { claves, consultaAjustesPlantilla, consultaAjustesPuestos } from '@/api/consultas'
import { cn } from '@/lib/cn'
import { fechaCorta } from '@/lib/fechas'
import { enfocarPrimerError } from '@/lib/formulario'
import { useAutoFoco } from '@/lib/medios'
import { plural, titulo } from '@/lib/texto'
import { Aviso } from '@/ui/aviso'
import { AvisoGuardado } from '@/ui/aviso-guardado'
import { Boton } from '@/ui/boton'
import { Campo, estiloEntrada } from '@/ui/campo'
import { Casilla } from '@/ui/casilla'
import { Dialogo } from '@/ui/dialogo'
import { DialogoFormulario, useBorradorFormulario } from '@/ui/dialogo-formulario'
import { Insignia } from '@/ui/insignia'
import { Tarjeta } from '@/ui/tarjeta'

const ruta = getRouteApi('/t/$tableroId/ajustes')

const SECCIONES = [
  { valor: 'plantilla', texto: 'Plantilla del grupo' },
  { valor: 'puestos', texto: 'Puestos de trabajo' },
]

/**
 * Ajustes del tablero: quién está en el grupo y qué puestos hay.
 *
 * Nada se borra. Dar de baja cierra la vigencia y lo capturado se queda donde
 * está; el renglón sigue en la lista, apagado, porque «¿y este de julio quién
 * era?» es la pregunta que se hace al revisar un mes cerrado.
 */
export function Ajustes() {
  const { tableroId } = ruta.useParams()
  const { seccion } = ruta.useSearch()
  const navegar = ruta.useNavigate()

  return (
    <main id="contenido" tabIndex={-1} className="flex flex-1 flex-col px-4 pt-4 pb-10 sm:px-6">
      <Tarjeta className="p-4 sm:p-5">
        <h1 className="text-subtitle font-semibold sm:text-title">Ajustes del tablero</h1>
        <p className="text-body text-fg-muted">
          La plantilla y los puestos alimentan la captura del día, la matriz y la línea. Nada se borra: dar de baja
          apaga el renglón y conserva lo registrado.
        </p>
      </Tarjeta>

      <Tabs.Root
        value={seccion}
        onValueChange={(v) => void navegar({ search: { seccion: String(v) }, replace: true })}
        className="mt-4"
      >
        <Tabs.List className="flex flex-wrap gap-1 rounded-[1.5rem] bg-surface-muted p-1">
          {SECCIONES.map((s) => (
            <Tabs.Tab
              key={s.valor}
              value={s.valor}
              className="rounded-full px-4 py-2 text-body font-medium text-fg-muted transition-colors duration-150 hover:text-fg aria-selected:bg-primary aria-selected:text-on-primary"
            >
              {s.texto}
            </Tabs.Tab>
          ))}
        </Tabs.List>

        <Tabs.Panel value="plantilla" className="mt-4 outline-none">
          <PanelPlantilla tableroId={tableroId} />
        </Tabs.Panel>
        <Tabs.Panel value="puestos" className="mt-4 outline-none">
          <PanelPuestos tableroId={tableroId} />
        </Tabs.Panel>
      </Tabs.Root>
    </main>
  )
}

// ------------------------------------------------------------------ plantilla

type AccionPersona =
  | { tipo: 'baja'; persona: ColaboradorAjustes }
  | { tipo: 'alta'; persona: ColaboradorAjustes }
  | { tipo: 'corregir'; persona: ColaboradorAjustes }
  | { tipo: 'letra'; persona: ColaboradorAjustes }

function PanelPlantilla({ tableroId }: { tableroId: string }) {
  const queryClient = useQueryClient()
  const { data } = useSuspenseQuery(consultaAjustesPlantilla(tableroId))
  const [accion, setAccion] = useState<AccionPersona | null>(null)
  const [verBajas, setVerBajas] = useState(false)
  const [error, setError] = useState('')

  const bajas = data.colaboradores.length - data.vigentes
  const visibles = verBajas ? data.colaboradores : data.colaboradores.filter((c) => c.vigente)

  // Cada acción es su propia ruta tipada: construir la dirección a mano
  // compilaba, pero dejaba fuera al contrato, que es justo lo que avisa cuando
  // la API cambia un campo.
  const guardar = useMutation({
    mutationFn: (v: Peticion) => {
      const path = { tablero_id: tableroId, nc: v.nc }
      if (v.accion === 'baja') {
        return exigir(
          api.PUT('/api/tableros/{tablero_id}/ajustes/plantilla/{nc}/baja', {
            params: { path },
            body: { hasta: v.fecha, motivo: v.motivo },
          }),
        )
      }
      if (v.accion === 'alta') {
        return exigir(
          api.PUT('/api/tableros/{tablero_id}/ajustes/plantilla/{nc}/alta', {
            params: { path },
            body: { desde: v.fecha, motivo: v.motivo },
          }),
        )
      }
      if (v.accion === 'letra') {
        return exigir(
          api.PUT('/api/tableros/{tablero_id}/ajustes/plantilla/{nc}/letra', {
            params: { path },
            body: { letra: v.letra ?? '', desde: v.fecha, motivo: v.motivo },
          }),
        )
      }
      return exigir(
        api.PUT('/api/tableros/{tablero_id}/ajustes/plantilla/{nc}', {
          params: { path },
          body: { nombre: v.nombre ?? '', desde: null, motivo: v.motivo },
        }),
      )
    },
    onSuccess: (nueva: PlantillaAjustes) => {
      queryClient.setQueryData(claves.ajustesPlantilla(tableroId), nueva)
      void queryClient.invalidateQueries({ queryKey: claves.plantilla(tableroId) })
      setAccion(null)
      setError('')
    },
    onError: (e: Error) => setError(e.message),
  })

  return (
    <div className="flex flex-col gap-4">
      <Tarjeta className="p-4">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
          <p className="text-body text-fg-muted">
            {data.vigentes} {plural(data.vigentes, 'persona', 'personas')} en el grupo
            {bajas ? ` · ${bajas} de baja` : ''}
          </p>
          <div className="flex flex-wrap items-center gap-3 sm:ml-auto">
            {bajas ? (
              <Casilla marcada={verBajas} alCambiar={setVerBajas}>
                {bajas === 1 ? 'Ver la baja' : `Ver las ${bajas} bajas`}
              </Casilla>
            ) : null}
          </div>
        </div>
        {data.motivo_no_editable ? (
          <Aviso tono="info" className="mt-3">
            {data.motivo_no_editable}
          </Aviso>
        ) : null}
        {error ? (
          <Aviso tono="peligro" role="alert" className="mt-3">
            {error}
          </Aviso>
        ) : null}
      </Tarjeta>

      <Tarjeta className="overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-body">
            <caption className="sr-only">Plantilla del grupo</caption>
            <thead>
              <tr className="text-label text-fg-muted">
                <th scope="col" className="border-b border-line px-3 py-2 text-left">
                  Letra
                </th>
                <th scope="col" className="border-b border-line px-3 py-2 text-left">
                  Nombre
                </th>
                <th scope="col" className="border-b border-line px-3 py-2 text-left">
                  N.º de control
                </th>
                <th scope="col" className="border-b border-line px-3 py-2 text-left">
                  Procedencia
                </th>
                <th scope="col" className="border-b border-line px-3 py-2 text-left">
                  Desde
                </th>
                <th scope="col" className="border-b border-line px-3 py-2" />
              </tr>
            </thead>
            <tbody>
              {visibles.map((c) => (
                <tr key={c.nc} className={cn('align-top', !c.vigente && 'bg-surface-muted')}>
                  <td className="border-b border-line px-3 py-2">
                    <span
                      translate="no"
                      className={cn(
                        'flex h-7 min-w-9 w-fit items-center justify-center rounded-control px-1.5 font-semibold',
                        c.es_gs ? 'bg-m-portavoz' : 'bg-surface-muted',
                      )}
                    >
                      {c.letra}
                    </span>
                  </td>
                  <td className="border-b border-line px-3 py-2">
                    <span className="block max-w-56 min-w-40">
                      {titulo(c.nombre)}
                      {c.vigente ? null : (
                        <span className="mt-1 block text-label font-normal text-fg-muted">
                          De baja{c.vigente_hasta ? ` el ${fechaCorta(c.vigente_hasta)}` : ''}
                        </span>
                      )}
                    </span>
                  </td>
                  <td className="border-b border-line px-3 py-2 tabular-nums">{c.nc}</td>
                  <td className="border-b border-line px-3 py-2">
                    <span className="block max-w-44 min-w-28 text-fg-muted">{c.origen || '—'}</span>
                  </td>
                  <td className="border-b border-line px-3 py-2 whitespace-nowrap tabular-nums">
                    {c.antiguedad ? fechaCorta(c.antiguedad) : '—'}
                  </td>
                  <td className="border-b border-line px-3 py-2">
                    <div className="flex flex-wrap items-center justify-end gap-2">
                      {c.vigente ? (
                        <>
                          <Boton
                            variante="secundario"
                            tamano="sm"
                            disabled={!data.editable}
                            onClick={() => setAccion({ tipo: 'corregir', persona: c })}
                          >
                            Corregir
                          </Boton>
                          <Boton
                            variante="secundario"
                            tamano="sm"
                            disabled={!data.editable}
                            onClick={() => setAccion({ tipo: 'letra', persona: c })}
                          >
                            Letra
                          </Boton>
                          <Boton
                            variante="fantasma"
                            tamano="sm"
                            disabled={!data.editable}
                            onClick={() => setAccion({ tipo: 'baja', persona: c })}
                          >
                            <UserMinus aria-hidden />
                            Dar de baja
                          </Boton>
                        </>
                      ) : (
                        <Boton
                          variante="fantasma"
                          tamano="sm"
                          disabled={!data.editable}
                          onClick={() => setAccion({ tipo: 'alta', persona: c })}
                        >
                          <RotateCcw aria-hidden />
                          Reincorporar
                        </Boton>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {visibles.length ? null : (
          <p className="p-6 text-center text-body-lg text-fg-muted">Nadie en el grupo todavía.</p>
        )}
      </Tarjeta>

      <DialogoPersona
        tableroId={tableroId}
        accion={accion}
        letrasLibres={data.letras_libres}
        hoy={data.hoy}
        guardando={guardar.isPending}
        errorDeGuardado={error}
        alCerrar={() => setAccion(null)}
        alGuardar={(peticion) => guardar.mutate(peticion)}
      />
      <AvisoGuardado guardando={guardar.isPending} />
    </div>
  )
}

/** Lo que el diálogo pide guardar, ya resuelto a una de las cuatro acciones. */
type Peticion = {
  accion: AccionPersona['tipo']
  nc: string
  fecha: string
  motivo: string
  nombre?: string
  letra?: string
}

type PropsPersona = {
  tableroId: string
  accion: AccionPersona | null
  letrasLibres: string[]
  hoy: string
  guardando: boolean
  errorDeGuardado: string
  alCerrar: () => void
  alGuardar: (peticion: Peticion) => void
}

function DialogoPersona(props: PropsPersona) {
  return (
    <DialogoFormulario abierto={props.accion !== null} alCerrar={props.alCerrar}>
      {(alCerrar) => <CuerpoPersona {...props} alCerrar={alCerrar} />}
    </DialogoFormulario>
  )
}

const TITULOS: Record<AccionPersona['tipo'], string> = {
  baja: 'Dar de baja',
  alta: 'Reincorporar',
  corregir: 'Corregir los datos',
  letra: 'Cambiar la letra',
}

function CuerpoPersona({ tableroId, accion, letrasLibres, hoy, guardando, errorDeGuardado, alCerrar,
  alGuardar }: PropsPersona) {
  const { tipo, persona } = accion as AccionPersona
  const formulario = useRef<HTMLFormElement>(null)
  const autoFoco = useAutoFoco()
  const [fecha, setFecha] = useState(hoy)
  const [motivo, setMotivo] = useState('')
  const [nombre, setNombre] = useState(titulo(persona.nombre))
  const [letra, setLetra] = useState(letrasLibres[0] ?? '')
  const [error, setError] = useState('')
  const [confirmacion, setConfirmacion] = useState('')
  const [errorConfirmacion, setErrorConfirmacion] = useState('')
  const [errorFecha, setErrorFecha] = useState('')
  useBorradorFormulario({ fecha, nombre, letra, motivo, confirmacion })

  const pideMotivo = tipo === 'baja' || tipo === 'alta'

  function enviar(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    if (tipo === 'baja' && confirmacion !== tableroId) {
      setErrorConfirmacion(`Escribe exactamente ${tableroId} para confirmar la baja en este tablero.`)
      enfocarPrimerError(formulario.current)
      return
    }
    if (tipo !== 'corregir' && !fecha) {
      setErrorFecha('Elige una fecha para indicar cuándo cambia la vigencia.')
      enfocarPrimerError(formulario.current)
      return
    }
    if (pideMotivo && motivo.trim().length < 4) {
      setError('Escribe el motivo: queda en la bitácora, con tu nombre y la hora.')
      enfocarPrimerError(formulario.current)
      return
    }
    if (tipo === 'corregir' && nombre.trim().length < 5) {
      setError('El nombre completo, como aparece en el sistema.')
      enfocarPrimerError(formulario.current)
      return
    }
    alGuardar({
      accion: tipo,
      nc: persona.nc,
      fecha,
      motivo: motivo.trim(),
      nombre: nombre.trim().toUpperCase(),
      letra,
    })
  }

  return (
    <>
      <Dialogo.Titulo>
        {TITULOS[tipo]} · <span translate="no">{titulo(persona.nombre)}</span>
      </Dialogo.Titulo>
      <Dialogo.Descripcion>
        {tipo === 'baja'
          ? 'Sale de la captura desde el día siguiente al que elijas. Lo ya registrado se conserva, y el renglón sigue en la lista marcado como baja.'
          : tipo === 'alta'
            ? 'Vuelve a la plantilla desde esa fecha. El tiempo que estuvo fuera se conserva: los reportes de esos meses lo siguen mostrando fuera.'
            : tipo === 'letra'
              ? 'La letra nueva rige desde esa fecha. Los meses anteriores conservan la que tenía, porque así se capturaron.'
              : 'Una corrección de captura alcanza también al pasado: un nombre mal tecleado nunca fue el nombre bueno.'}
      </Dialogo.Descripcion>
      <form ref={formulario} noValidate onSubmit={enviar} className="mt-6 flex flex-col gap-5">
        {tipo === 'baja' ? (
          <Campo etiqueta="Confirma el tablero" name="confirmacion_tablero"
            ayuda={<span>Escribe <span translate="no">{tableroId}</span> para dar de baja a esta persona.</span>}
            autoComplete="off" autoFocus={autoFoco} value={confirmacion}
            onChange={(e) => { setConfirmacion(e.currentTarget.value); setErrorConfirmacion('') }}
            error={errorConfirmacion || null} />
        ) : null}
        {tipo === 'corregir' ? (
          <Campo
            etiqueta="Nombre completo"
            autoComplete="off"
            autoFocus={autoFoco}
            maxLength={80}
            value={nombre}
            onChange={(e) => {
              setNombre(e.currentTarget.value)
              setError('')
            }}
            error={error || null}
          />
        ) : null}

        {tipo === 'letra' ? (
          <label className="flex flex-col gap-1.5">
            <span className="text-label font-normal text-fg-muted">Letra nueva</span>
            <select
              value={letra}
              onChange={(e) => setLetra(e.currentTarget.value)}
              className={estiloEntrada}
              autoFocus={autoFoco}
            >
              {letrasLibres.length ? null : <option value="">No quedan letras libres</option>}
              {letrasLibres.map((l) => (
                <option key={l} value={l}>
                  {l}
                </option>
              ))}
            </select>
          </label>
        ) : null}

        {tipo !== 'corregir' ? (
          <Campo etiqueta={tipo === 'baja' ? 'Último día en el grupo' : 'Desde'}
            name="fecha_vigencia" type="date" value={fecha}
            onChange={(e) => { setFecha(e.currentTarget.value); setErrorFecha('') }}
            error={errorFecha || null} />
        ) : null}

        <Campo
          etiqueta={pideMotivo ? 'Motivo' : 'Motivo (opcional)'}
          autoComplete="off"
          maxLength={300}
          value={motivo}
          onChange={(e) => {
            setMotivo(e.currentTarget.value)
            setError('')
          }}
          ayuda="Queda en la bitácora junto al cambio."
          error={pideMotivo ? error || null : null}
        />

        {errorDeGuardado ? <Aviso tono="peligro" role="alert">{errorDeGuardado}</Aviso> : null}
        <div className="flex flex-col-reverse gap-3 sm:flex-row sm:justify-end">
          <Boton variante="fantasma" disabled={guardando} onClick={alCerrar}>
            Cancelar
          </Boton>
          <Boton type="submit" variante="primario" disabled={guardando}>
            {guardando ? 'Guardando…' : TITULOS[tipo]}
          </Boton>
        </div>
      </form>
    </>
  )
}

// -------------------------------------------------------------------- puestos

type AccionPuesto =
  | { tipo: 'nuevo' }
  | { tipo: 'renombrar'; puesto: PuestoAjustes }
  | { tipo: 'retirar'; puesto: PuestoAjustes }
  | { tipo: 'reactivar'; puesto: PuestoAjustes }

function PanelPuestos({ tableroId }: { tableroId: string }) {
  const queryClient = useQueryClient()
  const { data } = useSuspenseQuery(consultaAjustesPuestos(tableroId))
  const [accion, setAccion] = useState<AccionPuesto | null>(null)
  const [verRetirados, setVerRetirados] = useState(false)
  const [error, setError] = useState('')

  const retirados = data.puestos.length - data.vigentes
  const visibles = verRetirados ? data.puestos : data.puestos.filter((p) => p.vigente)

  function recibir(nueva: PuestosAjustes) {
    queryClient.setQueryData(claves.ajustesPuestos(tableroId), nueva)
    setAccion(null)
    setError('')
  }

  const crear = useMutation({
    mutationFn: (v: PeticionPuesto) =>
      exigir(
        api.POST('/api/tableros/{tablero_id}/ajustes/puestos', {
          params: { path: { tablero_id: tableroId } },
          body: { descripcion: v.descripcion ?? '', desde: v.fecha, motivo: v.motivo },
        }),
      ),
    onSuccess: recibir,
    onError: (e: Error) => setError(e.message),
  })

  const cambiar = useMutation({
    mutationFn: (v: PeticionPuesto) => {
      const path = { tablero_id: tableroId, num: v.num }
      if (v.accion === 'retirar') {
        return exigir(
          api.PUT('/api/tableros/{tablero_id}/ajustes/puestos/{num}/retiro', {
            params: { path },
            body: { hasta: v.fecha, motivo: v.motivo },
          }),
        )
      }
      if (v.accion === 'reactivar') {
        return exigir(
          api.PUT('/api/tableros/{tablero_id}/ajustes/puestos/{num}/reactivar', {
            params: { path },
            body: { desde: v.fecha, motivo: v.motivo },
          }),
        )
      }
      return exigir(
        api.PUT('/api/tableros/{tablero_id}/ajustes/puestos/{num}', {
          params: { path },
          body: { descripcion: v.descripcion ?? '', desde: v.conFecha ? v.fecha : null, motivo: v.motivo },
        }),
      )
    },
    onSuccess: recibir,
    onError: (e: Error) => setError(e.message),
  })

  return (
    <div className="flex flex-col gap-4">
      <Tarjeta className="p-4">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
          <p className="text-body text-fg-muted">
            {data.vigentes} {plural(data.vigentes, 'puesto', 'puestos')} en servicio
            {retirados ? ` · ${retirados} ${plural(retirados, 'retirado', 'retirados')}` : ''} · el siguiente sería el{' '}
            {data.siguiente_numero}.
          </p>
          <div className="flex flex-wrap items-center gap-3 sm:ml-auto">
            {retirados ? (
              <Casilla marcada={verRetirados} alCambiar={setVerRetirados}>
                {retirados === 1 ? 'Ver el retirado' : `Ver los ${retirados} retirados`}
              </Casilla>
            ) : null}
            <Boton variante="primario" disabled={!data.editable} onClick={() => setAccion({ tipo: 'nuevo' })}>
              <Plus aria-hidden />
              Nuevo puesto
            </Boton>
          </div>
        </div>
        {data.motivo_no_editable ? (
          <Aviso tono="info" className="mt-3">
            {data.motivo_no_editable}
          </Aviso>
        ) : null}
        {error ? (
          <Aviso tono="peligro" role="alert" className="mt-3">
            {error}
          </Aviso>
        ) : null}
      </Tarjeta>

      <Tarjeta className="overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-body">
            <caption className="sr-only">Puestos de trabajo del tablero</caption>
            <thead>
              <tr className="text-label text-fg-muted">
                <th scope="col" className="border-b border-line px-3 py-2 text-left">
                  N.º
                </th>
                <th scope="col" className="border-b border-line px-3 py-2 text-left">
                  Descripción
                </th>
                <th scope="col" className="border-b border-line px-3 py-2 text-left">
                  En la línea
                </th>
                <th scope="col" className="border-b border-line px-3 py-2 text-left">
                  Desde
                </th>
                <th scope="col" className="border-b border-line px-3 py-2" />
              </tr>
            </thead>
            <tbody>
              {visibles.map((p) => (
                <tr key={p.num} className={cn('align-top', !p.vigente && 'bg-surface-muted')}>
                  <td className="border-b border-line px-3 py-2 text-cell tabular-nums">{p.num}</td>
                  <td className="border-b border-line px-3 py-2">
                    <span className="block max-w-80 min-w-56">
                      {p.descripcion}
                      {p.vigente ? null : (
                        <span className="mt-1 block text-label font-normal text-fg-muted">
                          Retirado{p.vigente_hasta ? ` el ${fechaCorta(p.vigente_hasta)}` : ''}
                        </span>
                      )}
                    </span>
                  </td>
                  <td className="border-b border-line px-3 py-2">
                    {p.ciclo ? (
                      <Insignia tono="borde" translate="no">
                        {p.ciclo}
                      </Insignia>
                    ) : (
                      <span className="text-fg-muted">Sin sitio</span>
                    )}
                  </td>
                  <td className="border-b border-line px-3 py-2 whitespace-nowrap tabular-nums">
                    {p.vigente_desde ? fechaCorta(p.vigente_desde) : '—'}
                  </td>
                  <td className="border-b border-line px-3 py-2">
                    <div className="flex flex-wrap items-center justify-end gap-2">
                      {p.vigente ? (
                        <>
                          <Boton
                            variante="secundario"
                            tamano="sm"
                            disabled={!data.editable}
                            onClick={() => setAccion({ tipo: 'renombrar', puesto: p })}
                          >
                            Renombrar
                          </Boton>
                          <Boton
                            variante="fantasma"
                            tamano="sm"
                            disabled={!data.editable}
                            onClick={() => setAccion({ tipo: 'retirar', puesto: p })}
                          >
                            Retirar
                          </Boton>
                        </>
                      ) : (
                        <Boton
                          variante="fantasma"
                          tamano="sm"
                          disabled={!data.editable}
                          onClick={() => setAccion({ tipo: 'reactivar', puesto: p })}
                        >
                          <RotateCcw aria-hidden />
                          Volver al servicio
                        </Boton>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {visibles.length ? null : (
          <p className="p-6 text-center text-body-lg text-fg-muted">
            Este tablero todavía no tiene puestos de trabajo.
          </p>
        )}
      </Tarjeta>

      <AvisoGuardado guardando={crear.isPending || cambiar.isPending} />
      <DialogoPuesto
        tableroId={tableroId}
        errorDeGuardado={error}
        accion={accion}
        hoy={data.hoy}
        siguiente={data.siguiente_numero}
        guardando={crear.isPending || cambiar.isPending}
        alCerrar={() => setAccion(null)}
        alGuardar={(peticion) =>
          peticion.accion === 'nuevo' ? crear.mutate(peticion) : cambiar.mutate(peticion)
        }
      />
    </div>
  )
}

type PeticionPuesto = {
  accion: AccionPuesto['tipo']
  num: number
  fecha: string
  motivo: string
  descripcion?: string
  conFecha?: boolean
}

type PropsPuesto = {
  tableroId: string
  errorDeGuardado: string
  accion: AccionPuesto | null
  hoy: string
  siguiente: number
  guardando: boolean
  alCerrar: () => void
  alGuardar: (peticion: PeticionPuesto) => void
}

function DialogoPuesto(props: PropsPuesto) {
  return (
    <DialogoFormulario abierto={props.accion !== null} alCerrar={props.alCerrar}>
      {(alCerrar) => <CuerpoPuesto {...props} alCerrar={alCerrar} />}
    </DialogoFormulario>
  )
}

function CuerpoPuesto({ tableroId, accion, hoy, siguiente, guardando, errorDeGuardado, alCerrar, alGuardar }: PropsPuesto) {
  const a = accion as AccionPuesto
  const puesto = 'puesto' in a ? a.puesto : null
  const formulario = useRef<HTMLFormElement>(null)
  const autoFoco = useAutoFoco()
  const [descripcion, setDescripcion] = useState(puesto?.descripcion ?? '')
  const [fecha, setFecha] = useState(hoy)
  const [conFecha, setConFecha] = useState(false)
  const [motivo, setMotivo] = useState('')
  const [confirmacion, setConfirmacion] = useState('')
  const [errorConfirmacion, setErrorConfirmacion] = useState('')
  useBorradorFormulario({ descripcion, fecha, conFecha, motivo, confirmacion })
  const [error, setError] = useState('')

  function enviar(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    if (a.tipo === 'retirar' && confirmacion !== tableroId) {
      setErrorConfirmacion(`Escribe exactamente ${tableroId} para confirmar el retiro.`)
      enfocarPrimerError(formulario.current)
      return
    }
    if (a.tipo === 'retirar' || a.tipo === 'reactivar') {
      if (motivo.trim().length < 4) {
        setError('Escribe el motivo: queda en la bitácora, con tu nombre y la hora.')
        enfocarPrimerError(formulario.current)
        return
      }
      return alGuardar({ accion: a.tipo, num: puesto?.num ?? 0, fecha, motivo: motivo.trim() })
    }
    if (descripcion.trim().length < 3) {
      setError('Describe el puesto: es lo que se lee en la línea y en la matriz.')
      enfocarPrimerError(formulario.current)
      return
    }
    alGuardar({
      accion: a.tipo,
      num: puesto?.num ?? 0,
      fecha,
      motivo: motivo.trim(),
      descripcion: descripcion.trim(),
      conFecha,
    })
  }

  const titulos: Record<AccionPuesto['tipo'], string> = {
    nuevo: `Nuevo puesto (será el ${siguiente})`,
    renombrar: `Puesto ${puesto?.num}`,
    retirar: `Retirar el puesto ${puesto?.num}`,
    reactivar: `Volver al servicio el puesto ${puesto?.num}`,
  }

  return (
    <>
      <Dialogo.Titulo>{titulos[a.tipo]}</Dialogo.Titulo>
      <Dialogo.Descripcion>
        {a.tipo === 'nuevo'
          ? 'Los puestos activos van del 1 al N sin saltos, porque así se leen en la línea y así se dictan en voz alta: el número lo pone el servidor.'
          : a.tipo === 'renombrar'
            ? 'Si cambió de verdad, pon la fecha y los meses anteriores conservan el nombre viejo. Si fue un error de captura, déjala sin marcar y se corrige también el pasado.'
            : a.tipo === 'retirar'
              ? 'Sale de la captura después del último día en servicio. El renglón se queda, apagado, y lo capturado se conserva.'
              : 'Vuelve al servicio con un número NUEVO, al final de la lista: el suyo puede estar ya ocupado, y dos puestos con el mismo número a la vez harían que «puesto 3» dejara de significar una sola cosa.'}
      </Dialogo.Descripcion>
      <form ref={formulario} noValidate onSubmit={enviar} className="mt-6 flex flex-col gap-5">
        {a.tipo === 'retirar' ? <Campo etiqueta="Confirma el tablero" autoComplete="off" value={confirmacion}
          onChange={(e) => { setConfirmacion(e.currentTarget.value); setErrorConfirmacion('') }}
          ayuda={<span>Escribe <span translate="no">{tableroId}</span> para retirar este puesto.</span>}
          error={errorConfirmacion || null} /> : null}
        {a.tipo === 'nuevo' || a.tipo === 'renombrar' ? (
          <Campo
            etiqueta="Descripción del puesto"
            autoComplete="off"
            autoFocus={autoFoco}
            maxLength={120}
            value={descripcion}
            onChange={(e) => {
              setDescripcion(e.currentTarget.value)
              setError('')
            }}
            error={error || null}
          />
        ) : null}

        {a.tipo === 'renombrar' ? (
          <Casilla marcada={conFecha} alCambiar={setConFecha}>
            Cambió de verdad a partir de una fecha
          </Casilla>
        ) : null}

        {a.tipo !== 'renombrar' || conFecha ? (
          <label className="flex flex-col gap-1.5">
            <span className="text-label font-normal text-fg-muted">
              {a.tipo === 'retirar' ? 'Último día en servicio' : 'Desde'}
            </span>
            <input
              type="date"
              value={fecha}
              onChange={(e) => setFecha(e.currentTarget.value)}
              className={estiloEntrada}
            />
          </label>
        ) : null}

        <Campo
          etiqueta={a.tipo === 'retirar' || a.tipo === 'reactivar' ? 'Motivo' : 'Motivo (opcional)'}
          autoComplete="off"
          maxLength={300}
          value={motivo}
          onChange={(e) => {
            setMotivo(e.currentTarget.value)
            setError('')
          }}
          ayuda="Queda en la bitácora junto al cambio."
          error={a.tipo === 'retirar' || a.tipo === 'reactivar' ? error || null : null}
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
