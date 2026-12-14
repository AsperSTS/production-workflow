"""
Las listas cerradas de la planta: regla de trabajo, unidad y centro de costos.

Existen para que nadie vuelva a teclear "M/G-MA1.1" a mano. Un formulario con
campo libre produce "MA1.1", "M/G MA1.1", "m/g-ma1.1" y "MA 1.1", y despues no
hay forma de agrupar por unidad en el tablero de control sin limpiar a mano.

Los valores viven AQUI, en el codigo: una instalacion nueva arranca con la
planta entera cargada sin depender de ningun archivo.

En el MVP un catalogos.json junto a los datos mandaba sobre el codigo, para
poder editar un centro de costos con el Bloc de notas sin recompilar. En la
web desplegar es subir una version, asi que ese archivo ya no hace falta; si
algun dia se quiere editar desde la aplicacion, ira a la base con su bitacora
como todo lo demas.

La relacion centro de costos -> banda -> unidad es de la planta, no del grupo.
Por eso en los formularios solo se elige unidad y centro de costos: la banda
sale sola. Un dato que se deriva no se captura, porque capturarlo es darle a
alguien la oportunidad de equivocarse.
"""
from __future__ import annotations


# ---------------------------------------------------------------- por defecto

# Reglas de trabajo en uso. La lista es cerrada a proposito: RG y turno son lo
# que distingue un tablero de otro, y un tablero mal nombrado no se puede
# arreglar despues sin mover el historico.
REGLAS = ["RG1_3T", "RG2_3T", "RG3_3T"]

# El concentrado de la planta. `cc` es la llave; la banda y la unidad se
# derivan de el. Los nombres van en mayusculas porque asi se muestran en la
# interfaz y asi viajan al tablero de control: una sola forma de escribirlos.
CENTROS = [
    {"cc": "6332500", "banda": "HEAD OF ASSEMBLY/OPERATIONS MANAGEMENT", "uo": "M/G-MA5"},
    {"cc": "6332600", "banda": "LINE SECTION 0A,0B,CK", "uo": "M/G-MA1.1"},
    {"cc": "6332610", "banda": "LINE SECTION 0B, COCKPIT", "uo": "M/G-MA1.1"},
    {"cc": "6332620", "banda": "LINE SECTION 01,02", "uo": "M/G-MA1.2"},
    {"cc": "6332630", "banda": "LINE SECTION 2", "uo": "M/G-MA1.2"},
    {"cc": "6332700", "banda": "LINE SECTION 03,TW, AM, EB", "uo": "M/G-MA2"},
    {"cc": "6332710", "banda": "LINE SECTION 04", "uo": "M/G-MA3"},
    {"cc": "6332720", "banda": "PRE-ASSEMBLY ENGINE", "uo": "M/G-MA2"},
    {"cc": "6332800", "banda": "LINE SECTION 5", "uo": "M/G-MA4"},
    {"cc": "6332810", "banda": "LINE SECTION 05,06,07,TVM", "uo": "M/G-MA4"},
    {"cc": "6332820", "banda": "LINE SEC QLTY, INSP A", "uo": "M/G-MA4"},
    {"cc": "6332830", "banda": "PRE-ASSEMBLY DOORS", "uo": "M/G-MA4"},
    {"cc": "6332900", "banda": "LINE SECTION FINISH", "uo": "M/G-MA6"},
    {"cc": "6332910", "banda": "ASSEMBLY REWORK", "uo": "M/G-MA"},
    {"cc": "6332920", "banda": "ASSEMBLY FINISH", "uo": "M/G-MA6"},
    {"cc": "6332930", "banda": "LAUNCH HALL", "uo": "M/G-MA"},
    {"cc": "6333000", "banda": "MAINTENANCE ASSEMBLY", "uo": "M/G-MA8"},
]

# Grupos de la planta, para cuando alguien de OTRO grupo viene de apoyo. La
# lista se ofrece como sugerencia y se puede escribir uno que no este: los
# grupos nacen y se fusionan mas rapido de lo que se actualiza un catalogo.
GRUPOS = ["1110", "1120", "1121", "1130", "1210", "1220", "1230", "1310",
          "2110", "2120", "2210", "2220"]


def por_defecto() -> dict:
    return {
        "reglas": list(REGLAS),
        "centros": [dict(c) for c in CENTROS],
        "grupos": list(GRUPOS),
    }


def cargar() -> dict:
    return por_defecto()


def recargar() -> dict:
    return cargar()


# ----------------------------------------------------------------- consultas

def reglas() -> list[str]:
    return [str(r).strip().upper() for r in cargar()["reglas"] if str(r).strip()]


def centros() -> list[dict]:
    """Los centros de costo con su banda y su unidad, ordenados por numero."""
    out = []
    for c in cargar()["centros"]:
        if not isinstance(c, dict):
            continue
        cc = str(c.get("cc", "")).strip()
        if not cc:
            continue
        out.append({
            "cc": cc,
            "banda": str(c.get("banda", "")).strip().upper(),
            "uo": str(c.get("uo", "")).strip().upper(),
        })
    return sorted(out, key=lambda c: c["cc"])


def unidades() -> list[str]:
    """
    Las unidades organizacionales, sacadas de los propios centros de costo.

    No se listan aparte para que no puedan contradecirse: si alguien agrega un
    centro con una unidad nueva, la unidad aparece sola en el desplegable.
    """
    return sorted({c["uo"] for c in centros() if c["uo"]})


def centros_de(uo: str) -> list[dict]:
    """Los centros de costo que cuelgan de una unidad."""
    u = (uo or "").strip().upper()
    return [c for c in centros() if c["uo"] == u]


def _centro(cc: str) -> dict:
    objetivo = str(cc or "").strip()
    for c in centros():
        if c["cc"] == objetivo:
            return c
    return {}


def banda_de(cc: str) -> str:
    """La banda de un centro de costos. Nunca se captura: se deriva."""
    return _centro(cc).get("banda", "")


def uo_de(cc: str) -> str:
    return _centro(cc).get("uo", "")


def grupos() -> list[str]:
    return sorted({str(g).strip() for g in cargar()["grupos"] if str(g).strip()})
