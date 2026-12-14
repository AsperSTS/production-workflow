"""5S metadata and point results must retain their distinct audit meaning."""
import pytest

from tableros.core.auditoria import Movimiento


@pytest.mark.parametrize("clave,anterior,valor,antes,despues", [
    ("2026-10-10|colaborador", "410001", "410000", "410001", "410000"),
    ("2026-10-10|puesto", "5", "1", "5", "1"),
    ("gl|41", "1", "OK", "1", "OK"),
    ("2026-10-10|colaborador", "", "410000", "(vacío)", "410000"),
    ("2026-10-10|puesto", "1", "", "1", "(vacío)"),
    ("2026-10-10|c1i1", "17", "ok", "No cumple · contramedida 17", "Cumple"),
])
def test_valor_5s_respeta_el_campo(clave, anterior, valor, antes, despues):
    movimiento = Movimiento(
        ts="2026-10-10T10:00:00", usuario_nc="403069", usuario_nombre="GS SINTETICO",
        rol="GS", pc="PRUEBAS", entidad="cincos", tablero="2110_RG3_3T",
        clave=clave, valor=valor, anterior=anterior, motivo="", origen="PRUEBAS",
    )
    assert movimiento.antes == antes
    assert movimiento.despues == despues
