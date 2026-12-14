import { Dialog } from '@base-ui/react/dialog'
import { Popover } from '@base-ui/react/popover'
import { useQuery } from '@tanstack/react-query'
import { Check, X } from 'lucide-react'
import {
  type ComponentType,
  type FormEvent,
  type ReactNode,
  type RefObject,
  useId,
  useMemo,
  useRef,
  useState,
} from 'react'
import type { ColaboradorDia, Leyenda, Puesto } from '@/api/cliente'
import { consultaGrupos } from '@/api/consultas'
import { cn } from '@/lib/cn'
import { fechaLarga } from '@/lib/fechas'
import { useMedia } from '@/lib/medios'
import { titulo } from '@/lib/texto'
import { Boton, estiloBoton } from '@/ui/boton'
import { Casilla } from '@/ui/casilla'
import { estiloEntrada } from '@/ui/campo'
import { BORDE_TIPO, codigoDe, FONDO_NIVEL, FONDO_TIPO, GRUPOS_PALETA, leerMarca, type Ocupante, ocupados } from './marcas'

export type Eleccion = { codigo: string; todoElDia: boolean }

type PropsPaleta = {
  ancla: HTMLElement | null
  colaborador: ColaboradorDia
  colaboradores: ColaboradorDia[]
  cuadrante: number
  fecha: string
  rango: string
  puestos: Puesto[]
  grupoPropio: string
  leyenda: Leyenda
  textoInicial: string
  todoElDiaInicial?: boolean
  errorDeGuardado?: string
  alElegir: (eleccion: Eleccion) => void
  alCerrar: () => void
}

/**
 * Paleta de marcas: un clic = un valor.
 *
 * Cada puesto enseña su número, la descripción completa y el nivel que ESTA
 * persona tiene en él, con su color: la asignación se ve correcta o no ANTES
 * de hacerla. También se puede teclear el código tal como se escribe en el
 * papel («5», «E9», «PV», «P1120»).
 */
export function PaletaMarcas(props: PropsPaleta) {
  const anclaRef = useRef<HTMLElement | null>(props.ancla)
  anclaRef.current = props.ancla
  const entradaRef = useRef<HTMLInputElement | null>(null)
  // En un teléfono no hay a un lado de la celda donde ponerla: sube desde abajo.
  const angosto = useMedia('(max-width: 639px)')

  const alCambiar = (abierta: boolean) => {
    if (!abierta) props.alCerrar()
  }
  // Con teclado o ratón, directo al campo del código. En táctil no: el teclado
  // virtual taparía la paleta, que ahí se usa con el dedo.
  const focoInicial = (tipo: string) => (tipo === 'touch' || tipo === 'pen' ? true : entradaRef.current)
  const contenido = (partes: Partes) => (
    <Contenido key={`${props.colaborador.nc}:${props.cuadrante}`} {...props} entradaRef={entradaRef} partes={partes} />
  )

  if (angosto) {
    return (
      <Dialog.Root open={Boolean(props.ancla)} onOpenChange={alCambiar}>
        <Dialog.Portal>
          <Dialog.Backdrop className="fixed inset-0 z-40 bg-black/40 transition-opacity duration-200 data-[ending-style]:opacity-0 data-[starting-style]:opacity-0" />
          <Dialog.Popup
            initialFocus={focoInicial}
            finalFocus={anclaRef}
            className="fixed inset-x-0 bottom-0 z-50 flex max-h-[90dvh] flex-col overscroll-contain rounded-t-card bg-surface pb-[env(safe-area-inset-bottom)] shadow-pop outline-none transition-transform duration-200 data-[ending-style]:translate-y-full data-[starting-style]:translate-y-full"
          >
            {contenido({ Titulo: Dialog.Title, Descripcion: Dialog.Description, Cerrar: Dialog.Close })}
          </Dialog.Popup>
        </Dialog.Portal>
      </Dialog.Root>
    )
  }

  return (
    <Popover.Root open={Boolean(props.ancla)} onOpenChange={alCambiar}>
      <Popover.Portal>
        <Popover.Positioner
          anchor={props.ancla}
          // Fija a la ventana: si la paleta naciera en la esquina del documento,
          // al enfocar el campo el navegador saltaría hasta arriba de la página.
          positionMethod="fixed"
          // Al lado del cubo y no debajo: en una portátil de 768 px de alto,
          // arriba o abajo de una celda no cabe la lista de puestos; a un lado
          // tiene la altura entera de la pantalla.
          side="left"
          align="center"
          sideOffset={10}
          collisionPadding={12}
          collisionAvoidance={{ side: 'flip', align: 'shift', fallbackAxisSide: 'end' }}
          className="z-40"
        >
          <Popover.Popup
            initialFocus={focoInicial}
            finalFocus={anclaRef}
            className="flex max-h-[min(46rem,var(--available-height))] w-[min(calc(100vw-1.5rem),36rem)] origin-[var(--transform-origin)] flex-col rounded-card border border-line bg-surface shadow-pop outline-none transition-[opacity,scale] duration-150 data-[ending-style]:scale-95 data-[ending-style]:opacity-0 data-[starting-style]:scale-95 data-[starting-style]:opacity-0"
          >
            {contenido({ Titulo: Popover.Title, Descripcion: Popover.Description, Cerrar: Popover.Close })}
          </Popover.Popup>
        </Popover.Positioner>
      </Popover.Portal>
    </Popover.Root>
  )
}

