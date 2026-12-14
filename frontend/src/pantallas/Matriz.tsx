import { Tabs } from '@base-ui/react/tabs'
import { useMutation, useQueryClient, useSuspenseQuery } from '@tanstack/react-query'
import { AvisoGuardado } from '@/ui/aviso-guardado'
import { getRouteApi, useNavigate } from '@tanstack/react-router'
import { Check, CircleCheck, Download, LoaderCircle, UserPlus } from 'lucide-react'
import { type FormEvent, useState } from 'react'
import { api, esErrorApi, exigir, type Matriz as MatrizApi } from '@/api/cliente'
import { claves, consultaLeyenda, consultaMatriz, consultaTablero } from '@/api/consultas'
import { type Celda, SelectorNivel } from '@/matriz/SelectorNivel'
import { type FilaNiveles, RejillaNiveles } from '@/matriz/RejillaNiveles'
import { cn } from '@/lib/cn'
import { useAutoFoco } from '@/lib/medios'
import { horaActualPlanta } from '@/lib/fechas'
import { plural, titulo } from '@/lib/texto'
import { DialogoAlta } from '@/plantilla/DialogoAlta'
import { SelectorMes } from '@/tablero/SelectorMes'
import { Aviso } from '@/ui/aviso'
import { Boton } from '@/ui/boton'
import { estiloEntrada } from '@/ui/campo'
import { Dialogo } from '@/ui/dialogo'
import { Tarjeta } from '@/ui/tarjeta'

const ruta = getRouteApi('/t/$tableroId/matriz/$mes')

const PESTANAS = [
  { valor: 'equipo', texto: 'Operación en el equipo' },
  { valor: 'externos', texto: 'Colaboradores de otros equipos' },
  { valor: 'fuera', texto: 'Flexibilidad fuera del equipo' },
] as const

/**
 * Matriz de habilidades: quién puede hacer qué puesto y con qué nivel.
 *
 * Es requisito de la asistencia —sin ella nadie puede quedar como titular— y
 * casi nunca cambia de un mes a otro, así que se puede traer la del anterior.
 */
export function Matriz() {
  const { tableroId, mes } = ruta.useParams()
  return <Hoja key={`${tableroId}:${mes}`} tableroId={tableroId} mes={mes} />
}

