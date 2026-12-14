"""
Importa los datos del MVP de escritorio a PostgreSQL.

    python -m tableros.herramientas.importar_mvp RAIZ [--semilla catalogos.xlsx] [--simular]

RAIZ es la carpeta de datos del MVP: la que contiene `app/` y `powerbi/`
(en desarrollo, `app/data`; en producción, la biblioteca sincronizada de
SharePoint). Se lee, nunca se escribe.

Qué se importa y a dónde:

    app/config/catalogos.xlsx          -> tabla `semilla` (se reemplaza entera)
    app/config/{usuarios,tableros,     -> tabla `registros`
               pines,purgas}/*.ndjson
    app/config/turnos/*.ndjson         -> eventos, flujo turnos/<n>
    app/plantilla/<tablero>.ndjson     -> eventos, flujo plantilla/<tablero>
    app/bitacora/<año>/<t>__<año-mes>  -> eventos, flujo mes/<t>/<año-mes>
    app/bitacora/<año>/<entidad>/<t>   -> eventos, flujo anual/<entidad>/<t>/<año>

Qué NO se importa: `powerbi/` (era un derivado), `app/sesiones/` (latidos de
sesiones que ya no existen) y los restos de estructuras anteriores del MVP.

Se puede correr las veces que haga falta: cada evento lleva su firma y la base
rechaza el duplicado, igual que el MVP descartaba las copias en conflicto de
OneDrive. Correrlo dos veces no cuenta nada doble.

Corre con el rol dueño de las tablas (TABLEROS_BASE_DATOS_URL_ADMIN): la
aplicación no tiene permiso para cargar la semilla.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import sys
from dataclasses import dataclass, field, fields
from pathlib import Path

import sqlalchemy as sa

from .. import bd, esquema
from ..ajustes import aplicar_zona_horaria
from ..core import almacen, rutas

HOJAS_SEMILLA = ("Tableros", "Colaboradores", "Puestos", "Usuarios")

# OneDrive renombra lo que no puede fusionar añadiendo el nombre del equipo:
# «2110_RG3_3T-DESKTOP-4F2A1B3 (2).ndjson». Los nombres de equipo de Windows
# llevan guiones, así que no se intenta recortar el sufijo: igual que el MVP,
# que leía con `glob("<llave>*.ndjson")`, la identidad es el PREFIJO del
# nombre. Un tablero (2110_RG3_3T), un número de control o un turno nunca
# llevan guion ni espacio.
_RE_IDENTIDAD = re.compile(r"^[A-Za-z0-9_.]+")
_RE_MES = re.compile(r"^(?P<tablero>[A-Za-z0-9_.]+?)__(?P<anio>\d{4})-(?P<mes>\d{2})")
_CAMPOS_EVENTO = {f.name for f in fields(almacen.Evento)}


@dataclass
class Informe:
    eventos_leidos: int = 0
    eventos_nuevos: int = 0
    registros_leidos: int = 0
    registros_nuevos: int = 0
    lineas_invalidas: int = 0
    semilla_filas: dict[str, int] = field(default_factory=dict)
    flujos: set[str] = field(default_factory=set)
    ignorados: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)

    def texto(self) -> str:
        lineas = [
            f"Eventos:   {self.eventos_leidos} leídos, {self.eventos_nuevos} nuevos "
            f"en {len(self.flujos)} flujos",
            f"Registros: {self.registros_leidos} leídos, {self.registros_nuevos} nuevos",
            f"Líneas inválidas (truncadas o mal formadas): {self.lineas_invalidas}",
        ]
        if self.semilla_filas:
            lineas.append("Semilla: " + ", ".join(
                f"{h} {n}" for h, n in self.semilla_filas.items()))
        lineas += [f"Ignorado: {i}" for i in self.ignorados]
        lineas += [f"AVISO: {a}" for a in self.avisos]
        return "\n".join(lineas)


# ------------------------------------------------------------------ semilla

def _celda(valor) -> str:
    """Una celda de Excel como texto, igual que `pandas.read_excel(dtype=str)`."""
    if valor is None:
        return ""
    if isinstance(valor, bool):
        return "1" if valor else "0"
    if isinstance(valor, float) and valor.is_integer():
        return str(int(valor))
    if isinstance(valor, (dt.datetime, dt.date)):
        return valor.date().isoformat() if isinstance(valor, dt.datetime) \
            else valor.isoformat()
    return str(valor).strip()


def leer_semilla_xlsx(ruta: Path) -> dict[str, list[dict]]:
    """Las cuatro hojas de catalogos.xlsx como listas de renglones de texto."""
    from openpyxl import load_workbook

    libro = load_workbook(ruta, read_only=True, data_only=True)
    try:
        hojas: dict[str, list[dict]] = {}
        for nombre in HOJAS_SEMILLA:
            if nombre not in libro.sheetnames:
                hojas[nombre] = []
                continue
            filas = libro[nombre].iter_rows(values_only=True)
            encabezado = [_celda(c) for c in next(filas, ())]
            renglones = []
            for fila in filas:
                valores = [_celda(c) for c in fila]
                if not any(valores):
                    continue
                renglones.append({col: valores[i] if i < len(valores) else ""
                                  for i, col in enumerate(encabezado) if col})
            hojas[nombre] = renglones
        return hojas
    finally:
        libro.close()


def cargar_semilla(hojas: dict[str, list[dict]], origen: str = "") -> dict[str, int]:
    """
    Reemplaza la semilla por la dada. Requiere la unidad de trabajo de admin.

    La semilla no es historial: es la carga inicial de RH. Reemplazarla no
    borra nada capturado, porque lo capturado vive en la bitácora. Cada carga
    queda anotada en el registro `semillas` con su huella.
    """
    con = bd.conexion()
    lote = hashlib.sha256(json.dumps(hojas, ensure_ascii=False, sort_keys=True)
                          .encode("utf-8")).hexdigest()
    con.execute(sa.delete(esquema.semilla))
    conteo: dict[str, int] = {}
    for hoja in HOJAS_SEMILLA:
        filas = [{"hoja": hoja, "fila": i, "datos": d, "lote": lote}
                 for i, d in enumerate(hojas.get(hoja, []), start=1)]
        if filas:
            con.execute(sa.insert(esquema.semilla), filas)
        conteo[hoja] = len(filas)
    almacen.anexar_registro("semillas", lote[:16], {
        "ts": almacen.ahora_iso(), "lote": lote, "origen": origen,
        "filas": conteo, "pc": rutas.nombre_pc(),
    })
    return conteo


# ----------------------------------------------------------------- bitácoras

def _llave_de(ruta: Path) -> str:
    """La identidad del dato: el nombre del archivo sin sufijos de OneDrive."""
    m = _RE_IDENTIDAD.match(ruta.stem)
    return m.group(0) if m else ruta.stem


def _leer_lineas(ruta: Path, informe: Informe) -> list[dict]:
    out = []
    with open(ruta, "r", encoding="utf-8") as fh:
        for linea in fh:
            linea = linea.strip()
            if not linea:
                continue
            try:
                d = json.loads(linea)
            except json.JSONDecodeError:
                informe.lineas_invalidas += 1
                continue
            if isinstance(d, dict):
                out.append(d)
            else:
                informe.lineas_invalidas += 1
    return out


def _eventos(ruta: Path, informe: Informe) -> list[almacen.Evento]:
    out = []
    for d in _leer_lineas(ruta, informe):
        faltan = {"ts", "usuario_nc", "entidad", "tablero", "clave", "valor"} - d.keys()
        if faltan:
            informe.lineas_invalidas += 1
            continue
        datos = {k: v for k, v in d.items() if k in _CAMPOS_EVENTO}
        try:
            dt.datetime.fromisoformat(str(datos["ts"]))
            seq = int(datos.pop("seq", 0) or 0)
        except (TypeError, ValueError):
            informe.lineas_invalidas += 1
            continue
        textos = {k: "" if v is None else str(v) for k, v in datos.items()}
        for k in ("usuario_nombre", "rol", "pc"):
            textos.setdefault(k, "")
        out.append(almacen.Evento(**textos, seq=seq))
    return out


def _anexar_eventos(flujo: str, eventos: list[almacen.Evento],
                    informe: Informe) -> None:
    if not eventos:
        return
    antes = _contar(flujo)
    almacen.anexar(flujo, eventos)
    informe.eventos_leidos += len(eventos)
    informe.eventos_nuevos += _contar(flujo) - antes
    informe.flujos.add(flujo)


def _contar(flujo: str) -> int:
    t = esquema.eventos
    return bd.conexion().execute(
        sa.select(sa.func.count()).select_from(t).where(t.c.flujo == flujo)
    ).scalar_one()


def _contar_registros() -> int:
    return bd.conexion().execute(
        sa.select(sa.func.count()).select_from(esquema.registros)).scalar_one()


def importar(raiz: Path, semilla: Path | None = None) -> Informe:
    """Importa todo lo que encuentre. Requiere la unidad de trabajo de admin."""
    informe = Informe()
    app = raiz / "app"
    if not app.is_dir():
        raise FileNotFoundError(
            f"No encuentro {app}. RAIZ debe ser la carpeta que contiene app/ "
            f"y powerbi/ del MVP.")

    xlsx = semilla or (app / "config" / "catalogos.xlsx")
    if xlsx.exists():
        informe.semilla_filas = cargar_semilla(leer_semilla_xlsx(xlsx), str(xlsx.name))
    elif semilla is not None:
        raise FileNotFoundError(f"No existe la semilla {semilla}")

    # Registros de configuración.
    antes = _contar_registros()
    for nombre in ("usuarios", "tableros", "pines", "purgas"):
        carpeta = app / "config" / nombre
        for ruta in sorted(carpeta.glob("*.ndjson")) if carpeta.is_dir() else []:
            for d in _leer_lineas(ruta, informe):
                # Las purgas se llaman por su marca de tiempo, que lleva guiones.
                llave = d.get("nc") or d.get("tablero_id") or (
                    ruta.stem if nombre == "purgas" else _llave_de(ruta))
                almacen.anexar_registro(nombre, llave, d)
                informe.registros_leidos += 1
    informe.registros_nuevos = _contar_registros() - antes

    # Horarios de turno.
    carpeta = app / "config" / "turnos"
    for ruta in sorted(carpeta.glob("*.ndjson")) if carpeta.is_dir() else []:
        _anexar_eventos(rutas.turno(_llave_de(ruta)), _eventos(ruta, informe), informe)

    # Plantillas.
    carpeta = app / "plantilla"
    for ruta in sorted(carpeta.glob("*.ndjson")) if carpeta.is_dir() else []:
        _anexar_eventos(rutas.plantilla(_llave_de(ruta)), _eventos(ruta, informe),
                        informe)

    # Bitácoras mensuales y listas anuales.
    carpeta = app / "bitacora"
    for anio_dir in sorted(p for p in carpeta.iterdir() if p.is_dir()) \
            if carpeta.is_dir() else []:
        if not anio_dir.name.isdigit():
            informe.ignorados.append(str(anio_dir.relative_to(raiz)))
            continue
        for ruta in sorted(anio_dir.glob("*.ndjson")):
            m = _RE_MES.match(ruta.stem)
            if not m:
                informe.ignorados.append(str(ruta.relative_to(raiz)))
                continue
            flujo = rutas.bitacora(m["tablero"], int(m["anio"]), int(m["mes"]))
            _anexar_eventos(flujo, _eventos(ruta, informe), informe)
        for entidad_dir in sorted(p for p in anio_dir.iterdir() if p.is_dir()):
            for ruta in sorted(entidad_dir.glob("*.ndjson")):
                flujo = rutas.archivo_anual(entidad_dir.name, _llave_de(ruta),
                                            int(anio_dir.name))
                _anexar_eventos(flujo, _eventos(ruta, informe), informe)

    for viejo in ("datos", "bitacora", "plantilla", "config"):
        if (raiz / viejo).exists():
            informe.ignorados.append(f"{viejo}/ (estructura anterior del MVP)")

    _revisar_catalogos_json(raiz, informe)
    return informe


def _revisar_catalogos_json(raiz: Path, informe: Informe) -> None:
    """
    En el MVP, catalogos.json mandaba sobre los valores del código. La web solo
    usa los del código: si el archivo trae cambios, hay que decirlo.
    """
    from ..core import catalogos_fijos

    ruta = raiz / "catalogos.json"
    if not ruta.exists():
        return
    try:
        leido = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        informe.avisos.append("catalogos.json no se pudo leer.")
        return
    base = catalogos_fijos.por_defecto()
    distintas = [k for k in ("reglas", "centros", "grupos")
                 if isinstance(leido, dict) and leido.get(k) and leido[k] != base[k]]
    if distintas:
        informe.avisos.append(
            "catalogos.json trae cambios respecto a los valores del código en: "
            + ", ".join(distintas)
            + ". La web usa los del código (core/catalogos_fijos.py): "
              "pásalos ahí si siguen vigentes.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("raiz", type=Path, help="carpeta de datos del MVP")
    parser.add_argument("--semilla", type=Path, default=None,
                        help="catalogos.xlsx, si no está en app/config/")
    parser.add_argument("--simular", action="store_true",
                        help="hace todo y al final deshace la transacción")
    args = parser.parse_args(argv)

    aplicar_zona_horaria()

    class _Simulacion(Exception):
        pass

    try:
        with bd.unidad_de_trabajo(origen="IMPORTACION-MVP", admin=True):
            informe = importar(args.raiz.resolve(), args.semilla)
            print(informe.texto())
            if args.simular:
                raise _Simulacion
    except _Simulacion:
        print("\nSimulación: no se guardó nada.")
        return 0
    except FileNotFoundError as e:
        print(e, file=sys.stderr)
        return 1
    print("\nImportación confirmada.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
