import { useMutation, useQuery, useQueryClient, useSuspenseQuery } from '@tanstack/react-query'
import { getRouteApi, Link, useNavigate } from '@tanstack/react-router'
import { CalendarOff, ChevronLeft, ChevronRight, CircleCheck, LoaderCircle, UserPlus } from 'lucide-react'
import { type KeyboardEvent, type ReactNode, useCallback, useMemo, useRef, useState } from 'react'
import { type Alerta, api, type ColaboradorDia, type DiaAsistencia, esErrorApi, exigir, type Leyenda } from '@/api/cliente'
import { claves, consultaDia, consultaLeyenda, consultaTurnos } from '@/api/consultas'
import { Cubo } from '@/asistencia/Cubo'
import { DialogoAutorizacion } from '@/asistencia/DialogoAutorizacion'
import { DialogoNoLaborable } from '@/asistencia/DialogoNoLaborable'
import { BotonLeyenda } from '@/asistencia/Leyenda'
import { codigoDe, FONDO_NIVEL, leerMarca } from '@/asistencia/marcas'
import { moverFoco } from '@/asistencia/navegacion'
import { type Eleccion, PaletaMarcas } from '@/asistencia/PaletaMarcas'
import { PanelHallazgos } from '@/asistencia/PanelHallazgos'
import { describir, estadoCandado, explicacion, porQueAutorizar } from '@/asistencia/textos'
import { cn } from '@/lib/cn'
import { fechaLarga, horaActualPlanta, momento, sumarDias } from '@/lib/fechas'
import { titulo } from '@/lib/texto'
import { DialogoAlta } from '@/plantilla/DialogoAlta'
import { Aviso } from '@/ui/aviso'
import { AvisoGuardado } from '@/ui/aviso-guardado'
import { Boton, estiloBoton } from '@/ui/boton'
import { estiloEntrada } from '@/ui/campo'
import { Tarjeta } from '@/ui/tarjeta'

const ruta = getRouteApi('/t/$tableroId/asistencia/$fecha')

type Celda = { nc: string; q: number }
type Turno = '1' | '2' | '3'
type DatosCaptura = { nc: string; cuadrante: number; codigo: string; todo_el_dia: boolean; turno: Turno | null }

/** Lo que quedó esperando la firma de un supervisor, para retomarlo al tenerla. */
type Pendiente =
  | { tipo: 'abrir'; nc: string; q: number; texto: string }
  | { tipo: 'capturar'; datos: DatosCaptura }
  | { tipo: 'no-laborable'; motivo: string }

/**
 * Asistencia del día: la pantalla de captura.
 *
 * Cada día cambia de estado por completo (selección, paleta, errores), así que
 * se monta de nuevo al cambiar la fecha.
 */
export function AsistenciaDia() {
  const { tableroId, fecha } = ruta.useParams()
  return <Dia key={`${tableroId}:${fecha}`} tableroId={tableroId} fecha={fecha} />
}

