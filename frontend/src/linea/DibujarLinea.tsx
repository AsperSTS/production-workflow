import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Pencil, Plus, Trash2, X } from 'lucide-react'
import { type FormEvent, useRef, useState } from 'react'
import type { ColumnaLinea, HuecoLinea, Linea } from '@/api/cliente'
import { api, exigir } from '@/api/cliente'
import { claves } from '@/api/consultas'
import { cn } from '@/lib/cn'
import { enfocarPrimerError } from '@/lib/formulario'
import { useAutoFoco } from '@/lib/medios'
import { plural } from '@/lib/texto'
import { Aviso } from '@/ui/aviso'
import { Boton } from '@/ui/boton'
import { Campo, estiloEntrada } from '@/ui/campo'
import { Casilla as CasillaUI } from '@/ui/casilla'
import { Dialogo } from '@/ui/dialogo'
import { Tarjeta } from '@/ui/tarjeta'

type Accion =
  | { tipo: 'renombrar'; cicloId: string; nombre: string }
  | { tipo: 'retirarColumna'; orden: number; nombre: string }
  | { tipo: 'colocar'; columna: ColumnaLinea; hueco: HuecoLinea }
  | { tipo: 'quitar'; puesto: number }

type Props = {
  tableroId: string
  fecha: string
  cuadrante: number
  linea: Linea
}

/**
 * Dibujar la línea: renombrar ciclos, colocar puestos y añadir o quitar coches.
 *
 * Es otra tarea que mirar la línea, y por eso vive en su propio modo: mirarla
 * es lo que se hace todos los días delante del tablero, y dibujarla, dos veces
 * al año. Mezclar las dos llenaba la vista de botones que estorban.
 *
 * Nada se borra: quitar una columna la cierra con fecha y deja sus puestos sin
 * sitio, listos para colocarse donde toque.
 */