/** Título, descripción y cierre del contenedor que toque: ventana flotante u hoja inferior. */
type Partes = {
  Titulo: ComponentType<{ className?: string; children?: ReactNode }>
  Descripcion: ComponentType<{ className?: string; children?: ReactNode }>
  Cerrar: ComponentType<{ className?: string; children?: ReactNode; 'aria-label'?: string }>
}

function Contenido({
  colaborador: c,
  colaboradores,
  cuadrante,
  fecha,
  rango,
  puestos,
  grupoPropio,
  leyenda,
  textoInicial,
  todoElDiaInicial = false,
  errorDeGuardado,
  alElegir,
  entradaRef,
  partes: { Titulo, Descripcion, Cerrar },
}: PropsPaleta & { entradaRef: RefObject<HTMLInputElement | null>; partes: Partes }) {
  const actual = c.marcas[cuadrante - 1]
  const [texto, setTexto] = useState(textoInicial)
  const [error, setError] = useState('')
  const [todoElDia, setTodoElDia] = useState(todoElDiaInicial)
  const [pidiendoGrupo, setPidiendoGrupo] = useState(false)
  const idError = useId()

  const niveles = useMemo(() => new Map(c.niveles.map((n) => [n.puesto, n.nivel])), [c.niveles])
  const numeros = useMemo(() => new Set(puestos.map((p) => p.num)), [puestos])

  // Con «todo el día» cuenta cualquier cuadrante: el servidor revisa los cuatro.
  const ocupantes = useMemo(() => {
    const out = new Map<number, Ocupante>()
    for (const q of todoElDia ? [1, 2, 3, 4] : [cuadrante]) {
      for (const [puesto, o] of ocupados(colaboradores, q, c.nc)) {
        const previo = out.get(puesto)
        // Si hay uno del mismo origen, ese es el que choca.
        if (!previo || (previo.esApoyo !== c.es_apoyo && o.esApoyo === c.es_apoyo)) out.set(puesto, o)
      }
    }
    return out
  }, [colaboradores, cuadrante, c.nc, c.es_apoyo, todoElDia])

  function titular(puesto: number): { permitido: boolean; nota: string } {
    const nivel = niveles.get(puesto)
    const ocupante = ocupantes.get(puesto)
    const donde = todoElDia ? 'en algún cuadrante del día' : 'en este cuadrante'
    if (ocupante && ocupante.esApoyo === c.es_apoyo) {
      const quienes = c.es_apoyo ? 'dos personas de apoyo' : 'dos personas del grupo'
      return {
        permitido: false,
        nota: `Ya lo ocupa ${titulo(ocupante.nombre)} ${donde}, y no puede haber ${quienes} en el mismo puesto. Si se está entrenando, márcalo como E${puesto}.`,
      }
    }
    if (nivel === undefined || nivel < leyenda.nivel_minimo_titular) {
      return {
        permitido: false,
        nota: `Para ser titular se requiere nivel ${leyenda.nivel_minimo_titular} o más en la matriz de habilidades.`,
      }
    }
    if (ocupante) {
      return {
        permitido: true,
        nota: `${titulo(ocupante.nombre)} ya está en este puesto: marcarlo aquí lo registra como apoyo.`,
      }
    }
    return { permitido: true, nota: '' }
  }

  function elegir(codigo: string) {
    if (codigo === 'P') {
      setPidiendoGrupo(true)
      return
    }
    alElegir({ codigo, todoElDia })
  }

  // Flexible al recibir («e9 », «p1120»), estricto al guardar.
  function aplicarTexto(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const escrito = texto.trim()
    if (!escrito) {
      setError('Escribe un código o elige una opción de la lista.')
      return
    }
    const leida = leerMarca(escrito)
    if (!leida) {
      setError(`«${escrito}» no es un código del formato. Prueba con 5, E9, PV, A o P1120.`)
      return
    }
    if (leida.tipo === 'prestado' && !leida.grupo) {
      setPidiendoGrupo(true)
      return
    }
    if (leida.tipo === 'prestado' && leida.grupo === grupoPropio) {
      setError('Prestarse al propio grupo no es un préstamo.')
      return
    }
    if (leida.puesto !== null && !numeros.has(leida.puesto)) {
      setError(`El puesto ${leida.puesto} no existe en este tablero ese día.`)
      return
    }
    if (leida.tipo === 'puesto' && leida.puesto !== null) {
      const t = titular(leida.puesto)
      if (!t.permitido) {
        setError(t.nota)
        return
      }
    }
    alElegir({ codigo: codigoDe(leida), todoElDia })
  }

  const esActual = (codigo: string) =>
    codigo === 'P' ? actual?.tipo === 'prestado' : actual?.codigo.toUpperCase() === codigo.toUpperCase()

  return (
    <>
      <div className="border-b border-line p-4">
        <div className="flex items-start gap-3">
          <div className="min-w-0 flex-1">
            <Titulo className="text-subtitle">{titulo(c.nombre)}</Titulo>
            <Descripcion className="text-body text-fg-muted">
              Letra <span translate="no">{c.letra}</span> · <span className="tabular-nums">{c.nc}</span> · Cuadrante{' '}
              {cuadrante}
              {rango ? ` (${rango})` : ''} · {fechaLarga(fecha)}
            </Descripcion>
          </div>
          <Cerrar aria-label="Cerrar" className={estiloBoton({ variante: 'fantasma', tamano: 'icono-sm' })}>
            <X aria-hidden />
          </Cerrar>
        </div>

        {pidiendoGrupo ? null : (
          <>
            <form onSubmit={aplicarTexto} className="mt-3 flex gap-2">
              <label className="min-w-0 flex-1">
                <span className="sr-only">Código de la marca</span>
                <input
                  ref={entradaRef}
                  name="codigo"
                  value={texto}
                  onChange={(e) => {
                    setTexto(e.currentTarget.value)
                    setError('')
                  }}
                  placeholder="Escribe el código: 5, E9, PV, A, P1120…"
                  maxLength={8}
                  autoComplete="off"
                  spellCheck={false}
                  translate="no"
                  aria-invalid={Boolean(error)}
                  aria-describedby={error ? idError : undefined}
                  className={cn(estiloEntrada, 'h-10 font-semibold uppercase placeholder:font-normal placeholder:normal-case')}
                />
              </label>
              <Boton type="submit" variante="primario">
                Marcar
              </Boton>
            </form>
            {errorDeGuardado ? (
              <p role="alert" className="mt-2 text-body text-danger">{errorDeGuardado}</p>
            ) : null}
            {error ? (
              <p id={idError} role="alert" className="mt-2 text-body text-danger">
                {error}
              </p>
            ) : null}
            <Casilla marcada={todoElDia} alCambiar={setTodoElDia} className="mt-2 -mx-3">
              Aplicar a los cuatro cuadrantes del día
            </Casilla>
          </>
        )}
      </div>

      {pidiendoGrupo ? (
        <PedirGrupo
          grupoPropio={grupoPropio}
          inicial={actual?.tipo === 'prestado' ? actual.codigo.slice(1) : ''}
          alVolver={() => setPidiendoGrupo(false)}
          alGuardar={(grupo) => alElegir({ codigo: `P${grupo}`, todoElDia })}
        />
      ) : (
        <>
          <div className="min-h-0 flex-1 overflow-y-auto p-4">
            <section aria-labelledby={`${idError}-puestos`}>
              <div className="flex items-baseline justify-between gap-3 pb-2">
                <h3 id={`${idError}-puestos`} className="text-label text-fg">
                  Puestos de trabajo
                </h3>
                <span className="text-label font-normal text-fg-muted">Su nivel en cada puesto</span>
              </div>
              {puestos.length ? (
                <ul className="flex flex-col divide-y divide-line">
                  {puestos.map((p) => {
                    const nivel = niveles.get(p.num)
                    const t = titular(p.num)
                    return (
                      <li key={p.num} className="grid grid-cols-[2rem_minmax(0,1fr)] gap-x-3 gap-y-2 py-2.5 sm:grid-cols-[2rem_minmax(0,1fr)_auto]">
                        <span className="pt-1 text-center text-subtitle font-semibold tabular-nums">{p.num}</span>
                        <div className="min-w-0">
                          <p className="text-body text-fg">{p.descripcion}</p>
                          <p className="mt-1 flex flex-wrap items-center gap-2">
                            {nivel === undefined ? (
                              <span className="text-label font-normal text-fg-muted">Sin nivel registrado</span>
                            ) : (
                              <span
                                className={cn(
                                  'inline-flex h-6 items-center rounded-cell border border-nivel-borde px-2 text-label',
                                  FONDO_NIVEL[nivel],
                                )}
                              >
                                {nivel} · {leyenda.niveles.find((n) => n.nivel === nivel)?.corto}
                              </span>
                            )}
                          </p>
                          {t.nota ? <p className="mt-1 text-label font-normal text-fg-muted">{t.nota}</p> : null}
                        </div>
                        <div className="col-start-2 flex gap-2 sm:col-start-3 sm:row-start-1 sm:self-start">
                          <OpcionMarca
                            codigo={String(p.num)}
                            texto="Titular"
                            actual={esActual(String(p.num))}
                            disabled={!t.permitido}
                            alElegir={elegir}
                          />
                          <OpcionMarca
                            codigo={`E${p.num}`}
                            texto={`E${p.num} · Entrenamiento`}
                            tipo="entrenamiento"
                            actual={esActual(`E${p.num}`)}
                            alElegir={elegir}
                          />
                        </div>
                      </li>
                    )
                  })}
                </ul>
              ) : (
                <p className="text-body text-fg-muted">Este tablero no tiene puestos registrados ese día.</p>
              )}
            </section>

            {GRUPOS_PALETA.map((g) => (
              <section key={g.titulo} className="mt-4">
                <h3 className="pb-2 text-label text-fg">{g.titulo}</h3>
                <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
                  {g.codigos.map((codigo) => {
                    const m = leyenda.marcas.find((x) => x.codigo === codigo)
                    return (
                      <OpcionMarca
                        key={codigo}
                        codigo={codigo}
                        texto={m?.nombre ?? codigo}
                        tipo={m?.tipo}
                        actual={esActual(codigo)}
                        alElegir={elegir}
                        className="h-auto min-h-11 justify-start py-2 text-left whitespace-normal"
                        conCodigo
                      />
                    )
                  })}
                </div>
              </section>
            ))}
          </div>

          <div className="flex items-center justify-between gap-2 border-t border-line p-3">
            <OpcionMarca codigo="/" texto="Día no laborable" tipo="no_laborable" actual={esActual('/')} alElegir={elegir} conCodigo />
            <Boton variante="fantasma" tamano="sm" disabled={!actual?.codigo} onClick={() => elegir('')}>
              Dejar en blanco
            </Boton>
          </div>
        </>
      )}
    </>
  )
}

