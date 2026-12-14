import { Tabs } from '@base-ui/react/tabs'
import { useMutation, useQueryClient, useSuspenseQuery } from '@tanstack/react-query'
import { getRouteApi, Link } from '@tanstack/react-router'
import { Download, KeyRound, Plus, RotateCcw, UserMinus, UserPlus } from 'lucide-react'
import { type FormEvent, useRef, useState } from 'react'
import type { CuentaAdministrada, Cuentas, TableroAdministrado, TablerosAdministrados } from '@/api/cliente'
import { api, exigir } from '@/api/cliente'
import { claves, consultaAdminCuentas, consultaAdminTableros, consultaPlanta, consultaSesion } from '@/api/consultas'
import { cn } from '@/lib/cn'
import { enfocarPrimerError } from '@/lib/formulario'
import { useAutoFoco } from '@/lib/medios'
import { plural } from '@/lib/texto'
import { MenuUsuario } from '@/sesion/MenuUsuario'
import { Aviso } from '@/ui/aviso'
import { Boton, estiloBoton } from '@/ui/boton'
import { Campo, estiloEntrada } from '@/ui/campo'
import { Casilla } from '@/ui/casilla'
import { Dialogo } from '@/ui/dialogo'
import { Insignia } from '@/ui/insignia'
import { MarcaApp } from '@/ui/marca-app'
import { Tarjeta } from '@/ui/tarjeta'

const ruta = getRouteApi('/administracion')

const SECCIONES = [
  { valor: 'cuentas', texto: 'Cuentas' },
  { valor: 'tableros', texto: 'Tableros' },
  // Solo administración: lo de planta vale para los 154 tableros a la vez.
  { valor: 'planta', texto: 'Planta', soloAdmin: true },
]

/**
 * Panel de administración: cuentas, tableros y portavoces.
 *
 * La pantalla no decide quién puede qué —eso lo comprueba el núcleo en cada
 * operación—, pero sí evita ofrecer lo que va a ser un «no»: lo que no se
 * puede administrar sale sin botones, con su razón a la vista.
 *
 * Un PIN que se escribe aquí es siempre **provisional**: quien entra con él
 * tiene que cambiarlo antes de poder capturar, porque un PIN que eligió otra
 * persona es un PIN que otra persona conoce.
 */
export function Administracion() {
  const { seccion } = ruta.useSearch()
  const navegar = ruta.useNavigate()
  const { data: usuario } = useSuspenseQuery(consultaSesion)

  // La dirección acepta `planta` para que la pestaña no se rebote sola, pero
  // quién puede verla se decide aquí: a quien no lo es, la sección no le
  // existe y se queda en cuentas, no en una pestaña en blanco.
  const esAdmin = usuario?.rol === 'ADMIN'
  const activa = seccion === 'planta' && !esAdmin ? 'cuentas' : seccion

  return (
    <div className="min-h-dvh">
      <header className="border-b border-line bg-surface">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
          <Link to="/tableros" className="rounded-control" aria-label="Production Workflow: ir a mis tableros">
            <MarcaApp />
          </Link>
          {usuario ? <MenuUsuario usuario={usuario} /> : null}
        </div>
      </header>

      <main id="contenido" tabIndex={-1} className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
        <h1 className="text-title">Administración</h1>
        <p className="mt-1 text-body-lg text-fg-muted">
          Cuentas y tableros de la planta. Solo se administra hacia abajo en la jerarquía, nada se borra, y todo queda
          firmado en la bitácora.
        </p>

        <Tabs.Root
          value={activa}
          onValueChange={(v) => void navegar({ search: { seccion: String(v) }, replace: true })}
          className="mt-6"
        >
          <Tabs.List className="flex flex-wrap gap-1 rounded-[1.5rem] bg-surface-muted p-1">
            {SECCIONES.filter((s) => !s.soloAdmin || esAdmin).map((s) => (
              <Tabs.Tab
                key={s.valor}
                value={s.valor}
                className="rounded-full px-4 py-2 text-body font-medium text-fg-muted transition-colors duration-150 hover:text-fg aria-selected:bg-primary aria-selected:text-on-primary"
              >
                {s.texto}
              </Tabs.Tab>
            ))}
          </Tabs.List>

          <Tabs.Panel value="cuentas" className="mt-4 outline-none">
            <PanelCuentas />
          </Tabs.Panel>
          <Tabs.Panel value="tableros" className="mt-4 outline-none">
            <PanelTableros />
          </Tabs.Panel>
          {esAdmin ? (
            <Tabs.Panel value="planta" className="mt-4 outline-none">
              <PanelPlanta />
            </Tabs.Panel>
          ) : null}
        </Tabs.Root>
      </main>
    </div>
  )
}

/**
 * Lo que solo administración toca: horarios y catálogos de la planta.
 *
 * Un GL o un gerente administran su gente y sus tableros; esto vale para los
 * 154 a la vez, así que vive en su propia pestaña y solo la ve quien puede
 * cambiarlo.
 */
