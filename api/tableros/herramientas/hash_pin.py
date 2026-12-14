"""
Cifra un PIN con Argon2id para ponerlo en `TABLEROS_ADMINS`.

    python -m tableros.herramientas.hash_pin

Pide el PIN sin mostrarlo en pantalla y sin dejarlo en el historial de la
terminal. Lo que imprime es el hash, que es lo único que debe viajar a la
configuración del servidor.
"""
from __future__ import annotations

import getpass
import sys

from argon2 import PasswordHasher


def main() -> int:
    pin = getpass.getpass("PIN (mínimo 6 dígitos para administración): ")
    if len(pin) < 6 or not pin.isdigit():
        print("El PIN de administración debe tener al menos 6 dígitos.",
              file=sys.stderr)
        return 1
    if getpass.getpass("Repite el PIN: ") != pin:
        print("Los PIN no coinciden.", file=sys.stderr)
        return 1
    print(PasswordHasher().hash(pin))
    return 0


if __name__ == "__main__":
    sys.exit(main())
