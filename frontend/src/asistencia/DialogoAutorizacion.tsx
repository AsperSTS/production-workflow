import { Radio } from '@base-ui/react/radio'
import { RadioGroup } from '@base-ui/react/radio-group'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { type FormEvent, useId, useState } from 'react'
import { api, exigir } from '@/api/cliente'
import { claves, consultaAutorizadores } from '@/api/consultas'
import { fechaConAnio } from '@/lib/fechas'
import { titulo } from '@/lib/texto'
import { Aviso } from '@/ui/aviso'
import { Boton } from '@/ui/boton'
import { Campo } from '@/ui/campo'
import { Dialogo } from '@/ui/dialogo'
import { Esqueleto } from '@/ui/esqueleto'
import { ROL_LARGO } from './textos'

type PropsAutorizacion = {
  abierto: boolean
  tableroId: string
  fecha: string
  explicacion: string
  alCerrar: () => void
  alAutorizar: () => void
}

/**
 * La firma de un superior para corregir un día cerrado.
 *
 * Enseña PRIMERO a quién se le puede pedir y luego el PIN: el portavoz que se
 * topa con el candado necesita saber a quién ir a buscar. Quien teclea el PIN
 * no toma la sesión: el cambio sigue a nombre del portavoz y queda anotado
 * quién lo respaldó.
 */
export function DialogoAutorizacion(props: PropsAutorizacion) {
  return (
    <Dialogo.Raiz
      open={props.abierto}
      onOpenChange={(abierto) => {
        if (!abierto) props.alCerrar()
      }}
    >
      {/* El foco al cerrar lo decide la pantalla: vuelve al cuadrante, o pasa a
          la paleta si la autorización era para abrirla. */}
      <Dialogo.Contenido finalFocus={false}>{props.abierto ? <Cuerpo {...props} /> : null}</Dialogo.Contenido>
    </Dialogo.Raiz>
  )
}

function Cuerpo({ tableroId, fecha, explicacion, alCerrar, alAutorizar }: PropsAutorizacion) {
  const queryClient = useQueryClient()
  const personas = useQuery(consultaAutorizadores(tableroId))
  const [nc, setNc] = useState('')
  const [pin, setPin] = useState('')
  const [falta, setFalta] = useState('')
  const idLista = useId()

  const autorizar = useMutation({
    mutationFn: (datos: { nc: string; pin: string }) =>
      exigir(
        api.POST('/api/tableros/{tablero_id}/asistencia/{fecha}/autorizacion', {
          params: { path: { tablero_id: tableroId, fecha } },
          body: datos,
        }),
      ),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: claves.dia(tableroId, fecha) })
      alAutorizar()
    },
    onError: () => setPin(''),
  })

  function enviar(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    if (!nc) setFalta('Elige de la lista quién autoriza el cambio.')
    else if (!/^\d{4,12}$/.test(pin)) setFalta('Falta el PIN de quien autoriza.')
    else {
      setFalta('')
      autorizar.mutate({ nc, pin })
    }
  }

  return (
    <>
      <Dialogo.Titulo>Hace falta autorización</Dialogo.Titulo>
      <Dialogo.Descripcion className="whitespace-pre-line">
        {explicacion}
        {`\n\nDía que se va a corregir: ${fechaConAnio(fecha)}.`}
      </Dialogo.Descripcion>

      {personas.isPending ? (
        <div className="mt-6 flex flex-col gap-2">
          <Esqueleto className="h-12" />
          <Esqueleto className="h-12" />
        </div>
      ) : personas.error ? (
        <Aviso tono="peligro" className="mt-6" role="alert">
          {personas.error.message}
        </Aviso>
      ) : personas.data.length === 0 ? (
        <>
          <Aviso tono="advertencia" className="mt-6">
            No hay ninguna cuenta de líder de grupo, gerente ni administrador con este tablero dentro de su alcance.
            Avisa a tu líder de grupo para que se dé de alta, o entra con una cuenta de administración.
          </Aviso>
          <div className="mt-6 flex justify-end">
            <Boton variante="primario" onClick={alCerrar}>
              Entendido
            </Boton>
          </div>
        </>
      ) : (
        <form noValidate onSubmit={enviar} className="mt-6 flex flex-col gap-5">
          <div>
            <p id={idLista} className="pb-2 text-label">
              Pueden autorizarlo
            </p>
            <RadioGroup
              aria-labelledby={idLista}
              value={nc}
              onValueChange={(v) => {
                setNc(String(v))
                setFalta('')
              }}
              className="flex max-h-56 flex-col gap-2 overflow-y-auto"
            >
              {personas.data.map((p) => (
                <label
                  key={p.nc}
                  className="flex min-h-12 cursor-pointer items-center gap-3 rounded-control border border-line-control px-3 py-2 transition-colors duration-150 hover:bg-surface-muted has-[[data-checked]]:border-2 has-[[data-checked]]:border-primary"
                >
                  <Radio.Root
                    value={p.nc}
                    className="flex size-5 shrink-0 items-center justify-center rounded-full border-2 border-fg bg-surface data-[checked]:border-primary data-[checked]:bg-primary"
                  >
                    <Radio.Indicator className="size-2 rounded-full bg-on-primary" />
                  </Radio.Root>
                  <span className="flex flex-col">
                    <span className="text-body font-medium">{titulo(p.nombre)}</span>
                    <span className="text-label font-normal text-fg-muted">{ROL_LARGO[p.rol] ?? p.rol}</span>
                  </span>
                </label>
              ))}
            </RadioGroup>
          </div>

          <Campo
            etiqueta="PIN de quien autoriza"
            type="password"
            inputMode="numeric"
            // Es el PIN de otra persona: que el navegador no lo ofrezca guardar.
            autoComplete="off"
            maxLength={12}
            value={pin}
            onChange={(e) => {
              setPin(e.currentTarget.value)
              setFalta('')
            }}
            ayuda="Lo teclea esa persona, no tú."
          />

          {falta || autorizar.error ? (
            <Aviso tono="peligro" role="alert">
              {falta || autorizar.error?.message}
            </Aviso>
          ) : null}

          <p className="text-body text-fg-muted">
            El cambio se sigue guardando a tu nombre. Lo que queda anotado es que esta persona lo autorizó, y aparece así
            en la auditoría.
          </p>

          <div className="flex flex-col-reverse gap-3 sm:flex-row sm:justify-end">
            <Dialogo.Cerrar render={<Boton variante="fantasma" />}>Dejarlo como está</Dialogo.Cerrar>
            <Boton type="submit" variante="primario" disabled={autorizar.isPending}>
              {autorizar.isPending ? 'Comprobando…' : 'Autorizar el cambio'}
            </Boton>
          </div>
        </form>
      )}
    </>
  )
}