export function DibujarLinea({ tableroId, fecha, cuadrante, linea }: Props) {
  const queryClient = useQueryClient()
  const [accion, setAccion] = useState<Accion | null>(null)
  const [error, setError] = useState('')

  function recibir(nueva: Linea) {
    queryClient.setQueryData(claves.linea(tableroId, fecha, cuadrante), nueva)
    setAccion(null)
    setError('')
  }

  const path = { tablero_id: tableroId, fecha }
  const query = { cuadrante }

  const agregar = useMutation({
    mutationFn: () =>
      exigir(
        api.POST('/api/tableros/{tablero_id}/linea/{fecha}/columnas', {
          params: { path, query },
          body: { base: 201, motivo: 'Columna nueva en la línea' },
        }),
      ),
    onSuccess: recibir,
    onError: (e: Error) => setError(e.message),
  })

  const aplicar = useMutation({
    mutationFn: (v: { accion: Accion; nombre: string; motivo: string; conFecha: boolean }) => {
      if (v.accion.tipo === 'renombrar') {
        return exigir(
          api.PUT('/api/tableros/{tablero_id}/linea/{fecha}/ciclos/{ciclo_id}', {
            params: { path: { ...path, ciclo_id: v.accion.cicloId }, query },
            body: { nombre: v.nombre, desde: v.conFecha ? fecha : null, motivo: v.motivo },
          }),
        )
      }
      if (v.accion.tipo === 'retirarColumna') {
        return exigir(
          api.PUT('/api/tableros/{tablero_id}/linea/{fecha}/columnas/{orden}/retiro', {
            params: { path: { ...path, orden: v.accion.orden }, query },
            body: { motivo: v.motivo, desde: null },
          }),
        )
      }
      if (v.accion.tipo === 'quitar') {
        return exigir(
          api.PUT('/api/tableros/{tablero_id}/linea/{fecha}/puestos/{num}/quitar', {
            params: { path: { ...path, num: v.accion.puesto }, query },
            body: { motivo: v.motivo, desde: null },
          }),
        )
      }
      const { columna, hueco } = v.accion
      return exigir(
        api.PUT('/api/tableros/{tablero_id}/linea/{fecha}/puestos/{num}', {
          params: { path: { ...path, num: Number(v.nombre) }, query },
          body: {
            ciclo_id: columna.ciclo_arriba_id || columna.ciclo_abajo_id,
            fila: hueco.fila,
            lado: hueco.lado,
            desde: null,
            motivo: v.motivo,
          },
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
          <p className="min-w-0 flex-1 text-body text-fg-muted">
            Toca un ciclo para renombrarlo o un hueco para colocar un puesto. Nada se borra: quitar una columna la
            cierra con fecha y sus puestos quedan listos para recolocarse.
          </p>
          <Boton variante="primario" disabled={agregar.isPending} onClick={() => agregar.mutate()}>
            <Plus aria-hidden />
            {agregar.isPending ? 'Añadiendo…' : 'Añadir columna'}
          </Boton>
        </div>
        {linea.sin_ubicar.length ? (
          <Aviso tono="advertencia" className="mt-3">
            {linea.sin_ubicar.length} {plural(linea.sin_ubicar.length, 'puesto', 'puestos')} sin sitio:{' '}
            {linea.sin_ubicar.join(', ')}. Toca un hueco para colocarlos.
          </Aviso>
        ) : null}
        {error ? (
          <Aviso tono="peligro" role="alert" className="mt-3">
            {error}
          </Aviso>
        ) : null}
      </Tarjeta>

      <Tarjeta className="overflow-hidden">
        <div className="min-w-0 overflow-x-auto p-4">
          <ul className="flex min-w-max gap-3">
            {linea.columnas.map((c) => (
              <li key={c.orden}>
                <ColumnaEditable columna={c} alTocar={setAccion} />
              </li>
            ))}
          </ul>
        </div>
        {linea.columnas.length ? null : (
          <p className="p-6 text-center text-body-lg text-fg-muted">
            La línea está vacía. Empieza añadiendo una columna.
          </p>
        )}
      </Tarjeta>

      <DialogoLinea
        accion={accion}
        sinUbicar={linea.sin_ubicar}
        guardando={aplicar.isPending}
        alCerrar={() => setAccion(null)}
        alGuardar={(nombre, motivo, conFecha) =>
          accion && aplicar.mutate({ accion, nombre, motivo, conFecha })
        }
      />
    </div>
  )
}

function ColumnaEditable({
  columna,
  alTocar,
}: {
  columna: ColumnaLinea
  alTocar: (a: Accion) => void
}) {
  const filas = [1, 2, 3]
  const casillaEn = (fila: number, lado: number) =>
    columna.casillas.find((c) => c.fila === fila && c.lado === lado)
  const huecoEn = (fila: number, lado: number) =>
    columna.libres.find((h) => h.fila === fila && h.lado === lado)

  const banda = (nombre: string, id: string, posicion: 'arriba' | 'abajo') =>
    id ? (
      <button
        type="button"
        onClick={() => alTocar({ tipo: 'renombrar', cicloId: id, nombre })}
        className={cn(
          'flex w-full items-center justify-center gap-1.5 bg-ciclo px-2 py-1 text-label font-semibold text-white tabular-nums hover:bg-ciclo/85',
          posicion === 'arriba' ? 'rounded-t-cell' : 'rounded-b-cell',
        )}
      >
        {nombre}
        <Pencil aria-hidden className="size-3" />
        <span className="sr-only">Renombrar el ciclo {nombre}</span>
      </button>
    ) : (
      <p
        className={cn(
          'bg-surface-muted px-2 py-1 text-center text-label text-fg-muted',
          posicion === 'arriba' ? 'rounded-t-cell' : 'rounded-b-cell',
        )}
      >
        sin ciclo
      </p>
    )

  return (
    <section aria-label={`Columna ${columna.ciclo_arriba || columna.orden}`} className="w-fit">
      {banda(columna.ciclo_arriba, columna.ciclo_arriba_id, 'arriba')}
      <div className="flex flex-col gap-px border-x border-line-control bg-line-control/40 p-px">
        {filas.map((fila) => (
          <div key={fila} className="flex gap-px">
            {[1, 2].map((lado) => {
              const casilla = casillaEn(fila, lado)
              const hueco = huecoEn(fila, lado)
              const contenido = casilla ? (
                <button
                  type="button"
                  onClick={() => alTocar({ tipo: 'quitar', puesto: casilla.puesto })}
                  className="flex h-9 w-20 items-center justify-center gap-1.5 bg-puesto-linea text-cell font-semibold text-fg tabular-nums hover:bg-puesto-linea/80"
                >
                  {casilla.puesto}
                  <X aria-hidden className="size-3.5" />
                  <span className="sr-only">
                    Quitar el puesto {casilla.puesto} de la línea, {casilla.puesto_descripcion}
                  </span>
                </button>
              ) : hueco ? (
                <button
                  type="button"
                  onClick={() => alTocar({ tipo: 'colocar', columna, hueco })}
                  className="flex h-9 w-20 items-center justify-center border border-dashed border-line-control bg-surface text-label text-fg-muted hover:border-primary hover:text-fg"
                >
                  <Plus aria-hidden className="size-4" />
                  <span className="sr-only">
                    Colocar un puesto en la fila {fila}, {hueco.lado_nombre.toLocaleLowerCase('es-MX')}
                  </span>
                </button>
              ) : (
                <span aria-hidden className="h-9 w-20 bg-surface" />
              )
              return lado === 1 ? (
                <span key={lado} className="contents">
                  {contenido}
                  <span aria-hidden className="w-6 border-x border-dashed border-line-control bg-surface-muted" />
                </span>
              ) : (
                <span key={lado} className="contents">
                  {contenido}
                </span>
              )
            })}
          </div>
        ))}
      </div>
      {banda(columna.ciclo_abajo, columna.ciclo_abajo_id, 'abajo')}
      <div className="mt-1 flex justify-center">
        <Boton
          variante="fantasma"
          tamano="sm"
          onClick={() =>
            alTocar({
              tipo: 'retirarColumna',
              orden: columna.orden,
              nombre: columna.ciclo_arriba || `columna ${columna.orden}`,
            })
          }
        >
          <Trash2 aria-hidden />
          Retirar
        </Boton>
      </div>
    </section>
  )
}

type PropsDialogo = {
  accion: Accion | null
  sinUbicar: number[]
  guardando: boolean
  alCerrar: () => void
  alGuardar: (nombre: string, motivo: string, conFecha: boolean) => void
}

function DialogoLinea(props: PropsDialogo) {
  return (
    <Dialogo.Raiz
      open={props.accion !== null}
      onOpenChange={(abierto) => {
        if (!abierto) props.alCerrar()
      }}
    >
      <Dialogo.Contenido>{props.accion ? <CuerpoLinea {...props} /> : null}</Dialogo.Contenido>
    </Dialogo.Raiz>
  )
}

function CuerpoLinea({ accion, sinUbicar, guardando, alCerrar, alGuardar }: PropsDialogo) {
  const a = accion as Accion
  const formulario = useRef<HTMLFormElement>(null)
  const autoFoco = useAutoFoco()
  const [nombre, setNombre] = useState(a.tipo === 'renombrar' ? a.nombre : String(sinUbicar[0] ?? ''))
  const [motivo, setMotivo] = useState('')
  const [conFecha, setConFecha] = useState(false)
  const [error, setError] = useState('')

  const pideMotivo = a.tipo === 'retirarColumna'

  function enviar(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    if (pideMotivo && motivo.trim().length < 4) {
      setError('Escribe el motivo: queda en la bitácora, con tu nombre y la hora.')
      enfocarPrimerError(formulario.current)
      return
    }
    if (a.tipo === 'renombrar' && !nombre.trim()) {
      setError('Escribe el nombre nuevo del ciclo.')
      enfocarPrimerError(formulario.current)
      return
    }
    if (a.tipo === 'colocar' && !nombre) {
      setError('Elige el puesto que va en esa casilla.')
      enfocarPrimerError(formulario.current)
      return
    }
    alGuardar(nombre.trim(), motivo.trim(), conFecha)
  }

  const titulos: Record<Accion['tipo'], string> = {
    renombrar: `Ciclo ${a.tipo === 'renombrar' ? a.nombre : ''}`,
    retirarColumna: `Retirar la columna ${a.tipo === 'retirarColumna' ? a.nombre : ''}`,
    colocar: 'Colocar un puesto',
    quitar: `Quitar el puesto ${a.tipo === 'quitar' ? a.puesto : ''} de la línea`,
  }

  return (
    <>
      <Dialogo.Titulo>{titulos[a.tipo]}</Dialogo.Titulo>
      <Dialogo.Descripcion>
        {a.tipo === 'renombrar'
          ? 'Si el ciclo cambió de nombre de verdad, pon la fecha y los meses anteriores conservan el viejo. Si fue un error al escribirlo, déjala sin marcar.'
          : a.tipo === 'retirarColumna'
            ? 'Se retira el coche entero: sus dos ciclos y los puestos que tuviera colocados. No se borra nada, y esos puestos quedan sin sitio para recolocarse donde toque.'
            : a.tipo === 'colocar'
              ? 'Solo aparecen los puestos que todavía no tienen sitio en la línea.'
              : 'El puesto sale del mapa de la línea, pero sigue siendo un puesto del tablero y se puede volver a colocar.'}
      </Dialogo.Descripcion>
      <form ref={formulario} noValidate onSubmit={enviar} className="mt-6 flex flex-col gap-5">
        {a.tipo === 'renombrar' ? (
          <>
            <Campo
              etiqueta="Nombre del ciclo"
              autoComplete="off"
              autoFocus={autoFoco}
              maxLength={20}
              value={nombre}
              onChange={(e) => {
                setNombre(e.currentTarget.value)
                setError('')
              }}
              error={error || null}
            />
            <CasillaUI marcada={conFecha} alCambiar={setConFecha}>
              Cambió de nombre a partir de hoy
            </CasillaUI>
          </>
        ) : null}

        {a.tipo === 'colocar' ? (
          <label className="flex flex-col gap-1.5">
            <span className="text-label font-normal text-fg-muted">Puesto</span>
            <select
              value={nombre}
              autoFocus={autoFoco}
              onChange={(e) => {
                setNombre(e.currentTarget.value)
                setError('')
              }}
              className={estiloEntrada}
            >
              {sinUbicar.length ? null : <option value="">No queda ningún puesto sin sitio</option>}
              {sinUbicar.map((n) => (
                <option key={n} value={n}>
                  Puesto {n}
                </option>
              ))}
            </select>
          </label>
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
