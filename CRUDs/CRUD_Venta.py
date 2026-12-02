from collections.abc import Mapping
from decimal import Decimal

from sqlalchemy import bindparam, text
from sqlalchemy.exc import SQLAlchemyError
from CRUDs.common import StockInsuficienteError, decimal_finito, error_db
from CRUDs.connection import engine



_CONSULTA_CARRITO = text("""
    SELECT p.id, p.nombre, p.tamanio, p.empresa_emisora, p.fecha_baja,
           pr.precio_venta,
           COALESCE(s.cantidad, 0) AS stock_actual
    FROM producto p
    LEFT JOIN precio pr ON pr.id_producto = p.id AND pr.fecha_fin IS NULL
    LEFT JOIN stock s ON s.id_producto = p.id
    WHERE p.id IN :ids
""").bindparams(bindparam("ids", expanding=True))


def _validar_descuento(descuento):
    desc = decimal_finito(descuento)
    if desc is None:
        return False, "[Descuento] Debe ser un número entre 0 y 100 (ej: 0 o 10.5).", None

    if desc < Decimal("0") or desc > Decimal("100"):
        return False, "[Descuento] Rango permitido: 0% a 100%.", None

    return True, "OK", round(desc, 3)


def _preparar_carrito(conn, cliente_id, items, descuento):
    if not isinstance(cliente_id, int) or cliente_id <= 0:
        return False, "[Cliente] ID inválido.", None

    cliente = conn.execute(
        text("SELECT id, razon_social FROM empresas_clientas WHERE id = :id"),
        {"id": cliente_id},
    ).fetchone()
    if not cliente:
        return False, f"[Cliente] No existe cliente con ID {cliente_id}.", None

    ok_d, msg_d, desc_pct = _validar_descuento(descuento)
    if not ok_d:
        return False, msg_d, None

    if not isinstance(items, (list, tuple)) or not items:
        return False, "[Carrito] Debe incluir al menos un producto.", None

    # Consolidar cantidades si repiten producto_id en la misma venta
    cantidades_por_prod = {}
    for item in items:
        if not isinstance(item, Mapping):
            return False, "[Ítem] Cada ítem debe indicar producto_id y cantidad.", None
        pid = item.get("producto_id")
        cant = item.get("cantidad")
        if not isinstance(pid, int) or pid <= 0 or not isinstance(cant, int) or cant <= 0:
            return False, "[Ítem] producto_id y cantidad deben ser enteros mayores a 0.", None
        cantidades_por_prod[pid] = cantidades_por_prod.get(pid, 0) + cant

    detalles = []
    total_bruto = Decimal("0.00")

    filas = conn.execute(
        _CONSULTA_CARRITO,
        {"ids": list(cantidades_por_prod)},
    ).mappings()
    # La consulta normal devuelve una fila por producto. ``setdefault``
    # conserva el primer resultado si existieran datos históricos anómalos.
    filas_por_producto = {}
    for fila in filas:
        filas_por_producto.setdefault(fila["id"], fila)

    for pid, cant in cantidades_por_prod.items():
        fila = filas_por_producto.get(pid)

        if not fila:
            return False, f"[Producto] No existe producto con ID {pid}.", None
        if fila["fecha_baja"] is not None:
            return False, f"[Inactivo] '{fila['nombre']}' (ID {pid}) está dado de baja.", None
        if fila["precio_venta"] is None:
            return False, f"[Sin precio] '{fila['nombre']}' (ID {pid}) no tiene precio vigente.", None
        if fila["stock_actual"] < cant:
            return False, (
                f"[Sin stock] '{fila['nombre']}' (ID {pid}) -> Disponible: "
                f"{fila['stock_actual']} u. | Pedido: {cant} u."
            ), None

        precio_unit = Decimal(str(fila["precio_venta"]))
        subtotal = round(precio_unit * cant, 2)
        total_bruto += subtotal

        detalles.append({
            "producto_id": pid,
            "nombre": fila["nombre"],
            "tamanio": fila["tamanio"],
            "empresa": fila["empresa_emisora"],
            "cantidad": cant,
            "precio_unitario": precio_unit,
            "subtotal": subtotal,
        })

    monto_descuento = round(total_bruto * (desc_pct / Decimal("100")), 3)
    precio_total = round(total_bruto - monto_descuento, 3)

    return True, "OK", {
        "cliente_id": cliente.id,
        "cliente_nombre": cliente.razon_social,
        "descuento_pct": desc_pct,
        "total_bruto": total_bruto,
        "precio_total": precio_total,
        "detalles": detalles,
    }


def previsualizar_venta(items, cliente_id=1, descuento=0):
    """Valida stock/precios y devuelve el resumen formateado antes de confirmar."""
    try:
        with engine.connect() as conn:
            ok, msg, resumen = _preparar_carrito(conn, cliente_id, items, descuento)
            if not ok:
                return {"ok": False, "mensaje": msg}

            lineas = [
                f"Cliente: {resumen['cliente_id']} - {resumen['cliente_nombre']}",
                *[
                    f"  {d['producto_id']} - {d['nombre']} ({d['tamanio']} L) | "
                    f"{d['cantidad']} u. x ${d['precio_unitario']} = ${d['subtotal']}"
                    for d in resumen["detalles"]
                ],
                f"Subtotal: ${resumen['total_bruto']} | Desc.: "
                f"{resumen['descuento_pct']}% | TOTAL: ${resumen['precio_total']}",
            ]
            return {"ok": True, "lineas": lineas, "resumen": resumen}

    except SQLAlchemyError as error:
        return error_db("previsualizar la venta", error)


