from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from CRUDs.common import error_db
from CRUDs.connection import engine



def ajustar_stock(producto_id, cantidad):
    if not isinstance(producto_id, int) or producto_id <= 0:
        return {"ok": False, "mensaje": "[ID Producto] Debe ser un entero positivo."}
    if not isinstance(cantidad, int) or cantidad < 0:
        return {"ok": False, "mensaje": "[Cantidad] Debe ser un entero mayor o igual a 0."}

    try:
        with engine.begin() as conn:
            prod = conn.execute(
                text("SELECT id, nombre, fecha_baja FROM producto WHERE id = :id FOR UPDATE"),
                {"id": producto_id},
            ).fetchone()

            if not prod:
                return {"ok": False, "mensaje": f"[No encontrado] No existe producto con ID {producto_id}."}
            if prod.fecha_baja is not None:
                return {"ok": False, "mensaje": f"[Inactivo] El producto '{prod.nombre}' está dado de baja."}

            fila_stock = conn.execute(
                text("SELECT id FROM stock WHERE id_producto = :id_producto FOR UPDATE"),
                {"id_producto": producto_id},
            ).fetchone()

            if fila_stock:
                conn.execute(
                    text("""
                        UPDATE stock
                        SET cantidad = :cantidad, fecha_actualizacion = CURDATE()
                        WHERE id_producto = :id_producto
                    """),
                    {"cantidad": cantidad, "id_producto": producto_id},
                )
            else:
                conn.execute(
                    text("""
                        INSERT INTO stock (id_producto, cantidad, fecha_actualizacion)
                        VALUES (:id_producto, :cantidad, CURDATE())
                    """),
                    {"id_producto": producto_id, "cantidad": cantidad},
                )

            return {"ok": True, "mensaje": f"OK | {prod.nombre} (ID {prod.id}) -> Stock: {cantidad} u."}

    except SQLAlchemyError as error:
        return error_db("ajustar el stock", error)


def mover_stock(producto_id, delta):
    if not isinstance(producto_id, int) or producto_id <= 0:
        return {"ok": False, "mensaje": "[ID Producto] Debe ser un entero positivo."}
    if not isinstance(delta, int) or delta == 0:
        return {"ok": False, "mensaje": "[Movimiento] Ingresá un entero distinto de 0 (ej: 15 o -5)."}

    try:
        with engine.begin() as conn:
            actual = conn.execute(
                text("""
                    SELECT p.id, p.nombre, p.fecha_baja, s.id AS stock_id,
                           COALESCE(s.cantidad, 0) AS cantidad
                    FROM producto p
                    LEFT JOIN stock s ON s.id_producto = p.id
                    WHERE p.id = :id
                """),
                {"id": producto_id},
            ).fetchone()

            if not actual:
                return {"ok": False, "mensaje": f"[No encontrado] No existe producto con ID {producto_id}."}
            if actual.fecha_baja is not None:
                return {"ok": False, "mensaje": f"[Inactivo] El producto '{actual.nombre}' está dado de baja."}

            if actual.stock_id is None and delta < 0:
                return {
                    "ok": False,
                    "mensaje": f"[Sin stock] Disponible: 0 u. | Solicitado descontar: {abs(delta)} u.",
                }

            if actual.stock_id is not None:
                if delta < 0:
                    actualizado = conn.execute(
                        text("""
                            UPDATE stock
                            SET cantidad = cantidad + :delta, fecha_actualizacion = CURDATE()
                            WHERE id_producto = :id_producto
                              AND cantidad >= :cantidad_requerida
                        """),
                        {
                            "delta": delta,
                            "id_producto": producto_id,
                            "cantidad_requerida": abs(delta),
                        },
                    )
                    if actualizado.rowcount != 1:
                        return {
                            "ok": False,
                            "mensaje": (
                                "[Sin stock] El saldo cambió durante la operación. "
                                "Revisá el stock e intentá nuevamente."
                            ),
                        }
                else:
                    conn.execute(
                        text("""
                            UPDATE stock
                            SET cantidad = cantidad + :delta, fecha_actualizacion = CURDATE()
                            WHERE id_producto = :id_producto
                        """),
                        {"delta": delta, "id_producto": producto_id},
                    )
            else:
                conn.execute(
                    text("""
                        INSERT INTO stock (id_producto, cantidad, fecha_actualizacion)
                        VALUES (:id_producto, :nuevo_stock, CURDATE())
                    """),
                    {"id_producto": producto_id, "nuevo_stock": delta},
                )

            nuevo_stock = conn.execute(
                text("SELECT cantidad FROM stock WHERE id_producto = :id_producto"),
                {"id_producto": producto_id},
            ).scalar_one()

            signo = "+" if delta > 0 else ""
            return {
                "ok": True,
                "mensaje": f"OK | {actual.nombre} (ID {actual.id}) -> {signo}{delta} u. | Total: {nuevo_stock} u.",
            }

    except SQLAlchemyError as error:
        return error_db("mover el stock", error)


def listar_stock():
    try:
        with engine.connect() as conn:
            filas = conn.execute(
                text("""
                    SELECT p.id, p.nombre, p.tamanio, p.empresa_emisora,
                           COALESCE(s.cantidad, 0) AS cantidad, s.fecha_actualizacion
                    FROM producto p
                    LEFT JOIN stock s ON s.id_producto = p.id
                    WHERE p.fecha_baja IS NULL
                    ORDER BY p.id ASC
                """)
            ).mappings().all()

            lineas = [
                f"{r['id']} - {r['nombre']} - {r['tamanio']} L - {r['empresa_emisora']} | "
                f"Stock: {r['cantidad']} u. | Act.: {r['fecha_actualizacion'] or 'Sin registro'}"
                for r in filas
            ]
            return {"ok": True, "lineas": lineas}

    except SQLAlchemyError as error:
        return error_db("listar el stock", error)