function PanelPlanta() {
  const { data: planta } = useSuspenseQuery(consultaPlanta)
  const { data: tableros } = useSuspenseQuery(consultaAdminTableros)
  const { data: cuentas } = useSuspenseQuery(consultaAdminCuentas)

  const porRol = new Map<string, number>()
  for (const c of cuentas.cuentas) {
    if (c.activo) porRol.set(c.rol, (porRol.get(c.rol) ?? 0) + 1)
  }

  return (
    <div className="flex flex-col gap-4">
      <Tarjeta className="p-4 sm:p-5">
        <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-2">
          <h2 className="text-subtitle">Horarios de turno</h2>
          <Link to="/planta" className="text-body font-medium underline">
            Abrir y cambiar los horarios
          </Link>
        </div>
        <p className="text-body text-fg-muted">
          Valen para toda la planta: el turno 1 es el mismo en los {tableros.tableros.length} tableros. De aquí salen
          los cuatro cuadrantes con los que se captura.
        </p>
        <ul className="mt-3 grid gap-3 sm:grid-cols-3">
          {planta.turnos.map((t) => (
            <li key={t.numero} className="rounded-control border border-line p-3">
              <p className="text-body font-medium">{t.nombre}</p>
              <p className="text-label font-normal text-fg-muted tabular-nums">
                {t.horario} · comida {t.horario_comida}
              </p>
              {t.incoherencias.length ? (
                <p className="mt-1 text-label font-normal text-warning">{t.incoherencias.length} aviso(s)</p>
              ) : null}
            </li>
          ))}
        </ul>
        <p className="mt-3 text-label font-normal text-fg-muted">
          Versión del estándar: <span translate="no">{planta.ksu}</span>
        </p>
      </Tarjeta>

      <Tarjeta className="p-4 sm:p-5">
        <h2 className="text-subtitle">Catálogos</h2>
        <p className="text-body text-fg-muted">
          El grupo, el centro de costos y la regla de trabajo son lo que relaciona un tablero con los demás y lo que
          decide qué ve cada cuenta.
        </p>
        <dl className="mt-3 grid gap-4 sm:grid-cols-3">
          <div>
            <dt className="text-label font-normal text-fg-muted">Centros de costo</dt>
            <dd className="text-title tabular-nums">{tableros.centros_de_costo.length}</dd>
            <dd className="mt-1 text-label font-normal text-fg-muted">
              {tableros.centros_de_costo.join(', ') || '—'}
            </dd>
          </div>
          <div>
            <dt className="text-label font-normal text-fg-muted">Reglas de trabajo</dt>
            <dd className="text-title tabular-nums">{tableros.reglas.length}</dd>
            <dd className="mt-1 text-label font-normal text-fg-muted" translate="no">
              {tableros.reglas.join(', ')}
            </dd>
          </div>
          <div>
            <dt className="text-label font-normal text-fg-muted">Tableros activos</dt>
            <dd className="text-title tabular-nums">{tableros.activos}</dd>
            <dd className="mt-1 text-label font-normal text-fg-muted">
              {tableros.huerfanos.length
                ? `${tableros.huerfanos.length} sin portavoz`
                : 'Todos con portavoz'}
            </dd>
          </div>
        </dl>
      </Tarjeta>

      <Tarjeta className="p-4 sm:p-5">
        <h2 className="text-subtitle">Cuentas activas por rol</h2>
        <dl className="mt-3 flex flex-wrap gap-x-8 gap-y-3">
          {[...porRol.entries()].map(([rol, n]) => (
            <div key={rol}>
              <dt className="text-label font-normal text-fg-muted">{rol}</dt>
              <dd className="text-title tabular-nums">{n}</dd>
            </div>
          ))}
        </dl>
        <p className="mt-3 text-body text-fg-muted">
          Las cuentas ADMIN vienen del entorno del servidor (<span translate="no">TABLEROS_ADMINS</span>) con el PIN ya
          cifrado, y no se crean ni se dan de baja desde aquí: si se pudieran, un error dejaría a la planta sin nadie
          capaz de arreglar nada.
        </p>
      </Tarjeta>
    </div>
  )
}

// ------------------------------------------------------------------- cuentas

type AccionCuenta =
  | { tipo: 'nueva' }
  | { tipo: 'baja'; cuenta: CuentaAdministrada }
  | { tipo: 'alta'; cuenta: CuentaAdministrada }
  | { tipo: 'alcance'; cuenta: CuentaAdministrada }
  | { tipo: 'pin'; cuenta: CuentaAdministrada }

