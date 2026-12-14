"""
Hojas CSV para abrir en Excel en español, sin fórmulas escondidas.

Dos cosas que todo CSV de esta aplicación tiene que hacer igual:

  · BOM y punto y coma: así lo abre Excel en español sin pasar por el
    asistente de importación, que es donde se pierde media planta.
  · Ninguna celda empieza por `=`, `+`, `-`, `@`, tabulador o retorno. Un
    motivo escrito como `=HIPERVINCULO(...)` es texto en la aplicación, pero
    en Excel se ejecuta como fórmula al abrir la hoja (inyección de CSV). Se
    le antepone un apóstrofo: se lee igual y ya no calcula nada. Lo que se
    exporta aquí lo abre un auditor, y es justo a quien no hay que ponerle
    una trampa.
"""
from __future__ import annotations

import csv
import io
from collections.abc import Iterable

from fastapi.responses import StreamingResponse

PELIGROSOS = ("=", "+", "-", "@", "\t", "\r")


def celda(valor: object) -> str:
    texto = "" if valor is None else str(valor)
    return "'" + texto if texto.startswith(PELIGROSOS) else texto


def csv_para_excel(encabezados: Iterable[object],
                   filas: Iterable[Iterable[object]]) -> str:
    buffer = io.StringIO()
    buffer.write("﻿")
    escritor = csv.writer(buffer, delimiter=";", lineterminator="\r\n")
    escritor.writerow([celda(x) for x in encabezados])
    for fila in filas:
        escritor.writerow([celda(x) for x in fila])
    return buffer.getvalue()


def respuesta_csv(contenido: str, nombre: str) -> StreamingResponse:
    return StreamingResponse(
        iter([contenido]), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{nombre}"'})
