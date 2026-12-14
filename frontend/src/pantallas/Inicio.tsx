import { useSuspenseQuery } from '@tanstack/react-query'
import { getRouteApi, Link } from '@tanstack/react-router'
import {
  ArrowRight,
  CalendarCheck,
  CalendarClock,
  CalendarOff,
  CalendarX,
  ChevronRight,
  CircleAlert,
  CircleCheck,
  CircleMinus,
  type LucideIcon,
  TriangleAlert,
} from 'lucide-react'
import type { CifraInicio, HoyInicio, Inicio as InicioApi, PendienteInicio } from '@/api/cliente'
import { consultaInicio } from '@/api/consultas'
import { cn } from '@/lib/cn'
import { fechaCorta, fechaLarga } from '@/lib/fechas'
import { plural } from '@/lib/texto'
import { agrupar, type Grupo } from '@/tablero/pendientes'
import { estiloBoton } from '@/ui/boton'
import { Insignia } from '@/ui/insignia'
import { Tarjeta } from '@/ui/tarjeta'

const ruta = getRouteApi('/t/$tableroId/')

/**
 * Cómo se lee cada tono. Siempre icono + palabra además del color: impreso en
 * blanco y negro, o con daltonismo, el color solo no dice nada.
 */
const TONO: Record<CifraInicio['tono'], { texto: string; Icono: LucideIcon; icono: string; franja: string }> = {
  bien: { texto: 'Va bien', Icono: CircleCheck, icono: 'text-success', franja: 'bg-success' },
  atencion: { texto: 'Pide atención', Icono: TriangleAlert, icono: 'text-warning', franja: 'bg-warning' },
  urgente: { texto: 'Urgente', Icono: CircleAlert, icono: 'text-danger', franja: 'bg-danger' },
  neutro: { texto: 'Sin datos todavía', Icono: CircleMinus, icono: 'text-fg-muted', franja: 'bg-line' },
}

/**
 * Inicio del tablero: qué me falta.
 *
 * Es la pantalla «Inicio» del escritorio. Primero el día de hoy —lo que se
 * captura a diario y lo primero que se atrasa—, luego seis cifras y la lista
 * de lo que falta, cada cosa con el enlace al sitio exacto donde se arregla.
 * No guarda nada: abrirla no deja rastro.
 */
export function Inicio() {
  const { tableroId } = ruta.useParams()
  const { data } = useSuspenseQuery(consultaInicio(tableroId))

  return (
    <main id="contenido" tabIndex={-1} className="flex flex-1 flex-col gap-5 px-4 pt-4 pb-10 sm:px-6">
      <div>
        <p className="text-label font-normal text-fg-muted">{data.mes_texto}</p>
        <h1 className="text-subtitle font-semibold sm:text-title">Inicio del grupo {data.tablero.grupo}</h1>
      </div>

      <Hoy hoy={data.hoy} tableroId={tableroId} />

      <section aria-labelledby="titulo-cifras">
        <h2 id="titulo-cifras" className="sr-only">
          El mes en seis cifras
        </h2>
        <ul className="grid grid-cols-2 gap-3 lg:grid-cols-3 xl:grid-cols-6">
          {data.cifras.map((c) => (
            <li key={c.clave} className="flex">
              <Cifra cifra={c} />
            </li>
          ))}
        </ul>
      </section>

      <Pendientes datos={data} tableroId={tableroId} />

      <p className="text-label font-normal text-fg-muted">
        Este resumen se calcula de lo capturado y no guarda nada. Para comparar con otros grupos está el{' '}
        <Link to="/control" search={{}} className="font-medium text-fg underline">
          tablero de control
        </Link>
        .
      </p>
    </main>
  )
}

