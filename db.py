import os
import urllib.parse
from sqlalchemy import create_engine


def get_engine():
    usuario = os.getenv("DB_USER", "USUARIO")
    password_plana = os.getenv("DB_PASS", "CONTRASENIA")
    host = os.getenv("DB_HOST", "localhost")
    puerto = os.getenv("DB_PORT", "3306")
    base_datos = os.getenv("DB_NAME", "cocucha")

    password_codificada = urllib.parse.quote_plus(password_plana)
    url = f"mysql+pymysql://{usuario}:{password_codificada}@{host}:{puerto}/{base_datos}"

    # pool_pre_ping=True evita errores si MySQL cierra conexiones inactivas
    return create_engine(url, pool_pre_ping=True)
