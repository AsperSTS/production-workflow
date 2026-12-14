import { useMutation, useQueryClient } from '@tanstack/react-query'
import { type FormEvent, useRef, useState } from 'react'
import { api, exigir } from '@/api/cliente'
import { fechaLarga } from '@/lib/fechas'
import { enfocarPrimerError } from '@/lib/formulario'
import { useAutoFoco } from '@/lib/medios'
import { Aviso } from '@/ui/aviso'
import { Boton } from '@/ui/boton'
import { Campo } from '@/ui/campo'
import { Dialogo } from '@/ui/dialogo'
import { DialogoFormulario, useBorradorFormulario } from '@/ui/dialogo-formulario'

export type Hallazgo5S = {
  fecha: string
  categoria: number
  categoriaNombre: string
  numero: number
  texto: string
}

type Props = {
  tableroId: string
  mes: string
  hallazgo: Hallazgo5S | null
  alAbrir: (numero: number) => void
  alCerrar: () => void
}

/**
 * Un punto que no cumple y no se pudo corregir ahí mismo abre su contramedida.
 *
 * El número que devuelve el servidor se escribe solo en la casilla: es el
 * mismo gesto del lápiz sobre el impreso, sin el paso de copiarlo a mano.
 */
export function DialogoContramedida5S(props: Props) {
  return (
    <DialogoFormulario abierto={props.hallazgo !== null} alCerrar={props.alCerrar}>
      {(alCerrar) => <Cuerpo {...props} alCerrar={alCerrar} />}
    </DialogoFormulario>
  )
}

function Cuerpo({ tableroId, mes, hallazgo, alAbrir, alCerrar }: Props) {
  const queryClient = useQueryClient()
  const dato = hallazgo as Hallazgo5S
  const dia = fechaLarga(dato.fecha).toLocaleLowerCase('es-MX')
  const [descripcion, setDescripcion] = useState(
    `5S · ${dato.categoriaNombre}: ${dato.texto} — no cumple el ${dia}`,
  )
  useBorradorFormulario({ descripcion })
  const [error, setError] = useState('')
  const autoFoco = useAutoFoco()
  const formulario = useRef<HTMLFormElement>(null)

  const abrir = useMutation({
    mutationFn: () =>
      exigir(
        api.POST('/api/tableros/{tablero_id}/cincos/{mes}/{fecha}/punto/{categoria}/{numero}/contramedida', {
          params: {
            path: {
              tablero_id: tableroId,
              mes,
              fecha: dato.fecha,
              categoria: dato.categoria,
              numero: dato.numero,
            },
          },
          body: { descripcion: descripcion.trim() },
        }),
      ),
    onSuccess: async (c) => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['contramedidas', tableroId] }),
        queryClient.invalidateQueries({ queryKey: ['cincos', tableroId, mes] }),
      ])
      alAbrir(c.numero)
    },
    onError: (e: Error) => setError(e.message),
  })

  function enviar(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    if (descripcion.trim().length < 10) {
      setError('Describe qué se encontró: con menos de diez letras la contramedida no sirve en una auditoría.')
      enfocarPrimerError(formulario.current)
      return
    }
    abrir.mutate()
  }

  return (
    <>
      <Dialogo.Titulo>Punto que no cumple</Dialogo.Titulo>
      <Dialogo.Descripcion>
        «{dato.texto}» quedó marcado como no conforme el {dia} y no se resolvió en el momento. Se abre una contramedida
        numerada en la lista de 5S, y su número queda escrito en la casilla.
      </Dialogo.Descripcion>
      <form ref={formulario} noValidate onSubmit={enviar} className="mt-6 flex flex-col gap-5">
        <Campo
          etiqueta="Descripción y causa"
          autoComplete="off"
          autoFocus={autoFoco}
          maxLength={300}
          value={descripcion}
          onChange={(e) => {
            setDescripcion(e.currentTarget.value)
            setError('')
          }}
          ayuda="Se puede completar después con la acción correctiva, el responsable y la fecha meta."
          error={error || null}
        />
        {abrir.error && !error ? (
          <Aviso tono="peligro" role="alert">
            {abrir.error.message}
          </Aviso>
        ) : null}
        <div className="flex flex-col-reverse gap-3 sm:flex-row sm:justify-end">
          <Boton variante="fantasma" onClick={alCerrar}>
            Ahora no
          </Boton>
          <Boton type="submit" variante="primario" disabled={abrir.isPending}>
            {abrir.isPending ? 'Abriendo…' : 'Abrir contramedida'}
          </Boton>
        </div>
      </form>
    </>
  )
}
