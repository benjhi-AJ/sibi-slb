"""Hash y verificación de contraseñas.

En PostgreSQL la columna ``usuario.hash_contrasena`` guarda bcrypt (``$2b$...``,
60 caracteres), como indica el modelo relacional. También acepta el formato
``pbkdf2_sha256$<sal>$<hash>`` de los usuarios importados desde
``datos/sistema.json``; esos se pasan a bcrypt en el siguiente inicio de sesión
correcto (ver ``necesita_actualizar``).
"""
from __future__ import annotations

import hashlib
import hmac

ITERACIONES_PBKDF2 = 200_000
PREFIJO_PBKDF2 = "pbkdf2_sha256$"


def pbkdf2(contrasena: str, sal: str) -> str:
    """El hash que usa el modo sin servidor (``datos/sistema.json``)."""
    return hashlib.pbkdf2_hmac("sha256", contrasena.encode(), bytes.fromhex(sal), ITERACIONES_PBKDF2).hex()


def generar(contrasena: str) -> str:
    import bcrypt

    return bcrypt.hashpw(contrasena.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("ascii")


def verificar(contrasena: str, guardado: str) -> bool:
    guardado = (guardado or "").strip()
    if guardado.startswith(PREFIJO_PBKDF2):
        _, sal, esperado = guardado.split("$", 2)
        return hmac.compare_digest(pbkdf2(contrasena, sal), esperado)
    if guardado.startswith("$2"):
        import bcrypt

        return bcrypt.checkpw(contrasena.encode("utf-8"), guardado.encode("ascii"))
    return False


def necesita_actualizar(guardado: str) -> bool:
    return not (guardado or "").startswith("$2")


def desde_json(sal: str, hash_: str) -> str:
    """Convierte la sal y el hash de ``sistema.json`` al formato de la columna."""
    return f"{PREFIJO_PBKDF2}{sal}${hash_}"