function Hoja({ tableroId, mes }: { tableroId: string; mes: string }) {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const { seccion } = ruta.useSearch()
  const { data: matriz } = useSuspenseQuery(consultaMatriz(tableroId, mes))
  const { data: leyenda } = useSuspenseQuery(consultaLeyenda)
  const { data: tablero } = useSuspenseQuery(consultaTablero(tableroId))

  const [celda, setCelda] = useState<(Celda & { ancla: HTMLElement }) | null>(null)
  const [alta, setAlta] = useState(false)
  const [porQuitar, setPorQuitar] = useState<{ nc: string; nombre: string } | null>(null)
  const [gruposAbierto, setGruposAbierto] = useState(false)
  const [error, setError] = useState('')
  const [nota, setNota] = useState('')
  const [guardadoA, setGuardadoA] = useState('')

  const clave = claves.matriz(tableroId, mes)
  const editable = matriz.editable

  function recibir(nueva: MatrizApi) {
    queryClient.setQueryData(clave, nueva)
    setGuardadoA(horaActualPlanta())
    setError('')
  }

  function fallar(e: Error) {
    void queryClient.invalidateQueries({ queryKey: clave })
    if (!esErrorApi(e) || !e.codigo) setError(e.message)
  }

  const calificar = useMutation({
    mutationFn: (v: { nc: string; puesto: number; nivel: number | null }) =>
      exigir(
        api.PUT('/api/tableros/{tablero_id}/matriz/{mes}/{nc}/{puesto}', {
          params: { path: { tablero_id: tableroId, mes, nc: v.nc, puesto: v.puesto } },
          body: { nivel: v.nivel, motivo: '' },
        }),
      ),
    // La celda cambia al instante; el servidor confirma detrás.
    onMutate: async (v) => {
      setError('')
      await queryClient.cancelQueries({ queryKey: clave })
      const previa = queryClient.getQueryData<MatrizApi>(clave)
      if (previa) queryClient.setQueryData(clave, conNivel(previa, v))
      return { previa }
    },
    onError: (e, _v, contexto) => {
      if (contexto?.previa) queryClient.setQueryData(clave, contexto.previa)
      fallar(e)
    },
    onSuccess: recibir,
  })

  const traer = useMutation({
    mutationFn: (v: { anio: number; mes: number }) =>
      exigir(
        api.POST('/api/tableros/{tablero_id}/matriz/{mes}/traer', {
          params: { path: { tablero_id: tableroId, mes } },
          body: v,
        }),
      ),
    onSuccess: ({ copiadas, matriz: nueva }) => {
      recibir(nueva)
      setNota(
        copiadas
          ? `Se copiaron ${copiadas} ${plural(copiadas, 'calificación', 'calificaciones')} del mes anterior. Revísalas y ajusta lo que haya cambiado.`
          : 'No había nada nuevo que traer: este mes ya tiene todo lo que había en el anterior.',
      )
    },
    onError: fallar,
  })

  const cubrir = useMutation({
    mutationFn: (v: { nc: string; grupo: string; puede: boolean }) =>
      exigir(
        api.PUT('/api/tableros/{tablero_id}/matriz/{mes}/cobertura/{nc}/{grupo}', {
          params: { path: { tablero_id: tableroId, mes, nc: v.nc, grupo: v.grupo } },
          body: { puede: v.puede },
        }),
      ),
    onSuccess: recibir,
    onError: fallar,
  })

  const fijarGrupos = useMutation({
    mutationFn: (grupos: string[]) =>
      exigir(
        api.PUT('/api/tableros/{tablero_id}/matriz/{mes}/cobertura', {
          params: { path: { tablero_id: tableroId, mes } },
          body: { grupos },
        }),
      ),
    onSuccess: (nueva) => {
      recibir(nueva)
      setGruposAbierto(false)
    },
    onError: fallar,
  })

  const quitarExterno = useMutation({
    mutationFn: (nc: string) =>
      exigir(
        api.DELETE('/api/tableros/{tablero_id}/matriz/{mes}/externos/{nc}', {
          params: { path: { tablero_id: tableroId, mes, nc } },
        }),
      ),
    onSuccess: recibir,
    onError: fallar,
  })

  const guardando = calificar.isPending || traer.isPending || cubrir.isPending || fijarGrupos.isPending

  const filasEquipo: FilaNiveles[] = matriz.equipo.map((f) => ({
    nc: f.nc,
    etiqueta: f.letra,
    nombre: f.nombre,
    destacada: f.es_gs,
    niveles: f.niveles,
  }))
  const filasExternos: FilaNiveles[] = matriz.externos.map((e) => ({
    nc: e.nc,
    etiqueta: e.grupo || 'OE',
    nombre: e.nombre,
    niveles: e.niveles,
  }))

  function abrirNivel(nc: string, puesto: number, boton: HTMLButtonElement) {
    const fila = [...filasEquipo, ...filasExternos].find((f) => f.nc === nc)
    const p = matriz.puestos.find((x) => x.num === puesto)
    if (!fila || !p) return
    setCelda({
      nc,
      nombre: fila.nombre,
      puesto,
      descripcion: p.descripcion,
      nivel: fila.niveles.find((n) => n.puesto === puesto)?.nivel,
      ancla: boton,
    })
  }

  return (
    <main id="contenido" tabIndex={-1} className="flex flex-1 flex-col px-4 pt-4 pb-10 sm:px-6">
      <Tarjeta className="p-4 sm:p-5">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
          <div className="min-w-0">
            <h1 className="text-subtitle font-semibold sm:text-title">Matriz de habilidades</h1>
            <p className="text-body text-fg-muted">
              Nivel {leyenda.nivel_minimo_titular} o más para ser titular de un puesto; nivel {leyenda.nivel_tutor} para
              tener un aprendiz a cargo.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 sm:ml-auto">
            <SelectorMes tableroId={tableroId} mes={mes} meses={tablero.meses} ruta="/t/$tableroId/matriz/$mes" />
            {matriz.anterior && editable ? (
              <Boton
                variante="primario"
                disabled={traer.isPending}
                onClick={() =>
                  matriz.anterior && traer.mutate({ anio: matriz.anterior.anio, mes: matriz.anterior.mes })
                }
              >
                <Download aria-hidden />
                Traer de {matriz.anterior.nombre.toLocaleLowerCase('es-MX')}
              </Boton>
            ) : null}
          </div>
        </div>

        {/* Sin nada que decir, la franja no se dibuja, pero sigue ahí para los
            lectores de pantalla: una región `aria-live` que aparece junto con
            su texto no se anuncia. */}
        <div
          className={cn(
            'flex flex-wrap items-center gap-x-6 gap-y-2 text-body',
            matriz.anterior || guardando || guardadoA ? 'mt-3 border-t border-line pt-3' : 'sr-only',
          )}
        >
          {matriz.anterior ? (
            <p className="text-fg-muted">
              En {matriz.anterior.nombre.toLocaleLowerCase('es-MX')} hay {matriz.anterior.calificaciones}{' '}
              {plural(matriz.anterior.calificaciones, 'calificación', 'calificaciones')} de{' '}
              {matriz.anterior.personas} {plural(matriz.anterior.personas, 'persona', 'personas')}. Traerlas no pisa lo
              capturado aquí.
            </p>
          ) : null}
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

        {matriz.motivo_no_editable ? (
          <Aviso tono="info" className="mt-3">
            {matriz.motivo_no_editable}
          </Aviso>
        ) : null}
        {nota ? (
          <Aviso tono="exito" className="mt-3" role="status">
            <div className="flex items-start justify-between gap-3">
              <p>{nota}</p>
              <button type="button" onClick={() => setNota('')} className="shrink-0 font-medium underline">
                Entendido
              </button>
            </div>
          </Aviso>
        ) : null}
        {error ? (
          <Aviso tono="peligro" className="mt-3" role="alert">
            <div className="flex items-start justify-between gap-3">
              <p className="whitespace-pre-line">{error}</p>
              <button type="button" onClick={() => setError('')} className="shrink-0 font-medium underline">
                Entendido
              </button>
            </div>
          </Aviso>
        ) : null}
      </Tarjeta>

      <Tabs.Root
        value={seccion}
        onValueChange={(v) =>
          void navigate({
            to: '/t/$tableroId/matriz/$mes',
            params: { tableroId, mes },
            search: { seccion: String(v) },
            replace: true,
          })
        }
        className="mt-4"
      >
        <Tabs.List className="flex flex-wrap gap-1 rounded-[1.5rem] bg-surface-muted p-1">
          {PESTANAS.map((p) => (
            <Tabs.Tab
              key={p.valor}
              value={p.valor}
              className="rounded-full px-4 py-2 text-body font-medium text-fg-muted transition-colors duration-150 hover:text-fg aria-selected:bg-primary aria-selected:text-on-primary"
            >
              {p.texto}
            </Tabs.Tab>
          ))}
        </Tabs.List>

        <Tabs.Panel value="equipo" className="mt-4 flex flex-col gap-4 outline-none">
          <Tarjeta className="overflow-hidden">
            <RejillaNiveles
              puestos={matriz.puestos}
              filas={filasEquipo}
              leyenda={leyenda}
              editable={editable}
              encabezadoFila="Colaborador"
              alTocar={abrirNivel}
            />
          </Tarjeta>
          <CoberturaLinea matriz={matriz} leyenda={leyenda} />
        </Tabs.Panel>

        <Tabs.Panel value="externos" className="mt-4 flex flex-col gap-4 outline-none">
          <Tarjeta className="p-4">
            <div className="flex flex-wrap items-center gap-3">
              <p className="min-w-0 flex-1 text-body text-fg-muted">
                Personas de otros grupos calificadas para cubrir aquí. Entran también a la plantilla, así que se les
                puede marcar asistencia.
              </p>
              <Boton variante="primario" disabled={!editable} onClick={() => setAlta(true)}>
                <UserPlus aria-hidden />
                Agregar colaborador de otro equipo
              </Boton>
            </div>
          </Tarjeta>
          {matriz.externos.length ? (
            <Tarjeta className="overflow-hidden">
              <RejillaNiveles
                puestos={matriz.puestos}
                filas={filasExternos}
                leyenda={leyenda}
                editable={editable}
                encabezadoFila="De otro equipo"
                alTocar={abrirNivel}
                accionFila={(f) => (
                  <Boton
                    variante="fantasma"
                    tamano="sm"
                    disabled={!editable || quitarExterno.isPending}
                    onClick={() => setPorQuitar({ nc: f.nc, nombre: f.nombre })}
                  >
                    Quitar
                  </Boton>
                )}
              />
            </Tarjeta>
          ) : (
            <p className="py-6 text-center text-body-lg text-fg-muted">
              Todavía no hay colaboradores de otros equipos registrados.
            </p>
          )}
        </Tabs.Panel>

        <Tabs.Panel value="fuera" className="mt-4 flex flex-col gap-4 outline-none">
          <Tarjeta className="p-4">
            <div className="flex flex-wrap items-center gap-3">
              <p className="min-w-0 flex-1 text-body text-fg-muted">
                A qué otros grupos o actividades puede ir cada colaborador. Sin puesto ni nivel: solo si puede cubrir
                allá.
              </p>
              <Boton disabled={!editable} onClick={() => setGruposAbierto(true)}>
                Configurar grupos y actividades
              </Boton>
            </div>
          </Tarjeta>
          {matriz.grupos_cobertura.length ? (
            <Tarjeta className="overflow-hidden">
              <TablaCobertura
                matriz={matriz}
                editable={editable && !cubrir.isPending}
                alCambiar={(nc, grupo, puede) => cubrir.mutate({ nc, grupo, puede })}
              />
            </Tarjeta>
          ) : (
            <p className="py-6 text-center text-body-lg text-fg-muted">
              Todavía no hay grupos configurados. Usa «Configurar grupos y actividades» para añadirlos.
            </p>
          )}
        </Tabs.Panel>
      </Tabs.Root>

      <SelectorNivel
        celda={celda}
        leyenda={leyenda}
        alCerrar={() => setCelda(null)}
        alElegir={(nivel) => {
          if (celda) calificar.mutate({ nc: celda.nc, puesto: celda.puesto, nivel })
          setCelda(null)
        }}
      />

      <DialogoAlta
        abierto={alta}
        tableroId={tableroId}
        fechaBase={tablero.hoy}
        mesMatriz={mes}
        titulo="Agregar colaborador de otro equipo"
        descripcion="Alguien que no pertenece a este grupo pero puede cubrir ciclos aquí. Entra a la plantilla y a la matriz; después le registras sus niveles."
        alCerrar={() => setAlta(false)}
        alAgregar={(nombre, letra) => {
          setAlta(false)
          setNota(`${titulo(nombre)} entra como ${letra}. Ya puedes registrarle niveles.`)
        }}
      />

      <Dialogo.Raiz
        open={porQuitar !== null}
        onOpenChange={(abierto) => {
          if (!abierto) setPorQuitar(null)
        }}
      >
        <Dialogo.Contenido>
          <Dialogo.Titulo>Quitar de los apoyos</Dialogo.Titulo>
          <Dialogo.Descripcion>
            {porQuitar ? titulo(porQuitar.nombre) : ''} sale de la lista de colaboradores de otros equipos. Los niveles
            que le registraste se conservan en la bitácora, y sigue en la plantilla mientras esté vigente.
          </Dialogo.Descripcion>
          <div className="mt-6 flex flex-col-reverse gap-3 sm:flex-row sm:justify-end">
            <Boton variante="fantasma" onClick={() => setPorQuitar(null)}>
              Cancelar
            </Boton>
            <Boton
              variante="primario"
              disabled={quitarExterno.isPending}
              onClick={() => {
                if (porQuitar) quitarExterno.mutate(porQuitar.nc)
                setPorQuitar(null)
              }}
            >
              Quitar
            </Boton>
          </div>
        </Dialogo.Contenido>
      </Dialogo.Raiz>

      <DialogoGrupos
        abierto={gruposAbierto}
        grupos={matriz.grupos_cobertura}
        guardando={fijarGrupos.isPending}
        alGuardar={(grupos) => fijarGrupos.mutate(grupos)}
        alCerrar={() => setGruposAbierto(false)}
      />
      <AvisoGuardado guardando={calificar.isPending || traer.isPending || cubrir.isPending || fijarGrupos.isPending || quitarExterno.isPending} />
    </main>
  )
}