type PropsOpcion = {
  codigo: string
  texto: string
  tipo?: string
  actual: boolean
  disabled?: boolean
  conCodigo?: boolean
  className?: string
  alElegir: (codigo: string) => void
}

/**
 * Un botón de la paleta con el color de su marca. Lo ya elegido se ve elegido
 * sin pasar el ratón; el hover solo oscurece el borde, para no cambiar el color
 * que significa algo.
 */
function OpcionMarca({ codigo, texto, tipo, actual, disabled, conCodigo, className, alElegir }: PropsOpcion) {
  return (
    <button
      type="button"
      disabled={disabled}
      aria-pressed={actual}
      onClick={() => alElegir(codigo)}
      className={cn(
        // Sin `whitespace-nowrap` ni alto fijo: «Taller de mejora continua» no
        // cabe en una celda de la rejilla y se cortaba a media palabra. Ahora
        // el nombre baja de renglón y el botón crece.
        'inline-flex min-h-9 items-center justify-start gap-2 rounded-control border border-line-control bg-white px-3 py-1.5 text-left text-body text-fg transition-colors duration-150 hover:border-primary [&_svg]:size-4',
        tipo && FONDO_TIPO[tipo],
        tipo && BORDE_TIPO[tipo],
        actual && 'border-2 border-primary font-semibold',
        'disabled:cursor-not-allowed disabled:border-line disabled:bg-surface-muted disabled:text-fg-muted',
        className,
      )}
    >
      {conCodigo ? (
        <span translate="no" className="w-9 shrink-0 font-semibold">
          {codigo}
        </span>
      ) : null}
      <span className="min-w-0 flex-1">{texto}</span>
      {actual ? <Check aria-hidden className="ml-auto" /> : null}
    </button>
  )
}

