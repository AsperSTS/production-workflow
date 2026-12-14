"""
Distribución de la línea por ciclos: el formato de asistencia actual.

Un ciclo es una estación física de la línea ("201-1"). La línea corre en DOS
carriles paralelos —arriba "201-1", abajo "201-2"— con el coche entre los dos,
y cada ciclo tiene su propio puesto de trabajo. La hoja de asistencia actual es
esa planta: los ciclos en dos filas azules, y en cada uno el número de puesto y
la letra de quien lo está cubriendo.

La decisión de fondo: **esto NO es un formato de captura**. Quién está en qué
puesto ya lo dice la asistencia diaria, y tener dos sitios donde escribir lo
mismo es la forma más rápida de acabar con dos verdades. Lo único que aporta
este formato, y lo único que guarda, es el MAPA:

    ciclo  ->  puesto de trabajo

La letra que se ve en cada casilla se JALA de la asistencia del día y cuadrante
elegidos; desde aquí no se puede cambiar. Es la misma información en otra
presentación, tal cual: si hay que corregir a una persona, se corrige en la
asistencia diaria, que es donde vive.

El mapa vive en la bitácora permanente del tablero (la misma de plantilla y
puestos), porque es estructura de la línea, no dato de un mes.
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import json
from dataclasses import dataclass

from . import almacen, rutas
from .catalogo import Catalogo, _fecha, _vigentes
from .dominio import Marca, Tipo

ENTIDAD = "ciclos"

# Cuántas columnas caben en un bloque del formato impreso. Al llegar a este
# número la línea "dobla" y sigue en el bloque de abajo.
COLUMNAS_POR_BLOQUE = 8

# Los dos carriles de la línea. El coche va en medio.
LINEA_1 = 1
LINEA_2 = 2
LINEAS = (LINEA_1, LINEA_2)

NOMBRE_LINEA = {
    LINEA_1: "Línea superior",
    LINEA_2: "Línea inferior",
}

# Geometría de una columna. Una columna es UN COCHE: un ciclo arriba, otro
# abajo, y hasta seis puestos alrededor —tres a cada lado— porque eso es lo
# que se ve en la planta.
#
#             ┌──────────────┐
#             │   ciclo ↑    │
#     ┌───────┼──────────────┼───────┐
#     │ puesto│              │ puesto│   fila 1
#     │ puesto│    COCHE     │ puesto│   fila 2
#     │ puesto│              │ puesto│   fila 3
#     └───────┼──────────────┼───────┘
#             │   ciclo ↓    │
#             └──────────────┘
#      lado 1                 lado 2
FILAS_POR_COLUMNA = 3
FILAS = (1, 2, 3)

LADO_IZQUIERDA = 1
LADO_DERECHA = 2
LADOS = (LADO_IZQUIERDA, LADO_DERECHA)

NOMBRE_LADO = {
    LADO_IZQUIERDA: "Izquierda",
    LADO_DERECHA: "Derecha",
}

# Cuántos puestos caben en una columna.
PUESTOS_POR_COLUMNA = FILAS_POR_COLUMNA * len(LADOS)


@dataclass
class Ciclo:
    """
    Una estación de la línea. El nombre es libre: «201-1», «H-14»…

    `orden` es la columna (el coche que tiene enfrente) y `linea` el carril.
    Dos ciclos con el mismo `orden` y distinta `linea` comparten coche.
    """

    id: str
    nombre: str
    orden: int = 0
    linea: int = LINEA_1
    vigente_desde: str = ""
    vigente_hasta: str = ""


@dataclass
class Posicion:
    """
    Dónde se hace un puesto de trabajo dentro de la línea.

    `ciclo_id` dice de qué estación cuelga; `fila` y `lado` lo ubican dentro de
    la columna. Antes bastaba el ciclo porque cada ciclo tenía un solo puesto;
    ahora una columna lleva hasta seis y hay que saber cuál va dónde.
    """

    puesto: int
    ciclo_id: str = ""
    fila: int = 1
    lado: int = LADO_IZQUIERDA
    vigente_desde: str = ""
    vigente_hasta: str = ""

    @property
    def lado_nombre(self) -> str:
        return NOMBRE_LADO.get(int(self.lado or 1), "")


@dataclass
class Casilla:
    """Lo que se pinta en una celda del formato."""

    ciclo: Ciclo
    puesto: int | None = None
    puesto_desc: str = ""
    nc: str = ""
    letra: str = ""
    nombre: str = ""
    marca: Marca | None = None

    @property
    def vacia(self) -> bool:
        return self.puesto is None

    @property
    def cubierto(self) -> bool:
        return bool(self.nc)

    @property
    def es_entrenamiento(self) -> bool:
        return bool(self.marca and self.marca.tipo is Tipo.ENTRENAMIENTO)

    @property
    def texto_puesto(self) -> str:
        """El número del puesto: va en el recuadro amarillo."""
        return "" if self.puesto is None else str(self.puesto)

    @property
    def texto_letra(self) -> str:
        """La letra de quien lo cubre: va en el recuadro verde."""
        return self.letra


def _aplicar_versiones(base: list, eventos: list[almacen.Evento], clase: str,
                       ident_de, construir) -> list:
    """
    Misma semántica que la plantilla y los puestos, por la misma razón.

    CON `vigente_desde`  -> versión nueva; la anterior se cierra el día previo.
                            Mover un puesto de ciclo en agosto no cambia dónde
                            estaba en julio.
    SIN `vigente_desde`  -> corrección de la versión vigente (un nombre mal
                            escrito, o cerrar con `vigente_hasta`).
    """
    versiones: dict[str, list] = {}
    for it in base:
        versiones.setdefault(ident_de(it), []).append(it)

    for ev in eventos:
        partes = ev.clave.split("|", 1)
        if len(partes) != 2 or partes[0] != clase:
            continue
        ident = partes[1]
        try:
            campos = json.loads(ev.valor) if ev.valor else {}
        except json.JSONDecodeError:
            continue
        if not campos:
            continue

        lista = versiones.get(ident)
        if not lista:
            versiones[ident] = [construir(ident, campos)]
            continue

        actual = lista[-1]
        desde = _fecha(campos.get("vigente_desde", ""))
        if desde:
            actual.vigente_hasta = (desde - dt.timedelta(days=1)).isoformat()
            lista.append(dataclasses.replace(
                actual, **{**campos, "vigente_hasta": ""}))
        else:
            for k, v in campos.items():
                if k in type(actual).__dataclass_fields__:
                    setattr(actual, k, v)

    return [it for lista in versiones.values() for it in lista]


class Distribucion:
    """El mapa de la línea de un tablero: ciclos y qué puesto va en cada uno."""

    def __init__(self, tablero_id: str, catalogo: Catalogo, journal=None):
        self.tablero_id = tablero_id
        self.catalogo = catalogo
        self.journal = journal
        self.recargar()

    def recargar(self) -> None:
        self._eventos = [e for e in almacen.leer_plantilla(self.tablero_id)
                         if e.entidad == ENTIDAD]

    # --------------------------------------------------------------- lectura

    def ciclos(self, a_fecha: dt.date | None = None) -> list[Ciclo]:
        def construir(ident, campos):
            campos = {k: v for k, v in campos.items()
                      if k in Ciclo.__dataclass_fields__}
            campos.setdefault("nombre", ident)
            campos.setdefault("orden", 0)
            campos.setdefault("linea", LINEA_1)
            campos["id"] = ident
            return Ciclo(**campos)

        todos = _aplicar_versiones([], self._eventos, "ciclo",
                                   lambda t: t.id, construir)
        vig = _vigentes(todos, a_fecha)
        return sorted(vig, key=lambda t: (int(t.orden or 0),
                                          int(t.linea or 1), t.nombre))

    def posiciones(self, a_fecha: dt.date | None = None) -> list[Posicion]:
        def construir(ident, campos):
            campos = {k: v for k, v in campos.items()
                      if k in Posicion.__dataclass_fields__}
            campos["puesto"] = int(ident)
            # Los mapas dibujados antes de que existieran `fila` y `lado` no
            # los traen. Se les da la primera casilla en vez de descartarlos:
            # un mapa a medias se recoloca en pantalla en un minuto, pero
            # perderlo obliga a rehacer la línea entera.
            campos.setdefault("fila", 1)
            campos.setdefault("lado", LADO_IZQUIERDA)
            return Posicion(**campos)

        todas = _aplicar_versiones([], self._eventos, "posicion",
                                   lambda p: str(p.puesto), construir)
        # Una posición sin ciclo es una posición retirada del mapa.
        return [p for p in _vigentes(todas, a_fecha) if p.ciclo_id]

    def rejilla(self, a_fecha: dt.date | None = None
                ) -> dict[int, dict[tuple[int, int], Posicion]]:
        """
        Las posiciones ordenadas por columna: {orden: {(fila, lado): Posicion}}.

        Es lo que necesita la pantalla para dibujar cada matriz sin recorrer
        la lista entera por casilla.
        """
        por_id = {t.id: t for t in self.ciclos(a_fecha)}
        out: dict[int, dict[tuple[int, int], Posicion]] = {}
        for p in self.posiciones(a_fecha):
            t = por_id.get(p.ciclo_id)
            if t is None:
                continue
            col = int(t.orden or 0)
            out.setdefault(col, {})[(int(p.fila or 1), int(p.lado or 1))] = p
        return out

    def casillas_libres(self, orden: int,
                        a_fecha: dt.date | None = None) -> list[tuple[int, int]]:
        """Las casillas (fila, lado) que quedan vacías en una columna."""
        ocupadas = set(self.rejilla(a_fecha).get(orden, {}))
        return [(f, l) for f in FILAS for l in LADOS if (f, l) not in ocupadas]

    def mapa(self, a_fecha: dt.date | None = None) -> dict[str, int]:
        """ciclo_id -> puesto. Si dos puestos chocan, gana el último."""
        return {p.ciclo_id: p.puesto for p in self.posiciones(a_fecha)}

    def ciclo_de_puesto(self, puesto: int,
                        a_fecha: dt.date | None = None) -> Posicion | None:
        return next((p for p in self.posiciones(a_fecha) if p.puesto == puesto),
                    None)

    def puestos_sin_ubicar(self, a_fecha: dt.date | None = None) -> list[int]:
        """
        Puestos del catálogo que todavía no tienen sitio en la línea.

        Es la lista de pendientes al configurar el formato por primera vez.
        """
        ubicados = {p.puesto for p in self.posiciones(a_fecha)}
        return [p.num for p in self.catalogo.puestos(self.tablero_id, a_fecha)
                if p.num not in ubicados]

    def columnas(self, a_fecha: dt.date | None = None
                 ) -> list[tuple[Ciclo | None, Ciclo | None]]:
        """
        Las columnas de la línea: (ciclo de arriba, ciclo de abajo).

        Una columna es un coche. Puede faltarle uno de los dos carriles, y en
        el formato impreso eso se ve como una celda vacía.
        """
        por_orden: dict[int, dict[int, Ciclo]] = {}
        for t in self.ciclos(a_fecha):
            por_orden.setdefault(int(t.orden or 0), {})[int(t.linea or 1)] = t
        return [(por_orden[o].get(LINEA_1), por_orden[o].get(LINEA_2))
                for o in sorted(por_orden)]

    def bloques(self, a_fecha: dt.date | None = None) -> list[list[tuple]]:
        """Las columnas repartidas en bloques, como el formato impreso."""
        cols = self.columnas(a_fecha)
        return [cols[i:i + COLUMNAS_POR_BLOQUE]
                for i in range(0, len(cols), COLUMNAS_POR_BLOQUE)]

    def siguiente_id(self) -> str:
        """
        Un identificador que NUNCA se haya usado en este tablero.

        Se mira la bitácora cruda y no los ciclos vigentes: un ciclo retirado
        ya no aparece en `ciclos()`, pero su historia sigue ahí. Reciclarle el
        identificador haría que el ciclo nuevo se leyera como una corrección
        del viejo y naciera ya retirado.
        """
        usados = {ev.clave.split("|", 1)[1] for ev in self._eventos
                  if ev.clave.startswith("ciclo|")}
        n = 1
        while f"t{n}" in usados:
            n += 1
        return f"t{n}"

    # -------------------------------------------------------------- escritura

    def _anexar(self, clave: str, campos: dict, motivo: str) -> None:
        if self.journal is None:
            raise RuntimeError("Esta distribución se abrió en modo consulta")
        u = self.journal.usuario
        ev = almacen.Evento(
            ts=almacen.ahora_iso(), usuario_nc=u.nc, usuario_nombre=u.nombre,
            rol=u.rol, pc=rutas.nombre_pc(), seq=0, entidad=ENTIDAD,
            tablero=self.tablero_id, clave=clave,
            valor=json.dumps(campos, ensure_ascii=False), motivo=motivo,
        )
        almacen.anexar_plantilla(self.tablero_id, [ev])
        self.recargar()

    def crear_ciclo(self, nombre: str, linea: int = LINEA_1,
                    orden: int | None = None,
                    motivo: str = "") -> tuple[bool, str]:
        nombre = nombre.strip()
        if not nombre:
            return False, "Escribe el nombre del ciclo, por ejemplo «201-1»."
        if linea not in LINEAS:
            return False, "La línea debe ser la superior o la inferior."
        actuales = self.ciclos()
        if any(t.nombre.lower() == nombre.lower() for t in actuales):
            return False, f"Ya existe un ciclo llamado «{nombre}»."
        if orden is None:
            orden = max((int(t.orden or 0) for t in actuales), default=0) + 1
        if any(int(t.orden or 0) == orden and int(t.linea or 1) == linea
               for t in actuales):
            return False, (
                f"La columna {orden} ya tiene un ciclo en la "
                f"{NOMBRE_LINEA[linea].lower()}."
            )
        self._anexar(f"ciclo|{self.siguiente_id()}",
                     {"nombre": nombre, "orden": orden, "linea": linea},
                     motivo or "Alta de ciclo")
        return True, f"Ciclo «{nombre}» agregado a la línea."

    def crear_columna(self, base: str, orden: int | None = None,
                      motivo: str = "") -> tuple[bool, str]:
        """
        Crea de un golpe los dos ciclos de una columna: «201» -> 201-1 y 201-2.

        Es como se nombran de verdad en la línea, y pedir los dos por separado
        obligaba a teclear el mismo número dos veces para nada.
        """
        base = base.strip().rstrip("-")
        if not base:
            return False, "Escribe el número de la columna, por ejemplo «201»."
        if orden is None:
            orden = max((int(t.orden or 0) for t in self.ciclos()),
                        default=0) + 1
        hechos = []
        for linea in LINEAS:
            ok, msg = self.crear_ciclo(f"{base}-{linea}", linea, orden, motivo)
            if not ok:
                return False, msg
            hechos.append(f"{base}-{linea}")
        return True, f"Columna agregada: {' y '.join(hechos)}."

    def renombrar_ciclo(self, ciclo_id: str, nombre: str, desde: dt.date | None,
                        motivo: str = "") -> tuple[bool, str]:
        """
        Con fecha, es un cambio real de la línea y nace una versión nueva.
        Sin fecha, es corregir un nombre mal escrito y se arregla en su sitio.
        """
        nombre = nombre.strip()
        if not nombre:
            return False, "Escribe el nombre nuevo."
        campos = {"nombre": nombre}
        if desde:
            campos["vigente_desde"] = desde.isoformat()
        self._anexar(f"ciclo|{ciclo_id}", campos,
                     motivo or "Cambio de nombre del ciclo")
        return True, f"El ciclo se llama ahora «{nombre}»."

    def retirar_ciclo(self, ciclo_id: str, hasta: dt.date,
                      motivo: str = "") -> tuple[bool, str]:
        if len(motivo.strip()) < 4:
            return False, "Escribe el motivo: queda en la bitácora."
        self._anexar(f"ciclo|{ciclo_id}",
                     {"vigente_hasta": hasta.isoformat()}, motivo)
        return True, ("El ciclo sale de la línea a partir de esa fecha. "
                      "Lo capturado antes se conserva.")

    def fijar_posicion(self, puesto: int, ciclo_id: str,
                       desde: dt.date | None = None, motivo: str = "",
                       fila: int = 1,
                       lado: int = LADO_IZQUIERDA) -> tuple[bool, str]:
        """
        Coloca un puesto en una casilla concreta de la línea.

        Lo que se comprueba es la CASILLA, no el ciclo: una columna tiene seis
        huecos y varios cuelgan del mismo ciclo, así que preguntar «¿está
        ocupado el ciclo?» rechazaba colocaciones perfectamente válidas.
        """
        orden = next((int(t.orden or 0) for t in self.ciclos(desde)
                      if t.id == ciclo_id), None)
        if orden is not None:
            ocupa = self.rejilla(desde).get(orden, {}).get((fila, lado))
            if ocupa is not None and ocupa.puesto != puesto:
                return False, (
                    f"Esa casilla ya la ocupa el puesto {ocupa.puesto}. "
                    f"Quítalo primero o elige otra."
                )
        campos = {"ciclo_id": ciclo_id, "fila": int(fila), "lado": int(lado)}
        if desde:
            campos["vigente_desde"] = desde.isoformat()
        self._anexar(f"posicion|{puesto}", campos,
                     motivo or "Ubicación del puesto en la línea")
        return True, f"El puesto {puesto} queda en esa casilla."

    def quitar_posicion(self, puesto: int, desde: dt.date | None = None,
                        motivo: str = "") -> tuple[bool, str]:
        campos = {"ciclo_id": ""}
        if desde:
            campos["vigente_desde"] = desde.isoformat()
        self._anexar(f"posicion|{puesto}", campos,
                     motivo or "El puesto sale del mapa de la línea")
        return True, f"El puesto {puesto} ya no aparece en la línea."

    def sembrar_por_defecto(self, columnas: int = 5,
                            motivo: str = "") -> int:
        """
        Deja una línea de arranque: 5 columnas, 10 ciclos numerados.

        Que el formato aparezca vacío la primera vez es la forma segura de que
        nadie lo use. Con una línea puesta, el portavoz ya solo renombra lo que
        no coincida y asigna puestos, que es trabajo de dos minutos.
        """
        if self.ciclos():
            return 0
        creados = 0
        for i in range(columnas):
            # Numeración por renglones, como el formato impreso: la línea de
            # arriba se recorre entera y luego la de abajo.
            for linea in LINEAS:
                n = i + 1 if linea == LINEA_1 else columnas + i + 1
                ok, _ = self.crear_ciclo(f"Ciclo {n}", linea, i + 1,
                                         motivo or "Línea inicial")
                if ok:
                    creados += 1
        return creados

    def agregar_columna(self, motivo: str = "") -> tuple[bool, str]:
        """Una columna más al final, con sus dos ciclos ya numerados."""
        cols = self.columnas()
        n = len(cols)
        orden = max((int(t.orden or 0) for t in self.ciclos()), default=0) + 1
        usados = {t.nombre for t in self.ciclos()}
        creados = []
        for linea in LINEAS:
            k = n + 1
            while f"Ciclo {k}" in usados:
                k += 1
            nombre = f"Ciclo {k}"
            usados.add(nombre)
            ok, msg = self.crear_ciclo(nombre, linea, orden,
                                       motivo or "Columna agregada a la línea")
            if not ok:
                return False, msg
            creados.append(nombre)
        return True, f"Columna agregada: {' y '.join(creados)}."

    def quitar_columna(self, orden: int, motivo: str, fecha: dt.date | None = None) -> tuple[bool, str]:
        """
        Retira UNA columna entera, la que sea. No borra: la cierra con fecha.

        Se quita la columna completa —sus dos ciclos y los seis puestos que
        tuviera colocados— porque es la unidad con la que se piensa la línea:
        un coche entra o no entra, no medio coche.

        Lo capturado con esa columna sigue en la bitácora y en el histórico; lo
        único que cambia es que deja de dibujarse a partir de hoy (o de la fecha dada).
        """
        if len(motivo.strip()) < 4:
            return False, "Escribe el motivo: queda en la bitácora."

        # Se usa la fecha solicitada para saber qué había en la línea ESE día
        ciclos = [t for t in self.ciclos(fecha) if int(t.orden or 0) == orden]
        posiciones = [p for p in self.posiciones(fecha)
                      if p.ciclo_id in {t.id for t in ciclos}]
        rejilla = self.rejilla(fecha).get(orden, {})
        posiciones += [p for p in rejilla.values() if p not in posiciones]
        if not ciclos and not posiciones:
            return False, "Esa columna ya no está en la línea."

        # Se toma la fecha elegida; si no viene, se usa hoy.
        dia_referencia = fecha or dt.date.today()
        # Vigente HASTA el día anterior a la fecha elegida
        ayer = dia_referencia - dt.timedelta(days=1)
        
        con_puesto = sorted({str(p.puesto) for p in posiciones})
        for p in posiciones:
            # Se le pasa el dia_referencia para que sepa cuándo sale el puesto
            self.quitar_posicion(p.puesto, desde=dia_referencia, motivo=motivo)
        for t in ciclos:
            self.retirar_ciclo(t.id, ayer, motivo)

        nombres = " y ".join(t.nombre for t in ciclos) or f"columna {orden}"
        aviso = ""
        if con_puesto:
            aviso = (f"\n\nLos puestos {', '.join(con_puesto)} quedaron sin "
                     f"sitio en la línea; vuelve a colocarlos donde toque.")
        return True, f"Se retiró la columna ({nombres}).{aviso}"

    def quitar_ultima_columna(self, motivo: str, fecha: dt.date | None = None) -> tuple[bool, str]:
        """La última columna de la línea. Atajo de `quitar_columna`."""
        ordenes = sorted({int(t.orden or 0) for t in self.ciclos(fecha)})
        if not ordenes:
            return False, "La línea ya está vacía."
        return self.quitar_columna(ordenes[-1], motivo, fecha)

    def sembrar_desde_puestos(self, base: int = 201,
                              motivo: str = "") -> int:
        """
        Arranque rápido: una columna por cada dos puestos, ya colocados.

        La primera vez que se abre el formato no hay nada, y pedirle a un
        portavoz que dé de alta veinte ciclos a mano antes de ver algo es la
        forma segura de que no lo use nunca. Esto deja una línea razonable que
        después se ajusta con los nombres reales.
        """
        pendientes = self.puestos_sin_ubicar()
        if not pendientes:
            return 0
        creadas = 0
        arranque = max((int(t.orden or 0) for t in self.ciclos()), default=0)
        for i in range(0, len(pendientes), 2):
            orden = arranque + creadas + 1
            ok, _ = self.crear_columna(str(base + creadas), orden, motivo)
            if not ok:
                continue
            nuevos = {int(t.linea): t for t in self.ciclos()
                      if int(t.orden or 0) == orden}
            # Uno a cada lado del coche. Los dos colgaban del mismo ciclo pero
            # en la misma casilla (fila 1, izquierda), y como `fijar_posicion`
            # comprueba la CASILLA y no el ciclo, el segundo se rechazaba en
            # silencio: la mitad de los puestos se quedaba sin ubicar.
            for (linea, lado), puesto in zip(zip(LINEAS, LADOS), pendientes[i:i + 2]):
                ciclo = nuevos.get(linea) or next(iter(nuevos.values()), None)
                if ciclo is not None:
                    self.fijar_posicion(puesto, ciclo.id, motivo=motivo, lado=lado)
            creadas += 1
        return creadas


# ------------------------------------------------------- unión con asistencia

def ocupacion(distribucion: Distribucion, asistencia, fecha: dt.date,
              cuadrante: int) -> dict[str, Casilla]:
    """
    El formato de un día y cuadrante: cada ciclo con su puesto y su letra.

    La letra NO se guarda aquí: se JALA de la asistencia diaria. Si alguien
    está de aprendiz en el puesto (E9), también aparece, marcado como tal.
    """
    cat = distribucion.catalogo
    tid = distribucion.tablero_id
    mapa = distribucion.mapa(fecha)

    # Quién está en cada puesto ese día y cuadrante, según la asistencia.
    por_puesto: dict[int, tuple] = {}
    for c in asistencia.plantilla(fecha):
        m = asistencia.marca(fecha, c.nc, cuadrante)
        if m.puesto is None or not m.ocupa_puesto:
            continue
        # El titular manda sobre el aprendiz: es quien responde del puesto.
        previo = por_puesto.get(m.puesto)
        if previo is None or m.tipo is Tipo.PUESTO:
            por_puesto[m.puesto] = (c, m)

    out: dict[str, Casilla] = {}
    for t in distribucion.ciclos(fecha):
        puesto = mapa.get(t.id)
        casilla = Casilla(ciclo=t, puesto=puesto)
        if puesto is not None:
            casilla.puesto_desc = cat.puesto_desc(tid, puesto, fecha)
            quien = por_puesto.get(puesto)
            if quien:
                c, m = quien
                casilla.nc, casilla.letra = c.nc, c.letra
                casilla.nombre, casilla.marca = c.nombre, m
        out[t.id] = casilla
    return out


def rejilla_del_dia(distribucion: Distribucion, asistencia, fecha: dt.date,
                    cuadrante: int) -> dict[int, dict]:
    """
    La línea de un día y cuadrante, columna por columna.

    Devuelve {orden: {"arriba": Ciclo|None, "abajo": Ciclo|None,
                      "casillas": {(fila, lado): Casilla}}}

    Es la forma que necesita la pantalla: una columna es un coche, con su ciclo
    arriba, el de abajo, y los puestos repartidos a los dos lados. `ocupacion`
    sigue existiendo y devuelve lo mismo indexado por ciclo, que es lo que
    necesita el resumen.
    """
    cat = distribucion.catalogo
    tid = distribucion.tablero_id

    por_puesto: dict[int, tuple] = {}
    for c in asistencia.plantilla(fecha):
        m = asistencia.marca(fecha, c.nc, cuadrante)
        if m.puesto is None or not m.ocupa_puesto:
            continue
        previo = por_puesto.get(m.puesto)
        if previo is None or m.tipo is Tipo.PUESTO:
            por_puesto[m.puesto] = (c, m)

    ciclos_por_col: dict[int, dict[int, Ciclo]] = {}
    for t in distribucion.ciclos(fecha):
        ciclos_por_col.setdefault(int(t.orden or 0), {})[int(t.linea or 1)] = t

    rejilla = distribucion.rejilla(fecha)
    out: dict[int, dict] = {}
    for orden in sorted(set(ciclos_por_col) | set(rejilla)):
        lados = ciclos_por_col.get(orden, {})
        casillas: dict[tuple[int, int], Casilla] = {}
        for (fila, lado), pos in rejilla.get(orden, {}).items():
            ciclo = lados.get(LINEA_1) or lados.get(LINEA_2)
            cas = Casilla(ciclo=ciclo, puesto=pos.puesto)
            cas.puesto_desc = cat.puesto_desc(tid, pos.puesto, fecha)
            quien = por_puesto.get(pos.puesto)
            if quien:
                c, m = quien
                cas.nc, cas.letra, cas.nombre, cas.marca = c.nc, c.letra, c.nombre, m
            casillas[(fila, lado)] = cas
        out[orden] = {
            "arriba": lados.get(LINEA_1),
            "abajo": lados.get(LINEA_2),
            "casillas": casillas,
        }
    return out


def resumen_rejilla(rejilla: dict[int, dict]) -> dict:
    """
    Cifras de la cabecera a partir de la rejilla nueva.

    `resumen` cuenta sobre `ocupacion`, que indexa por ciclo, y desde que una
    columna admite seis puestos eso se queda corto: dos ciclos no pueden
    representar seis casillas. Aquí se cuentan las casillas, que es lo que hay.
    """
    todas = [c for datos in rejilla.values()
             for c in datos.get("casillas", {}).values() if not c.vacia]
    cubiertas = [c for c in todas if c.cubierto]
    return {
        "posiciones": len(todas),
        "cubiertas": len(cubiertas),
        "descubiertas": len(todas) - len(cubiertas),
        "aprendices": sum(1 for c in cubiertas if c.es_entrenamiento),
    }


def resumen(casillas: dict[str, Casilla]) -> dict:
    """Cifras de la cabecera: cuántos ciclos hay y cuántos están cubiertos."""
    con_puesto = [c for c in casillas.values() if not c.vacia]
    cubiertos = [c for c in con_puesto if c.cubierto]
    return {
        "posiciones": len(con_puesto),
        "cubiertas": len(cubiertos),
        "descubiertas": len(con_puesto) - len(cubiertos),
        "aprendices": sum(1 for c in cubiertos if c.es_entrenamiento),
    }
