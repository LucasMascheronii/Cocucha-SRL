"""Interfaz de consola de Cocucha.

Mantiene las funciones públicas de los CRUD y mejora la experiencia de uso
sin dependencias externas ni cambios en MySQL.
"""

from __future__ import annotations

import os
import sys
from typing import Any

from CRUDs.CRUD_Cliente import actualizar_cliente, buscar_cliente, crear_cliente, listar_clientes
from CRUDs.CRUD_Precio import listar_precios_vigentes, registrar_precio
from CRUDs.CRUD_Producto import (
    actualizar_producto,
    buscar_producto_por_sku_o_nombre,
    crear_producto,
    dar_de_baja_producto,
    listar_productos,
)
from CRUDs.CRUD_Stock import ajustar_stock, listar_stock, mover_stock
from CRUDs.CRUD_Venta import (
    listar_ventas,
    previsualizar_venta,
    registrar_venta,
    ver_detalle_venta,
)


_ANCHO = 68
_COLOR = sys.stdout.isatty() and not os.getenv("NO_COLOR")


def _pintar(texto: str, codigo: str) -> str:
    return f"\033[{codigo}m{texto}\033[0m" if _COLOR else texto


def _encabezado(titulo: str, subtitulo: str | None = None) -> None:
    borde = "═" * _ANCHO
    print(f"\n{_pintar(f'╔{borde}╗', '36')}")
    print(_pintar(f"║{titulo.center(_ANCHO)}║", "1;36"))
    if subtitulo:
        print(_pintar(f"║{subtitulo.center(_ANCHO)}║", "2;36"))
    print(_pintar(f"╚{borde}╝", "36"))


def _menu(titulo: str, opciones: str) -> None:
    _encabezado(titulo)
    print(_pintar(opciones, "1"))


def _entrada(prompt: str) -> str:
    """Permite a ``main`` cerrar con limpieza ante EOF o Ctrl+C."""

    return input(_pintar(prompt, "33"))


def _entero(prompt: str, default: int | None = None) -> int | None:
    valor = _entrada(prompt).strip()
    if valor == "" and default is not None:
        return default
    try:
        return int(valor)
    except ValueError:
        return None


def _bool(prompt: str) -> bool | None:
    valor = _entrada(prompt).strip().lower()
    if valor in ("s", "si", "sí", "1", "true"):
        return True
    if valor in ("n", "no", "0", "false"):
        return False
    return None


def _mensaje(texto: str, exito: bool | None = None) -> None:
    if exito is True:
        print(_pintar(f"✓ {texto}", "32"))
    elif exito is False:
        print(_pintar(f"! {texto}", "31"))
    else:
        print(_pintar(texto, "33"))


def _mostrar_resultado(resultado: dict[str, Any]) -> None:
    _mensaje(str(resultado["mensaje"]), bool(resultado["ok"]))


def _imprimir_lineas(respuesta: dict[str, Any]) -> None:
    if not respuesta["ok"]:
        _mostrar_resultado(respuesta)
        return
    if not respuesta.get("lineas"):
        _mensaje("Sin registros.")
        return
    print()
    for linea in respuesta["lineas"]:
        print(f"  {linea}")


def _confirmar(prompt: str) -> bool:
    confirmado = _bool(prompt)
    if confirmado is None:
        _mensaje("Respondé 's' para confirmar o 'n' para cancelar.", False)
        return False
    return confirmado


