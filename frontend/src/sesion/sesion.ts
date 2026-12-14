import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useRouter } from '@tanstack/react-router'
import { api, exigir, type Usuario } from '@/api/cliente'
import { claves } from '@/api/consultas'

/**
 * Cerrar sesión: la cookie muere en el servidor y aquí se olvida todo lo que
 * se había consultado, para que el siguiente turno no vea nada del anterior.
 */
export function useSalir() {
  const queryClient = useQueryClient()
  const router = useRouter()
  return useMutation({
    mutationFn: () => exigir(api.DELETE('/api/sesion')),
    onSettled: async () => {
      queryClient.clear()
      queryClient.setQueryData(claves.sesion, null)
      await router.navigate({ to: '/entrar' })
    },
  })
}

/** Deja al usuario recién identificado como el de la sesión, sin datos del anterior. */
export function useFijarUsuario() {
  const queryClient = useQueryClient()
  return (usuario: Usuario, limpiar: boolean) => {
    if (limpiar) queryClient.clear()
    queryClient.setQueryData(claves.sesion, usuario)
  }
}

export function iniciales(nombre: string): string {
  const palabras = nombre.trim().split(/\s+/).filter(Boolean)
  const primera = palabras.at(-1)?.[0] ?? ''
  const segunda = palabras[0]?.[0] ?? ''
  return (primera + (palabras.length > 1 ? segunda : '')).toLocaleUpperCase('es-MX')
}
