"""Strict mutations reject unknown fields, coercion, and invalid dates."""
import pytest
from pydantic import ValidationError

from tableros.api.modelos import AltaColaborador, CapturaMarca, CambioTurno


@pytest.mark.parametrize("valor", ["false", 1, None])
def test_una_marca_no_coacciona_booleanos(valor):
    with pytest.raises(ValidationError):
        CapturaMarca.model_validate({"codigo": "5", "todo_el_dia": valor})


def test_una_marca_no_admite_autorizacion_inyectada():
    with pytest.raises(ValidationError):
        CapturaMarca.model_validate({"codigo": "5", "autorizado_por": "000001"})


@pytest.mark.parametrize("desde", ["2026-02-30", "20261009", 20261009, True])
def test_alta_rechaza_fechas_imposibles_y_coaccion(desde):
    with pytest.raises(ValidationError):
        AltaColaborador.model_validate({"nc": "410099", "nombre": "PERSONA PRUEBA",
                                       "desde": desde})


def test_una_fecha_iso_correcta_sigue_aceptandose():
    alta = AltaColaborador.model_validate({"nc": "410099", "nombre": "PERSONA PRUEBA",
                                          "desde": "2026-10-09"})
    assert alta.desde.isoformat() == "2026-10-09"


def test_horario_anidado_rechaza_campos_extra():
    with pytest.raises(ValidationError):
        CambioTurno.model_validate({"inicio": "06:00", "fin": "14:00",
                                   "comida_inicio": "10:00", "comida_fin": "10:30",
                                   "cuadrantes": [{"inicio": "06:00", "fin": "08:00",
                                                   "autorizado": True}]})
