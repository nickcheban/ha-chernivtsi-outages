"""All translation files must have the same keys as en.json."""

import json
from pathlib import Path

import pytest

BASE = Path(__file__).parents[1] / "custom_components" / "chernivtsi_outages"


def _keys(obj, prefix=""):
    if isinstance(obj, dict):
        out = set()
        for k, v in obj.items():
            out |= _keys(v, f"{prefix}.{k}")
        return out
    return {prefix}


@pytest.mark.parametrize("lang", ["uk", "ru"])
def test_translation_keys_match(lang: str) -> None:
    strings = json.loads((BASE / "translations" / "en.json").read_text(encoding="utf-8"))
    tr = json.loads((BASE / "translations" / f"{lang}.json").read_text(encoding="utf-8"))
    assert _keys(tr) == _keys(strings)


def test_manifest_and_hacs() -> None:
    manifest = json.loads((BASE / "manifest.json").read_text())
    hacs = json.loads((BASE.parents[1] / "hacs.json").read_text())
    assert manifest["domain"] == BASE.name
    for key in ("domain", "name", "codeowners", "documentation", "iot_class", "version"):
        assert manifest[key]
    assert hacs["name"] == manifest["name"]
    assert manifest["categories"] == ["local_services"]
    assert not (BASE / "strings.json").exists()  # custom integrations ship translations/ only