function Dia({ tableroId, fecha }: { tableroId: string; fecha: string }) {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const { data: dia } = useSuspenseQuery({
    ...consultaDia(tableroId, fecha),
    // En modo consulta se ve lo que va capturando el portavoz, sin recargar.
    refetchInterval: (q) => (q.state.data?.solo_lectura ? 20_000 : false),
  })
  const { data: leyenda } = useSuspenseQuery(consultaLeyenda)

  const [seleccion, setSeleccion] = useState<Celda | null>(null)
  const [foco, setFoco] = useState<Celda | null>(null)
  const [paleta, setPaleta] = useState<
    (Celda & { ancla: HTMLElement; texto: string; todoElDiaInicial?: boolean; errorDeGuardado?: string }) | null
  >(null)
  const [pendiente, setPendiente] = useState<Pendiente | null>(null)
  const [porQue, setPorQue] = useState('')
  const [noLaborableAbierto, setNoLaborableAbierto] = useState(false)
  const [turnoElegido, setTurnoElegido] = useState<Turno | ''>('')
  const [error, setError] = useState('')
  const [nota, setNota] = useState('')
  const [altaAbierta, setAltaAbierta] = useState(false)
  const [guardadoA, setGuardadoA] = useState('')

  const botones = useRef(new Map<string, HTMLButtonElement>())
  // Lo último que contestó el servidor, para que los manejadores del cubo no
  // cambien en cada render y las filas memorizadas no se repinten de balde.
  const diaRef = useRef(dia)
  diaRef.current = dia

  const claveDia = claves.dia(tableroId, fecha)
  const claveEscritura = ['escritura', tableroId, fecha]

  const pedirAutorizacion = useCallback((p: Pendiente, texto: string) => {
    setPendiente(p)
    setPorQue(texto)
  }, [])

  const capturar = useMutation({
    mutationKey: claveEscritura,
    mutationFn: (d: DatosCaptura) =>
      exigir(
        api.PUT('/api/tableros/{tablero_id}/asistencia/{fecha}/{nc}/{cuadrante}', {
          params: { path: { tablero_id: tableroId, fecha, nc: d.nc, cuadrante: d.cuadrante } },
          body: { codigo: d.codigo, todo_el_dia: d.todo_el_dia, turno: d.turno, motivo: '' },
        }),
      ),
    // La celda cambia al instante; el servidor confirma detrás (umbral de Doherty).
    onMutate: async (d) => {
      setError('')
      await queryClient.cancelQueries({ queryKey: claveDia })
      const previo = queryClient.getQueryData<DiaAsistencia>(claveDia)
      if (previo) queryClient.setQueryData(claveDia, conMarca(previo, d))
      return { previo }
    },
    onError: (e, d, contexto) => {
      if (contexto?.previo) queryClient.setQueryData(claveDia, contexto.previo)
      void queryClient.invalidateQueries({ queryKey: claveDia })
      if (esErrorApi(e) && e.codigo === 'requiere_autorizacion') pedirAutorizacion({ tipo: 'capturar', datos: d }, e.message)
      else {
        const ancla = botones.current.get(`${d.nc}:${d.cuadrante}`)
        if (ancla && (!esErrorApi(e) || e.estado === 0 || e.estado >= 500)) {
          // Conservar la captura fallida para reintentar sin volver a escribirla.
          setPaleta((actual) => actual ?? {
            nc: d.nc, q: d.cuadrante, ancla, texto: d.codigo,
            todoElDiaInicial: d.todo_el_dia, errorDeGuardado: e.message,
          })
        }
        setError(e.message)
      }
    },
    onSuccess: (nuevo) => {
      // Con otra marca todavía en camino, esperar a la última evita un parpadeo.
      if (queryClient.isMutating({ mutationKey: claveEscritura }) <= 1) queryClient.setQueryData(claveDia, nuevo)
      setGuardadoA(horaActualPlanta())
    },
  })

  const noLaborable = useMutation({
    mutationKey: claveEscritura,
    mutationFn: (motivo: string) =>
      exigir(
        api.POST('/api/tableros/{tablero_id}/asistencia/{fecha}/no-laborable', {
          params: { path: { tablero_id: tableroId, fecha } },
          body: { motivo },
        }),
      ),
    onSuccess: (nuevo) => {
      queryClient.setQueryData(claveDia, nuevo)
      setNoLaborableAbierto(false)
      setGuardadoA(horaActualPlanta())
    },
    onError: (e, motivo) => {
      if (esErrorApi(e) && e.codigo === 'requiere_autorizacion') {
        setNoLaborableAbierto(false)
        pedirAutorizacion({ tipo: 'no-laborable', motivo }, e.message)
      }
    },
  })

  const abrirCelda = useCallback(
    (nc: string, q: number, boton: HTMLElement, texto = '') => {
      setSeleccion({ nc, q })
      setFoco({ nc, q })
      const d = diaRef.current
      const m = d.colaboradores.find((c) => c.nc === nc)?.marcas[q - 1]
      if (!d.editable || !m) return
      // El candado, antes de abrir la paleta: más vale decirlo ahora que
      // después de elegir la marca.
      if (m.requiere_autorizacion) {
        pedirAutorizacion({ tipo: 'abrir', nc, q, texto }, porQueAutorizar(d, Boolean(m.codigo)))
        return
      }
      setPaleta({ nc, q, ancla: boton, texto })
    },
    [pedirAutorizacion],
  )

  const alTecla = useCallback(
    (nc: string, q: number, e: KeyboardEvent<HTMLButtonElement>) => {
      const lista = diaRef.current.colaboradores
      const i = lista.findIndex((c) => c.nc === nc)
      const destino = moverFoco(i, q, e.key, lista.length, e.ctrlKey || e.metaKey)
      if (destino) {
        e.preventDefault()
        const otro = lista[destino[0]]
        if (!otro) return
        setFoco({ nc: otro.nc, q: destino[1] })
        botones.current.get(`${otro.nc}:${destino[1]}`)?.focus()
        return
      }
      // Teclear el código directo sobre el cuadrante abre la paleta con él escrito.
      if (/^[0-9a-zA-Z/]$/.test(e.key) && !e.ctrlKey && !e.metaKey && !e.altKey) {
        e.preventDefault()
        abrirCelda(nc, q, e.currentTarget, e.key)
      }
    },
    [abrirCelda],
  )

  const registrar = useCallback((clave: string, boton: HTMLButtonElement | null) => {
    if (boton) botones.current.set(clave, boton)
    else botones.current.delete(clave)
  }, [])

  function elegir({ codigo, todoElDia }: Eleccion) {
    if (!paleta) return
    const celda = paleta
    setPaleta(null)
    const c = dia.colaboradores.find((x) => x.nc === celda.nc)
    if (!c) return
    if (!todoElDia && c.marcas[celda.q - 1]?.codigo.toUpperCase() === codigo.toUpperCase()) return
    const datos: DatosCaptura = {
      nc: celda.nc,
      cuadrante: celda.q,
      codigo,
      todo_el_dia: todoElDia,
      // El turno se elige una vez y se guarda con la primera marca real.
      turno: dia.turno ? null : turnoElegido || null,
    }
    // «Todo el día» puede alcanzar cuadrantes con información aunque el
    // tocado estuviera vacío: se pregunta por el conjunto real.
    const bloqueadas = todoElDia ? c.marcas.filter((m) => m.requiere_autorizacion) : []
    if (bloqueadas.length) {
      pedirAutorizacion({ tipo: 'capturar', datos }, porQueAutorizar(dia, bloqueadas.some((m) => Boolean(m.codigo))))
      return
    }
    capturar.mutate(datos)
  }

  function continuarTrasAutorizar() {
    const p = pendiente
    setPendiente(null)
    if (!p) return
    if (p.tipo === 'abrir') {
      const boton = botones.current.get(`${p.nc}:${p.q}`)
      if (boton) setPaleta({ nc: p.nc, q: p.q, ancla: boton, texto: p.texto })
    } else if (p.tipo === 'capturar') {
      botones.current.get(`${p.datos.nc}:${p.datos.cuadrante}`)?.focus()
      capturar.mutate(p.datos)
    } else {
      noLaborable.mutate(p.motivo)
    }
  }

  function cancelarAutorizacion() {
    const p = pendiente
    setPendiente(null)
    if (p?.tipo === 'abrir') botones.current.get(`${p.nc}:${p.q}`)?.focus()
    if (p?.tipo === 'capturar') botones.current.get(`${p.datos.nc}:${p.datos.cuadrante}`)?.focus()
  }

  function irAHallazgo(a: Alerta) {
    const q = a.cuadrante ?? 1
    const boton = botones.current.get(`${a.nc}:${q}`)
    setSeleccion({ nc: a.nc, q })
    setFoco({ nc: a.nc, q })
    const suave = !window.matchMedia('(prefers-reduced-motion: reduce)').matches
    boton?.scrollIntoView({ block: 'center', behavior: suave ? 'smooth' : 'auto' })
    boton?.focus({ preventScroll: true })
  }

  const rangos = useMemo(() => dia.turno?.cuadrantes.map((c) => c.rango) ?? null, [dia.turno])
  const resaltes = useMemo(() => {
    const porNc = new Map<string, number[]>()
    for (const a of dia.alertas) {
      if (a.nivel !== 'BLOQUEO' || !a.nc || !a.cuadrante) continue
      porNc.set(a.nc, [...(porNc.get(a.nc) ?? []), a.cuadrante])
    }
    return porNc
  }, [dia.alertas])
  const nombres = useMemo(() => new Map(dia.colaboradores.map((c) => [c.nc, c.nombre])), [dia.colaboradores])

  const enfocable = foco ?? (dia.colaboradores[0] ? { nc: dia.colaboradores[0].nc, q: 1 } : null)
  const mitad = Math.ceil(dia.colaboradores.length / 2)
  const columnas = [dia.colaboradores.slice(0, mitad), dia.colaboradores.slice(mitad)]
  const enPaleta = paleta ? dia.colaboradores.find((c) => c.nc === paleta.nc) : undefined
  const guardando = capturar.isPending || noLaborable.isPending

  return (
    <main id="contenido" tabIndex={-1} className="flex flex-1 flex-col px-4 pt-4 sm:px-6">
      <Encabezado
        dia={dia}
        tableroId={tableroId}
        turnoElegido={turnoElegido}
        alElegirTurno={setTurnoElegido}
        alIrAFecha={(nueva) => void navigate({ to: '/t/$tableroId/asistencia/$fecha', params: { tableroId, fecha: nueva } })}
        alNoLaborable={() => {
          noLaborable.reset()
          setNoLaborableAbierto(true)
        }}
        alAgregarApoyo={() => setAltaAbierta(true)}
        nota={nota}
        alDescartarNota={() => setNota('')}
        guardando={guardando}
        guardadoA={guardadoA}
        error={paleta?.errorDeGuardado === error ? '' : error}
        alDescartarError={() => setError('')}
      />

      <div className="mt-4 grid grid-cols-[minmax(0,1fr)] items-start gap-4 2xl:grid-cols-[minmax(0,1fr)_22rem]">
        <PanelHallazgos
          alertas={dia.alertas}
          nombres={nombres}
          alIr={irAHallazgo}
          className="min-w-0 2xl:sticky 2xl:top-20 2xl:col-start-2 2xl:row-start-1"
        />

        <Tarjeta className="min-w-0 2xl:col-start-1 2xl:row-start-1">
          <div className="flex flex-wrap items-center gap-x-5 gap-y-3 border-b border-line px-4 py-3">
            <h2 className="text-subtitle">Plantilla del día</h2>
            <Progreso capturados={dia.capturados} total={dia.total} />
            <div className="ml-auto flex items-center gap-3">
              <Horarios rangos={rangos} />
              <BotonLeyenda leyenda={leyenda} />
            </div>
          </div>

          {!dia.hay_matriz && dia.editable ? (
            <Aviso tono="advertencia" className="m-4">
              Este mes todavía no tiene matriz de habilidades: nadie puede quedar como titular de un puesto hasta que se
              registren los niveles.
            </Aviso>
          ) : null}

          {dia.colaboradores.length ? (
            <div
              role="grid"
              aria-label="Cuadrantes de asistencia del día"
              aria-rowcount={dia.colaboradores.length * 2}
              aria-colcount={2}
              className="grid xl:grid-cols-2 xl:divide-x xl:divide-line"
            >
              {columnas.map((grupo, i) =>
                grupo.length ? (
                  <div key={i} role="rowgroup" className="divide-y divide-line border-line max-xl:[&:nth-child(2)]:border-t">
                    {grupo.map((c, indice) => (
                      <FilaColaborador
                        key={c.nc}
                        colaborador={c}
                        filaInicio={(indice + (i === 0 ? 0 : mitad)) * 2 + 1}
                        leyenda={leyenda}
                        rangos={rangos}
                        seleccionado={seleccion?.nc === c.nc ? seleccion.q : null}
                        enfocable={enfocable?.nc === c.nc ? enfocable.q : null}
                        resaltes={resaltes.get(c.nc)}
                        registrar={registrar}
                        alActivar={abrirCelda}
                        alTecla={alTecla}
                      />
                    ))}
                  </div>
                ) : null,
              )}
            </div>
          ) : (
            <p className="p-6 text-body-lg text-fg-muted">Este tablero no tiene a nadie en la plantilla ese día.</p>
          )}
          {dia.colaboradores.length ? <TablaDelDia dia={dia} leyenda={leyenda} rangos={rangos} /> : null}
        </Tarjeta>
      </div>

      <Detalle dia={dia} seleccion={seleccion} leyenda={leyenda} />

      {paleta && enPaleta ? (
        <PaletaMarcas
          ancla={paleta.ancla}
          colaborador={enPaleta}
          colaboradores={dia.colaboradores}
          cuadrante={paleta.q}
          fecha={fecha}
          rango={rangos?.[paleta.q - 1] ?? ''}
          puestos={dia.puestos}
          grupoPropio={dia.tablero.grupo}
          leyenda={leyenda}
          textoInicial={paleta.texto}
          todoElDiaInicial={paleta.todoElDiaInicial}
          errorDeGuardado={paleta.errorDeGuardado}
          alElegir={elegir}
          alCerrar={() => setPaleta(null)}
        />
      ) : null}

      <DialogoAutorizacion
        abierto={pendiente !== null}
        tableroId={tableroId}
        fecha={fecha}
        explicacion={porQue}
        alCerrar={cancelarAutorizacion}
        alAutorizar={continuarTrasAutorizar}
      />

      <DialogoAlta
        abierto={altaAbierta}
        tableroId={tableroId}
        fechaBase={fecha}
        titulo="Agregar apoyo del día"
        descripcion="Alguien de otro grupo o de fuera que viene a reforzar. Entra a la plantilla con su propia numeración y con los días que se quede."
        alCerrar={() => setAltaAbierta(false)}
        alAgregar={(nombre, letra) => {
          setAltaAbierta(false)
          setNota(
            `${titulo(nombre)} entra a la plantilla como ${letra}. Ya puedes marcarle sus cuadrantes; para ser titular de un puesto necesita nivel en la matriz.`,
          )
        }}
      />

      <DialogoNoLaborable
        abierto={noLaborableAbierto}
        fecha={fecha}
        personas={dia.colaboradores.length}
        guardando={noLaborable.isPending}
        error={noLaborable.error && !(esErrorApi(noLaborable.error) && noLaborable.error.codigo) ? noLaborable.error.message : ''}
        alConfirmar={(motivo) => noLaborable.mutate(motivo)}
        alCerrar={() => setNoLaborableAbierto(false)}
      />
      <AvisoGuardado guardando={guardando} />
    </main>
  )
}

