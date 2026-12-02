from decimal import Decimal
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from CRUDs.common import decimal_finito, error_db
from CRUDs.connection import engine



def _parsear_monto(valor, campo):
    monto = decimal_finito(valor)
    if monto is None:
        return False, f"[{campo}] Inválido: usá un número (ej: 1500 o 1500.50).", None

    if monto <= Decimal("0"):
        return False, f"[{campo}] Debe ser mayor a 0.", None

    return True, "OK", round(monto, 2)


def registrar_precio(producto_id, precio_compra, precio_venta):
    if not isinstance(producto_id, int) or producto_id <= 0:
        return {"ok": False, "mensaje": "[ID Producto] Debe ser un número entero positivo."}

    ok_c, msg_c, compra = _parsear_monto(precio_compra, "Precio compra")
    if not ok_c:
        return {"ok": False, "mensaje": msg_c}

    ok_v, msg_v, venta = _parsear_monto(precio_venta, "Precio venta")
    if not ok_v:
        return {"ok": False, "mensaje": msg_v}

    if venta < compra:
        return {
            "ok": False,
            "mensaje": f"[Regla de margen] Precio venta ({venta}) no puede ser menor a precio compra ({compra}).",
        }

    try:
        with engine.begin() as conn:
            prod = conn.execute(
                text("SELECT id, nombre, fecha_baja FROM producto WHERE id = :id"),
                {"id": producto_id},
            ).fetchone()

            if not prod:
                return {"ok": False, "mensaje": f"[No encontrado] No existe producto con ID {producto_id}."}

            if prod.fecha_baja is not None:
                return {"ok": False, "mensaje": f"[Inactivo] El producto '{prod.nombre}' está dado de baja."}

            # Cerrar precio vigente anterior si existe
            conn.execute(
                text("""
                    UPDATE precio
                    SET fecha_fin = CURDATE()
                    WHERE id_producto = :id_producto AND fecha_fin IS NULL
                """),
                {"id_producto": producto_id},
            )

            conn.execute(
                text("""
                    INSERT INTO precio (id_producto, precio_compra, precio_venta, fecha_inicio, fecha_fin)
                    VALUES (:id_producto, :compra, :venta, CURDATE(), NULL)
                """),
                {"id_producto": producto_id, "compra": compra, "venta": venta},
            )

            return {
                "ok": True,
                "mensaje": f"OK | {prod.nombre} (ID {prod.id}) -> Compra: ${compra} | Venta: ${venta} (Vigente hoy)",
            }

    except SQLAlchemyError as error:
        return error_db("registrar el precio", error)


def listar_precios_vigentes():
    try:
        with engine.connect() as conn:
            filas = conn.execute(
                text("""
                    SELECT p.id AS prod_id, p.nombre, p.tamanio, p.empresa_emisora,
                           pr.id AS precio_id, pr.precio_compra, pr.precio_venta, pr.fecha_inicio
                    FROM precio pr
                    INNER JOIN producto p ON p.id = pr.id_producto
                    WHERE pr.fecha_fin IS NULL AND p.fecha_baja IS NULL
                    ORDER BY p.id ASC
                """)
            ).mappings().all()

            lineas = [
                f"{r['prod_id']} - {r['nombre']} - {r['tamanio']} L - {r['empresa_emisora']} | "
                f"Compra: ${r['precio_compra']} | Venta: ${r['precio_venta']} | Desde: {r['fecha_inicio']}"
                for r in filas
            ]
            return {"ok": True, "lineas": lineas}

    except SQLAlchemyError as error:
        return error_db("listar los precios vigentes", error)
