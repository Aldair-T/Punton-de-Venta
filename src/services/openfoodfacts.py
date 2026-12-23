from __future__ import annotations

import json
import urllib.parse
import urllib.request


def suggest_name_openfoodfacts(barcode: str, timeout: float = 2.0) -> str:
    """Sugiere un nombre de producto consultando OpenFoodFacts.

    No agrega dependencias externas: usa urllib.request con un timeout corto.
    Ante cualquier error, timeout o respuesta inválida devuelve una cadena vacía
    para no interrumpir nunca la carga manual del producto.
    """
    code = str(barcode).strip()
    if not code:
        return ""

    encoded_code = urllib.parse.quote(code, safe="")
    url = (
        f"https://world.openfoodfacts.org/api/v2/product/{encoded_code}.json"
        "?fields=product_name,brands"
    )
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "POS-Almacen/1.0 (Raspberry Pi; offline-first)",
            "Accept": "application/json",
        },
        method="GET",
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except Exception:
        return ""

    if not isinstance(payload, dict):
        return ""

    product = payload.get("product")
    if not isinstance(product, dict):
        return ""

    name = str(product.get("product_name") or "").strip()
    if name:
        return name

    brands = str(product.get("brands") or "").strip()
    if brands:
        return brands.split(",")[0].strip()

    return ""
