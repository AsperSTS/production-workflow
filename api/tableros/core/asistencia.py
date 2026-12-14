"""
Estado y validaciones de la asistencia de un tablero-mes.

Clave de celda:  "<fecha ISO>|<NC>|<cuadrante>"
Se indexa por NUMERO DE CONTROL, no por letra: la letra es presentacion y el GS
puede reordenarla; el NC es lo que identifica a la persona para siempre.

Clave de encabezado del mes: "meta|turno" (el turno lo fija el GS, no se automatiza).
"""
from __future__ import annotations

import datetime as dt
from collections import defaultdict
from dataclasses import dataclass
from enum import IntEnum

from . import almacen, dominio
from .catalogo import Catalogo, Colaborador
from .dominio import Marca, Tipo, parse_marca

ENTIDAD = "asistencia"


class Nivel(IntEnum):
    INFO = 0
    ALERTA = 1
    BLOQUEO = 2


ETIQUETA_NIVEL = {
    Nivel.BLOQUEO: "Debe corregirse",
    Nivel.ALERTA: "Conviene revisar",
    Nivel.INFO: "Información",
}


@dataclass(frozen=True)
class Alerta:
    """
    Un hallazgo. Se cuenta lo mismo tres veces a distinta profundidad para que
    el GS entienda sin adivinar:
        titulo  -> que tipo de problema es (identificable de un vistazo)
        detalle -> que pasa exactamente, con nombres y numeros
        accion  -> que tiene que hacer para resolverlo
    """

    nivel: Nivel
    titulo: str
    detalle: str
    accion: str = ""
    nc: str = ""
    cuadrante: int | None = None
    puesto: int | None = None

    @property
    def icono(self) -> str:
        return {Nivel.INFO: "i", Nivel.ALERTA: "!", Nivel.BLOQUEO: "X"}[self.nivel]

    @property
    def ubicacion(self) -> str:
        return f"Cuadrante {self.cuadrante}" if self.cuadrante else "Todo el turno"


def clave(fecha: dt.date, nc: str, cuadrante: int) -> str:
    return f"{fecha.isoformat()}|{nc}|{cuadrante}"