/** La marca elegida, pintada antes de que conteste el servidor. */
function conMarca(dia: DiaAsistencia, d: DatosCaptura): DiaAsistencia {
  const leida = leerMarca(d.codigo)
  const codigo = leida ? codigoDe(leida) : d.codigo.toUpperCase()
  const tipo = leida?.tipo ?? 'vacio'
  return {
    ...dia,
    colaboradores: dia.colaboradores.map((c) =>
      c.nc !== d.nc
        ? c
        : {
            ...c,
            marcas: c.marcas.map((m) =>
              d.todo_el_dia || m.cuadrante === d.cuadrante ? { ...m, codigo, tipo, descripcion: '' } : m,
            ),
          },
    ),
  }
}

// ------------------------------------------------------------------ piezas

type PropsFila = {
  colaborador: ColaboradorDia
  filaInicio: number
  leyenda: Leyenda
  rangos: readonly string[] | null
  seleccionado: number | null
  enfocable: number | null
  resaltes: readonly number[] | undefined
  registrar: (clave: string, boton: HTMLButtonElement | null) => void
  alActivar: (nc: string, q: number, boton: HTMLButtonElement) => void
  alTecla: (nc: string, q: number, e: KeyboardEvent<HTMLButtonElement>) => void
}

function FilaColaborador({ colaborador: c, ...cubo }: PropsFila) {
  return (
    <div role="presentation" className={cn('flex items-center gap-3 px-4 py-1.5', cubo.seleccionado !== null && 'bg-canvas')}>
      <span
        translate="no"
        title={c.es_gs ? 'Portavoz del grupo' : `Colaborador ${c.letra}`}
        className={cn(
          'flex size-8 shrink-0 items-center justify-center rounded-control text-body font-semibold',
          c.es_gs ? 'bg-m-portavoz' : 'bg-surface-muted',
        )}
      >
        {c.letra}
      </span>
      <div aria-hidden="true" translate="no" className="min-w-0 flex-1">
        <p className="text-body font-medium text-fg">{titulo(c.nombre)}</p>
        <p className="text-label font-normal text-fg-muted">
          <span className="tabular-nums">{c.nc}</span>
          {c.es_apoyo ? ` · ${c.origen}` : ''}
        </p>
      </div>
      <Cubo nc={c.nc} nombre={titulo(c.nombre)} marcas={c.marcas} {...cubo} />
    </div>
  )
}

