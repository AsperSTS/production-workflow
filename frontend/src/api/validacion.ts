import { z } from 'zod'
import type { Middleware } from 'openapi-fetch'
import { contratoRuntime } from '@/api/contrato.runtime'

type Esquema = {
  $ref?: string
  type?: string
  enum?: (string | number | boolean | null)[]
  anyOf?: Esquema[]
  properties?: Record<string, Esquema>
  required?: string[]
  items?: Esquema
  pattern?: string
  format?: string
  minimum?: number
  maximum?: number
  minLength?: number
  maxLength?: number
  minItems?: number
  maxItems?: number
}
type Operacion = { request: Esquema | null; responses: Record<string, Esquema | null> }
const contrato = contratoRuntime as unknown as {
  schemas: Record<string, Esquema>
  paths: Record<string, Record<string, Operacion>>
}
const cache = new Map<string, z.ZodType>()

export class ErrorContrato extends Error {
  constructor() {
    super('Los datos no cumplen el contrato de la aplicación. Recarga y vuelve a intentarlo.')
  }
}

function convertir(s: Esquema): z.ZodType {
  if (s.$ref) {
    const nombre = s.$ref.split('/').at(-1)!
    const previo = cache.get(nombre)
    if (previo) return previo
    const fuente = contrato.schemas[nombre]
    if (!fuente) throw new ErrorContrato()
    const ref = z.lazy(() => convertir(fuente))
    cache.set(nombre, ref)
    return ref
  }
  if (s.enum) return z.union(s.enum.map((v) => z.literal(v)))
  if (s.anyOf) return z.union(s.anyOf.map(convertir))
  switch (s.type) {
    case 'null': return z.null()
    case 'boolean': return z.boolean()
    case 'integer':
    case 'number': {
      let n = s.type === 'integer' ? z.number().int() : z.number()
      if (s.minimum !== undefined) n = n.min(s.minimum)
      if (s.maximum !== undefined) n = n.max(s.maximum)
      return n
    }
    case 'string': {
      let texto = z.string()
      if (s.minLength !== undefined) texto = texto.min(s.minLength)
      if (s.maxLength !== undefined) texto = texto.max(s.maxLength)
      if (s.pattern) texto = texto.regex(new RegExp(s.pattern))
      if (s.format === 'date') return texto.pipe(z.iso.date())
      if (s.format === 'date-time') return texto.pipe(z.iso.datetime({ offset: true, local: true }))
      return texto
    }
    case 'array': {
      if (!s.items) throw new ErrorContrato()
      let lista = z.array(convertir(s.items))
      if (s.minItems !== undefined) lista = lista.min(s.minItems)
      if (s.maxItems !== undefined) lista = lista.max(s.maxItems)
      return lista
    }
    case 'object': {
      const campos: Record<string, z.ZodType> = {}
      for (const [nombre, campo] of Object.entries(s.properties ?? {})) {
        const esquema = convertir(campo)
        campos[nombre] = s.required?.includes(nombre) ? esquema : esquema.optional()
      }
      return z.strictObject(campos)
    }
    default: throw new ErrorContrato()
  }
}

export function validarDatos(ruta: string, metodo: string, valor: unknown, estado?: number): void {
  const operacion = contrato.paths[ruta]?.[metodo.toLowerCase()]
  if (!operacion) throw new ErrorContrato()
  const esquema = estado === undefined ? operacion.request : operacion.responses[String(estado)]
  if (!esquema || !convertir(esquema).safeParse(valor).success) throw new ErrorContrato()
}

export const validarContrato: Middleware = {
  async onRequest({ request, schemaPath }) {
    if (request.body !== null) {
      try {
        validarDatos(schemaPath, request.method, await request.clone().json())
      } catch { throw new ErrorContrato() }
    }
  },
  async onResponse({ request, response, schemaPath }) {
    if (response.ok && response.status !== 204) {
      const operacion = contrato.paths[schemaPath]?.[request.method.toLowerCase()]
      // CSV downloads have no JSON body in their declared contract.
      if (operacion && String(response.status) in operacion.responses
        && operacion.responses[String(response.status)] === null) return
      try {
        validarDatos(schemaPath, request.method, await response.clone().json(), response.status)
      } catch { throw new ErrorContrato() }
    }
  },
}