/** El día de hoy, con la acción que toca: capturarlo, terminarlo o revisarlo. */
function Hoy({ hoy, tableroId }: { hoy: HoyInicio; tableroId: string }) {
  const estado = !hoy.habil
    ? { Icono: CalendarOff, texto: 'Día no hábil', tono: 'neutro' as const, accion: 'Ver el día' }
    : hoy.estado === 'sin_capturar'
      ? { Icono: CalendarX, texto: 'Sin capturar', tono: 'peligro' as const, accion: 'Capturar la asistencia de hoy' }
      : hoy.estado === 'a_medias'
        ? {
            Icono: CalendarClock,
            texto: `${hoy.cuadrantes_vacios} ${plural(hoy.cuadrantes_vacios, 'cuadrante', 'cuadrantes')} sin marcar`,
            tono: 'advertencia' as const,
            accion: 'Terminar la asistencia de hoy',
          }
        : { Icono: CalendarCheck, texto: 'Capturado', tono: 'exito' as const, accion: 'Ver la asistencia de hoy' }
  const pendiente = hoy.habil && hoy.estado !== 'capturado'

  return (
    <Tarjeta className="flex flex-col gap-4 p-4 sm:flex-row sm:items-center sm:p-5">
      <div className="flex min-w-0 flex-1 items-start gap-4 sm:items-center">
        <div
          className={cn(
            'flex size-12 shrink-0 items-center justify-center rounded-control',
            estado.tono === 'peligro' && 'bg-danger-bg text-danger',
            estado.tono === 'advertencia' && 'bg-warning-bg text-warning',
            estado.tono === 'exito' && 'bg-success-bg text-success',
            estado.tono === 'neutro' && 'bg-surface-muted text-fg-muted',
          )}
        >
          <estado.Icono aria-hidden className="size-6" />
        </div>
        <div className="min-w-0 flex-1">
          <p className="text-label font-normal text-fg-muted">Hoy</p>
          <h2 className="text-subtitle font-semibold">{fechaLarga(hoy.fecha)}</h2>
          <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1.5">
            <Insignia tono={estado.tono}>{estado.texto}</Insignia>
            <span className="text-body text-fg-muted">
              {hoy.turno ? `Turno ${hoy.turno}` : 'Turno sin definir'} · {hoy.colaboradores}{' '}
              {plural(hoy.colaboradores, 'colaborador', 'colaboradores')}
            </span>
          </div>
        </div>
      </div>
      <Link
        to="/t/$tableroId/asistencia/$fecha"
        params={{ tableroId, fecha: hoy.fecha }}
        className={cn(estiloBoton({ variante: pendiente ? 'primario' : 'secundario', tamano: 'lg' }), 'w-full sm:w-auto')}
      >
        {estado.accion}
        <ArrowRight aria-hidden />
      </Link>
    </Tarjeta>
  )
}

function Cifra({ cifra }: { cifra: CifraInicio }) {
  const tono = TONO[cifra.tono]
  return (
    <Tarjeta className="relative flex min-w-0 flex-1 flex-col overflow-hidden p-3 sm:p-4">
      {/* La franja de color es adorno; lo que cuenta es el icono y su texto. */}
      <span aria-hidden className={cn('absolute inset-x-0 top-0 h-1', tono.franja)} />
      {/* Dos renglones reservados al título: si uno ocupa dos y el de al lado
          uno, las cifras de la misma fila quedan a distinta altura. */}
      <div className="flex min-h-8 items-start justify-between gap-2">
        <h3 className="text-label text-fg-muted">{cifra.titulo}</h3>
        <tono.Icono aria-hidden className={cn('size-4 shrink-0', tono.icono)} />
      </div>
      <p className="mt-1 text-title tabular-nums">{cifra.valor}</p>
      <p className="mt-1 text-label font-normal text-fg-muted sm:text-body">
        <span className="sr-only">{tono.texto}. </span>
        {cifra.nota}
      </p>
    </Tarjeta>
  )
}

function Pendientes({ datos, tableroId }: { datos: InicioApi; tableroId: string }) {
  const { pendientes, pendientes_total: total } = datos
  const ocultos = total - pendientes.length

  return (
    <Tarjeta className="overflow-hidden">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b border-line px-4 py-3 sm:px-5">
        <h2 className="text-subtitle font-semibold">Lo que falta</h2>
        {total ? <Insignia tono="neutro">{total}</Insignia> : null}
        {pendientes.some((p) => p.tono === 'urgente') ? (
          <span className="text-label font-normal text-fg-muted sm:ml-auto">Lo urgente va primero</span>
        ) : null}
      </div>

      {pendientes.length ? (
        <ul className="divide-y divide-line">
          {agrupar(pendientes).map((g, i) =>
            g.clase === 'dias' ? (
              <li key={g.tipo}>
                <GrupoDias grupo={g} tableroId={tableroId} />
              </li>
            ) : (
              <li key={`${g.item.tipo}-${g.item.periodo}-${g.item.dia ?? ''}-${i}`}>
                <Renglon pendiente={g.item} tableroId={tableroId} />
              </li>
            ),
          )}
        </ul>
      ) : (
        <p className="flex items-center gap-2 px-4 py-6 text-body text-success sm:px-5">
          <CircleCheck aria-hidden className="size-5" />
          No hay nada pendiente. El tablero está al día.
        </p>
      )}

      {ocultos > 0 ? (
        <p className="border-t border-line px-4 py-3 text-body text-fg-muted sm:px-5">
          Y {ocultos} más: cada formato enseña el resto.
        </p>
      ) : null}
    </Tarjeta>
  )
}

