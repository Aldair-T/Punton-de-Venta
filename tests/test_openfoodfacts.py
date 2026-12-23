from __future__ import annotations

import json
from io import BytesIO
from unittest.mock import patch
from urllib.error import URLError

from src.services.openfoodfacts import suggest_name_openfoodfacts


def test_suggest_name_openfoodfacts_success() -> None:
    body = json.dumps(
        {
            "status": 1,
            "product": {
                "product_name": "Leche Entera 1L",
                "brands": "La Serenísima",
            },
        }
    ).encode("utf-8")

    with patch(
        "urllib.request.urlopen", return_value=BytesIO(body)
    ) as mock_urlopen:
        name = suggest_name_openfoodfacts("7790742050018")

    assert name == "Leche Entera 1L"
    request = mock_urlopen.call_args[0][0]
    assert "world.openfoodfacts.org/api/v2/product/7790742050018.json" in request.full_url
    assert "fields=product_name,brands" in request.full_url


def test_suggest_name_openfoodfacts_uses_brand_fallback() -> None:
    body = json.dumps({"product": {"product_name": "", "brands": "Marca X, Otra"}})
    with patch("urllib.request.urlopen", return_value=BytesIO(body.encode("utf-8"))):
        assert suggest_name_openfoodfacts("123") == "Marca X"


def test_suggest_name_openfoodfacts_timeout_returns_empty() -> None:
    with patch("urllib.request.urlopen", side_effect=URLError("timeout")):
        assert suggest_name_openfoodfacts("123", timeout=0.1) == ""


def test_suggest_name_openfoodfacts_invalid_json_returns_empty() -> None:
    with patch("urllib.request.urlopen", return_value=BytesIO(b"not-json")):
        assert suggest_name_openfoodfacts("123") == ""


def test_suggest_name_openfoodfacts_empty_barcode_returns_empty() -> None:
    assert suggest_name_openfoodfacts("   ") == ""
