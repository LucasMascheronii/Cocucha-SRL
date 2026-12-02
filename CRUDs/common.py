"""Utilidades compartidas para los módulos de acceso a datos.

Este módulo no abre conexiones ni conoce tablas: concentra validaciones y el
tratamiento seguro de errores para que los CRUD conserven una respuesta
consistente hacia la interfaz de consola.
"""

from __future__ import annotations

import logging
from decimal import Decimal, InvalidOperation
from typing import Any


logger = logging.getLogger(__name__)
logger.addHandler(logging.NullHandler())


def decimal_finito(valor: Any) -> Decimal | None:
    """Convierte una entrada de usuario en Decimal sólo si es finita.

    ``Decimal('NaN')`` e infinitos se pueden construir correctamente, pero
    fallan al compararse o redondearse. Se rechazan aquí para que las capas
    superiores siempre devuelvan un error controlado.
    """

    try:
        decimal = Decimal(str(valor).strip().replace(",", "."))
    except (InvalidOperation, ValueError):
        return None
    return decimal if decimal.is_finite() else None


def error_db(operacion: str, error: Exception) -> dict[str, object]:
    """Registra el diagnóstico sin exponer SQL ni infraestructura al usuario."""

    logger.exception("Fallo de base de datos durante %s", operacion, exc_info=error)
    return {
        "ok": False,
        "mensaje": f"[Error DB] No se pudo {operacion}. Verificá la conexión e intentá nuevamente.",
    }


class StockInsuficienteError(RuntimeError):
    """Indica que el stock cambió entre la validación y la actualización."""

