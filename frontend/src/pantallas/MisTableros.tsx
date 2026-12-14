import { useSuspenseQuery } from '@tanstack/react-query'
import { getRouteApi, Link } from '@tanstack/react-router'
import { ArrowRight, Gauge, Search } from 'lucide-react'
import { useDeferredValue, useState } from 'react'
import type { Tablero } from '@/api/cliente'
import { consultaTableros } from '@/api/consultas'
import { cn } from '@/lib/cn'
import { plural, titulo } from '@/lib/texto'
import { agruparTableros, type GrupoDeTableros } from '@/tablero/agrupar'
import { MenuUsuario } from '@/sesion/MenuUsuario'
import { estiloBoton } from '@/ui/boton'
import { estiloEntrada } from '@/ui/campo'
import { Insignia } from '@/ui/insignia'
import { MarcaApp } from '@/ui/marca-app'

const ruta = getRouteApi('/tableros')

/** A partir de cuántos tableros vale la pena el buscador: un GS tiene uno. */
const CON_BUSCADOR = 7

function coincide(t: Tablero, filtro: string): boolean {
  const texto = `${t.grupo} ${t.regla} ${t.banda} ${t.gs} ${t.gl} ${t.cc} ${t.uo}`.toLocaleLowerCase('es-MX')
  return filtro
    .toLocaleLowerCase('es-MX')
    .split(/\s+/)
    .every((palabra) => texto.includes(palabra))
}

export function MisTableros() {
  const { usuario } = ruta.useRouteContext()
  const { data: tableros } = useSuspenseQuery(consultaTableros)
  const [filtro, setFiltro] = useState('')
  const filtroDiferido = useDeferredValue(filtro.trim())
  const visibles = filtroDiferido ? tableros.filter((t) => coincide(t, filtroDiferido)) : tableros

  return (
    <div className="min-h-dvh">
      <header className="border-b border-line bg-surface">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
          <MarcaApp />
          <MenuUsuario usuario={usuario} />
        </div>
      </header>

      <main id="contenido" tabIndex={-1} className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1 className="text-title">Hola, {titulo(usuario.nombre)}</h1>
            <p className="mt-1 text-body-lg text-fg-muted">
              {tableros.length
                ? `${tableros.length} ${plural(tableros.length, 'tablero', 'tableros')} a tu cargo. Elige cuál abrir.`
                : 'No tienes tableros asignados. Avisa a tu líder de grupo.'}
            </p>
          </div>
          {/* El tablero de control es la pantalla con la que un líder empieza
              el día: desde aquí se llega, no solo desde el menú de la cuenta. */}
          {tableros.length ? (
            <Link
              to="/control"
              search={{}}
              className={cn(estiloBoton({ variante: 'secundario' }), tableros.length >= CON_BUSCADOR ? '' : 'sm:ml-auto')}
            >
              <Gauge aria-hidden />
              Tablero de control
            </Link>
          ) : null}
          {tableros.length >= CON_BUSCADOR ? (
            <label className="relative w-full sm:w-80">
              <span className="sr-only">Buscar tablero</span>
              <Search aria-hidden className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-fg-muted" />
              <input
                type="search"
                value={filtro}
                onChange={(e) => setFiltro(e.currentTarget.value)}
                placeholder="Grupo, regla, portavoz…"
                autoComplete="off"
                spellCheck={false}
                className={cn(estiloEntrada, 'pl-9')}
              />
            </label>
          ) : null}
        </div>

        {visibles.length ? (
          <div className="mt-6 flex flex-col gap-8">
            {agruparTableros(visibles).map((c) => (
              <section key={c.cc} aria-labelledby={`cc-${c.cc}`}>
                <h2 id={`cc-${c.cc}`} className="flex flex-wrap items-baseline gap-x-2 px-1 text-label text-fg-muted">
                  <span className="tracking-[0.08em] uppercase">Centro de costos</span>
                  <span className="text-body font-semibold text-fg tabular-nums" translate="no">
                    {c.cc}
                  </span>
                  {c.uo ? <span translate="no">{c.uo}</span> : null}
                </h2>
                <ul className="mt-2 grid grid-cols-[minmax(0,1fr)] gap-3 lg:grid-cols-2">
                  {c.grupos.map((g) => (
                    <li key={g.grupo}>
                      <TarjetaGrupo grupo={g} />
                    </li>
                  ))}
                </ul>
              </section>
            ))}
          </div>
        ) : tableros.length ? (
          <p className="mt-10 text-center text-body-lg text-fg-muted" role="status">
            Ningún tablero coincide con «{filtro}».
          </p>
        ) : null}
      </main>
    </div>
  )
}

/**
 * Un grupo con sus turnos lado a lado. Cada turno es un tablero y un enlace;
 * el grupo, el GL y la banda se dicen una vez, no en cada tarjeta.
 */
function TarjetaGrupo({ grupo: g }: { grupo: GrupoDeTableros }) {
  return (
    <div className="flex h-full flex-col rounded-card border border-line bg-surface p-4 shadow-card sm:p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <h3 className="flex items-baseline gap-2">
          <span className="text-label font-normal text-fg-muted">Grupo</span>
          <span className="text-title tabular-nums">{g.grupo}</span>
        </h3>
        <p className="text-body text-fg-muted">{g.gl ? `GL ${titulo(g.gl)}` : 'Sin GL'}</p>
      </div>
      {g.banda ? <p className="text-body text-fg-muted">{g.banda}</p> : null}
      <ul className="mt-3 grid grid-cols-[repeat(auto-fill,minmax(9rem,1fr))] gap-2">
        {g.tableros.map((t) => (
          <li key={t.tablero_id}>
            <Turno tablero={t} />
          </li>
        ))}
      </ul>
    </div>
  )
}

function Turno({ tablero: t }: { tablero: Tablero }) {
  return (
    <Link
      to="/t/$tableroId"
      params={{ tableroId: t.tablero_id }}
      // Empieza por lo que se ve (regla y portavoz) y añade el grupo, que en la
      // pantalla solo lo dice el encabezado de la tarjeta (WCAG 2.5.3).
      aria-label={`${t.regla} Portavoz ${t.gs ? titulo(t.gs) : 'Sin portavoz'}, grupo ${t.grupo}`}
      className={cn(
        'group flex h-full flex-col gap-2 rounded-control border border-line-control bg-surface p-3 transition-colors duration-150 hover:border-primary hover:bg-surface-muted',
        !t.activo && 'bg-surface-muted',
      )}
    >
      <span className="flex items-center justify-between gap-2">
        <Insignia tono="borde" translate="no">
          {t.regla}
        </Insignia>
        <ArrowRight
          aria-hidden
          className="size-4 text-fg-muted transition-transform duration-150 group-hover:translate-x-0.5 group-hover:text-fg"
        />
      </span>
      <span className="min-w-0 text-body">
        <span className="block text-label font-normal text-fg-muted">Portavoz</span>
        {/* Parte en renglones, no se recorta: un nombre a medias es un dato
            equivocado, y en esta tarjeta es lo único que distingue un turno. */}
        <span className="block break-words">{t.gs ? titulo(t.gs) : 'Sin portavoz'}</span>
      </span>
      {t.activo ? null : <Insignia tono="advertencia">Dado de baja</Insignia>}
    </Link>
  )
}
