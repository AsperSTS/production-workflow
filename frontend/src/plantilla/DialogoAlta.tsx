import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { type FormEvent, useRef, useState } from 'react'
import { api, esErrorApi, exigir } from '@/api/cliente'
import { claves, consultaOpcionesPlantilla } from '@/api/consultas'
import { fechaLarga, sumarDias } from '@/lib/fechas'
import { enfocarPrimerError } from '@/lib/formulario'
import { useAutoFoco } from '@/lib/medios'
import { Aviso } from '@/ui/aviso'
import { Boton } from '@/ui/boton'
import { Campo, estiloEntrada } from '@/ui/campo'
import { Dialogo } from '@/ui/dialogo'
import { DialogoFormulario, useBorradorFormulario } from '@/ui/dialogo-formulario'

type Procedencia = 'grupo' | 'otro_grupo' | 'externo'

type PropsAlta = {
  abierto: boolean
  tableroId: string
  /** Día desde el que entra: el que se está capturando, no «hoy». */
  fechaBase: string
  /** Cuando viene de la matriz, además entra en sus renglones. */
  mesMatriz?: string
  titulo: string
  descripcion: string
  /** La asistencia del día y la matriz solo dan de alta refuerzos. */
  procedenciaFija?: Procedencia
  alAgregar: (nombre: string, letra: string) => void
  alCerrar: () => void
}

const DIAS = [1, 2, 3, 5, 10, 30]

/**
 * Alta de una persona en la plantilla. Es el mismo formulario desde la
 * asistencia del día y desde la matriz: cuando había uno por pantalla, las dos
 * listas acababan diciendo cosas distintas de la misma gente.
 */
export function DialogoAlta(props: PropsAlta) {
  return (
    <DialogoFormulario abierto={props.abierto} alCerrar={props.alCerrar}>
      {(alCerrar) => <Cuerpo {...props} alCerrar={alCerrar} />}
    </DialogoFormulario>
  )
}