/** El nivel elegido, pintado antes de que conteste el servidor. */
function conNivel(m: MatrizApi, v: { nc: string; puesto: number; nivel: number | null }): MatrizApi {
  const cambiar = (niveles: { puesto: number; nivel: number }[]) => {
    const resto = niveles.filter((n) => n.puesto !== v.puesto)
    return v.nivel === null
      ? resto
      : [...resto, { puesto: v.puesto, nivel: v.nivel }].sort((a, b) => a.puesto - b.puesto)
  }
  return {
    ...m,
    equipo: m.equipo.map((f) => (f.nc === v.nc ? { ...f, niveles: cambiar(f.niveles) } : f)),
    externos: m.externos.map((e) => (e.nc === v.nc ? { ...e, niveles: cambiar(e.niveles) } : e)),
  }
}

/** Dónde está floja la línea, en palabras. */
function CoberturaLinea({ matriz, leyenda }: { matriz: MatrizApi; leyenda: { nivel_tutor: number } }) {
  const { sin_titular, un_solo, sin_tutor } = matriz.cobertura
  const lista = (p: number[]) => p.join(', ')
  return (
    <Tarjeta className="p-4">
      <h2 className="text-subtitle">Cobertura de la línea</h2>
      <ul className="mt-2 flex flex-col gap-1.5 text-body">
        {sin_titular.length ? (
          <li className="text-danger">
            <span className="font-semibold">Sin nadie calificado:</span> {plural(sin_titular.length, 'puesto', 'puestos')}{' '}
            {lista(sin_titular)}
          </li>
        ) : null}
        {un_solo.length ? (
          <li className="text-warning">
            <span className="font-semibold">Una sola persona calificada:</span>{' '}
            {plural(un_solo.length, 'puesto', 'puestos')} {lista(un_solo)} — si falta, la línea se detiene
          </li>
        ) : null}
        {sin_tutor.length ? (
          <li className="text-fg-muted">
            Sin nadie que pueda capacitar (nivel {leyenda.nivel_tutor}):{' '}
            {plural(sin_tutor.length, 'puesto', 'puestos')} {lista(sin_tutor)}
          </li>
        ) : null}
        {!sin_titular.length && !un_solo.length && !sin_tutor.length ? (
          <li className="text-success">
            Todos los puestos tienen al menos dos personas calificadas y alguien que pueda capacitar.
          </li>
        ) : null}
      </ul>
    </Tarjeta>
  )
}