type PropsGrupo = {
  grupoPropio: string
  inicial: string
  alVolver: () => void
  alGuardar: (grupo: string) => void
}

/**
 * A qué grupo se prestó. Se pregunta aquí mismo, sin cambiar de pantalla,
 * porque es el momento en que se sabe; sin el grupo, el préstamo no se puede
 * cuadrar contra lo que el otro grupo registró como apoyo.
 */
function PedirGrupo({ grupoPropio, inicial, alVolver, alGuardar }: PropsGrupo) {
  const [grupo, setGrupo] = useState(inicial)
  const [error, setError] = useState('')
  const lista = useId()
  const { data: grupos = [] } = useQuery(consultaGrupos)

  function guardar(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const g = grupo.trim()
    if (!/^\d{3,4}$/.test(g)) setError('El número de grupo son 3 o 4 dígitos.')
    else if (g === grupoPropio) setError('Prestarse al propio grupo no es un préstamo.')
    else alGuardar(g)
  }

  return (
    <form onSubmit={guardar} className="flex flex-col gap-3 p-4">
      <div>
        <p className="text-subtitle">¿A qué grupo se fue?</p>
        <p className="mt-1 text-body text-fg-muted">
          Queda registrado a dónde se prestó. Es lo que permite cuadrar después lo que este grupo prestó contra lo que el
          otro apuntó como apoyo recibido.
        </p>
      </div>
      <label className="flex flex-col gap-1.5">
        <span className="text-label">Número de grupo</span>
        <input
          autoFocus
          list={lista}
          inputMode="numeric"
          maxLength={4}
          value={grupo}
          onChange={(e) => {
            setGrupo(e.currentTarget.value)
            setError('')
          }}
          placeholder="Por ejemplo 1120"
          autoComplete="off"
          spellCheck={false}
          aria-invalid={Boolean(error)}
          className={estiloEntrada}
        />
        <datalist id={lista}>
          {grupos
            .filter((g) => g !== grupoPropio)
            .map((g) => (
              <option key={g} value={g} />
            ))}
        </datalist>
      </label>
      {error ? (
        <p role="alert" className="text-body text-danger">
          {error}
        </p>
      ) : null}
      <div className="flex justify-end gap-2">
        <Boton variante="fantasma" onClick={alVolver}>
          Volver
        </Boton>
        <Boton type="submit" variante="primario">
          Guardar préstamo
        </Boton>
      </div>
    </form>
  )
}
