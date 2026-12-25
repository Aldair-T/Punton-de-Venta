from __future__ import annotations

import json

from src.services.wifi_guest_service import (
    DEMO_PASSWORD,
    DEMO_SSID,
    build_wifi_qr_payload,
    escape_wifi_value,
    load_wifi_guest_info,
)


def test_load_reads_valid_json(tmp_path):
    path = tmp_path / "wifi_guest.json"
    path.write_text(
        json.dumps(
            {
                "ssid": "Almacen_Barrio",
                "password": "clave-segura-123",
                "updated_at": "2025-01-01T09:00:00",
            }
        ),
        encoding="utf-8",
    )

    info = load_wifi_guest_info(path)

    assert info.ssid == "Almacen_Barrio"
    assert info.password == "clave-segura-123"
    assert info.updated_at == "2025-01-01T09:00:00"
    assert info.is_demo is False


def test_load_missing_file_returns_demo(tmp_path):
    info = load_wifi_guest_info(tmp_path / "no_existe.json")

    assert info.is_demo is True
    assert info.ssid == DEMO_SSID
    assert info.password == DEMO_PASSWORD
    assert info.updated_at == ""


def test_load_empty_file_returns_demo(tmp_path):
    path = tmp_path / "wifi_guest.json"
    path.write_text("   \n", encoding="utf-8")

    info = load_wifi_guest_info(path)

    assert info.is_demo is True
    assert info.ssid == DEMO_SSID
    assert info.password == DEMO_PASSWORD


def test_load_invalid_json_returns_demo(tmp_path):
    path = tmp_path / "wifi_guest.json"
    path.write_text("{ esto no es json", encoding="utf-8")

    info = load_wifi_guest_info(path)

    assert info.is_demo is True
    assert info.ssid == DEMO_SSID


def test_load_missing_fields_returns_demo(tmp_path):
    path = tmp_path / "wifi_guest.json"
    path.write_text(json.dumps({"ssid": "Solo_Red"}), encoding="utf-8")

    info = load_wifi_guest_info(path)

    assert info.is_demo is True
    assert info.ssid == DEMO_SSID
    assert info.password == DEMO_PASSWORD


def test_load_default_path_returns_demo_when_absent(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "src.services.wifi_guest_service.default_wifi_guest_path",
        lambda: tmp_path / "inexistente.json",
    )

    info = load_wifi_guest_info()

    assert info.is_demo is True


def test_build_wifi_qr_payload_standard():
    assert (
        build_wifi_qr_payload("MiRed", "clave123")
        == "WIFI:T:WPA;S:MiRed;P:clave123;;"
    )


def test_build_wifi_qr_payload_escapes_special_characters():
    payload = build_wifi_qr_payload('Café;WiFi', 'a\\b;c,d:e"f')

    assert payload == 'WIFI:T:WPA;S:Café\\;WiFi;P:a\\\\b\\;c\\,d\\:e\\"f;;'


def test_escape_wifi_value_escapes_each_special_character():
    assert escape_wifi_value('\\;,:"') == '\\\\\\;\\,\\:\\"'
    assert escape_wifi_value("sin_especiales") == "sin_especiales"
