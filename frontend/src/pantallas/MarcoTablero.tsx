import { Dialog } from '@base-ui/react/dialog'
import { useSuspenseQuery } from '@tanstack/react-query'
import { getRouteApi, Link, Outlet } from '@tanstack/react-router'
import {
  ArrowLeftRight,
  BookCheck,
  CalendarDays,
  ClipboardCheck,
  ClipboardList,
  Grid3x3,
  History,
  Gauge,
  House,
  ListChecks,
  Menu as IconoMenu,
  type LucideIcon,
  Megaphone,
  Settings,
  Sparkles,
  Target,
  Users,
} from 'lucide-react'
import { type ReactNode, useState } from 'react'
import type { Presencia, TableroDetalle } from '@/api/cliente'
import { consultaTablero } from '@/api/consultas'
import { titulo } from '@/lib/texto'
import { MenuUsuario } from '@/sesion/MenuUsuario'
import { usePresencia } from '@/tablero/presencia'
import { Aviso } from '@/ui/aviso'
import { Insignia } from '@/ui/insignia'
import { MarcaApp } from '@/ui/marca-app'

const ruta = getRouteApi('/t/$tableroId')

type Ruta =
  | '/t/$tableroId'
  | '/t/$tableroId/asistencia'
  | '/t/$tableroId/mes'
  | '/t/$tableroId/linea'
  | '/t/$tableroId/matriz'
  | '/t/$tableroId/metas'
  | '/t/$tableroId/rutina'
  | '/t/$tableroId/cincos'
  | '/t/$tableroId/contramedidas'
  | '/t/$tableroId/avisos'
  | '/t/$tableroId/auditoria'
  | '/t/$tableroId/ajustes'
// `exacto`: el inicio es la raíz del tablero, y sin esto se marcaría como
// activo en todas las pantallas, que cuelgan de él.
type Destino = { texto: string; Icono: LucideIcon; a: Ruta; exacto?: boolean }

const INICIO: Destino = { texto: 'Inicio', Icono: House, a: '/t/$tableroId', exacto: true }

/**
 * Las doce pestañas del escritorio, agrupadas (ley de Miller). Lo que todavía
 * no se migra se ve, pero no se puede abrir: así se sabe qué falta.
 */
const SECCIONES: { titulo: string; destinos: Destino[] }[] = [
  {
    titulo: 'Turno',
    destinos: [
      { texto: 'Asistencia del día', Icono: CalendarDays, a: '/t/$tableroId/asistencia' },
      { texto: 'Asistencia actual', Icono: Users, a: '/t/$tableroId/linea' },
      { texto: 'Historial del mes', Icono: History, a: '/t/$tableroId/mes' },
      { texto: 'Matriz de habilidades', Icono: Grid3x3, a: '/t/$tableroId/matriz' },
    ],
  },
  {
    titulo: 'Formatos',
    destinos: [
      { texto: 'Metas', Icono: Target, a: '/t/$tableroId/metas' },
      { texto: 'Evaluación de rutina', Icono: ClipboardCheck, a: '/t/$tableroId/rutina' },
      { texto: 'Evaluación 5S', Icono: Sparkles, a: '/t/$tableroId/cincos' },
    ],
  },
  {
    titulo: 'Seguimiento',
    destinos: [
      { texto: 'Contramedidas', Icono: ListChecks, a: '/t/$tableroId/contramedidas' },
      { texto: 'Aviso de cambios', Icono: Megaphone, a: '/t/$tableroId/avisos' },
      { texto: 'Auditoría', Icono: BookCheck, a: '/t/$tableroId/auditoria' },
    ],
  },
]

