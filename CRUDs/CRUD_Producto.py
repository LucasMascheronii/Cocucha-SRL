from decimal import Decimal
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from CRUDs.common import decimal_finito, error_db
from CRUDs.connection import engine



def _validar_datos_producto(nombre, tamanio, empresa_emisora, retornable, sku):
    """Valida reglas de negocio y tipos de datos antes de ir a la DB."""
    if not nombre or not str(nombre).strip():
        return False, "El nombre del producto es obligatorio.", None
    nombre_limpio = " ".join(str(nombre).strip().split())
    if len(nombre_limpio) > 75:
        return False, "El nombre no puede superar los 75 caracteres.", None

    if not empresa_emisora or not str(empresa_emisora).strip():
        return False, "La empresa emisora es obligatoria.", None
    empresa_limpia = " ".join(str(empresa_emisora).strip().split())
    if len(empresa_limpia) > 30:
        return False, "La empresa emisora no puede superar los 30 caracteres.", None

    if not sku or not str(sku).strip():
        return False, "El SKU es obligatorio.", None
    sku_limpio = str(sku).strip().upper()
    if len(sku_limpio) > 30:
        return False, "El SKU no puede superar los 30 caracteres.", None

    tamanio_dec = decimal_finito(tamanio)
    if tamanio_dec is None:
        return False, "El tamaño debe ser un número válido (ej: 0.5, 2.25).", None

    if tamanio_dec < Decimal("0.020") or tamanio_dec > Decimal("4.000"):
        return False, "El tamaño debe estar entre 0.020 L (20 ml) y 4.000 L (4 L).", None

    if not isinstance(retornable, bool):
        return False, "El campo 'retornable' debe ser True o False.", None

    datos_limpios = {
        "nombre": nombre_limpio,
        "tamanio": round(tamanio_dec, 3),
        "empresa_emisora": empresa_limpia,
        "retornable": 1 if retornable else 0,
        "sku": sku_limpio,
    }
    return True, "OK", datos_limpios


# 1. CREATE
def crear_producto(nombre, tamanio, empresa_emisora, retornable, sku):
    valido, mensaje, datos = _validar_datos_producto(
        nombre, tamanio, empresa_emisora, retornable, sku
    )
    if not valido:
        return {"ok": False, "mensaje": mensaje}

    try:
        with engine.begin() as conn:
            # Verificar unicidad de SKU
            existe_sku = conn.execute(
                text("SELECT id, nombre FROM producto WHERE sku = :sku"),
                {"sku": datos["sku"]},
            ).fetchone()

            if existe_sku:
                return {
                    "ok": False,
                    "mensaje": (
                        f"Ya existe un producto con SKU '{datos['sku']}' "
                        f"(ID {existe_sku.id}: {existe_sku.nombre})."
                    ),
                }

            # Verificar si ya existe mismo nombre + tamaño + retornable activo
            existe_igual = conn.execute(
                text("""
                    SELECT id FROM producto
                    WHERE LOWER(nombre) = LOWER(:nombre)
                      AND tamanio = :tamanio
                      AND retornable = :retornable
                      AND fecha_baja IS NULL
                """),
                datos,
            ).fetchone()

            if existe_igual:
                return {
                    "ok": False,
                    "mensaje": f"Ya existe un producto activo idéntico (ID {existe_igual.id}).",
                }

            resultado = conn.execute(
                text("""
                    INSERT INTO producto (nombre, tamanio, empresa_emisora, fecha_alta, retornable, sku)
                    VALUES (:nombre, :tamanio, :empresa_emisora, CURDATE(), :retornable, :sku)
                """),
                datos,
            )
            return {
                "ok": True,
                "mensaje": f"Producto '{datos['nombre']}' creado con ID {resultado.lastrowid}.",
                "id": resultado.lastrowid,
            }

    except SQLAlchemyError as error:
        return error_db("crear el producto", error)


# 2. READ
def listar_productos(solo_activos=True):
    try:
        query = """
            SELECT id, nombre, tamanio, empresa_emisora,
                   CASE WHEN retornable = 1 THEN 'Retornable' ELSE 'No Retornable' END AS tipo_envase,
                   sku, fecha_alta, fecha_baja
            FROM producto
        """
        if solo_activos:
            query += " WHERE fecha_baja IS NULL"
        query += " ORDER BY id ASC"

        with engine.connect() as conn:
            filas = conn.execute(text(query)).mappings().all()
            lineas = [
                f"{r['id']} - {r['nombre']} - {r['tamanio']} L - "
                f"{r['empresa_emisora']} - {r['tipo_envase']} - SKU: {r['sku']}"
                for r in filas
            ]
            return {"ok": True, "lineas": lineas}

    except SQLAlchemyError as error:
        return error_db("listar los productos", error)


