"""The brand applied to the dashboard config and pitch decks (M34)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from consultancy.loader import accent_hex
from consultancy.schema import Brand
from services.deck_generator import apply_brand

SKELETON = '<nav><span class="logo">Harborline</span></nav><style>.dot{background:#0071E3}</style>'


def test_m34_c1_public_config_carries_the_brand(client: TestClient) -> None:
    brand = client.get("/config/public").json()["brand"]
    assert brand == {
        "app_name": "Pitchwire",
        "logo_url": "",
        "accent": "blue",
        "accent_hex": "#0071E3",
    }
    saved = {"app_name": "Harbor Growth", "logo_url": "", "accent": "teal"}
    assert client.put("/settings/brand", json=saved).status_code == 200
    brand = client.get("/config/public").json()["brand"]
    assert brand["app_name"] == "Harbor Growth" and brand["accent_hex"] == accent_hex("teal")


def test_m34_c1_decks_use_the_accent_and_logo() -> None:
    logo = "data:image/png;base64,iVBORw0KGgo="
    html = apply_brand(SKELETON, Brand(app_name="Harbor Growth", logo_url=logo, accent="teal"))
    assert "#0071E3" not in html and accent_hex("teal") in html
    assert f'<span class="logo"><img src="{logo}"' in html


def test_m34_c1_a_deck_without_a_logo_is_unchanged_apart_from_colour() -> None:
    assert apply_brand(SKELETON, Brand()) == SKELETON.replace("#0071E3", accent_hex("blue"))


def test_m34_c1_logo_urls_are_escaped() -> None:
    brand = Brand(logo_url='https://cdn.example/logo.png?a=1&b="x"')
    assert "&quot;x&quot;" in apply_brand(SKELETON, brand)
