import { type ErrorComponentProps, Link, useRouter } from '@tanstack/react-router'
import type { ReactNode } from 'react'
import { esErrorApi } from '@/api/cliente'
import { Boton, estiloBoton } from '@/ui/boton'
import { Esqueleto } from '@/ui/esqueleto'
import { MarcaApp } from '@/ui/marca-app'
import { Tarjeta } from '@/ui/tarjeta'

function Pantalla({ titulo, children }: { titulo: string; children: ReactNode }) {
  return (
    <main id="contenido" tabIndex={-1} className="flex min-h-dvh flex-col items-center justify-center gap-6 px-4 py-10">
      <MarcaApp />
      <Tarjeta className="w-full max-w-lg p-8">
        <h1 className="text-title">{titulo}</h1>
        {children}
      </Tarjeta>
    </main>
  )
}

/** Algo falló al cargar una ruta: se dice qué y se ofrece una salida. */
export function ErrorDeRuta({ error }: ErrorComponentProps) {
  const router = useRouter()
  const noEsTuyo = esErrorApi(error) && error.estado === 404
  const mensaje = esErrorApi(error)
    ? error.message
    : 'Algo no salió bien al mostrar esta pantalla. Vuelve a intentarlo; si sigue pasando, avisa a TI.'

  return (
    <Pantalla titulo={noEsTuyo ? 'Tablero no disponible' : 'No se pudo cargar'}>
      <p className="mt-2 text-body-lg text-fg-muted">{mensaje}</p>
      <div className="mt-6 flex flex-wrap gap-3">
        {noEsTuyo ? null : (
          <Boton variante="primario" onClick={() => void router.invalidate()}>
            Reintentar
          </Boton>
        )}
        <Link to="/tableros" className={estiloBoton({ variante: noEsTuyo ? 'primario' : 'secundario' })}>
          Ir a mis tableros
        </Link>
      </div>
    </Pantalla>
  )
}

export function NoEncontrada() {
  return (
    <Pantalla titulo="Esta página no existe">
      <p className="mt-2 text-body-lg text-fg-muted">
        Revisa la dirección o vuelve a tus tableros. Si llegaste desde un enlace, puede que esté incompleto.
      </p>
      <div className="mt-6">
        <Link to="/tableros" className={estiloBoton({ variante: 'primario' })}>
          Ir a mis tableros
        </Link>
      </div>
    </Pantalla>
  )
}

export function Cargando() {
  return (
    <div role="status" className="flex flex-col gap-4 p-6">
      <span className="sr-only">Cargando…</span>
      <Esqueleto className="h-24 w-full" />
      <Esqueleto className="h-64 w-full" />
    </div>
  )
}