function GrupoDias({ grupo, tableroId }: { grupo: Extract<Grupo, { clase: 'dias' }>; tableroId: string }) {
  const tono = TONO[grupo.tono]
  const n = grupo.items.length
  const titulo =
    grupo.tipo === 'dia_vacio'
      ? `${n} ${plural(n, 'día sin ninguna marca', 'días sin ninguna marca')}`
      : `${n} ${plural(n, 'día capturado a medias', 'días capturados a medias')}`
  return (
    <div className="flex items-start gap-3 px-4 py-3 sm:px-5">
      <tono.Icono aria-hidden className={cn('mt-0.5 size-4 shrink-0', tono.icono)} />
      <div className="min-w-0 flex-1">
        <p className="text-label font-normal text-fg-muted">
          <span className="sr-only">{tono.texto}. </span>
          Asistencia del día
        </p>
        <p className="text-body">{titulo}</p>
        <ul className="mt-2 flex flex-wrap gap-1.5" aria-label={titulo}>
          {grupo.items.map((p) => (
            <li key={p.periodo}>
              <Link
                to="/t/$tableroId/asistencia/$fecha"
                params={{ tableroId, fecha: p.periodo }}
                title={p.texto}
                className="inline-flex h-8 items-center gap-1.5 rounded-control border border-line-control bg-surface px-2.5 text-body tabular-nums transition-colors duration-150 hover:border-primary hover:bg-surface-muted"
              >
                {fechaCorta(p.periodo)}
                {p.faltan ? (
                  <span className="rounded-cell bg-warning-bg px-1 text-label text-warning">faltan {p.faltan}</span>
                ) : null}
              </Link>
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}

/** Un pendiente es un enlace entero: el renglón lleva a donde se arregla. */
function Renglon({ pendiente: p, tableroId }: { pendiente: PendienteInicio; tableroId: string }) {
  const tono = TONO[p.tono]
  const contenido = (
    <>
      <tono.Icono aria-hidden className={cn('mt-0.5 size-4 shrink-0', tono.icono)} />
      <span className="min-w-0 flex-1">
        <span className="block text-label font-normal text-fg-muted">
          <span className="sr-only">{tono.texto}. </span>
          {p.formato}
        </span>
        <span className="block text-body">{p.texto}</span>
      </span>
      <ChevronRight aria-hidden className="mt-2 size-4 shrink-0 text-fg-muted" />
    </>
  )
  const clase =
    'flex min-h-14 items-start gap-3 px-4 py-2.5 transition-colors duration-150 hover:bg-surface-muted sm:px-5'

  // Las rutas van escritas, no construidas: el enrutador las comprueba al
  // compilar y un formato que se renombre rompe aquí, no en la cara de nadie.
  switch (p.destino) {
    case 'asistencia':
      return (
        <Link to="/t/$tableroId/asistencia/$fecha" params={{ tableroId, fecha: p.periodo }} className={clase}>
          {contenido}
        </Link>
      )
    case 'contramedidas':
      return (
        <Link
          to="/t/$tableroId/contramedidas/$anio"
          params={{ tableroId, anio: p.periodo }}
          search={{ formato: p.formato_cm || 'metas' }}
          className={clase}
        >
          {contenido}
        </Link>
      )
    case 'matriz':
      return (
        <Link
          to="/t/$tableroId/matriz/$mes"
          params={{ tableroId, mes: p.periodo }}
          search={{ seccion: 'equipo' }}
          className={clase}
        >
          {contenido}
        </Link>
      )
    case 'metas':
      return (
        <Link to="/t/$tableroId/metas/$mes" params={{ tableroId, mes: p.periodo }} className={clase}>
          {contenido}
        </Link>
      )
    case 'rutina':
      return (
        <Link
          to="/t/$tableroId/rutina/$mes"
          params={{ tableroId, mes: p.periodo }}
          search={{ dia: p.dia ?? undefined }}
          className={clase}
        >
          {contenido}
        </Link>
      )
    case 'cincos':
      return (
        <Link
          to="/t/$tableroId/cincos/$mes"
          params={{ tableroId, mes: p.periodo }}
          search={{ hoja: 'verificacion', dia: p.dia ?? undefined }}
          className={clase}
        >
          {contenido}
        </Link>
      )
  }
}