function PanelCuentas() {
  const queryClient = useQueryClient()
  const { data } = useSuspenseQuery(consultaAdminCuentas)
  const { data: yo } = useSuspenseQuery(consultaSesion)
  const [accion, setAccion] = useState<AccionCuenta | null>(null)
  const [verBajas, setVerBajas] = useState(false)
  const [error, setError] = useState('')
  const [nota, setNota] = useState('')

  const bajas = data.cuentas.length - data.activas
  const visibles = verBajas ? data.cuentas : data.cuentas.filter((c) => c.activo)

  function recibir(nueva: Cuentas) {
    queryClient.setQueryData(claves.adminCuentas, nueva)
    setAccion(null)
    setError('')
  }

  const guardar = useMutation({
    mutationFn: (v: PeticionCuenta) => {
      const path = { nc: v.nc }
      if (v.accion === 'nueva') {
        return exigir(
          api.POST('/api/admin/cuentas', {
            body: {
              nc: v.nc,
              nombre: v.nombre,
              rol: v.rol as 'GS' | 'GL' | 'FAL',
              alcance: v.alcance,
              uo: '',
              cc: '',
              pin: v.pin,
            },
          }),
        )
      }
      if (v.accion === 'baja') {
        return exigir(
          api.PUT('/api/admin/cuentas/{nc}/baja', { params: { path }, body: { motivo: v.motivo } }),
        )
      }
      if (v.accion === 'alta') {
        return exigir(
          api.PUT('/api/admin/cuentas/{nc}/alta', { params: { path }, body: { motivo: v.motivo } }),
        )
      }
      return exigir(
        api.PUT('/api/admin/cuentas/{nc}/alcance', {
          params: { path },
          body: { alcance: v.alcance, motivo: v.motivo },
        }),
      )
    },
    onSuccess: recibir,
    onError: (e: Error) => setError(e.message),
  })

  // El reinicio va aparte: contesta 204 sin cuerpo, así que no hay lista que
  // recibir, y el aviso tiene que decir qué sigue.
  const reiniciar = useMutation({
    mutationFn: (v: { nc: string; pin: string }) =>
      exigir(api.PUT('/api/admin/cuentas/{nc}/pin', { params: { path: { nc: v.nc } }, body: { pin: v.pin } })),
    onSuccess: (_datos, v) => {
      const quien = data.cuentas.find((c) => c.nc === v.nc)
      setAccion(null)
      setError('')
      setNota(
        `PIN reiniciado para ${quien?.nombre ?? v.nc}. Dile el PIN en persona: al entrar, la aplicación le pedirá que lo cambie.`,
      )
    },
    onError: (e: Error) => setError(e.message),
  })

  return (
    <div className="flex flex-col gap-4">
      <Tarjeta className="p-4">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
          <p className="text-body text-fg-muted">
            {data.activas} {plural(data.activas, 'cuenta activa', 'cuentas activas')}
            {bajas ? ` · ${bajas} de baja` : ''}
          </p>
          <div className="flex flex-wrap items-center gap-3 sm:ml-auto">
            {bajas ? (
              <Casilla marcada={verBajas} alCambiar={setVerBajas}>
                {bajas === 1 ? 'Ver la baja' : `Ver las ${bajas} bajas`}
              </Casilla>
            ) : null}
            {/* Un enlace y no un botón: es una descarga normal con la cookie de
                la sesión, y así el navegador la guarda como cualquier archivo. */}
            <a href="/api/admin/inventario.csv" className={estiloBoton({ variante: 'secundario' })}>
              <Download aria-hidden />
              Inventario de accesos
            </a>
            <Boton variante="primario" disabled={!data.puedo_crear} onClick={() => setAccion({ tipo: 'nueva' })}>
              <UserPlus aria-hidden />
              Nueva cuenta
            </Boton>
          </div>
        </div>
        {nota ? (
          <Aviso tono="exito" role="status" className="mt-3">
            <div className="flex items-start justify-between gap-3">
              <p>{nota}</p>
              <button type="button" onClick={() => setNota('')} className="shrink-0 font-medium underline">
                Entendido
              </button>
            </div>
          </Aviso>
        ) : null}
        {error ? (
          <Aviso tono="peligro" role="alert" className="mt-3">
            {error}
          </Aviso>
        ) : null}
      </Tarjeta>

      <Tarjeta className="overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-body">
            <caption className="sr-only">Cuentas de la planta</caption>
            <thead>
              <tr className="text-label text-fg-muted">
                <th scope="col" className="border-b border-line px-3 py-2 text-left">
                  Nombre
                </th>
                <th scope="col" className="border-b border-line px-3 py-2 text-left">
                  N.º de control
                </th>
                <th scope="col" className="border-b border-line px-3 py-2 text-left">
                  Rol
                </th>
                <th scope="col" className="border-b border-line px-3 py-2 text-left">
                  A su cargo
                </th>
                <th scope="col" className="border-b border-line px-3 py-2 text-left">
                  Último acceso
                </th>
                <th scope="col" className="border-b border-line px-3 py-2" />
              </tr>
            </thead>
            <tbody>
              {visibles.map((c) => (
                <tr key={c.nc} className={cn('align-top', !c.activo && 'bg-surface-muted')}>
                  <td className="border-b border-line px-3 py-2">
                    <span className="block max-w-56 min-w-40">
                      {c.nombre}
                      {c.activo ? null : (
                        <span className="mt-1 block text-label font-normal text-fg-muted">
                          De baja{c.fecha_baja ? ` el ${c.fecha_baja}` : ''}
                          {c.motivo_baja ? `: ${c.motivo_baja}` : ''}
                        </span>
                      )}
                    </span>
                  </td>
                  <td className="border-b border-line px-3 py-2 tabular-nums">{c.nc}</td>
                  <td className="border-b border-line px-3 py-2">
                    <span className="block max-w-44 min-w-28">
                      {c.rol}
                      <span className="mt-0.5 block text-label font-normal text-fg-muted">{c.rol_texto}</span>
                    </span>
                  </td>
                  <td className="border-b border-line px-3 py-2">
                    <span className="block max-w-64 min-w-36 text-fg-muted">
                      {c.alcance.length ? c.alcance.join(', ') : '—'}
                    </span>
                  </td>
                  <td className="border-b border-line px-3 py-2">
                    <UltimoAcceso cuenta={c} />
                  </td>
                  <td className="border-b border-line px-3 py-2">
                    <div className="flex flex-wrap items-center justify-end gap-2">
                      {c.origen === 'incrustada' ? (
                        <Insignia tono="borde" title="Viene de la configuración del servidor">
                          Del servidor
                        </Insignia>
                      ) : null}
                      {c.administrable ? (
                        c.activo ? (
                          <>
                            <Boton variante="secundario" tamano="sm" onClick={() => setAccion({ tipo: 'alcance', cuenta: c })}>
                              A su cargo
                            </Boton>
                            <Boton variante="secundario" tamano="sm" onClick={() => setAccion({ tipo: 'pin', cuenta: c })}>
                              <KeyRound aria-hidden />
                              Reiniciar PIN
                            </Boton>
                            <Boton variante="fantasma" tamano="sm" onClick={() => setAccion({ tipo: 'baja', cuenta: c })}>
                              <UserMinus aria-hidden />
                              Dar de baja
                            </Boton>
                          </>
                        ) : (
                          <Boton variante="fantasma" tamano="sm" onClick={() => setAccion({ tipo: 'alta', cuenta: c })}>
                            <RotateCcw aria-hidden />
                            Reactivar
                          </Boton>
                        )
                      ) : c.origen === 'incrustada' ? null : (
                        // Nadie se administra a sí mismo, pero decirle «fuera de
                        // tu alcance» a alguien sobre su propia cuenta es falso.
                        <span className="text-label font-normal text-fg-muted">
                          {c.nc === yo?.nc ? 'Tu cuenta' : 'Fuera de tu alcance'}
                        </span>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Tarjeta>

      <DialogoCuenta
        accion={accion}
        roles={data.roles}
        guardando={guardar.isPending || reiniciar.isPending}
        alCerrar={() => setAccion(null)}
        alGuardar={(p) => (p.accion === 'pin' ? reiniciar.mutate({ nc: p.nc, pin: p.pin }) : guardar.mutate(p))}
      />
    </div>
  )
}

type PeticionCuenta = {
  accion: AccionCuenta['tipo']
  nc: string
  nombre: string
  rol: string
  alcance: string[]
  motivo: string
  pin: string
}

type PropsCuenta = {
  accion: AccionCuenta | null
  roles: { clave: string; texto: string }[]
  guardando: boolean
  alCerrar: () => void
  alGuardar: (peticion: PeticionCuenta) => void
}

function DialogoCuenta(props: PropsCuenta) {
  return (
    <Dialogo.Raiz
      open={props.accion !== null}
      onOpenChange={(abierto) => {
        if (!abierto) props.alCerrar()
      }}
    >
      <Dialogo.Contenido>{props.accion ? <CuerpoCuenta {...props} /> : null}</Dialogo.Contenido>
    </Dialogo.Raiz>
  )
}

const TITULOS: Record<AccionCuenta['tipo'], string> = {
  nueva: 'Nueva cuenta',
  baja: 'Dar de baja',
  alta: 'Reactivar la cuenta',
  alcance: 'Qué tiene a su cargo',
  pin: 'Reiniciar el PIN',
}

function CuerpoCuenta({ accion, roles, guardando, alCerrar, alGuardar }: PropsCuenta) {
  const a = accion as AccionCuenta
  const cuenta = 'cuenta' in a ? a.cuenta : null
  const formulario = useRef<HTMLFormElement>(null)
  const autoFoco = useAutoFoco()
  const [nc, setNc] = useState('')
  const [nombre, setNombre] = useState('')
  const [rol, setRol] = useState('GS')
  const [alcance, setAlcance] = useState((cuenta?.alcance ?? []).join(', '))
  const [motivo, setMotivo] = useState('')
  const [pin, setPin] = useState('')
  const [error, setError] = useState('')

  const pideMotivo = a.tipo === 'baja' || a.tipo === 'alta'

  function fallar(mensaje: string) {
    setError(mensaje)
    enfocarPrimerError(formulario.current)
  }

  function enviar(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const lista = alcance.split(',').map((x) => x.trim()).filter(Boolean)

    if (a.tipo === 'nueva') {
      if (!/^\d{4,6}$/.test(nc)) return fallar('El número de control son de 4 a 6 dígitos, sin letras.')
      if (nombre.trim().length < 5) return fallar('Escribe el nombre completo.')
      if (!lista.length) return fallar('Indica al menos un tablero, grupo o centro de costos.')
      if (!/^\d{4,12}$/.test(pin)) return fallar('El PIN provisional son de 4 a 12 dígitos.')
    }
    if (a.tipo === 'pin' && !/^\d{4,12}$/.test(pin)) {
      return fallar('El PIN provisional son de 4 a 12 dígitos.')
    }
    if (a.tipo === 'alcance' && !lista.length) {
      return fallar('Indica al menos un tablero, grupo o centro de costos.')
    }
    if (pideMotivo && motivo.trim().length < 4) {
      return fallar('Escribe el motivo: queda en la bitácora, con tu nombre y la hora.')
    }

    alGuardar({
      accion: a.tipo,
      nc: cuenta?.nc ?? nc,
      nombre: nombre.trim().toUpperCase(),
      rol,
      alcance: lista,
      motivo: motivo.trim(),
      pin,
    })
  }

  return (
    <>
      <Dialogo.Titulo>
        {TITULOS[a.tipo]}
        {cuenta ? ` · ${cuenta.nombre}` : ''}
      </Dialogo.Titulo>
      <Dialogo.Descripcion>
        {a.tipo === 'nueva'
          ? 'El PIN que pongas es provisional: al entrar, la aplicación le pedirá que lo cambie. Díselo en persona, nunca por escrito.'
          : a.tipo === 'pin'
            ? 'Para quien olvidó el suyo. Es provisional: al entrar tendrá que cambiarlo, porque un PIN que elegiste tú es un PIN que tú conoces.'
            : a.tipo === 'baja'
              ? 'Deja de poder entrar. No se borra: su nombre sigue resolviéndose en todo lo que capturó y sigue apareciendo en los reportes como inactivo.'
              : a.tipo === 'alta'
                ? 'Vuelve a poder entrar, con el alcance que tenía.'
                : 'Un GS lleva tableros; un líder, grupos; un gerente, centros de costos. Sepáralos con comas. Lo capturado antes no se toca.'}
      </Dialogo.Descripcion>
      <form ref={formulario} noValidate onSubmit={enviar} className="mt-6 flex flex-col gap-5">
        {a.tipo === 'nueva' ? (
          <>
            <div className="grid gap-5 sm:grid-cols-2">
              <Campo
                etiqueta="Número de control"
                inputMode="numeric"
                autoComplete="off"
                autoFocus={autoFoco}
                maxLength={6}
                value={nc}
                onChange={(e) => {
                  setNc(e.currentTarget.value.replace(/\D/g, ''))
                  setError('')
                }}
              />
              <label className="flex flex-col gap-1.5">
                <span className="text-label font-normal text-fg-muted">Rol</span>
                <select value={rol} onChange={(e) => setRol(e.currentTarget.value)} className={estiloEntrada}>
                  {roles.map((r) => (
                    <option key={r.clave} value={r.clave}>
                      {r.texto}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <Campo
              etiqueta="Nombre completo"
              autoComplete="off"
              maxLength={80}
              value={nombre}
              onChange={(e) => {
                setNombre(e.currentTarget.value)
                setError('')
              }}
            />
          </>
        ) : null}

        {a.tipo === 'nueva' || a.tipo === 'alcance' ? (
          <Campo
            etiqueta={rol === 'GS' || cuenta?.rol === 'GS' ? 'Tableros' : rol === 'GL' ? 'Grupos' : 'Centros de costos'}
            autoComplete="off"
            autoFocus={a.tipo === 'alcance' && autoFoco}
            maxLength={300}
            value={alcance}
            onChange={(e) => {
              setAlcance(e.currentTarget.value)
              setError('')
            }}
            ayuda="Separados por comas. Por ejemplo: 2110_RG3_3T, 2120_RG1_3T"
          />
        ) : null}

        {a.tipo === 'nueva' || a.tipo === 'pin' ? (
          <Campo
            etiqueta="PIN provisional"
            type="password"
            inputMode="numeric"
            autoComplete="new-password"
            autoFocus={a.tipo === 'pin' && autoFoco}
            maxLength={12}
            value={pin}
            onChange={(e) => {
              setPin(e.currentTarget.value.replace(/\D/g, ''))
              setError('')
            }}
            ayuda="De 4 a 12 dígitos. No queda escrito en ningún lado: se guarda cifrado."
          />
        ) : null}

        {a.tipo === 'alcance' || pideMotivo ? (
          <Campo
            etiqueta={pideMotivo ? 'Motivo' : 'Motivo (opcional)'}
            autoComplete="off"
            autoFocus={pideMotivo && autoFoco}
            maxLength={300}
            value={motivo}
            onChange={(e) => {
              setMotivo(e.currentTarget.value)
              setError('')
            }}
            ayuda="Queda en la bitácora junto al cambio."
          />
        ) : null}

        {error ? (
          <Aviso tono="peligro" role="alert">
            {error}
          </Aviso>
        ) : null}

        <div className="flex flex-col-reverse gap-3 sm:flex-row sm:justify-end">
          <Boton variante="fantasma" onClick={alCerrar}>
            Cancelar
          </Boton>
          <Boton type="submit" variante="primario" disabled={guardando}>
            {guardando ? 'Guardando…' : TITULOS[a.tipo]}
          </Boton>
        </div>
      </form>
    </>
  )
}

/** A partir de cuántos días sin entrar una cuenta activa se marca para revisar. */
const DIAS_INACTIVA = 90

/**
 * La columna de la revisión de accesos. Una cuenta activa que nadie usa es la
 * primera que hay que dar de baja; una que sigue con el PIN que le puso otra
 * persona, la primera a la que hay que avisar.
 */
function UltimoAcceso({ cuenta: c }: { cuenta: CuentaAdministrada }) {
  const dias = c.dias_sin_entrar
  const texto =
    dias === null || dias === undefined
      ? 'Nunca'
      : dias === 0
        ? 'Hoy'
        : dias === 1
          ? 'Ayer'
          : `Hace ${dias} días`
  const inactiva = c.activo && c.origen !== 'incrustada' && (dias === null || dias === undefined || dias >= DIAS_INACTIVA)
  return (
    <span className="flex min-w-28 flex-col items-start gap-1">
      <span className={cn('tabular-nums', inactiva ? 'text-fg' : 'text-fg-muted')}>{texto}</span>
      {inactiva && dias !== null && dias !== undefined ? (
        <Insignia tono="advertencia" title={`Más de ${DIAS_INACTIVA} días sin entrar: revisa si sigue haciendo falta`}>
          Revisar
        </Insignia>
      ) : null}
      {c.activo && c.pin_provisional ? (
        <Insignia tono="borde" title="Todavía no cambia el PIN que le pusieron">
          PIN provisional
        </Insignia>
      ) : null}
    </span>
  )
}

// ------------------------------------------------------------------ tableros

type AccionTablero =
  | { tipo: 'nuevo' }
  | { tipo: 'portavoz'; tablero: TableroAdministrado }
  | { tipo: 'baja'; tablero: TableroAdministrado }
  | { tipo: 'alta'; tablero: TableroAdministrado }

function PanelTableros() {
  const queryClient = useQueryClient()
  const { data } = useSuspenseQuery(consultaAdminTableros)
  const [accion, setAccion] = useState<AccionTablero | null>(null)
  const [verBajas, setVerBajas] = useState(false)
  const [error, setError] = useState('')

  const bajas = data.tableros.length - data.activos
  const visibles = verBajas ? data.tableros : data.tableros.filter((t) => t.activo)

  const guardar = useMutation({
    mutationFn: (v: PeticionTablero) => {
      const path = { tablero_id: v.tablero_id }
      if (v.accion === 'nuevo') {
        return exigir(
          api.POST('/api/admin/tableros', {
            body: { grupo: v.grupo, regla: v.regla, cc: v.cc, uo: '', banda: v.banda, gl: '' },
          }),
        )
      }
      if (v.accion === 'portavoz') {
        return exigir(
          api.PUT('/api/admin/tableros/{tablero_id}/portavoz', {
            params: { path },
            body: { nc: v.nc, motivo: v.motivo, anterior_a_comodin: v.anterior_a_comodin },
          }),
        )
      }
      const camino =
        v.accion === 'baja'
          ? ('/api/admin/tableros/{tablero_id}/baja' as const)
          : ('/api/admin/tableros/{tablero_id}/alta' as const)
      return exigir(api.PUT(camino, { params: { path }, body: { motivo: v.motivo } }))
    },
    onSuccess: (nueva: TablerosAdministrados) => {
      queryClient.setQueryData(claves.adminTableros, nueva)
      void queryClient.invalidateQueries({ queryKey: claves.tableros })
      setAccion(null)
      setError('')
    },
    onError: (e: Error) => setError(e.message),
  })

  return (
    <div className="flex flex-col gap-4">
      <Tarjeta className="p-4">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
          <p className="text-body text-fg-muted">
            {data.activos} {plural(data.activos, 'tablero activo', 'tableros activos')}
            {bajas ? ` · ${bajas} de baja` : ''}
          </p>
          <div className="flex flex-wrap items-center gap-3 sm:ml-auto">
            {bajas ? (
              <Casilla marcada={verBajas} alCambiar={setVerBajas}>
                {bajas === 1 ? 'Ver la baja' : `Ver las ${bajas} bajas`}
              </Casilla>
            ) : null}
            <Boton variante="primario" onClick={() => setAccion({ tipo: 'nuevo' })}>
              <Plus aria-hidden />
              Nuevo tablero
            </Boton>
          </div>
        </div>
        {data.huerfanos.length ? (
          <Aviso tono="advertencia" className="mt-3">
            {data.huerfanos.length} {plural(data.huerfanos.length, 'tablero', 'tableros')} sin portavoz que pueda
            entrar: {data.huerfanos.join(', ')}. Nadie captura ahí hasta que se le asigne uno.
          </Aviso>
        ) : null}
        {error ? (
          <Aviso tono="peligro" role="alert" className="mt-3">
            {error}
          </Aviso>
        ) : null}
      </Tarjeta>

      <Tarjeta className="overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-body">
            <caption className="sr-only">Tableros de la planta</caption>
            <thead>
              <tr className="text-label text-fg-muted">
                <th scope="col" className="border-b border-line px-3 py-2 text-left">
                  Tablero
                </th>
                <th scope="col" className="border-b border-line px-3 py-2 text-left">
                  Portavoz
                </th>
                <th scope="col" className="border-b border-line px-3 py-2 text-left">
                  Líder
                </th>
                <th scope="col" className="border-b border-line px-3 py-2 text-left">
                  CC
                </th>
                <th scope="col" className="border-b border-line px-3 py-2" />
              </tr>
            </thead>
            <tbody>
              {visibles.map((t) => (
                <tr key={t.tablero_id} className={cn('align-top', !t.activo && 'bg-surface-muted')}>
                  <td className="border-b border-line px-3 py-2">
                    <span className="block max-w-56 min-w-36">
                      <span className="font-medium tabular-nums">{t.grupo}</span>{' '}
                      <Insignia tono="borde" translate="no">
                        {t.regla}
                      </Insignia>
                      {t.banda ? (
                        <span className="mt-1 block text-label font-normal text-fg-muted">{t.banda}</span>
                      ) : null}
                    </span>
                  </td>
                  <td className="border-b border-line px-3 py-2">
                    <span className="block max-w-48 min-w-32">
                      {t.gs || <span className="text-danger">Sin portavoz</span>}
                      {/*
                        Quién es el portavoz se guarda en dos sitios: el tablero
                        (`gs_nc`) y el alcance de la cuenta, que es lo único que
                        deja entrar. Si el tablero nombra a alguien que no lo
                        tiene en su alcance, el nombre está pero nadie captura,
                        y eso hay que decirlo donde se ve, no solo contarlo
                        arriba. Volver a asignarlo lo arregla: `asignar_gs`
                        escribe los dos.
                      */}
                      {t.gs && data.huerfanos.includes(t.tablero_id) ? (
                        <span className="mt-1 block text-label font-normal text-danger">
                          Nombrado en el formato, pero no puede entrar. Vuelve a asignarlo.
                        </span>
                      ) : null}
                    </span>
                  </td>
                  <td className="border-b border-line px-3 py-2">
                    <span className="block max-w-48 min-w-32 text-fg-muted">{t.gl || '—'}</span>
                  </td>
                  <td className="border-b border-line px-3 py-2 tabular-nums">{t.cc || '—'}</td>
                  <td className="border-b border-line px-3 py-2">
                    <div className="flex flex-wrap items-center justify-end gap-2">
                      {t.activo ? (
                        <>
                          <Boton variante="secundario" tamano="sm" onClick={() => setAccion({ tipo: 'portavoz', tablero: t })}>
                            Portavoz
                          </Boton>
                          <Boton variante="fantasma" tamano="sm" onClick={() => setAccion({ tipo: 'baja', tablero: t })}>
                            Dar de baja
                          </Boton>
                        </>
                      ) : (
                        <Boton variante="fantasma" tamano="sm" onClick={() => setAccion({ tipo: 'alta', tablero: t })}>
                          <RotateCcw aria-hidden />
                          Reactivar
                        </Boton>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Tarjeta>

      <DialogoTablero
        accion={accion}
        reglas={data.reglas}
        centros={data.centros_de_costo}
        guardando={guardar.isPending}
        alCerrar={() => setAccion(null)}
        alGuardar={(p) => guardar.mutate(p)}
      />
    </div>
  )
}

type PeticionTablero = {
  accion: AccionTablero['tipo']
  tablero_id: string
  grupo: string
  regla: string
  cc: string
  banda: string
  nc: string
  motivo: string
  anterior_a_comodin: boolean
}

type PropsTablero = {
  accion: AccionTablero | null
  reglas: string[]
  centros: string[]
  guardando: boolean
  alCerrar: () => void
  alGuardar: (peticion: PeticionTablero) => void
}

function DialogoTablero(props: PropsTablero) {
  return (
    <Dialogo.Raiz
      open={props.accion !== null}
      onOpenChange={(abierto) => {
        if (!abierto) props.alCerrar()
      }}
    >
      <Dialogo.Contenido>{props.accion ? <CuerpoTablero {...props} /> : null}</Dialogo.Contenido>
    </Dialogo.Raiz>
  )
}

function CuerpoTablero({ accion, reglas, centros, guardando, alCerrar, alGuardar }: PropsTablero) {
  const a = accion as AccionTablero
  const tablero = 'tablero' in a ? a.tablero : null
  const formulario = useRef<HTMLFormElement>(null)
  const autoFoco = useAutoFoco()
  const [grupo, setGrupo] = useState('')
  const [regla, setRegla] = useState(reglas[0] ?? '')
  const [cc, setCc] = useState(centros[0] ?? '')
  const [banda, setBanda] = useState('')
  const [nc, setNc] = useState('')
  const [motivo, setMotivo] = useState('')
  const [aComodin, setAComodin] = useState(false)
  const [error, setError] = useState('')

  function fallar(mensaje: string) {
    setError(mensaje)
    enfocarPrimerError(formulario.current)
  }

  function enviar(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    if (a.tipo === 'nuevo') {
      if (!/^\d{3,5}$/.test(grupo)) return fallar('El número de grupo son de 3 a 5 dígitos.')
      if (!cc.trim()) return fallar('Elige el centro de costos.')
    }
    if (a.tipo === 'portavoz' && !/^\d{4,6}$/.test(nc)) {
      return fallar('El número de control del portavoz son de 4 a 6 dígitos.')
    }
    if ((a.tipo === 'baja' || a.tipo === 'alta') && motivo.trim().length < 4) {
      return fallar('Escribe el motivo: queda en la bitácora, con tu nombre y la hora.')
    }
    alGuardar({
      accion: a.tipo,
      tablero_id: tablero?.tablero_id ?? '',
      grupo,
      regla,
      cc,
      banda: banda.trim(),
      nc,
      motivo: motivo.trim(),
      anterior_a_comodin: aComodin,
    })
  }

  const titulos: Record<AccionTablero['tipo'], string> = {
    nuevo: 'Nuevo tablero',
    portavoz: `Portavoz de ${tablero?.grupo ?? ''}`,
    baja: `Dar de baja ${tablero?.tablero_id ?? ''}`,
    alta: `Reactivar ${tablero?.tablero_id ?? ''}`,
  }

  return (
    <>
      <Dialogo.Titulo>{titulos[a.tipo]}</Dialogo.Titulo>
      <Dialogo.Descripcion>
        {a.tipo === 'nuevo'
          ? 'El identificador sale del grupo y la regla, por ejemplo 2110_RG3_3T. Después hay que asignarle portavoz o nadie podrá capturar.'
          : a.tipo === 'portavoz'
            ? 'La persona queda registrada como portavoz, el tablero entra en su alcance y entra en la plantilla del grupo con la letra PV. Las tres cosas pasan juntas.'
            : a.tipo === 'baja'
              ? 'Deja de aparecer y de poder capturarse. Lo registrado se conserva: un tablero de baja sigue en el histórico y en los reportes.'
              : 'Vuelve a estar disponible para capturar.'}
      </Dialogo.Descripcion>
      <form ref={formulario} noValidate onSubmit={enviar} className="mt-6 flex flex-col gap-5">
        {a.tipo === 'nuevo' ? (
          <>
            <div className="grid gap-5 sm:grid-cols-2">
              <Campo
                etiqueta="Grupo"
                inputMode="numeric"
                autoComplete="off"
                autoFocus={autoFoco}
                maxLength={5}
                value={grupo}
                onChange={(e) => {
                  setGrupo(e.currentTarget.value.replace(/\D/g, ''))
                  setError('')
                }}
              />
              <label className="flex flex-col gap-1.5">
                <span className="text-label font-normal text-fg-muted">Regla de trabajo</span>
                <select value={regla} onChange={(e) => setRegla(e.currentTarget.value)} className={estiloEntrada}>
                  {reglas.map((r) => (
                    <option key={r} value={r}>
                      {r}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <label className="flex flex-col gap-1.5">
              <span className="text-label font-normal text-fg-muted">Centro de costos</span>
              <select value={cc} onChange={(e) => setCc(e.currentTarget.value)} className={estiloEntrada}>
                {centros.map((x) => (
                  <option key={x} value={x}>
                    {x}
                  </option>
                ))}
              </select>
            </label>
            <Campo
              etiqueta="Banda (opcional)"
              autoComplete="off"
              maxLength={60}
              value={banda}
              onChange={(e) => setBanda(e.currentTarget.value)}
            />
          </>
        ) : null}

        {a.tipo === 'portavoz' ? (
          <>
            <Campo
              etiqueta="Número de control del portavoz"
              inputMode="numeric"
              autoComplete="off"
              autoFocus={autoFoco}
              maxLength={6}
              value={nc}
              onChange={(e) => {
                setNc(e.currentTarget.value.replace(/\D/g, ''))
                setError('')
              }}
              ayuda="Tiene que tener cuenta ya creada en la pestaña de Cuentas."
            />
            {/*
              El relevo: solo sale si de verdad hay alguien a quien relevar.
              Preguntarlo con el tablero libre sería una pantalla de más en el
              camino de todos los días.
            */}
            {tablero?.gs_nc && tablero.gs_nc !== nc ? (
              <Aviso tono="advertencia">
                <p>
                  Este grupo ya tiene portavoz: <strong>{tablero.gs}</strong>. Deja de llevar la letra PV, pero no
                  se da de baja: sigue en el grupo y lo que capturó sigue firmado con su nombre.
                </p>
                <Casilla marcada={aComodin} alCambiar={setAComodin} className="mt-3">
                  {tablero.gs} pasa a ser el comodín del grupo (letra A)
                </Casilla>
                {aComodin && tablero.comodin_nc && tablero.comodin_nc !== tablero.gs_nc ? (
                  <p className="mt-2">
                    El comodín de ahora, {tablero.comodin}, deja la letra A y se queda con otra. Tampoco se da de
                    baja.
                  </p>
                ) : null}
              </Aviso>
            ) : null}
          </>
        ) : null}

        {a.tipo !== 'nuevo' ? (
          <Campo
            etiqueta={a.tipo === 'portavoz' ? 'Motivo (opcional)' : 'Motivo'}
            autoComplete="off"
            maxLength={300}
            value={motivo}
            onChange={(e) => {
              setMotivo(e.currentTarget.value)
              setError('')
            }}
            ayuda="Queda en la bitácora junto al cambio."
          />
        ) : null}

        {error ? (
          <Aviso tono="peligro" role="alert">
            {error}
          </Aviso>
        ) : null}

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
