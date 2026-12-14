import { Menu } from '@base-ui/react/menu'
import { useRouter } from '@tanstack/react-router'
import { Building2, ChevronDown, Gauge, KeyRound, LayoutGrid, LogOut, Users } from 'lucide-react'
import type { Usuario } from '@/api/cliente'
import { cn } from '@/lib/cn'
import { titulo } from '@/lib/texto'
import { iniciales, useSalir } from './sesion'

const ROLES: Record<string, string> = {
  GS: 'Portavoz',
  GL: 'Líder de grupo',
  FAL: 'Gerente',
  ADMIN: 'Administración',
}

const estiloItem =
  'flex h-10 cursor-default items-center gap-3 rounded-control px-3 text-body text-fg outline-none select-none data-[highlighted]:bg-surface-muted [&_svg]:size-4 [&_svg]:text-fg-muted'

export function MenuUsuario({ usuario, tono = 'claro' }: { usuario: Usuario; tono?: 'claro' | 'oscuro' }) {
  const router = useRouter()
  const salir = useSalir()
  const nombre = titulo(usuario.nombre)

  return (
    <Menu.Root>
      <Menu.Trigger
        translate="no"
        className={cn(
          'flex h-10 items-center gap-2 rounded-full pr-2 pl-1 text-body transition-colors duration-150',
          tono === 'claro' ? 'hover:bg-surface-muted data-[popup-open]:bg-surface-muted' : 'text-white hover:bg-white/10',
        )}
        aria-label={`Cuenta de ${nombre}`}
      >
        <span
          aria-hidden
          translate="no"
          className="flex size-8 items-center justify-center rounded-full bg-primary text-label text-on-primary"
        >
          {iniciales(usuario.nombre)}
        </span>
        <span translate="no" className="hidden max-w-48 truncate font-medium md:inline">{nombre}</span>
        <ChevronDown aria-hidden className="size-4 opacity-70" />
      </Menu.Trigger>
      <Menu.Portal>
        <Menu.Positioner sideOffset={6} align="end" className="z-50">
          <Menu.Popup className="w-64 rounded-card border border-line bg-surface p-1.5 shadow-pop outline-none transition-[opacity,scale] duration-150 data-[ending-style]:scale-95 data-[ending-style]:opacity-0 data-[starting-style]:scale-95 data-[starting-style]:opacity-0">
            <div className="px-3 pt-2 pb-3">
              <p translate="no" className="truncate text-body font-medium">{nombre}</p>
              <p className="text-label font-normal text-fg-muted">
                {ROLES[usuario.rol] ?? usuario.rol} · <span translate="no" className="tabular-nums">{usuario.nc}</span>
              </p>
            </div>
            <Menu.Separator className="mx-1.5 my-1 h-px bg-line" />
            <Menu.Item className={estiloItem} onClick={() => void router.navigate({ to: '/tableros' })}>
              <LayoutGrid aria-hidden />
              Mis tableros
            </Menu.Item>
            {/* Administrar cuentas y tableros es de supervisores. La API lo
                cierra igual; esto solo evita ofrecer lo que sería un «no». */}
            {usuario.rol === 'GS' ? null : (
              <Menu.Item className={estiloItem} onClick={() => void router.navigate({ to: '/administracion', search: { seccion: 'cuentas' } })}>
                <Users aria-hidden />
                Administración
              </Menu.Item>
            )}
            <Menu.Item className={estiloItem} onClick={() => void router.navigate({ to: '/control', search: {} })}>
              <Gauge aria-hidden />
              Tablero de control
            </Menu.Item>
            {/* La configuración de planta es global y se toca dos veces al
                año: vive aquí y no como pestaña de un tablero. */}
            <Menu.Item className={estiloItem} onClick={() => void router.navigate({ to: '/planta' })}>
              <Building2 aria-hidden />
              Horarios de turno
            </Menu.Item>
            <Menu.Item
              className={estiloItem}
              onClick={() =>
                void router.navigate({ to: '/cambiar-pin', search: { volver: router.state.location.href } })
              }
            >
              <KeyRound aria-hidden />
              Cambiar mi PIN
            </Menu.Item>
            <Menu.Separator className="mx-1.5 my-1 h-px bg-line" />
            <Menu.Item className={estiloItem} disabled={salir.isPending} onClick={() => salir.mutate()}>
              <LogOut aria-hidden />
              Cerrar sesión
            </Menu.Item>
          </Menu.Popup>
        </Menu.Positioner>
      </Menu.Portal>
    </Menu.Root>
  )
}