def menu_productos() -> None:
    while True:
        _menu("PRODUCTOS", "1. Listar activos   2. Buscar   3. Crear   4. Editar   5. Dar de baja   0. Volver")
        opcion = _entrada("Opción: ").strip()

        if opcion == "1":
            _imprimir_lineas(listar_productos(solo_activos=True))
        elif opcion == "2":
            _imprimir_lineas(buscar_producto_por_sku_o_nombre(_entrada("Nombre o SKU: ")))
        elif opcion == "3":
            nombre = _entrada("Nombre (máx. 75): ")
            tamanio = _entrada("Tamaño en L [0.020 a 4.000]: ")
            empresa = _entrada("Empresa emisora (máx. 30): ")
            retornable = _bool("¿Retornable? [s/n]: ")
            if retornable is None:
                _mensaje("Respondé 's' o 'n' para indicar si el envase es retornable.", False)
                continue
            sku = _entrada("SKU único (ej.: CCOL-0.5-NR): ")
            _mostrar_resultado(crear_producto(nombre, tamanio, empresa, retornable, sku))
        elif opcion == "4":
            producto_id = _entero("ID de producto: ")
            if producto_id is None:
                _mensaje("El ID debe ser un número entero.", False)
                continue
            nombre = _entrada("Nuevo nombre: ")
            tamanio = _entrada("Nuevo tamaño en L [0.020 a 4.000]: ")
            empresa = _entrada("Nueva empresa emisora: ")
            retornable = _bool("¿Retornable? [s/n]: ")
            if retornable is None:
                _mensaje("Respondé 's' o 'n' para indicar si el envase es retornable.", False)
                continue
            sku = _entrada("Nuevo SKU: ")
            _mostrar_resultado(actualizar_producto(producto_id, nombre, tamanio, empresa, retornable, sku))
        elif opcion == "5":
            producto_id = _entero("ID de producto a dar de baja: ")
            if producto_id is None:
                _mensaje("El ID debe ser un número entero.", False)
            elif _confirmar(f"¿Confirmar baja lógica del ID {producto_id}? [s/n]: "):
                _mostrar_resultado(dar_de_baja_producto(producto_id))
            else:
                _mensaje("Operación cancelada.")
        elif opcion == "0":
            return
        else:
            _mensaje("Opción inválida. Elegí una alternativa del menú.", False)


def menu_precios() -> None:
    while True:
        _menu("PRECIOS", "1. Listar vigentes   2. Cargar / actualizar precio   0. Volver")
        opcion = _entrada("Opción: ").strip()

        if opcion == "1":
            _imprimir_lineas(listar_precios_vigentes())
        elif opcion == "2":
            producto_id = _entero("ID de producto: ")
            if producto_id is None:
                _mensaje("El ID debe ser un número entero.", False)
                continue
            compra = _entrada("Precio de compra ($ > 0): ")
            venta = _entrada("Precio de venta ($ >= compra): ")
            _mostrar_resultado(registrar_precio(producto_id, compra, venta))
        elif opcion == "0":
            return
        else:
            _mensaje("Opción inválida. Elegí una alternativa del menú.", False)


def menu_stock() -> None:
    while True:
        _menu("STOCK", "1. Listar stock   2. Fijar cantidad exacta   3. Movimiento (+/-)   0. Volver")
        opcion = _entrada("Opción: ").strip()

        if opcion == "1":
            _imprimir_lineas(listar_stock())
        elif opcion == "2":
            producto_id = _entero("ID de producto: ")
            cantidad = _entero("Cantidad exacta (>= 0): ")
            if producto_id is None or cantidad is None:
                _mensaje("ID y cantidad deben ser números enteros.", False)
                continue
            _mostrar_resultado(ajustar_stock(producto_id, cantidad))
        elif opcion == "3":
            producto_id = _entero("ID de producto: ")
            delta = _entero("Variación (ej.: 20 ingreso / -5 egreso): ")
            if producto_id is None or delta is None:
                _mensaje("ID y variación deben ser números enteros.", False)
                continue
            _mostrar_resultado(mover_stock(producto_id, delta))
        elif opcion == "0":
            return
        else:
            _mensaje("Opción inválida. Elegí una alternativa del menú.", False)


