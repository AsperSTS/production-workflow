import { type FormEvent, useState } from 'react'
import { fechaLarga } from '@/lib/fechas'
import { useAutoFoco } from '@/lib/medios'
import { Aviso } from '@/ui/aviso'
import { Boton } from '@/ui/boton'
import { Campo } from '@/ui/campo'
import { Dialogo } from '@/ui/dialogo'

type PropsNoLaborable = {
  abierto: boolean
  fecha: string
  personas: number
  guardando: boolean
  error: string
  alConfirmar: (motivo: string) => void
  alCerrar: () => void
}

/** Marcar el día entero con «/»: domingos, festivos o paros técnicos. */
export function DialogoNoLaborable(props: PropsNoLaborable) {
  return (
    <Dialogo.Raiz
      open={props.abierto}
      onOpenChange={(abierto) => {
        if (!abierto) props.alCerrar()
      }}
    >
      <Dialogo.Contenido>{props.abierto ? <Cuerpo {...props} /> : null}</Dialogo.Contenido>
    </Dialogo.Raiz>
  )
}

function Cuerpo({ fecha, personas, guardando, error, alConfirmar }: PropsNoLaborable) {
  const [motivo, setMotivo] = useState('')
  const autoFoco = useAutoFoco()

  function enviar(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    alConfirmar(motivo.trim())
  }

  return (
    <>
      <Dialogo.Titulo>Día no laborable</Dialogo.Titulo>
      <Dialogo.Descripcion>
        Se marcan con «/» los cuatro cuadrantes de las {personas} personas de la plantilla del{' '}
        {fechaLarga(fecha).toLocaleLowerCase('es-MX')}. Úsalo para domingos, festivos o paros técnicos.
      </Dialogo.Descripcion>
      <form noValidate onSubmit={enviar} className="mt-6 flex flex-col gap-5">
        <Campo
          etiqueta="Motivo (opcional)"
          maxLength={300}
          value={motivo}
          onChange={(e) => setMotivo(e.currentTarget.value)}
          placeholder="Por ejemplo: paro técnico por falta de material"
          autoComplete="off"
          autoFocus={autoFoco}
        />
        {error ? (
          <Aviso tono="peligro" role="alert">
            {error}
          </Aviso>
        ) : null}
        <div className="flex flex-col-reverse gap-3 sm:flex-row sm:justify-end">
          <Dialogo.Cerrar render={<Boton variante="fantasma" />}>Cancelar</Dialogo.Cerrar>
          <Boton type="submit" variante="primario" disabled={guardando}>
            {guardando ? 'Marcando…' : 'Marcar el día como no laborable'}
          </Boton>
        </div>
      </form>
    </>
  )
}