function TablaCobertura({
  matriz,
  editable,
  alCambiar,
}: {
  matriz: MatrizApi
  editable: boolean
  alCambiar: (nc: string, grupo: string, puede: boolean) => void
}) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full border-collapse text-body">
        <thead>
          <tr>
            <th scope="col" className="md:sticky md:left-0 md:z-20 border-b border-line bg-surface px-3 py-2 text-left text-label">
              Colaborador
            </th>
            {matriz.grupos_cobertura.map((g) => (
              <th key={g} scope="col" className="border-b border-l border-line bg-surface px-3 py-2 text-label">
                {g}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {matriz.equipo.map((f) => (
            <tr key={f.nc} translate="no">
              <th scope="row" className="md:sticky md:left-0 md:z-10 border-b border-line bg-surface px-3 py-1.5 text-left font-normal">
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
                  <span translate="no" className="truncate font-medium">{titulo(f.nombre)}</span>
                </span>
              </th>
              {matriz.grupos_cobertura.map((g) => {
                const puede = f.cubre.includes(g)
                return (
                  <td key={g} className="border-b border-l border-line p-0 text-center">
                    <button
                      type="button"
                      disabled={!editable}
                      aria-pressed={puede}
                      aria-label={`${titulo(f.nombre)} ${puede ? 'puede' : 'no puede'} cubrir en ${g}`}
                      onClick={() => alCambiar(f.nc, g, !puede)}
                      className={cn(
                        'flex h-10 w-full items-center justify-center [outline-offset:-3px]',
                        puede ? 'bg-success-bg text-success' : 'bg-surface',
                        editable && 'hover:shadow-[inset_0_0_0_2px_var(--color-primary)]',
                      )}
                    >
                      {puede ? <Check aria-hidden className="size-4" /> : null}
                    </button>
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function DialogoGrupos({
  abierto,
  grupos,
  guardando,
  alGuardar,
  alCerrar,
}: {
  abierto: boolean
  grupos: string[]
  guardando: boolean
  alGuardar: (grupos: string[]) => void
  alCerrar: () => void
}) {
  const [texto, setTexto] = useState(grupos.join(', '))
  const autoFoco = useAutoFoco()

  function enviar(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    alGuardar(
      texto
        .split(',')
        .map((g) => g.trim())
        .filter(Boolean),
    )
  }

  return (
    <Dialogo.Raiz
      open={abierto}
      onOpenChange={(v) => {
        if (!v) alCerrar()
        else setTexto(grupos.join(', '))
      }}
    >
      <Dialogo.Contenido>
        <Dialogo.Titulo>Grupos y actividades</Dialogo.Titulo>
        <Dialogo.Descripcion>
          Hacia dónde puede cubrir este equipo. Escríbelos separados por comas.
        </Dialogo.Descripcion>
        <form noValidate onSubmit={enviar} className="mt-6 flex flex-col gap-5">
          <label className="flex flex-col gap-1.5">
            <span className="text-label">Grupos y actividades</span>
            <input
              autoFocus={autoFoco}
              autoComplete="off"
              value={texto}
              onChange={(e) => setTexto(e.currentTarget.value)}
              placeholder="2210, 2220, 2120, Actividades de soporte"
              className={estiloEntrada}
            />
          </label>
          <div className="flex flex-col-reverse gap-3 sm:flex-row sm:justify-end">
            <Boton variante="fantasma" onClick={alCerrar}>
              Cancelar
            </Boton>
            <Boton type="submit" variante="primario" disabled={guardando}>
              Guardar
            </Boton>
          </div>
        </form>
      </Dialogo.Contenido>
    </Dialogo.Raiz>
  )
}
