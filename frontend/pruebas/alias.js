// Node no conoce el alias «@/» de Vite: se lo enseñamos para poder correr las
// pruebas con el ejecutor que trae el propio Node, sin dependencias nuevas.
import { register } from 'node:module'

register('./resolver.js', import.meta.url)
