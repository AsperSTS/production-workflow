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

type Incumplimiento = { bloque: string; titulo: string; fecha: string }

type PropsContramedida = {
  tableroId: string
  mes: string
  incumplimiento: Incumplimiento | null
  alAbrir: (numero: number) => void
  alCerrar: () => void
}

/**
 * Una meta no cumplida obliga a definir qué se va a hacer.
 *
 * Nace numerada en la lista anual del formato de metas, en «problema
 * notificado», y ligada al día del incumplimiento.
 */
export function DialogoContramedida(props: PropsContramedida) {
  return (
    <DialogoFormulario abierto={props.incumplimiento !== null} alCerrar={props.alCerrar}>
      {(alCerrar) => <Cuerpo {...props} alCerrar={alCerrar} />}
    </DialogoFormulario>
  )
}

function Cuerpo({ tableroId, mes, incumplimiento, alAbrir, alCerrar }: PropsContramedida) {
  const queryClient = useQueryClient()
  const dato = incumplimiento as Incumplimiento
  const [descripcion, setDescripcion] = useState(
    `${dato.titulo} — no cumplida el ${fechaLarga(dato.fecha).toLocaleLowerCase('es-MX')}`,
  )
  useBorradorFormulario({ descripcion })
  const [error, setError] = useState('')
  const autoFoco = useAutoFoco()
  const formulario = useRef<HTMLFormElement>(null)

  const abrir = useMutation({
    mutationFn: () =>
      exigir(
        api.POST('/api/tableros/{tablero_id}/metas/{mes}/contramedida', {
          params: { path: { tablero_id: tableroId, mes } },
          body: { fecha: dato.fecha, bloque: dato.bloque, descripcion: descripcion.trim() },
        }),
      ),
    onSuccess: async (c) => {
      await queryClient.invalidateQueries({ queryKey: ['contramedidas', tableroId] })
      alAbrir(c.numero)
    },
    onError: (e: Error) => setError(e.message),
  })

  function enviar(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    if (descripcion.trim().length < 10) {
      setError('Describe qué no se cumplió: con menos de diez letras la contramedida no sirve en una auditoría.')
      enfocarPrimerError(formulario.current)
      return
    }
    abrir.mutate()
  }

  return (
    <>
      <Dialogo.Titulo>Meta no cumplida</Dialogo.Titulo>
      <Dialogo.Descripcion>
        Se marcó «{dato.titulo}» como no cumplida el {fechaLarga(dato.fecha).toLocaleLowerCase('es-MX')}. En el papel se
        marca el rojo y ahí queda; aquí se abre una contramedida numerada en la lista del formato de metas.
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
