import { type ReactNode, useId, useLayoutEffect, useRef, useState } from 'react'
import { cn } from '@/lib/cn'
import { ventanaFilas } from '@/lib/ventana'
import { Boton } from '@/ui/boton'

type Ventana = { desde: number; hasta: number; antes: ReactNode; despues: ReactNode }

/** Mantiene las filas visibles; la lectura completa conserva toda la tabla. */
export function TablaVentana({ cantidad, columnas, nombre, children }: {
  cantidad: number
  columnas: number
  nombre: string
  children: (ventana: Ventana) => ReactNode
}) {
  const id = useId()
  const region = useRef<HTMLDivElement>(null)
  const destino = useRef<'inicio' | 'fin' | undefined>(undefined)
  const [completa, setCompleta] = useState(false)
  const [posicion, setPosicion] = useState({ arriba: 0, alto: 400 })
  const [alturas, setAlturas] = useState<Record<number, number>>({})
  const [foco, setFoco] = useState<number>()
  const virtual = cantidad > 50 && !completa
  const medidas = Array.from({ length: cantidad }, (_, i) => alturas[i] ?? 80)
  const rango = virtual
    ? ventanaFilas(medidas, posicion.arriba, posicion.alto, 4, foco)
    : { desde: 0, hasta: cantidad, antes: 0, despues: 0 }

  useLayoutEffect(() => {
    const elemento = region.current
    if (!elemento || !virtual) return
    const actualizar = () => setPosicion({
      arriba: Math.max(0, elemento.scrollTop - (elemento.querySelector('thead')?.getBoundingClientRect().height ?? 0)),
      alto: elemento.clientHeight,
    })
    const observador = new ResizeObserver(actualizar)
    observador.observe(elemento)
    elemento.addEventListener('scroll', actualizar, { passive: true })
    actualizar()
    return () => { observador.disconnect(); elemento.removeEventListener('scroll', actualizar) }
  }, [virtual])

  useLayoutEffect(() => {
    if (!virtual || !region.current) return
    const observador = new ResizeObserver((entradas) => {
      setAlturas((previas) => {
        let siguientes = previas
        for (const entrada of entradas) {
          const indice = Number((entrada.target as HTMLElement).dataset.fila)
          const altura = entrada.target.getBoundingClientRect().height
          if (altura > 0 && Math.abs((previas[indice] ?? 80) - altura) > 0.5) {
            if (siguientes === previas) siguientes = { ...previas }
            siguientes[indice] = altura
          }
        }
        return siguientes
      })
    })
    region.current.querySelectorAll('tbody tr[data-fila]').forEach((fila) => observador.observe(fila))
    return () => observador.disconnect()
  }, [virtual, rango.desde, rango.hasta])

  useLayoutEffect(() => {
    const elemento = region.current
    if (!elemento || !virtual || !destino.current) return
    elemento.scrollTop = destino.current === 'fin' ? elemento.scrollHeight : 0
  }, [virtual, alturas])

  const espacio = (altura: number) => altura > 0 ? (
    <tr aria-hidden="true"><td colSpan={columnas} style={{ height: altura, padding: 0, border: 0 }} /></tr>
  ) : null

  return (
    <>
      {cantidad > 50 ? (
        <div className="flex justify-end border-b border-line p-2">
          <Boton variante="secundario" aria-pressed={completa} aria-controls={id}
            onClick={() => setCompleta((valor) => !valor)}>
            {completa ? 'Volver a vista compacta' : 'Mostrar página completa'}
          </Boton>
        </div>
      ) : null}
      <div ref={region} id={id} role="region" aria-label={nombre} tabIndex={0}
        className={cn('relative min-w-0 overflow-auto [overflow-anchor:none]', virtual && 'max-h-[65vh]')}
        onPointerDownCapture={() => { destino.current = undefined }}
        onWheelCapture={() => { destino.current = undefined }}
        onKeyDown={(e) => {
          if (!virtual || e.target !== e.currentTarget) return
          if (e.key === 'Home' || e.key === 'End') {
            e.preventDefault()
            destino.current = e.key === 'Home' ? 'inicio' : 'fin'
            e.currentTarget.scrollTop = e.key === 'End' ? e.currentTarget.scrollHeight : 0
          } else destino.current = undefined
        }}
        onFocusCapture={(e) => {
          const fila = (e.target as HTMLElement).closest<HTMLElement>('tr[data-fila]')
          setFoco(fila ? Number(fila.dataset.fila) : undefined)
        }}
        onBlurCapture={(e) => {
          if (!e.currentTarget.contains(e.relatedTarget)) setFoco(undefined)
        }}>
        {children({ desde: rango.desde, hasta: rango.hasta, antes: espacio(rango.antes), despues: espacio(rango.despues) })}
      </div>
    </>
  )
}