export function MarcoTablero() {
  const { tableroId } = ruta.useParams()
  const { usuario } = ruta.useRouteContext()
  const { data: tablero } = useSuspenseQuery(consultaTablero(tableroId))
  const presencia = usePresencia(tableroId)

  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[13.5rem_minmax(0,1fr)]">
      <aside className="hidden border-r border-line bg-surface lg:block">
        <div className="sticky top-0 flex h-dvh flex-col gap-5 overflow-y-auto px-2 py-4">
          <Link to="/tableros" className="rounded-control px-2.5 py-1" aria-label="Production Workflow: ir a mis tableros">
            <MarcaApp />
          </Link>
          <Destinos tableroId={tableroId} />
          <div className="mt-auto">
            <Cierre tableroId={tableroId} />
          </div>
        </div>
      </aside>

      <div className="flex min-w-0 flex-col">
        <header className="sticky top-0 z-30 border-b border-line bg-surface/95 backdrop-blur-sm">
          <div className="flex min-h-16 items-center gap-x-4 px-4 py-2 sm:px-6">
            <CajonNavegacion tableroId={tableroId} />
            <Identidad tablero={tablero} />
            <div className="ml-auto flex shrink-0 items-center gap-3">
              <EstadoPresencia modo={presencia.modo} datos={presencia.consulta.data} />
              <MenuUsuario usuario={usuario} />
            </div>
          </div>
        </header>
        <AvisoPresencia presencia={presencia} />
        <Outlet />
      </div>
    </div>
  )
}

function ElementoNav({
  destino,
  tableroId,
  alNavegar,
}: {
  destino: Destino
  tableroId: string
  alNavegar?: () => void
}) {
  const { Icono, texto } = destino
  return (
    <Link
      to={destino.a}
      params={{ tableroId }}
      onClick={alNavegar}
      activeOptions={{ exact: destino.exacto ?? false }}
      className="flex h-9 items-center gap-2.5 rounded-control px-2.5 text-body text-fg transition-colors duration-150"
      activeProps={{ className: 'bg-primary text-on-primary hover:bg-primary', 'aria-current': 'page' }}
      inactiveProps={{ className: 'hover:bg-surface-muted' }}
    >
      <Icono aria-hidden className="size-4" />
      {texto}
    </Link>
  )
}

/**
 * Los mismos destinos, para la barra lateral y para el cajón del teléfono.
 *
 * En la línea se trabaja con tableta, y por debajo de 1024 px la barra lateral
 * no se dibuja: sin esto no había forma de pasar de la asistencia a las metas
 * sin volver a la lista de tableros.
 */
function Destinos({ tableroId, alNavegar }: { tableroId: string; alNavegar?: () => void }) {
  return (
    <nav aria-label="Formatos del tablero" className="flex flex-col gap-5">
      <ElementoNav destino={INICIO} tableroId={tableroId} alNavegar={alNavegar} />
      {SECCIONES.map((s) => (
        <div key={s.titulo}>
          <p className="px-2.5 pb-1 text-label tracking-[0.08em] text-fg-muted uppercase">{s.titulo}</p>
          <ul className="flex flex-col gap-0.5">
            {s.destinos.map((d) => (
              <li key={d.texto}>
                <ElementoNav destino={d} tableroId={tableroId} alNavegar={alNavegar} />
              </li>
            ))}
          </ul>
        </div>
      ))}
    </nav>
  )
}

function Cierre({ tableroId, alNavegar }: { tableroId: string; alNavegar?: () => void }) {
  return (
    <div className="flex flex-col gap-0.5 border-t border-line pt-4">
      <ElementoNav
        destino={{ texto: 'Ajustes', Icono: Settings, a: '/t/$tableroId/ajustes' }}
        tableroId={tableroId}
        alNavegar={alNavegar}
      />
      <Link
        to="/control"
        search={{}}
        onClick={alNavegar}
        className="flex h-9 items-center gap-2.5 rounded-control px-2.5 text-body text-fg transition-colors duration-150 hover:bg-surface-muted"
      >
        <Gauge aria-hidden className="size-4 text-fg-muted" />
        Tablero de control
      </Link>
      <Link
        to="/tableros"
        onClick={alNavegar}
        className="flex h-9 items-center gap-2.5 rounded-control px-2.5 text-body text-fg transition-colors duration-150 hover:bg-surface-muted"
      >
        <ArrowLeftRight aria-hidden className="size-4 text-fg-muted" />
        Cambiar de tablero
      </Link>
    </div>
  )
}

/**
 * El mismo menú en un cajón, para tableta y teléfono.
 *
 * Se cierra al navegar: en táctil, dejarlo abierto tapa justo lo que se acaba
 * de abrir.
 */