def menu_clientes() -> None:
    while True:
        _menu("CLIENTES", "1. Listar   2. Buscar   3. Crear   4. Editar   0. Volver")
        opcion = _entrada("Opción: ").strip()

        if opcion == "1":
            _imprimir_lineas(listar_clientes())
        elif opcion == "2":
            _imprimir_lineas(buscar_cliente(_entrada("Razón social o CUIT: ")))
        elif opcion == "3":
            razon_social = _entrada("Razón social (obligatoria): ")
            cuit = _entrada("CUIT/CUIL (11 dígitos): ")
            telefono = _entrada("Teléfono [Enter = omitir]: ")
            correo = _entrada("Correo [Enter = omitir]: ")
            direccion = _entrada("Dirección [Enter = omitir]: ")
            _mostrar_resultado(crear_cliente(razon_social, cuit, telefono, correo, direccion))
        elif opcion == "4":
            cliente_id = _entero("ID de cliente (> 1): ")
            if cliente_id is None:
                _mensaje("El ID debe ser un número entero.", False)
                continue
            razon_social = _entrada("Nueva razón social: ")
            cuit = _entrada("Nuevo CUIT/CUIL (11 dígitos): ")
            telefono = _entrada("Nuevo teléfono [Enter = omitir]: ")
            correo = _entrada("Nuevo correo [Enter = omitir]: ")
            direccion = _entrada("Nueva dirección [Enter = omitir]: ")
            _mostrar_resultado(actualizar_cliente(cliente_id, razon_social, cuit, telefono, correo, direccion))
        elif opcion == "0":
            return
        else:
            _mensaje("Opción inválida. Elegí una alternativa del menú.", False)


def _cargar_items_venta() -> list[dict[str, int]]:
    items: list[dict[str, int]] = []
    print(_pintar("\nAgregá productos al carrito. Ingresá 0 para finalizar.", "2"))
    while True:
        producto_id = _entero("ID de producto [0 = cerrar carrito]: ")
        if producto_id is None:
            _mensaje("Ingresá un número entero.", False)
            continue
        if producto_id == 0:
            return items
        cantidad = _entero("Cantidad (> 0): ")
        if cantidad is None or cantidad <= 0:
            _mensaje("La cantidad debe ser un entero mayor a 0.", False)
            continue
        items.append({"producto_id": producto_id, "cantidad": cantidad})
        _mensaje(f"Producto {producto_id} × {cantidad} agregado al carrito.", True)


def menu_ventas() -> None:
    while True:
        _menu("VENTAS", "1. Nueva venta   2. Listar ventas   3. Ver detalle de venta   0. Volver")
        opcion = _entrada("Opción: ").strip()

        if opcion == "1":
            cliente_id = _entero("ID cliente [Enter = 1 Consumidor Final]: ", default=1)
            if cliente_id is None:
                _mensaje("El ID de cliente no es válido.", False)
                continue
            items = _cargar_items_venta()
            if not items:
                _mensaje("Carrito vacío.", False)
                continue
            descuento = _entrada("Descuento % [Enter = 0]: ").strip() or "0"
            previsualizacion = previsualizar_venta(items, cliente_id=cliente_id, descuento=descuento)
            if not previsualizacion["ok"]:
                _mostrar_resultado(previsualizacion)
                continue
            _encabezado("RESUMEN DE VENTA")
            _imprimir_lineas(previsualizacion)
            if _confirmar("¿Confirmar venta y descontar stock? [s/n]: "):
                _mostrar_resultado(registrar_venta(items, cliente_id=cliente_id, descuento=descuento))
            else:
                _mensaje("Venta cancelada.")
        elif opcion == "2":
            _imprimir_lineas(listar_ventas())
        elif opcion == "3":
            venta_id = _entero("ID de venta: ")
            if venta_id is None:
                _mensaje("El ID debe ser un número entero.", False)
                continue
            _imprimir_lineas(ver_detalle_venta(venta_id))
        elif opcion == "0":
            return
        else:
            _mensaje("Opción inválida. Elegí una alternativa del menú.", False)


def main() -> None:
    try:
        while True:
            _menu("COCUCHA · GESTIÓN", "1. Productos   2. Precios   3. Stock   4. Clientes   5. Ventas   0. Salir")
            opcion = _entrada("Sección: ").strip()

            if opcion == "1":
                menu_productos()
            elif opcion == "2":
                menu_precios()
            elif opcion == "3":
                menu_stock()
            elif opcion == "4":
                menu_clientes()
            elif opcion == "5":
                menu_ventas()
            elif opcion == "0":
                _mensaje("Gracias por usar Cocucha. ¡Hasta pronto!", True)
                return
            else:
                _mensaje("Opción inválida. Elegí una alternativa del menú.", False)
    except (EOFError, KeyboardInterrupt):
        print()
        _mensaje("Sesión finalizada de forma segura.")


if __name__ == "__main__":
    main()
