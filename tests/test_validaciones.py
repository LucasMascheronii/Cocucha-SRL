"""Pruebas de reglas que no requieren una base de datos real."""

from __future__ import annotations

from types import SimpleNamespace
import unittest

from CRUDs import CRUD_Cliente, CRUD_Precio, CRUD_Producto, CRUD_Stock, CRUD_Venta
from CRUDs.common import decimal_finito, error_db
from CRUDs.connection import engine


class _Resultado:
    def __init__(self, fila=None, filas=None):
        self._fila = fila
        self._filas = filas or []

    def fetchone(self):
        return self._fila

    def mappings(self):
        return iter(self._filas)


class _ConexionCarrito:
    """Simula la consulta de cliente y la consulta agrupada del carrito."""

    def __init__(self, filas_producto=None):
        self.filas_producto = filas_producto or []
        self.llamadas = 0

    def execute(self, *_args, **_kwargs):
        self.llamadas += 1
        if self.llamadas == 1:
            return _Resultado(fila=SimpleNamespace(id=1, razon_social="Consumidor Final"))
        return _Resultado(filas=self.filas_producto)


class ValidacionesNumericasTests(unittest.TestCase):
    def test_decimal_finito_rechaza_valores_especiales(self):
        for valor in ("NaN", "sNaN", "Infinity", "-Infinity", ""):
            with self.subTest(valor=valor):
                self.assertIsNone(decimal_finito(valor))

    def test_decimal_finito_acepta_coma_decimal(self):
        self.assertEqual(str(decimal_finito("12,50")), "12.50")

    def test_producto_rechaza_tamanio_no_finito(self):
        for tamanio in ("NaN", "Infinity", "-Infinity"):
            with self.subTest(tamanio=tamanio):
                ok, _, _ = CRUD_Producto._validar_datos_producto("Cola", tamanio, "Cocucha", True, "COL-1")
                self.assertFalse(ok)

    def test_precio_rechaza_valor_no_finito(self):
        for monto in ("NaN", "Infinity", "-Infinity"):
            with self.subTest(monto=monto):
                ok, _, _ = CRUD_Precio._parsear_monto(monto, "Precio")
                self.assertFalse(ok)

    def test_descuento_rechaza_valor_no_finito(self):
        for descuento in ("NaN", "Infinity", "-Infinity"):
            with self.subTest(descuento=descuento):
                ok, _, _ = CRUD_Venta._validar_descuento(descuento)
                self.assertFalse(ok)


class ContratosInternosTests(unittest.TestCase):
    def test_error_db_no_expone_el_detalle_tecnico_en_la_respuesta(self):
        respuesta = error_db("guardar datos", RuntimeError("detalle-interno-no-publico"))
        self.assertFalse(respuesta["ok"])
        self.assertNotIn("detalle-interno-no-publico", respuesta["mensaje"])

    def test_cruds_comparten_un_unico_engine(self):
        self.assertIs(CRUD_Producto.engine, engine)
        self.assertIs(CRUD_Precio.engine, engine)
        self.assertIs(CRUD_Stock.engine, engine)
        self.assertIs(CRUD_Cliente.engine, engine)
        self.assertIs(CRUD_Venta.engine, engine)

    def test_carrito_rechaza_item_no_mapeable_con_error_controlado(self):
        ok, mensaje, resumen = CRUD_Venta._preparar_carrito(
            _ConexionCarrito(),
            cliente_id=1,
            items=[None],
            descuento=0,
        )
        self.assertFalse(ok)
        self.assertIn("Cada ítem", mensaje)
        self.assertIsNone(resumen)

    def test_carrito_rechaza_coleccion_no_permitida(self):
        ok, mensaje, resumen = CRUD_Venta._preparar_carrito(
            _ConexionCarrito(),
            cliente_id=1,
            items="no es un carrito",
            descuento=0,
        )
        self.assertFalse(ok)
        self.assertIn("Carrito", mensaje)
        self.assertIsNone(resumen)

    def test_carrito_consulta_productos_en_lote_y_consolida_repetidos(self):
        conexion = _ConexionCarrito(
            filas_producto=[
                {
                    "id": 10,
                    "nombre": "Cola",
                    "tamanio": "0.5",
                    "empresa_emisora": "Cocucha",
                    "fecha_baja": None,
                    "precio_venta": "100.00",
                    "stock_actual": 8,
                },
                {
                    "id": 20,
                    "nombre": "Naranja",
                    "tamanio": "1.0",
                    "empresa_emisora": "Cocucha",
                    "fecha_baja": None,
                    "precio_venta": "200.00",
                    "stock_actual": 3,
                },
            ]
        )

        ok, mensaje, resumen = CRUD_Venta._preparar_carrito(
            conexion,
            cliente_id=1,
            items=[
                {"producto_id": 10, "cantidad": 2},
                {"producto_id": 20, "cantidad": 1},
                {"producto_id": 10, "cantidad": 1},
            ],
            descuento="10",
        )

        self.assertTrue(ok, mensaje)
        self.assertEqual(conexion.llamadas, 2)
        self.assertEqual(resumen["detalles"][0]["cantidad"], 3)
        self.assertEqual(str(resumen["precio_total"]), "450.000")


if __name__ == "__main__":
    unittest.main()
