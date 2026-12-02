import re
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from CRUDs.common import error_db
from CRUDs.connection import engine



def _validar_cliente(razon_social, cuit_cuil, numero_telefono=None, correo=None, direccion=None):
    if not razon_social or not str(razon_social).strip():
        return False, "[Razón Social] Obligatoria.", None
    rs_limpia = " ".join(str(razon_social).strip().split())
    if len(rs_limpia) > 60:
        return False, "[Razón Social] Máximo 60 caracteres.", None

    if not cuit_cuil or not str(cuit_cuil).strip():
        return False, "[CUIT/CUIL] Obligatorio.", None
    cuit_solo_digitos = re.sub(r"\D", "", str(cuit_cuil))
    if len(cuit_solo_digitos) != 11:
        return False, "[CUIT/CUIL] Debe tener exactamente 11 dígitos (ej: 20-12345678-9).", None

    tel_limpio = str(numero_telefono).strip() if numero_telefono and str(numero_telefono).strip() else None
    if tel_limpio and len(tel_limpio) > 25:
        return False, "[Teléfono] Máximo 25 caracteres.", None

    correo_limpio = str(correo).strip().lower() if correo and str(correo).strip() else None
    if correo_limpio:
        if len(correo_limpio) > 60 or not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", correo_limpio):
            return False, "[Correo] Formato inválido (ej: contacto@empresa.com) o supera 60 caracteres.", None

    dir_limpia = " ".join(str(direccion).strip().split()) if direccion and str(direccion).strip() else None
    if dir_limpia and len(dir_limpia) > 60:
        return False, "[Dirección] Máximo 60 caracteres.", None

    return True, "OK", {
        "razon_social": rs_limpia,
        "cuit_cuil": cuit_solo_digitos,
        "numero_telefono": tel_limpio,
        "correo": correo_limpio,
        "direccion": dir_limpia,
    }


def crear_cliente(razon_social, cuit_cuil, numero_telefono=None, correo=None, direccion=None):
    ok, msg, datos = _validar_cliente(razon_social, cuit_cuil, numero_telefono, correo, direccion)
    if not ok:
        return {"ok": False, "mensaje": msg}

    try:
        with engine.begin() as conn:
            existe = conn.execute(
                text("SELECT id, razon_social FROM empresas_clientas WHERE cuit_cuil = :cuit"),
                {"cuit": datos["cuit_cuil"]},
            ).fetchone()

            if existe:
                return {
                    "ok": False,
                    "mensaje": (
                        f"[Duplicado] CUIT/CUIL {datos['cuit_cuil']} ya pertenece a ID "
                        f"{existe.id} - {existe.razon_social}."
                    ),
                }

            res = conn.execute(
                text("""
                    INSERT INTO empresas_clientas (razon_social, cuit_cuil, numero_telefono, correo, direccion)
                    VALUES (:razon_social, :cuit_cuil, :numero_telefono, :correo, :direccion)
                """),
                datos,
            )
            return {
                "ok": True,
                "id": res.lastrowid,
                "mensaje": (
                    f"OK | Cliente creado: {res.lastrowid} - {datos['razon_social']} "
                    f"- CUIT {datos['cuit_cuil']}"
                ),
            }

    except SQLAlchemyError as error:
        return error_db("crear el cliente", error)


def listar_clientes():
    try:
        with engine.connect() as conn:
            filas = conn.execute(
                text("""
                    SELECT id, razon_social, cuit_cuil,
                           COALESCE(numero_telefono, '-') AS tel,
                           COALESCE(correo, '-') AS correo,
                           COALESCE(direccion, '-') AS dir
                    FROM empresas_clientas
                    ORDER BY id ASC
                """)
            ).mappings().all()

            lineas = [
                f"{r['id']} - {r['razon_social']} - CUIT: {r['cuit_cuil']} - Tel: {r['tel']} - {r['correo']}"
                for r in filas
            ]
            return {"ok": True, "lineas": lineas}

    except SQLAlchemyError as error:
        return error_db("listar los clientes", error)


def buscar_cliente(termino):
    if not termino or not str(termino).strip():
        return {"ok": False, "mensaje": "[Búsqueda] Ingresá razón social o CUIT."}

    patron = f"%{str(termino).strip()}%"
    try:
        with engine.connect() as conn:
            filas = conn.execute(
                text("""
                    SELECT id, razon_social, cuit_cuil, COALESCE(numero_telefono, '-') AS tel
                    FROM empresas_clientas
                    WHERE razon_social LIKE :patron OR cuit_cuil LIKE :patron
                    ORDER BY id ASC
                """),
                {"patron": patron},
            ).mappings().all()

            lineas = [
                f"{r['id']} - {r['razon_social']} - CUIT: {r['cuit_cuil']} - Tel: {r['tel']}"
                for r in filas
            ]
            return {"ok": True, "lineas": lineas}

    except SQLAlchemyError as error:
        return error_db("buscar clientes", error)


def actualizar_cliente(cliente_id, razon_social, cuit_cuil, numero_telefono=None, correo=None, direccion=None):
    if not isinstance(cliente_id, int) or cliente_id <= 0:
        return {"ok": False, "mensaje": "[ID Cliente] Debe ser un entero positivo."}
    if cliente_id == 1:
        return {"ok": False, "mensaje": "[Protegido] El cliente ID 1 (Consumidor Final) no se edita."}

    ok, msg, datos = _validar_cliente(razon_social, cuit_cuil, numero_telefono, correo, direccion)
    if not ok:
        return {"ok": False, "mensaje": msg}

    datos["id"] = cliente_id

    try:
        with engine.begin() as conn:
            existe = conn.execute(
                text("SELECT id FROM empresas_clientas WHERE id = :id"),
                {"id": cliente_id},
            ).fetchone()
            if not existe:
                return {"ok": False, "mensaje": f"[No encontrado] No existe cliente ID {cliente_id}."}

            duplicado = conn.execute(
                text("SELECT id FROM empresas_clientas WHERE cuit_cuil = :cuit AND id <> :id"),
                {"cuit": datos["cuit_cuil"], "id": cliente_id},
            ).fetchone()
            if duplicado:
                return {"ok": False, "mensaje": f"[Duplicado] CUIT ya asignado al cliente ID {duplicado.id}."}

            conn.execute(
                text("""
                    UPDATE empresas_clientas
                    SET razon_social = :razon_social,
                        cuit_cuil = :cuit_cuil,
                        numero_telefono = :numero_telefono,
                        correo = :correo,
                        direccion = :direccion
                    WHERE id = :id
                """),
                datos,
            )
            return {"ok": True, "mensaje": f"OK | Cliente ID {cliente_id} actualizado."}

    except SQLAlchemyError as error:
        return error_db("actualizar el cliente", error)
