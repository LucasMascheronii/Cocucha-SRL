"""Punto único de acceso al Engine compartido por los CRUD.

La URL, credenciales y opciones de conexión continúan siendo responsabilidad
exclusiva de ``db.py``. Este módulo sólo evita crear un pool por cada CRUD.
"""

from db import get_engine


engine = get_engine()