def registrar_venta(items, cliente_id=1, descuento=0):
    """Ejecuta venta + detalle_venta + descuento de stock en una única transacción atómica."""
    try:
        with engine.begin() as conn:
            ok, msg, resumen = _preparar_carrito(conn, cliente_id, items, descuento)
            if not ok:
                return {"ok": False, "mensaje": msg}

            res_venta = conn.execute(
                text("""
                    INSERT INTO venta (empresas_clientas_id, fecha, descuento, precio_total)
                    VALUES (:cliente_id, CURDATE(), :descuento, :precio_total)
                """),
                {
                    "cliente_id": resumen["cliente_id"],
                    "descuento": resumen["descuento_pct"],
                    "precio_total": resumen["precio_total"],
                },
            )
            venta_id = res_venta.lastrowid

            detalles_a_insertar = [
                {
                    "venta_id": venta_id,
                    "producto_id": detalle["producto_id"],
                    "cantidad": detalle["cantidad"],
                    "precio_unitario": detalle["precio_unitario"],
                    "subtotal": detalle["subtotal"],
                }
                for detalle in resumen["detalles"]
            ]
            conn.execute(
                text("""
                    INSERT INTO detalle_venta (venta_id, producto_id, cantidad, precio_unitario, subtotal)
                    VALUES (:venta_id, :producto_id, :cantidad, :precio_unitario, :subtotal)
                """),
                detalles_a_insertar,
            )

            for detalle in resumen["detalles"]:
                descuento_stock = conn.execute(
                    text("""
                        UPDATE stock
                        SET cantidad = cantidad - :cantidad,
                            fecha_actualizacion = CURDATE()
                        WHERE id_producto = :producto_id
                          AND cantidad >= :cantidad
                    """),
                    {
                        "cantidad": detalle["cantidad"],
                        "producto_id": detalle["producto_id"],
                    },
                )
                if descuento_stock.rowcount != 1:
                    raise StockInsuficienteError(detalle["nombre"])

            return {
                "ok": True,
                "venta_id": venta_id,
                "mensaje": (
                    f"OK | Venta #{venta_id} - {resumen['cliente_nombre']} - "
                    f"Total: ${resumen['precio_total']} (Stock actualizado)"
                ),
            }

    except StockInsuficienteError as error:
        return {
            "ok": False,
            "mensaje": (
                f"[Sin stock] El stock de '{error}' cambió antes de confirmar la venta. "
                "La operación fue cancelada; revisá el carrito e intentá nuevamente."
            ),
        }
    except SQLAlchemyError as error:
        return error_db("registrar la venta", error)


def listar_ventas():
    try:
        with engine.connect() as conn:
            filas = conn.execute(
                text("""
                    SELECT v.id, v.fecha, c.razon_social, v.descuento, v.precio_total,
                           COUNT(dv.id) AS cant_items
                    FROM venta v
                    INNER JOIN empresas_clientas c ON c.id = v.empresas_clientas_id
                    LEFT JOIN detalle_venta dv ON dv.venta_id = v.id
                    GROUP BY v.id, v.fecha, c.razon_social, v.descuento, v.precio_total
                    ORDER BY v.id DESC
                """)
            ).mappings().all()

            lineas = [
                f"{r['id']} - {r['fecha']} - {r['razon_social']} - "
                f"Ítems: {r['cant_items']} - Desc.: {r['descuento']}% - Total: ${r['precio_total']}"
                for r in filas
            ]
            return {"ok": True, "lineas": lineas}

    except SQLAlchemyError as error:
        return error_db("listar las ventas", error)


def ver_detalle_venta(venta_id):
    if not isinstance(venta_id, int) or venta_id <= 0:
        return {"ok": False, "mensaje": "[ID Venta] Debe ser un entero positivo."}

    try:
        with engine.connect() as conn:
            cab = conn.execute(
                text("""
                    SELECT v.id, v.fecha, c.razon_social, v.descuento, v.precio_total
                    FROM venta v
                    INNER JOIN empresas_clientas c ON c.id = v.empresas_clientas_id
                    WHERE v.id = :id
                """),
                {"id": venta_id},
            ).fetchone()

            if not cab:
                return {"ok": False, "mensaje": f"[No encontrada] No existe venta ID {venta_id}."}

            detalles = conn.execute(
                text("""
                    SELECT p.id, p.nombre, p.tamanio, dv.cantidad, dv.precio_unitario, dv.subtotal
                    FROM detalle_venta dv
                    INNER JOIN producto p ON p.id = dv.producto_id
                    WHERE dv.venta_id = :id
                """),
                {"id": venta_id},
            ).mappings().all()

            lineas = [
                f"Venta #{cab.id} | Fecha: {cab.fecha} | Cliente: {cab.razon_social}",
                *[
                    f"  {d['id']} - {d['nombre']} ({d['tamanio']} L) | "
                    f"{d['cantidad']} u. x ${d['precio_unitario']} = ${d['subtotal']}"
                    for d in detalles
                ],
                f"Descuento: {cab.descuento}% | TOTAL: ${cab.precio_total}",
            ]
            return {"ok": True, "lineas": lineas}

    except SQLAlchemyError as error:
        return error_db("consultar el detalle de la venta", error)