def buscar_producto_por_sku_o_nombre(termino):
    if not termino or not str(termino).strip():
        return {"ok": False, "mensaje": "[Búsqueda] Ingresá un nombre o SKU válido."}

    patron = f"%{str(termino).strip()}%"
    try:
        with engine.connect() as conn:
            filas = conn.execute(
                text("""
                    SELECT id, nombre, tamanio, empresa_emisora,
                           CASE WHEN retornable = 1 THEN 'Retornable' ELSE 'No Retornable' END AS tipo_envase,
                           sku, fecha_baja
                    FROM producto
                    WHERE nombre LIKE :patron OR sku LIKE :patron
                    ORDER BY id ASC
                """),
                {"patron": patron},
            ).mappings().all()

            lineas = []
            for r in filas:
                estado = "ACTIVO" if r["fecha_baja"] is None else f"BAJA {r['fecha_baja']}"
                lineas.append(
                    f"{r['id']} - {r['nombre']} - {r['tamanio']} L - "
                    f"{r['empresa_emisora']} - {r['tipo_envase']} - SKU: {r['sku']} [{estado}]"
                )
            return {"ok": True, "lineas": lineas}

    except SQLAlchemyError as error:
        return error_db("buscar productos", error)


# 3. UPDATE
def actualizar_producto(producto_id, nombre, tamanio, empresa_emisora, retornable, sku):
    if not isinstance(producto_id, int) or producto_id <= 0:
        return {"ok": False, "mensaje": "El ID del producto debe ser un entero positivo."}

    valido, mensaje, datos = _validar_datos_producto(
        nombre, tamanio, empresa_emisora, retornable, sku
    )
    if not valido:
        return {"ok": False, "mensaje": mensaje}

    datos["id"] = producto_id

    try:
        with engine.begin() as conn:
            actual = conn.execute(
                text("SELECT id, fecha_baja FROM producto WHERE id = :id"),
                {"id": producto_id},
            ).fetchone()

            if not actual:
                return {"ok": False, "mensaje": f"No existe ningún producto con ID {producto_id}."}

            if actual.fecha_baja is not None:
                return {
                    "ok": False,
                    "mensaje": (
                        f"El producto ID {producto_id} está dado de baja "
                        f"({actual.fecha_baja}) y no se puede editar."
                    ),
                }

            # Chequear que el SKU no pertenezca a OTRO producto
            sku_duplicado = conn.execute(
                text("SELECT id FROM producto WHERE sku = :sku AND id <> :id"),
                {"sku": datos["sku"], "id": producto_id},
            ).fetchone()

            if sku_duplicado:
                return {
                    "ok": False,
                    "mensaje": f"El SKU '{datos['sku']}' ya está asignado al producto ID {sku_duplicado.id}.",
                }

            equivalente = conn.execute(
                text("""
                    SELECT id FROM producto
                    WHERE LOWER(nombre) = LOWER(:nombre)
                      AND tamanio = :tamanio
                      AND retornable = :retornable
                      AND fecha_baja IS NULL
                      AND id <> :id
                """),
                datos,
            ).fetchone()
            if equivalente:
                return {
                    "ok": False,
                    "mensaje": f"Ya existe un producto activo idéntico (ID {equivalente.id}).",
                }

            conn.execute(
                text("""
                    UPDATE producto
                    SET nombre = :nombre,
                        tamanio = :tamanio,
                        empresa_emisora = :empresa_emisora,
                        retornable = :retornable,
                        sku = :sku
                    WHERE id = :id
                """),
                datos,
            )
            return {"ok": True, "mensaje": f"Producto ID {producto_id} actualizado correctamente."}

    except SQLAlchemyError as error:
        return error_db("actualizar el producto", error)


# 4. DELETE (Baja lógica)
def dar_de_baja_producto(producto_id):
    if not isinstance(producto_id, int) or producto_id <= 0:
        return {"ok": False, "mensaje": "El ID del producto debe ser un entero positivo."}

    try:
        with engine.begin() as conn:
            actual = conn.execute(
                text("SELECT id, nombre, fecha_baja FROM producto WHERE id = :id"),
                {"id": producto_id},
            ).fetchone()

            if not actual:
                return {"ok": False, "mensaje": f"No existe ningún producto con ID {producto_id}."}

            if actual.fecha_baja is not None:
                return {
                    "ok": False,
                    "mensaje": f"El producto '{actual.nombre}' ya estaba dado de baja desde {actual.fecha_baja}.",
                }

            conn.execute(
                text("UPDATE producto SET fecha_baja = CURDATE() WHERE id = :id"),
                {"id": producto_id},
            )
            return {
                "ok": True,
                "mensaje": f"Producto '{actual.nombre}' (ID {producto_id}) dado de baja lógicamente.",
            }

    except SQLAlchemyError as error:
        return error_db("dar de baja el producto", error)
