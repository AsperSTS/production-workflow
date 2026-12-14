import { useMutation } from '@tanstack/react-query'
import { getRouteApi, useRouter } from '@tanstack/react-router'
import { type FormEvent, useRef, useState } from 'react'
import { api, exigir } from '@/api/cliente'
import { enfocarPrimerError } from '@/lib/formulario'
import { useAutoFoco } from '@/lib/medios'
import { useFijarUsuario } from '@/sesion/sesion'
import { Aviso } from '@/ui/aviso'
import { Boton } from '@/ui/boton'
import { Campo } from '@/ui/campo'
import { MarcaApp } from '@/ui/marca-app'
import { Tarjeta } from '@/ui/tarjeta'

const ruta = getRouteApi('/entrar')

const RE_NC = /^\d{1,10}$/
const RE_PIN = /^\d{4,12}$/

/**
 * Número de control y PIN. Nadie queda preseleccionado y no hay lista de
 * nombres: en la web, esa lista sería un directorio de la plantilla abierto a
 * cualquiera que llegue a esta página.
 */
export function Entrar() {
  const { volver } = ruta.useSearch()
  const router = useRouter()
  const fijarUsuario = useFijarUsuario()
  const [nc, setNc] = useState('')
  const [pin, setPin] = useState('')
  const [errores, setErrores] = useState<{ nc?: string; pin?: string }>({})
  const formulario = useRef<HTMLFormElement>(null)
  const autoFoco = useAutoFoco()

  const entrar = useMutation({
    mutationFn: (datos: { nc: string; pin: string }) => exigir(api.POST('/api/sesion', { body: datos })),
    onSuccess: async (usuario) => {
      fijarUsuario(usuario, true)
      if (usuario.pin_temporal) await router.navigate({ to: '/cambiar-pin', search: { volver } })
      else if (volver) router.history.push(volver)
      else await router.navigate({ to: '/' })
    },
    onError: () => setPin(''),
  })

  function enviar(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const n = nc.trim()
    const p = pin.trim()
    const nuevos = {
      nc: RE_NC.test(n) ? undefined : 'Escribe tu número de control, solo con números.',
      pin: RE_PIN.test(p) ? undefined : 'El PIN son de 4 a 12 números.',
    }
    setErrores(nuevos)
    if (nuevos.nc || nuevos.pin) {
      enfocarPrimerError(formulario.current)
      return
    }
    entrar.mutate({ nc: n, pin: p })
  }

  return (
    <main
      id="contenido"
      tabIndex={-1}
      className="mx-auto grid min-h-dvh w-full max-w-6xl items-center gap-12 px-4 py-10 sm:px-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,28rem)]"
    >
      <section className="flex flex-col gap-8">
        <MarcaApp />
        <div className="hidden flex-col gap-8 lg:flex">
          <div>
            <p className="text-label tracking-[0.08em] text-fg-muted uppercase">Planta Planta Demo · Montaje</p>
            <h1 className="mt-3 max-w-xl text-display">El tablero de tu grupo, al día y en un solo lugar.</h1>
            <p className="mt-4 max-w-lg text-body-lg text-fg-muted">
              La misma hoja M/G-4M42 que ya conoces: asistencia por cuadrante, matriz de habilidades y los formatos del
              turno. Lo que se captura queda firmado y no se puede reescribir.
            </p>
          </div>
          <CuboEjemplo />
          <ol className="grid max-w-xl grid-cols-3 gap-4 text-body">
            {[
              ['1', 'Entra con tu número de control y tu PIN'],
              ['2', 'Abre el tablero de tu grupo'],
              ['3', 'Toca un cuadrante y marca'],
            ].map(([n, texto]) => (
              <li key={n} className="flex flex-col gap-2">
                <span className="flex size-7 items-center justify-center rounded-full border border-line-control text-label">
                  {n}
                </span>
                <span className="text-fg-muted">{texto}</span>
              </li>
            ))}
          </ol>
        </div>
      </section>

      <Tarjeta className="w-full p-6 sm:p-8">
        <h2 className="text-title">Entrar</h2>
        <p className="mt-1 text-body-lg text-fg-muted">Lo que captures queda registrado a tu nombre.</p>

        <form ref={formulario} noValidate onSubmit={enviar} className="mt-6 flex flex-col gap-5">
          <Campo
            etiqueta="Número de control"
            name="nc"
            inputMode="numeric"
            autoComplete="username"
            maxLength={10}
            autoFocus={autoFoco}
            value={nc}
            onChange={(e) => setNc(e.currentTarget.value)}
            error={errores.nc}
          />
          <Campo
            etiqueta="PIN"
            name="pin"
            type="password"
            inputMode="numeric"
            autoComplete="current-password"
            maxLength={12}
            value={pin}
            onChange={(e) => setPin(e.currentTarget.value)}
            ayuda="La primera vez: los últimos 4 dígitos de tu número de control."
            error={errores.pin}
          />
          {entrar.error ? (
            <Aviso tono="peligro" role="alert">
              {entrar.error.message}
            </Aviso>
          ) : null}
          <Boton type="submit" variante="primario" tamano="lg" disabled={entrar.isPending}>
            {entrar.isPending ? 'Entrando…' : 'Entrar'}
          </Boton>
        </form>

        <p className="mt-6 border-t border-line pt-5 text-body text-fg-muted">
          ¿Olvidaste tu PIN? Pide a tu líder de grupo que lo reinicie.
        </p>
      </Tarjeta>
    </main>
  )
}

/** Un cubo de muestra con los colores reales del formato: el dato es lo único a color. */
function CuboEjemplo() {
  const cuadrantes = [
    { q: 1, codigo: 'PV', clase: 'bg-m-portavoz', col: 'col-start-1 row-start-1' },
    { q: 2, codigo: '5', clase: 'bg-white', col: 'col-start-2 row-start-1' },
    { q: 3, codigo: 'E9', clase: 'bg-m-entrenamiento', col: 'col-start-2 row-start-2' },
    { q: 4, codigo: 'A', clase: 'bg-m-ausente', col: 'col-start-1 row-start-2' },
  ]
  return (
    <figure className="flex items-center gap-6">
      <div aria-hidden className="grid grid-cols-2 grid-rows-2 gap-px rounded-cell border border-line-control bg-line-control">
        {cuadrantes.map((c) => (
          <span
            key={c.q}
            className={`${c.clase} ${c.col} flex h-14 w-20 flex-col items-center justify-center text-cell`}
            translate="no"
          >
            {c.codigo}
            <span className="text-label font-normal text-fg-muted">C{c.q}</span>
          </span>
        ))}
      </div>
      <figcaption className="max-w-56 text-body text-fg-muted">
        Cada día es un cubo de cuatro cuadrantes, en el sentido de las manecillas del reloj, igual que la rotación del
        turno.
      </figcaption>
    </figure>
  )
}