class Asistencia:
    """Vista mutable de un tablero-mes. Todo cambio pasa por el journal."""

    def __init__(self, tablero_id: str, anio: int, mes: int,
                 catalogo: Catalogo, journal: almacen.Journal):
        self.tablero_id = tablero_id
        self.anio = anio
        self.mes = mes
        self.catalogo = catalogo
        self.journal = journal
        self.tablero = catalogo.tablero(tablero_id)
        self.estado = almacen.reconstruir(tablero_id, anio, mes)
        self._flex: dict[tuple[str, int], int] | None = None

    # ------------------------------------------------------------- lectura

    @property
    def dias(self) -> list[dt.date]:
        return dominio.dias_del_mes(self.anio, self.mes)

    def plantilla(self, fecha: dt.date | None = None) -> list[Colaborador]:
        """Plantilla vigente. Para el mes usamos el ultimo dia como referencia."""
        ref = fecha or self.dias[-1]
        pl = self.catalogo.plantilla(self.tablero_id, ref)
        return sorted(pl, key=_orden_letra)

    def puestos(self, fecha: dt.date | None = None):
        return self.catalogo.puestos(self.tablero_id, fecha or self.dias[-1])

    def marca(self, fecha: dt.date, nc: str, cuadrante: int) -> Marca:
        return parse_marca(self.estado.get(ENTIDAD, clave(fecha, nc, cuadrante)))

    def autor(self, fecha: dt.date, nc: str, cuadrante: int):
        return self.estado.autor(ENTIDAD, clave(fecha, nc, cuadrante))

    @property
    def turno(self) -> str:
        """Turno vigente al final del mes (el que ve la cabecera del formato)."""
        return self.turno_de(self.dias[-1])

    def turno_de(self, fecha: dt.date) -> str:
        """
        Turno de un día concreto.

        Los turnos rotan, y a veces a mitad de mes. Cada cambio se guarda con la
        fecha desde la que aplica; el turno de un día es el último fijado en esa
        fecha o antes, y si no hay ninguno, el del mes.
        """
        vigente = self.estado.get(ENTIDAD, "meta|turno", "")
        for k, v in sorted(self.estado.de_entidad(ENTIDAD).items()):
            if not k.startswith("turno|"):
                continue
            try:
                desde = dt.date.fromisoformat(k.split("|", 1)[1])
            except ValueError:
                continue
            if desde <= fecha:
                vigente = v
        return vigente

    def preparar_turno(self, turno: str) -> None:
        """
        Turno elegido al abrir el tablero, sin escribir nada todavía.

        Entrar a consultar no debe dejar rastro: si el GS se equivocó de tablero
        y sale sin capturar, el mes queda exactamente como estaba. El turno se
        graba en el primer cambio real.
        """
        self._turno_pendiente = turno or ""

    def _asegurar_turno(self, fecha: dt.date | None = None) -> None:
        pendiente = getattr(self, "_turno_pendiente", "")
        if pendiente and not self.turno_de(fecha or self.dias[0]):
            self._turno_pendiente = ""
            self.fijar_turno(pendiente)

    def dia_capturado(self, fecha: dt.date) -> bool:
        return any(
            not self.marca(fecha, c.nc, q).vacia
            for c in self.plantilla(fecha) for q in dominio.CUADRANTES
        )

    # ------------------------------------------------------------ escritura

    def fijar(self, fecha: dt.date, nc: str, cuadrante: int,
              marca: Marca, motivo: str = "",
              autorizado_por: str = "") -> None:
        k = clave(fecha, nc, cuadrante)
        anterior = self.estado.get(ENTIDAD, k)
        nuevo = str(marca)
        if anterior == nuevo:
            return
        self._asegurar_turno(fecha)
        self.journal.registrar(ENTIDAD, k, nuevo, anterior, motivo,
                               autorizado_por)
        if nuevo:
            self.estado.valores[(ENTIDAD, k)] = nuevo
        else:
            self.estado.valores.pop((ENTIDAD, k), None)

    def fijar_turno(self, turno: str, motivo: str = "") -> None:
        """Turno base del mes."""
        anterior = self.estado.get(ENTIDAD, "meta|turno", "")
        if anterior == turno:
            return
        self.journal.registrar(ENTIDAD, "meta|turno", turno, anterior, motivo)
        self.estado.valores[(ENTIDAD, "meta|turno")] = turno

    def fijar_turno_desde(self, fecha: dt.date, turno: str,
                          motivo: str = "") -> None:
        """
        Cambio de turno a mitad de mes: aplica de esa fecha en adelante y deja
        intacto lo capturado en los días anteriores.
        """
        if fecha == self.dias[0]:
            self.fijar_turno(turno, motivo)
            return
        k = f"turno|{fecha.isoformat()}"
        anterior = self.estado.get(ENTIDAD, k)
        if anterior == turno:
            return
        self.journal.registrar(ENTIDAD, k, turno, anterior, motivo)
        if turno:
            self.estado.valores[(ENTIDAD, k)] = turno
        else:
            self.estado.valores.pop((ENTIDAD, k), None)

    def cambios_de_turno(self) -> list[tuple[dt.date, str]]:
        """Los cambios de turno del mes, en orden, para mostrarlos y exportarlos."""
        out = []
        for k, v in sorted(self.estado.de_entidad(ENTIDAD).items()):
            if k.startswith("turno|"):
                try:
                    out.append((dt.date.fromisoformat(k.split("|", 1)[1]), v))
                except ValueError:
                    continue
        return out

    def fijar_flex(self, nc: str, puesto: int, nivel: int, motivo: str = "") -> None:
        """Nivel de habilidad 0-4. La usara la pantalla de flexmatrix."""
        k = f"{nc}|{puesto}"
        anterior = self.estado.get("flex", k)
        valor = str(nivel)
        if anterior == valor:
            return
        self._asegurar_turno()
        self.journal.registrar("flex", k, valor, anterior, motivo)
        self.estado.valores[("flex", k)] = valor
        self._flex = None

    # --------------------------------- matriz: externos y cobertura fuera

    def externos(self) -> list[dict]:
        """
        Colaboradores de otros equipos que pueden cubrir ciclos en este grupo.
        En el formato impreso son los renglones OE del pie de la matriz.
        """
        import json
        out = []
        for k, v in sorted(self.estado.de_entidad("externo").items()):
            try:
                d = json.loads(v)
            except json.JSONDecodeError:
                continue
            d["nc"] = k
            out.append(d)
        return sorted(out, key=lambda d: (d.get("grupo", ""), d.get("nombre", "")))

    def alta_externo(self, nc: str, nombre: str, grupo: str, motivo: str = "") -> None:
        import json
        clave = nc.strip()
        anterior = self.estado.get("externo", clave)
        valor = json.dumps({"nombre": nombre.strip().upper(), "grupo": grupo.strip()},
                           ensure_ascii=False)
        if anterior == valor:
            return
        self.journal.registrar("externo", clave, valor, anterior, motivo)
        self.estado.valores[("externo", clave)] = valor

    def quitar_externo(self, nc: str, motivo: str = "") -> None:
        anterior = self.estado.get("externo", nc)
        if not anterior:
            return
        self.journal.registrar("externo", nc, "", anterior, motivo)
        self.estado.valores.pop(("externo", nc), None)

    def grupos_cobertura(self) -> list[str]:
        """Grupos hacia los que este equipo puede prestar gente."""
        crudo = self.estado.get("cobertura", "grupos")
        if not crudo:
            return []
        import json
        try:
            return [str(g) for g in json.loads(crudo)]
        except json.JSONDecodeError:
            return []

    def fijar_grupos_cobertura(self, grupos: list[str], motivo: str = "") -> None:
        import json
        anterior = self.estado.get("cobertura", "grupos")
        valor = json.dumps(grupos, ensure_ascii=False)
        if anterior == valor:
            return
        self.journal.registrar("cobertura", "grupos", valor, anterior, motivo)
        self.estado.valores[("cobertura", "grupos")] = valor

    def cubre_en(self, nc: str, grupo: str) -> bool:
        return self.estado.get("cobertura", f"{nc}|{grupo}") == "1"

    def fijar_cobertura(self, nc: str, grupo: str, puede: bool,
                        motivo: str = "") -> None:
        clave = f"{nc}|{grupo}"
        anterior = self.estado.get("cobertura", clave)
        valor = "1" if puede else ""
        if anterior == valor:
            return
        self.journal.registrar("cobertura", clave, valor, anterior, motivo)
        if valor:
            self.estado.valores[("cobertura", clave)] = valor
        else:
            self.estado.valores.pop(("cobertura", clave), None)

    def quitar_flex(self, nc: str, puesto: int, motivo: str = "") -> None:
        k = f"{nc}|{puesto}"
        anterior = self.estado.get("flex", k)
        if not anterior:
            return
        self.journal.registrar("flex", k, "", anterior, motivo)
        self.estado.valores.pop(("flex", k), None)
        self._flex = None

    def marcar_no_laborable(self, fecha: dt.date, motivo: str = "",
                            autorizado_por: str = "") -> None:
        for c in self.plantilla(fecha):
            for q in dominio.CUADRANTES:
                self.fijar(fecha, c.nc, q, Marca(Tipo.NO_LABORABLE), motivo,
                           autorizado_por)

    # ----------------------------------------------------------- validacion

    def nivel_flex(self, nc: str, puesto: int) -> int | None:
        """
        Nivel de habilidad segun la flexmatrix vigente (0-4), o None si aun no
        se ha capturado. Mientras la flexmatrix no exista, las reglas que
        dependen de ella se degradan a informativas en lugar de bloquear.
        """
        if self._flex is None:
            self._flex = _leer_flex(self.estado)
        return self._flex.get((nc, puesto))

    def invalidar_flex(self) -> None:
        """Llamar tras capturar la matriz para que las validaciones la vean."""
        self._flex = None

    # ------------------------------- arrastrar la matriz de un mes a otro

    def mes_con_flex_anterior(self, hasta_atras: int = 12
                               ) -> tuple[int, int] | None:
        """
        El mes mas reciente ANTES de este que tenga matriz capturada.

        La matriz de habilidades no cambia de un mes a otro salvo que alguien
        se califique: obligar al portavoz a recapturar 14 personas por 10
        puestos cada primero de mes es la forma segura de que deje de usarla.
        """
        anio, mes = self.anio, self.mes
        for _ in range(hasta_atras):
            mes -= 1
            if mes == 0:
                anio, mes = anio - 1, 12
            est = almacen.reconstruir(self.tablero_id, anio, mes)
            if any(k for k in est.de_entidad("flex")):
                return anio, mes
        return None

    def resumen_flex_de(self, anio: int, mes: int) -> dict:
        """Que hay en la matriz de ese mes, para poder decirlo antes de traerla."""
        est = almacen.reconstruir(self.tablero_id, anio, mes)
        niveles = _leer_flex(est)
        return {
            "calificaciones": len(niveles),
            "personas": len({nc for nc, _p in niveles}),
            "puestos": len({p for _nc, p in niveles}),
            "externos": len(est.de_entidad("externo")),
        }

    def copiar_flex_desde(self, anio: int, mes: int,
                           motivo: str = "") -> int:
        """
        Trae la matriz de otro mes a este. Devuelve cuantas calificaciones.

        NO es una migracion silenciosa: se copia como capturas nuevas de este
        mes, firmadas por quien las trae y con su motivo, asi que la auditoria
        ve exactamente de donde salieron. El mes de origen no se toca.

        Lo ya capturado en este mes manda: si alguien recalifico a una persona
        aqui, traer el mes anterior no le pisa el dato nuevo.
        """
        if (anio, mes) == (self.anio, self.mes):
            return 0
        origen = almacen.reconstruir(self.tablero_id, anio, mes)
        nota = motivo or (
            f"Matriz traida de {dominio.nombre_mes(mes)} {anio}")

        copiadas = 0
        for clave, valor in origen.de_entidad("flex").items():
            if self.estado.get("flex", clave):
                continue
            self.journal.registrar("flex", clave, valor, "", nota)
            self.estado.valores[("flex", clave)] = valor
            copiadas += 1

        # Los colaboradores de otros equipos y su cobertura son parte de la
        # misma hoja: traer la matriz sin ellos la dejaria a medias.
        for entidad in ("externo", "cobertura"):
            for clave, valor in origen.de_entidad(entidad).items():
                if self.estado.get(entidad, clave):
                    continue
                self.journal.registrar(entidad, clave, valor, "", nota)
                self.estado.valores[(entidad, clave)] = valor

        if copiadas:
            self._flex = None
        return copiadas

    @property
    def hay_flex(self) -> bool:
        if self._flex is None:
            self._flex = _leer_flex(self.estado)
        return bool(self._flex)

    def niveles_de(self, nc: str) -> dict[int, int]:
        """Todos los niveles capturados de una persona: {puesto: nivel}."""
        if self._flex is None:
            self._flex = _leer_flex(self.estado)
        return {p: n for (c, p), n in self._flex.items() if c == nc}

    def puede_ser_titular(self, nc: str, puesto: int) -> bool:
        nivel = self.nivel_flex(nc, puesto)
        return nivel is not None and nivel >= dominio.NIVEL_MINIMO_TITULAR

    def tutores_de(self, puesto: int, fecha: dt.date) -> list[str]:
        """Quienes pueden capacitar en ese puesto (nivel 3 o mas)."""
        return [
            c.nc for c in self.plantilla(fecha)
            if (self.nivel_flex(c.nc, puesto) or 0) >= dominio.NIVEL_TUTOR
        ]

    def validar_dia(self, fecha: dt.date) -> list[Alerta]:
        plantilla = self.plantilla(fecha)
        alertas: list[Alerta] = []
        por_nc = {c.nc: c for c in plantilla}

        def nombre(nc: str) -> str:
            c = por_nc.get(nc)
            return c.corto.title() if c else nc

        def desc(p: int) -> str:
            return f"puesto {p} ({self.catalogo.puesto_desc(self.tablero_id, p, fecha)})"

        # La matriz de habilidades es requisito: sin ella no se puede afirmar
        # que nadie esta en un puesto para el que no esta calificado.
        if not self.hay_flex:
            alertas.append(Alerta(
                Nivel.BLOQUEO,
                "Falta la matriz de habilidades",
                f"No hay matriz de habilidades capturada para "
                f"{dominio.nombre_mes(self.mes)} {self.anio}, así que no se puede "
                f"verificar si cada colaborador está calificado para su puesto.",
                "Ve a la pestaña Matriz de habilidades y captura los niveles del mes.",
            ))

        for q in dominio.CUADRANTES:
            ocupacion: dict[int, list[tuple[str, Marca]]] = defaultdict(list)
            for c in plantilla:
                m = self.marca(fecha, c.nc, q)
                if m.ocupa_puesto:
                    ocupacion[m.puesto].append((c.nc, m))

            for puesto, ocupantes in sorted(ocupacion.items()):
                titulares = [nc for nc, m in ocupantes if m.tipo is Tipo.PUESTO]
                aprendices = [nc for nc, m in ocupantes if m.tipo is Tipo.ENTRENAMIENTO]

                # Un puesto admite un titular del grupo y, como mucho, un
                # refuerzo de fuera. Es lo que pasa de verdad cuando la línea
                # va apretada: llega alguien de otro grupo o un externo y
                # trabajan el puesto entre dos. Lo que sigue sin tener sentido
                # es DOS del propio grupo: eso es un error de captura, porque
                # significa que uno de los dos no está donde dice estar.
                del_grupo = [n for n in titulares
                             if (por_nc.get(n) is None or por_nc[n].es_del_grupo)]
                apoyos = [n for n in titulares if n not in del_grupo]

                if len(del_grupo) > 1:
                    alertas.append(Alerta(
                        Nivel.BLOQUEO, "Dos personas del grupo en el mismo puesto",
                        f"{' y '.join(nombre(n) for n in del_grupo)} están los dos "
                        f"como titulares del {desc(puesto)}, y los dos son de "
                        f"este grupo.",
                        f"Deja a una sola persona. Si la otra se está entrenando, "
                        f"márcala como E{puesto}; si vino de apoyo, dala de alta "
                        f"como apoyo exterior o de otro grupo.",
                        del_grupo[1], q, puesto,
                    ))
                elif len(apoyos) > 1:
                    alertas.append(Alerta(
                        Nivel.BLOQUEO, "Dos personas de apoyo en el mismo puesto",
                        f"{' y '.join(nombre(n) for n in apoyos)} están los dos "
                        f"como titulares del {desc(puesto)} y ninguno es del "
                        f"grupo.",
                        f"El apoyo refuerza a alguien del grupo, no lo sustituye "
                        f"por partida doble. Deja uno solo en el {desc(puesto)}.",
                        apoyos[1], q, puesto,
                    ))

                for nc_ap in aprendices:
                    if not titulares:
                        alertas.append(Alerta(
                            Nivel.BLOQUEO, "Aprendiz sin tutor en el puesto",
                            f"{nombre(nc_ap)} está en entrenamiento en el {desc(puesto)} "
                            f"pero nadie más ocupa ese puesto.",
                            f"Asigna a alguien calificado como titular del puesto "
                            f"{puesto}, o cambia a {nombre(nc_ap)} de puesto.",
                            nc_ap, q, puesto,
                        ))
                        continue
                    if self.hay_flex and not any(
                        (self.nivel_flex(t, puesto) or 0) >= dominio.NIVEL_TUTOR
                        for t in titulares
                    ):
                        alertas.append(Alerta(
                            Nivel.BLOQUEO, "El tutor no puede capacitar",
                            f"{nombre(nc_ap)} se entrena en el {desc(puesto)}, pero "
                            f"{' ni '.join(nombre(t) for t in titulares)} tiene nivel "
                            f"{dominio.NIVEL_TUTOR} en ese puesto.",
                            f"Pon como titular a alguien con nivel {dominio.NIVEL_TUTOR} "
                            f"({dominio.NIVEL_CORTO[dominio.NIVEL_TUTOR].lower()}).",
                            nc_ap, q, puesto,
                        ))

            cubiertos_dia = {
                self.marca(fecha, c.nc, qq).puesto
                for c in plantilla for qq in dominio.CUADRANTES
                if self.marca(fecha, c.nc, qq).tipo is Tipo.PUESTO
            }
            for p in sorted(x for x in cubiertos_dia if x not in ocupacion):
                alertas.append(Alerta(
                    Nivel.ALERTA, "Puesto sin cubrir",
                    f"El {desc(p)} se cubrió en otros momentos del turno pero queda "
                    f"vacío en este cuadrante.",
                    "Asigna a alguien o confirma que la línea no lo requería.",
                    "", q, p,
                ))

        for c in plantilla:
            marcas = [self.marca(fecha, c.nc, q) for q in dominio.CUADRANTES]

            for q, m in zip(dominio.CUADRANTES, marcas):
                if m.tipo is not Tipo.PUESTO:
                    continue
                nivel = self.nivel_flex(c.nc, m.puesto)
                if nivel is None:
                    if self.hay_flex:
                        alertas.append(Alerta(
                            Nivel.BLOQUEO, "Sin nivel registrado para el puesto",
                            f"{nombre(c.nc)} está en el {desc(m.puesto)} pero no tiene "
                            f"nivel capturado en la matriz de habilidades.",
                            f"Registra su nivel en la matriz, o márcalo como "
                            f"E{m.puesto} si apenas está aprendiendo.",
                            c.nc, q, m.puesto,
                        ))
                    continue
                if nivel < dominio.NIVEL_MINIMO_TITULAR:
                    alertas.append(Alerta(
                        Nivel.BLOQUEO, "No está calificado para ese puesto",
                        f"{nombre(c.nc)} está como titular del {desc(m.puesto)}, "
                        f"pero su nivel es {nivel} "
                        f"({dominio.NIVEL_CORTO[nivel].lower()}). Para ser titular se "
                        f"requiere nivel {dominio.NIVEL_MINIMO_TITULAR} o más.",
                        f"Márcalo como E{m.puesto} junto a un titular con nivel "
                        f"{dominio.NIVEL_TUTOR}, o cámbialo de puesto.",
                        c.nc, q, m.puesto,
                    ))

            ocupados = [m.puesto for m in marcas if m.tipo is Tipo.PUESTO]
            if len(ocupados) == len(dominio.CUADRANTES) and len(set(ocupados)) == 1:
                alertas.append(Alerta(
                    Nivel.ALERTA, "No hubo rotación",
                    f"{nombre(c.nc)} permaneció en el {desc(ocupados[0])} durante "
                    f"los cuatro cuadrantes del turno.",
                    "La rotación es cada dos horas: cambia al menos un cuadrante.",
                    c.nc, None, ocupados[0],
                ))

        return sorted(alertas, key=lambda a: (-a.nivel, a.cuadrante or 0, a.titulo))

    def bloqueos_del_mes(self) -> dict[dt.date, int]:
        out = {}
        for d in self.dias:
            if self.dia_capturado(d):
                n = sum(1 for a in self.validar_dia(d) if a.nivel is Nivel.BLOQUEO)
                if n:
                    out[d] = n
        return out


def _orden_letra(c: Colaborador) -> tuple:
    """
    PV primero, luego A, B, C... y el apoyo al final.

    El refuerzo va abajo por la misma razon que en el formato impreso: la
    plantilla del grupo es la lista estable y se busca por posicion, mientras
    que quien viene de fuera cambia de un dia a otro.
    """
    if c.es_gs or c.letra == "PV":
        return (0, "", "")
    return (2 if c.es_apoyo else 1, len(c.letra), c.letra)


def _leer_flex(estado: almacen.Estado) -> dict[tuple[str, int], int]:
    """
    Niveles de la flexmatrix del mes. Clave "<NC>|<puesto>" -> nivel 0-4.

    Sale del mismo estado ya reconstruido, no de una segunda lectura a disco:
    asi refleja tambien lo capturado en esta misma sesion.

    La pantalla de captura de flexmatrix llega en una fase posterior; mientras
    no exista, esto viene vacio y las reglas que dependen de ella no bloquean.
    """
    out: dict[tuple[str, int], int] = {}
    for k, v in estado.de_entidad("flex").items():
        partes = k.split("|")
        if len(partes) == 2 and partes[1].isdigit() and str(v).isdigit():
            out[(partes[0], int(partes[1]))] = int(v)
    return out