function Cuerpo({
  tableroId,
  fechaBase,
  mesMatriz,
  titulo,
  descripcion,
  procedenciaFija = 'otro_grupo',
  alAgregar,
  alCerrar,
}: PropsAlta) {
  const queryClient = useQueryClient()
  const [procedencia, setProcedencia] = useState<Procedencia>(procedenciaFija)
  const [nombres, setNombres] = useState('')
  const [apellidos, setApellidos] = useState('')
  const [nc, setNc] = useState('')
  const [grupo, setGrupo] = useState('')
  const [dias, setDias] = useState(3)
  useBorradorFormulario({ procedencia, nombres, apellidos, nc, grupo, dias })
  const [errores, setErrores] = useState<Record<string, string | undefined>>({})
  const formulario = useRef<HTMLFormElement>(null)
  const autoFoco = useAutoFoco()

  const { data: opciones } = useQuery(consultaOpcionesPlantilla(tableroId, procedencia))
  const propio = procedencia === 'grupo'
  const hasta = sumarDias(fechaBase, dias)

  const agregar = useMutation({
    mutationFn: (cuerpo: Record<string, unknown>) =>
      mesMatriz
        ? exigir(
            api.POST('/api/tableros/{tablero_id}/matriz/{mes}/colaboradores', {
              params: { path: { tablero_id: tableroId, mes: mesMatriz } },
              body: cuerpo as never,
            }),
          )
        : exigir(
            api.POST('/api/tableros/{tablero_id}/plantilla', {
              params: { path: { tablero_id: tableroId } },
              body: cuerpo as never,
            }),
          ),
    onSuccess: async (nuevo) => {
      await queryClient.invalidateQueries({ queryKey: claves.dias(tableroId) })
      await queryClient.invalidateQueries({ queryKey: ['matriz', tableroId] })
      await queryClient.invalidateQueries({ queryKey: claves.plantilla(tableroId) })
      alAgregar(nuevo.nombre, nuevo.letra)
    },
  })

  function enviar(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const nuevos: Record<string, string | undefined> = {
      nc: /^\d{4,6}$/.test(nc.trim()) ? undefined : 'El número de control tiene entre 4 y 6 dígitos.',
      apellidos: apellidos.trim() ? undefined : 'Escribe los apellidos.',
      nombres: nombres.trim() ? undefined : 'Escribe el nombre.',
      grupo:
        procedencia === 'otro_grupo' && !/^\d{3,4}$/.test(grupo.trim())
          ? 'Indica de qué grupo viene: 3 o 4 dígitos.'
          : undefined,
    }
    setErrores(nuevos)
    if (Object.values(nuevos).some(Boolean)) {
      enfocarPrimerError(formulario.current)
      return
    }
    agregar.mutate({
      nc: nc.trim(),
      nombre: `${apellidos.trim()} ${nombres.trim()}`.toLocaleUpperCase('es-MX'),
      procedencia,
      letra: propio ? (opciones?.letra_sugerida ?? '') : '',
      grupo_origen: procedencia === 'otro_grupo' ? grupo.trim() : '',
      desde: fechaBase,
      hasta: propio ? null : hasta,
      motivo: mesMatriz ? 'Alta desde la matriz de habilidades' : 'Alta desde la asistencia del día',
    })
  }

  return (
    <>
      <Dialogo.Titulo>{titulo}</Dialogo.Titulo>
      <Dialogo.Descripcion>{descripcion}</Dialogo.Descripcion>

      <form ref={formulario} noValidate onSubmit={enviar} className="mt-6 flex flex-col gap-5">
        <div className="grid gap-5 sm:grid-cols-2">
          <Campo
            etiqueta="Apellidos"
            autoFocus={autoFoco}
            autoComplete="off"
            value={apellidos}
            onChange={(e) => setApellidos(e.currentTarget.value.toLocaleUpperCase('es-MX'))}
            placeholder="COLABORADOR DEMO 07"
            error={errores.apellidos}
          />
          <Campo
            etiqueta="Nombre(s)"
            autoComplete="off"
            value={nombres}
            onChange={(e) => setNombres(e.currentTarget.value.toLocaleUpperCase('es-MX'))}
            placeholder="COLABORADOR DEMO 07"
            error={errores.nombres}
          />
        </div>

        <div className="grid gap-5 sm:grid-cols-2">
          <Campo
            etiqueta="Número de control"
            inputMode="numeric"
            maxLength={6}
            autoComplete="off"
            spellCheck={false}
            value={nc}
            onChange={(e) => setNc(e.currentTarget.value)}
            error={errores.nc}
          />
          {procedenciaFija ? null : (
            <label className="flex flex-col gap-1.5">
              <span className="text-label">Procedencia</span>
              <select
                value={procedencia}
                onChange={(e) => setProcedencia(e.currentTarget.value as Procedencia)}
                className={estiloEntrada}
              >
                <option value="grupo">Pertenece a este grupo</option>
                <option value="otro_grupo">Pertenece a otro grupo</option>
                <option value="externo">Apoyo exterior</option>
              </select>
            </label>
          )}
          {procedencia === 'otro_grupo' ? (
            <label className="flex flex-col gap-1.5">
              <span className="text-label">Grupo del que viene</span>
              <input
                list="grupos-conocidos-alta"
                inputMode="numeric"
                maxLength={4}
                value={grupo}
                onChange={(e) => setGrupo(e.currentTarget.value)}
                placeholder="Por ejemplo 1120"
                className={estiloEntrada}
                aria-invalid={Boolean(errores.grupo)}
              />
              <datalist id="grupos-conocidos-alta">
                {(opciones?.grupos ?? []).map((g) => (
                  <option key={g} value={g} />
                ))}
              </datalist>
              {errores.grupo ? <span className="text-body text-danger">{errores.grupo}</span> : null}
            </label>
          ) : null}
        </div>

        {propio ? null : (
          <label className="flex flex-col gap-1.5">
            <span className="text-label">Días de apoyo</span>
            <select
              value={dias}
              onChange={(e) => setDias(Number(e.currentTarget.value))}
              className={estiloEntrada}
            >
              {DIAS.map((n) => (
                <option key={n} value={n}>
                  {n} {n === 1 ? 'día' : 'días'}
                </option>
              ))}
            </select>
            <span className="text-label font-normal text-fg-muted">
              Del {fechaLarga(fechaBase).toLocaleLowerCase('es-MX')} al{' '}
              {fechaLarga(hasta).toLocaleLowerCase('es-MX')}. Después sale solo de la plantilla.
            </span>
          </label>
        )}

        <Aviso tono="info">
          {propio ? (
            <>
              Entra como una persona más del grupo y ocupa la letra{' '}
              <span className="font-semibold">{opciones?.letra_sugerida || '—'}</span> de la plantilla.
            </>
          ) : (
            <>
              El apoyo entra con su propia numeración (
              <span className="font-semibold">{opciones?.letra_sugerida || '—'}</span>), así que se distingue de la
              gente del grupo en el tablero y en los reportes. Para ser titular de un puesto necesita nivel en la matriz
              de habilidades.
            </>
          )}
        </Aviso>

        {agregar.error ? (
          <Aviso tono={esErrorApi(agregar.error) && agregar.error.estado === 409 ? 'advertencia' : 'peligro'} role="alert">
            {agregar.error.message}
          </Aviso>
        ) : null}

        <div className="flex flex-col-reverse gap-3 sm:flex-row sm:justify-end">
          <Boton variante="fantasma" onClick={alCerrar}>
            Cancelar
          </Boton>
          <Boton type="submit" variante="primario" disabled={agregar.isPending}>
            {agregar.isPending ? 'Agregando…' : 'Agregar'}
          </Boton>
        </div>
      </form>
    </>
  )
}