/** Consulta semántica en orden C1-C4, con las mismas marcas de la captura. */
function TablaDelDia({ dia, leyenda, rangos }: { dia: DiaAsistencia; leyenda: Leyenda; rangos: readonly string[] | null }) {
  return (
    <details className="border-t border-line p-4">
      <summary className="cursor-pointer rounded-control py-2 text-body font-medium">Ver asistencia en tabla</summary>
      <div role="region" aria-label="Tabla de asistencia: desplazamiento horizontal" tabIndex={0} className="mt-3 min-w-0 overflow-x-auto">
        <table className="w-full text-left text-body">
          <caption className="sr-only">Asistencia de {fechaLarga(dia.fecha)}; consulta de los cuatro cuadrantes</caption>
          <thead>
            <tr className="border-b border-line">
              <th scope="col" className="p-2">Colaborador</th>
              <th scope="col" className="p-2">Número de control</th>
              {[1, 2, 3, 4].map((q) => <th key={q} scope="col" className="p-2">C{q}{rangos?.[q - 1] ? ` · ${rangos[q - 1]}` : ''}</th>)}
            </tr>
          </thead>
          <tbody>
            {dia.colaboradores.map((c) => (
              <tr key={c.nc} className="border-b border-line">
                <th scope="row" translate="no" className="p-2 font-medium">{c.letra} · {titulo(c.nombre)}</th>
                <td translate="no" className="p-2 tabular-nums">{c.nc}</td>
                {[1, 2, 3, 4].map((q) => {
                  const marca = c.marcas.find((m) => m.cuadrante === q)
                  return <td key={q} className="p-2">{marca?.codigo ? <><span translate="no" className="font-semibold">{marca.codigo}</span> · {describir(marca, leyenda)}</> : 'Sin marcar'}</td>
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  )
}

type PropsEncabezado = {
  dia: DiaAsistencia
  tableroId: string
  turnoElegido: Turno | ''
  alElegirTurno: (t: Turno | '') => void
  alIrAFecha: (fecha: string) => void
  alNoLaborable: () => void
  alAgregarApoyo: () => void
  guardando: boolean
  guardadoA: string
  error: string
  alDescartarError: () => void
  nota: string
  alDescartarNota: () => void
}

function Encabezado({
  dia,
  tableroId,
  turnoElegido,
  alElegirTurno,
  alIrAFecha,
  alNoLaborable,
  alAgregarApoyo,
  guardando,
  guardadoA,
  error,
  alDescartarError,
  nota,
  alDescartarNota,
}: PropsEncabezado) {
  const candado = estadoCandado(dia)
  const esHoy = dia.fecha === dia.hoy
  const anio = dia.fecha.slice(0, 4)

  return (
    <Tarjeta className="p-4 sm:p-5">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
        <div className="flex min-w-0 items-center gap-3">
          <nav aria-label="Cambiar de día" className="flex shrink-0 items-center gap-1">
            <Link
              to="/t/$tableroId/asistencia/$fecha"
              params={{ tableroId, fecha: sumarDias(dia.fecha, -1) }}
              aria-label="Día anterior"
              className={estiloBoton({ variante: 'secundario', tamano: 'icono' })}
            >
              <ChevronLeft aria-hidden />
            </Link>
            <Link
              to="/t/$tableroId/asistencia/$fecha"
              params={{ tableroId, fecha: sumarDias(dia.fecha, 1) }}
              aria-label="Día siguiente"
              className={estiloBoton({ variante: 'secundario', tamano: 'icono' })}
            >
              <ChevronRight aria-hidden />
            </Link>
          </nav>

          <div className="min-w-0">
            <h1 className="text-subtitle font-semibold sm:text-title">{fechaLarga(dia.fecha)}</h1>
            <p className="text-body text-fg-muted">
              Semana {dia.semana} · {anio}
              {esHoy ? ' · Hoy' : ''}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 sm:ml-auto">
          <label className="flex items-center">
            <span className="sr-only">Ir a una fecha</span>
            <input
              type="date"
              value={dia.fecha}
              onChange={(e) => {
                if (e.currentTarget.value) alIrAFecha(e.currentTarget.value)
              }}
              className={cn(estiloEntrada, 'h-10 w-auto text-body')}
            />
          </label>
          {esHoy ? null : (
            <Link
              to="/t/$tableroId/asistencia/$fecha"
              params={{ tableroId, fecha: dia.hoy }}
              className={estiloBoton({ variante: 'secundario' })}
            >
              Hoy
            </Link>
          )}
          <Boton variante="secundario" disabled={!dia.editable} onClick={alAgregarApoyo}>
            <UserPlus aria-hidden />
            Agregar apoyo
          </Boton>
          <Boton variante="secundario" disabled={!dia.editable} onClick={alNoLaborable}>
            <CalendarOff aria-hidden />
            Día no laborable
          </Boton>
        </div>
      </div>

      <div className="mt-4 flex flex-wrap items-center gap-x-6 gap-y-2 border-t border-line pt-3 text-body">
        <TurnoDelDia dia={dia} turnoElegido={turnoElegido} alElegir={alElegirTurno} />
        {candado ? (
          <p
            className={cn(
              'font-medium',
              candado.tono === 'exito' && 'text-success',
              candado.tono === 'advertencia' && 'text-warning',
              candado.tono === 'peligro' && 'text-danger',
            )}
          >
            {candado.texto}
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

      {dia.motivo_no_editable && !dia.solo_lectura ? (
        <Aviso tono="info" className="mt-3">
          {dia.motivo_no_editable}
        </Aviso>
      ) : null}
      {nota ? (
        <Aviso tono="exito" role="status" className="mt-3">
          <div className="flex items-start justify-between gap-3">
            <p>{nota}</p>
            <button type="button" onClick={alDescartarNota} className="shrink-0 text-body font-medium underline">
              Entendido
            </button>
          </div>
        </Aviso>
      ) : null}
      {error ? (
        <Aviso tono="peligro" role="alert" className="mt-3">
          <div className="flex items-start justify-between gap-3">
            <p className="whitespace-pre-line">{error}</p>
            <button type="button" onClick={alDescartarError} className="shrink-0 text-body font-medium underline">
              Entendido
            </button>
          </div>
        </Aviso>
      ) : null}
    </Tarjeta>
  )
}

function TurnoDelDia({
  dia,
  turnoElegido,
  alElegir,
}: {
  dia: DiaAsistencia
  turnoElegido: Turno | ''
  alElegir: (t: Turno | '') => void
}) {
  const sinTurno = !dia.turno && dia.editable
  const { data: turnos } = useQuery({ ...consultaTurnos, enabled: sinTurno })

  if (dia.turno) {
    return (
      <p>
        <span className="text-fg-muted">Turno</span>{' '}
        <span className="font-medium">
          {dia.turno.nombre} · {dia.turno.horario}
        </span>
      </p>
    )
  }
  if (!sinTurno) return <p className="text-fg-muted">Turno sin definir</p>

  // El turno lo fija el portavoz, no se automatiza. Se anota aquí y se guarda
  // con la primera marca: abrir el tablero para mirar no debe dejar rastro.
  return (
    <label className="flex flex-wrap items-center gap-2">
      <span className="text-fg-muted">Turno del mes</span>
      <select
        value={turnoElegido}
        onChange={(e) => alElegir(e.currentTarget.value as Turno | '')}
        className="h-9 rounded-control border border-line-control bg-surface px-2 text-body"
      >
        <option value="">Sin definir</option>
        {(turnos ?? [1, 2, 3].map((numero) => ({ numero, nombre: `Turno ${numero}`, horario: '' }))).map((t) => (
          <option key={t.numero} value={String(t.numero)}>
            {t.nombre}
            {t.horario ? ` · ${t.horario}` : ''}
          </option>
        ))}
      </select>
      {turnoElegido ? <span className="text-label font-normal text-fg-muted">Se guarda con la primera marca</span> : null}
    </label>
  )
}

function Progreso({ capturados, total }: { capturados: number; total: number }) {
  const porcentaje = total ? Math.round((capturados / total) * 100) : 0
  return (
    <div className="flex items-center gap-3">
      <div
        role="progressbar"
        aria-label="Cuadrantes capturados"
        aria-valuemin={0}
        aria-valuemax={total}
        aria-valuenow={capturados}
        className="h-1.5 w-28 overflow-hidden rounded-full bg-surface-muted"
      >
        <div className="h-full rounded-full bg-primary transition-[width] duration-200" style={{ width: `${porcentaje}%` }} />
      </div>
      <span className="text-body text-fg-muted tabular-nums">
        {capturados} de {total} cuadrantes
      </span>
    </div>
  )
}

/**
 * El diagrama del cubo con el horario dentro de cada cuadrante: la leyenda de
 * dónde va cada hora es el propio cubo.
 */
function Horarios({ rangos }: { rangos: readonly string[] | null }) {
  const lugar = ['col-start-1 row-start-1', 'col-start-2 row-start-1', 'col-start-2 row-start-2', 'col-start-1 row-start-2']
  if (!rangos) {
    return <p className="hidden text-label font-normal text-fg-muted md:block">Sin horario: el turno no está definido</p>
  }
  return (
    <div
      role="img"
      aria-label={`Horario de los cuadrantes: ${rangos.map((r, i) => `C${i + 1} ${r}`).join(', ')}`}
      className="hidden grid-cols-2 grid-rows-2 gap-px rounded-cell border border-line-control bg-line-control/50 md:grid"
    >
      {rangos.map((r, i) => (
        <span
          key={i}
          className={cn('bg-white px-2 py-0.5 text-label font-normal whitespace-nowrap text-fg-muted tabular-nums', lugar[i])}
        >
          <span className="font-semibold text-fg">C{i + 1}</span> {r}
        </span>
      ))}
    </div>
  )
}

/** Describe en palabras el cuadrante tocado. */
function Detalle({ dia, seleccion, leyenda }: { dia: DiaAsistencia; seleccion: Celda | null; leyenda: Leyenda }) {
  const c = seleccion ? dia.colaboradores.find((x) => x.nc === seleccion.nc) : undefined
  const m = seleccion && c ? c.marcas[seleccion.q - 1] : undefined

  let contenido: ReactNode
  if (!seleccion || !c || !m) {
    contenido = (
      <p className="text-fg-muted">
        {dia.editable
          ? 'Toca un cuadrante del cubo para ver el puesto y el nivel del colaborador, o para cambiarlo. También puedes moverte con las flechas y teclear el código.'
          : 'Toca un cuadrante del cubo para ver el puesto, el nivel del colaborador y quién lo capturó.'}
      </p>
    )
  } else {
    const rango = dia.turno?.cuadrantes[seleccion.q - 1]?.rango
    const puesto = m.tipo === 'puesto' || m.tipo === 'entrenamiento' ? Number(m.codigo.replace(/\D/g, '')) : null
    const nivel = puesto === null ? undefined : c.niveles.find((n) => n.puesto === puesto)?.nivel
    const desc = puesto === null ? '' : (dia.puestos.find((p) => p.num === puesto)?.descripcion ?? '')
    contenido = (
      <>
        <p>
          <span translate="no" className="font-semibold">{titulo(c.nombre)}</span>
          <span className="text-fg-muted">
            {' '}
            · Cuadrante {seleccion.q}
            {rango ? ` · ${rango}` : ''} —{' '}
          </span>
          {m.codigo ? (
            <>
              {describir(m, leyenda)}
              {desc ? (
                <>
                  : <span className="font-semibold">{desc}</span>
                </>
              ) : null}
              {puesto !== null ? (
                nivel === undefined ? (
                  <span className="text-danger"> · sin nivel registrado en la matriz de habilidades</span>
                ) : (
                  <span
                    className={cn('ml-2 inline-flex h-6 items-center rounded-cell border border-nivel-borde px-2 text-label', FONDO_NIVEL[nivel])}
                  >
                    Nivel {nivel} · {leyenda.niveles.find((n) => n.nivel === nivel)?.corto}
                  </span>
                )
              ) : (
                <span className="text-fg-muted"> — {explicacion(m.tipo, leyenda)}</span>
              )}
            </>
          ) : (
            <span className="text-fg-muted">sin marcar</span>
          )}
        </p>
        {m.capturado_por ? (
          <p className="text-label font-normal text-fg-muted">
            Capturó {m.capturado_por}
            {m.capturado_en ? ` · ${momento(m.capturado_en, dia.fecha)}` : ''}
            {m.autorizado_por ? ` · autorizó ${m.autorizado_por}` : ''}
          </p>
        ) : null}
      </>
    )
  }

  return (
    <div
      aria-live="polite"
      className="sticky bottom-0 z-20 -mx-4 mt-4 border-t border-line bg-surface/95 px-4 py-3 text-body backdrop-blur-sm sm:-mx-6 sm:px-6"
    >
      {contenido}
    </div>
  )
}
