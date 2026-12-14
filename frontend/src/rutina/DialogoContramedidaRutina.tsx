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

export type Hallazgo = { fecha: string; punto: number; titulo: string }

type PropsContramedida = {
  tableroId: string
  mes: string
  hallazgo: Hallazgo | null
  alAbrir: (numero: number) => void
  alCerrar: () => void
}

/**
 * Un punto no conforme obliga a decir qué se va a hacer.
 *
 * Nace numerada en la lista anual de rutina, en «problema notificado», y su número
 * queda escrito en la celda: es el mismo gesto que se hace con el lápiz sobre
 * el impreso, pero sin que se pueda olvidar.
 */
export function DialogoContramedidaRutina(props: PropsContramedida) {
  return (
    <DialogoFormulario abierto={props.hallazgo !== null} alCerrar={props.alCerrar}>
      {(alCerrar) => <Cuerpo {...props} alCerrar={alCerrar} />}
    </DialogoFormulario>
  )
}

function Cuerpo({ tableroId, mes, hallazgo, alAbrir, alCerrar }: PropsContramedida) {
  const queryClient = useQueryClient()
  const dato = hallazgo as Hallazgo
  const dia = fechaLarga(dato.fecha).toLocaleLowerCase('es-MX')
  const [descripcion, setDescripcion] = useState(`${dato.titulo} — no conforme el ${dia}`)
  useBorradorFormulario({ descripcion })
  const [error, setError] = useState('')
  const autoFoco = useAutoFoco()
  const formulario = useRef<HTMLFormElement>(null)

  const abrir = useMutation({
    mutationFn: () =>
      exigir(
        api.POST('/api/tableros/{tablero_id}/rutina/{mes}/{fecha}/punto/{numero}/contramedida', {
          params: { path: { tablero_id: tableroId, mes, fecha: dato.fecha, numero: dato.punto } },
          body: { descripcion: descripcion.trim() },
        }),
      ),
    onSuccess: async (c) => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['contramedidas', tableroId] }),
        queryClient.invalidateQueries({ queryKey: ['rutina', tableroId, mes] }),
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
      <Dialogo.Titulo>Punto {dato.punto} no conforme</Dialogo.Titulo>
      <Dialogo.Descripcion>
        «{dato.titulo}» quedó marcado como no conforme el {dia}. Se abre una contramedida numerada en la lista de rutina, y
        su número queda escrito en la celda.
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
