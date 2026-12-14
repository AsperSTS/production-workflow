import { ArrowRight } from 'lucide-react'
import { useState } from 'react'
import type { Alerta } from '@/api/cliente'
import { cn } from '@/lib/cn'
import { titulo } from '@/lib/texto'
import { Boton } from '@/ui/boton'
import { Insignia } from '@/ui/insignia'
import { Tarjeta } from '@/ui/tarjeta'

const GRUPOS = [
  { nivel: 'BLOQUEO', titulo: 'Se debe corregir', borde: 'border-danger', fondo: 'bg-danger-bg', color: 'text-danger' },
  { nivel: 'ALERTA', titulo: 'Conviene revisar', borde: 'border-warning', fondo: 'bg-warning-bg', color: 'text-warning' },
  { nivel: 'INFO', titulo: 'Información', borde: 'border-line-control', fondo: 'bg-info-bg', color: 'text-fg-muted' },
] as const

type PropsPanel = {
  alertas: Alerta[]
  nombres: ReadonlyMap<string, string>
  alIr: (alerta: Alerta) => void
  className?: string
}

/**
 * Hallazgos del día en tres niveles de lectura: qué tipo de problema, qué pasa
 * exactamente y qué hacer. Agrupados por gravedad y con conteo, para reconocerlos
 * sin leerlos todos. Pulsar uno lleva al cuadrante que lo causó.
 */
export function PanelHallazgos({ alertas, nombres, alIr, className }: PropsPanel) {
  const [abierto, setAbierto] = useState(false)
  const bloqueos = alertas.filter((a) => a.nivel === 'BLOQUEO').length
  const avisos = alertas.filter((a) => a.nivel === 'ALERTA').length

  return (
    <Tarjeta className={cn('p-4', className)}>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <h2 className="text-subtitle">Hallazgos</h2>
        <p aria-live="polite" className="flex flex-wrap items-center gap-2">
          {alertas.length === 0 ? (
            <Insignia tono="exito">Todo correcto</Insignia>
          ) : (
            <>
              {bloqueos ? <Insignia tono="peligro">{bloqueos} por corregir</Insignia> : null}
              {avisos ? <Insignia tono="advertencia">{avisos} por revisar</Insignia> : null}
              {alertas.length - bloqueos - avisos ? (
                <Insignia>{alertas.length - bloqueos - avisos} de información</Insignia>
              ) : null}
            </>
          )}
        </p>
        {alertas.length ? (
          <Boton
            variante="fantasma"
            tamano="sm"
            className="ml-auto 2xl:hidden"
            aria-expanded={abierto}
            onClick={() => setAbierto((v) => !v)}
          >
            {abierto ? 'Ocultar detalle' : 'Ver detalle'}
          </Boton>
        ) : null}
      </div>

      {alertas.length === 0 ? (
        <p className="mt-2 text-body text-fg-muted">La rotación de este día no tiene hallazgos.</p>
      ) : (
        // Acotado, como en el escritorio: el detalle informa, pero la rejilla de captura manda.
        <div
          className={cn(
            'mt-4 max-h-80 flex-col gap-4 overflow-y-auto pr-1 2xl:max-h-[calc(100dvh-14rem)]',
            abierto ? 'flex' : 'hidden 2xl:flex',
          )}
        >
          {GRUPOS.map((g) => {
            const grupo = alertas.filter((a) => a.nivel === g.nivel)
            if (!grupo.length) return null
            return (
              <section key={g.nivel}>
                <h3 className={cn('pb-2 text-label', g.color)}>
                  {g.titulo} ({grupo.length})
                </h3>
                <ul className="flex flex-col gap-2">
                  {grupo.map((a, i) => (
                    <li key={`${a.titulo}-${a.nc}-${a.cuadrante}-${i}`}>
                      <TarjetaHallazgo alerta={a} grupo={g} nombre={nombres.get(a.nc)} alIr={alIr} />
                    </li>
                  ))}
                </ul>
              </section>
            )
          })}
        </div>
      )}
    </Tarjeta>
  )
}

function TarjetaHallazgo({
  alerta: a,
  grupo: g,
  nombre,
  alIr,
}: {
  alerta: Alerta
  grupo: (typeof GRUPOS)[number]
  nombre: string | undefined
  alIr: (alerta: Alerta) => void
}) {
  const cuerpo = (
    <>
      <span className="flex flex-wrap items-center gap-2">
        <span className={cn('text-body font-semibold', g.color)}>{a.titulo}</span>
        <span className="rounded-cell bg-surface px-1.5 text-label font-normal text-fg-muted">
          {a.cuadrante ? `Cuadrante ${a.cuadrante}` : 'Todo el turno'}
          {a.puesto ? ` · Puesto ${a.puesto}` : ''}
        </span>
      </span>
      {nombre ? <span className="mt-1 block text-body font-medium text-fg">{titulo(nombre)}</span> : null}
      <span className="mt-1 block text-body text-fg">{a.detalle}</span>
      {a.accion ? (
        <span className={cn('mt-1 flex items-start gap-1.5 text-body font-medium', g.color)}>
          <ArrowRight aria-hidden className="mt-0.5 size-4 shrink-0" />
          {a.accion}
        </span>
      ) : null}
    </>
  )
  const clase = cn('block w-full rounded-control border-l-4 px-3 py-2 text-left', g.borde, g.fondo)
  if (!a.nc) return <div className={clase}>{cuerpo}</div>
  return (
    <button type="button" onClick={() => alIr(a)} className={cn(clase, 'transition-shadow duration-150 hover:shadow-card')}>
      {cuerpo}
    </button>
  )
}
