import { useMutation } from '@tanstack/react-query'
import { getRouteApi, useRouter } from '@tanstack/react-router'
import { type FormEvent, useRef, useState } from 'react'
import { api, exigir } from '@/api/cliente'
import { enfocarPrimerError } from '@/lib/formulario'
import { useAutoFoco } from '@/lib/medios'
import { titulo } from '@/lib/texto'
import { useFijarUsuario, useSalir } from '@/sesion/sesion'
import { Aviso } from '@/ui/aviso'
import { Boton } from '@/ui/boton'
import { Campo } from '@/ui/campo'
import { MarcaApp } from '@/ui/marca-app'
import { Tarjeta } from '@/ui/tarjeta'

const ruta = getRouteApi('/cambiar-pin')
const RE_PIN = /^\d{4,12}$/

type Errores = { actual?: string; nuevo?: string; repetido?: string }

/**
 * Cambiar el PIN. Con el PIN inicial es obligatorio: son los últimos 4 dígitos
 * del número de control, y cualquiera que lo sepa podría capturar a tu nombre.
 */
export function CambiarPin() {
  const { volver } = ruta.useSearch()
  const { usuario } = ruta.useRouteContext()
  const router = useRouter()
  const fijarUsuario = useFijarUsuario()
  const salir = useSalir()
  // Se decide al entrar: después de cambiarlo, el usuario ya no es temporal.
  const [obligatorio] = useState(usuario.pin_temporal)
  const [actual, setActual] = useState('')
  const [nuevo, setNuevo] = useState('')
  const [repetido, setRepetido] = useState('')
  const [errores, setErrores] = useState<Errores>({})
  const formulario = useRef<HTMLFormElement>(null)
  const autoFoco = useAutoFoco()

  const cambiar = useMutation({
    mutationFn: (datos: { pin_actual: string; pin_nuevo: string }) =>
      exigir(api.POST('/api/sesion/pin', { body: datos })),
    onSuccess: async (u) => {
      fijarUsuario(u, false)
      if (volver && !volver.startsWith('/cambiar-pin')) router.history.push(volver)
      else await router.navigate({ to: '/' })
    },
    onError: () => setActual(''),
  })

  function enviar(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const nuevos: Errores = {}
    if (!RE_PIN.test(actual)) nuevos.actual = 'Escribe tu PIN actual.'
    if (!RE_PIN.test(nuevo)) nuevos.nuevo = 'El PIN nuevo son de 4 a 12 números.'
    else if (usuario.nc.endsWith(nuevo)) nuevos.nuevo = 'No puede ser el final de tu número de control.'
    else if (nuevo === actual) nuevos.nuevo = 'Tiene que ser distinto del PIN actual.'
    if (!nuevos.nuevo && repetido !== nuevo) nuevos.repetido = 'No coincide con el PIN nuevo.'
    setErrores(nuevos)
    if (Object.keys(nuevos).length) {
      enfocarPrimerError(formulario.current)
      return
    }
    cambiar.mutate({ pin_actual: actual, pin_nuevo: nuevo })
  }

  return (
    <main id="contenido" tabIndex={-1} className="flex min-h-dvh flex-col items-center justify-center gap-6 px-4 py-10">
      <MarcaApp />
      <Tarjeta className="w-full max-w-md p-6 sm:p-8">
        <h1 className="text-title">{obligatorio ? 'Cambia tu PIN inicial' : 'Cambiar mi PIN'}</h1>
        <p className="mt-2 text-body-lg text-fg-muted">
          {obligatorio
            ? `${titulo(usuario.nombre)}, tu PIN actual son los últimos 4 dígitos de tu número de control. Cualquiera que lo sepa podría capturar a tu nombre, así que antes de seguir elige uno nuevo.`
            : 'Necesitas tu PIN actual. El nuevo sirve desde este momento en cualquier computadora.'}
        </p>

        <form ref={formulario} noValidate onSubmit={enviar} className="mt-6 flex flex-col gap-5">
          <Campo
            etiqueta="PIN actual"
            type="password"
            inputMode="numeric"
            autoComplete="current-password"
            maxLength={12}
            autoFocus={autoFoco}
            value={actual}
            onChange={(e) => setActual(e.currentTarget.value)}
            error={errores.actual}
          />
          <Campo
            etiqueta="PIN nuevo"
            type="password"
            inputMode="numeric"
            autoComplete="new-password"
            maxLength={12}
            value={nuevo}
            onChange={(e) => setNuevo(e.currentTarget.value)}
            ayuda="De 4 a 12 números. Que no sea tu fecha de nacimiento ni el final de tu número de control."
            error={errores.nuevo}
          />
          <Campo
            etiqueta="Repite el PIN nuevo"
            type="password"
            inputMode="numeric"
            autoComplete="new-password"
            maxLength={12}
            value={repetido}
            onChange={(e) => setRepetido(e.currentTarget.value)}
            error={errores.repetido}
          />
          {cambiar.error ? (
            <Aviso tono="peligro" role="alert">
              {cambiar.error.message}
            </Aviso>
          ) : null}
          <div className="flex flex-col-reverse gap-3 sm:flex-row sm:justify-end">
            {obligatorio ? (
              <Boton variante="fantasma" onClick={() => salir.mutate()} disabled={salir.isPending}>
                Cerrar sesión
              </Boton>
            ) : (
              <Boton variante="fantasma" onClick={() => router.history.push(volver ?? '/tableros')}>
                Cancelar
              </Boton>
            )}
            <Boton type="submit" variante="primario" disabled={cambiar.isPending}>
              {cambiar.isPending ? 'Guardando…' : 'Guardar PIN nuevo'}
            </Boton>
          </div>
        </form>
      </Tarjeta>
    </main>
  )
}