function CajonNavegacion({ tableroId }: { tableroId: string }) {
  const [abierto, setAbierto] = useState(false)
  return (
    <Dialog.Root open={abierto} onOpenChange={setAbierto}>
      <Dialog.Trigger
        aria-label="Abrir los formatos del tablero"
        className="flex size-10 shrink-0 items-center justify-center rounded-control text-fg hover:bg-surface-muted lg:hidden"
      >
        <IconoMenu aria-hidden className="size-5" />
      </Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Backdrop className="fixed inset-0 z-40 bg-black/40 transition-opacity duration-200 data-[ending-style]:opacity-0 data-[starting-style]:opacity-0" />
        <Dialog.Popup className="fixed inset-y-0 left-0 z-50 flex w-[min(20rem,85vw)] flex-col gap-6 overflow-y-auto bg-surface px-3 py-5 shadow-pop outline-none transition-transform duration-200 data-[ending-style]:-translate-x-full data-[starting-style]:-translate-x-full">
          <Dialog.Title className="px-2.5">
            <MarcaApp />
          </Dialog.Title>
          <Destinos tableroId={tableroId} alNavegar={() => setAbierto(false)} />
          <div className="mt-auto">
            <Cierre tableroId={tableroId} alNavegar={() => setAbierto(false)} />
          </div>
        </Dialog.Popup>
      </Dialog.Portal>
    </Dialog.Root>
  )
}

/** La franja de identidad del escritorio: de qué tablero es lo que se ve. */
function Identidad({ tablero: t }: { tablero: TableroDetalle }) {
  const datos: [string, ReactNode][] = [
    ['GS', t.gs ? titulo(t.gs) : '—'],
    ['GL', t.gl ? titulo(t.gl) : '—'],
  ]
  // Sin gerente con alcance se enseña la unidad, que es el dato útil que sí existe.
  if (t.gerente) datos.push(['FAL', titulo(t.gerente)])
  else if (t.uo) datos.push(['UO', t.uo])

  return (
    <div className="flex min-w-0 items-center gap-x-4">
      <p className="flex shrink-0 items-center gap-2">
        <span className="text-subtitle font-semibold tabular-nums">Grupo {t.grupo}</span>
        <Insignia tono="borde" translate="no">
          {t.regla}
        </Insignia>
      </p>
      <dl className="hidden min-w-0 gap-x-4 overflow-hidden text-body whitespace-nowrap xl:flex">
        {datos.map(([etiqueta, valor]) => (
          <div key={etiqueta} className="flex gap-1.5">
            <dt className="text-fg-muted">{etiqueta}</dt>
            <dd translate="no">{valor}</dd>
          </div>
        ))}
      </dl>
    </div>
  )
}

function EstadoPresencia({ modo, datos }: { modo: string | null; datos: Presencia | undefined }) {
  const otros = datos?.tambien_dentro ?? []
  return (
    <div className="flex items-center gap-2">
      {otros.length ? (
        <p className="hidden text-body text-fg-muted md:block">
          También dentro:{' '}
          {otros.map((p, i) => (
            <span key={p.nc}>
              {i ? ', ' : ''}
              <span translate="no" className="text-fg">{titulo(p.nombre)}</span> ({p.rol})
            </span>
          ))}
        </p>
      ) : null}
      {modo === 'captura' ? (
        <Insignia tono="carbon" className="max-sm:hidden">
          <ClipboardList aria-hidden className="size-3.5" />
          Captura
        </Insignia>
      ) : modo ? (
        <Insignia tono="borde">Consulta</Insignia>
      ) : null}
    </div>
  )
}

function AvisoPresencia({ presencia }: { presencia: ReturnType<typeof usePresencia> }) {
  const { consulta, modo, conflicto } = presencia
  if (modo === 'consulta' && consulta.data?.aviso) {
    return (
      <div className="px-4 pt-4 sm:px-6">
        <Aviso tono="info" role="status">
          <p className="whitespace-pre-line">{consulta.data.aviso}</p>
        </Aviso>
      </div>
    )
  }
  if (conflicto && consulta.error) {
    return (
      <div className="px-4 pt-4 sm:px-6">
        <Aviso tono="advertencia" role="status">
          <p className="whitespace-pre-line">{consulta.error.message}</p>
          <p className="mt-2">Mientras tanto puedes consultar. Se vuelve a intentar solo cada 30 segundos.</p>
        </Aviso>
      </div>
    )
  }
  if (consulta.error && !conflicto) {
    return (
      <div className="px-4 pt-4 sm:px-6">
        <Aviso tono="peligro" role="alert">
          {consulta.error.message}
        </Aviso>
      </div>
    )
  }
  return null
}
