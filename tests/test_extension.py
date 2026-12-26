"""Extension loader tests."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.extensions.loader import ExtensionLoader  # noqa: E402


def test_extension_discovery():
    loader = ExtensionLoader(extensions_dir="extensions")
    found = loader.discover()
    ids = [e["id"] for e in found]
    assert "sample" in ids


def test_sample_extension_metadata():
    loader = ExtensionLoader(extensions_dir="extensions")
    found = loader.discover()
    sample = next(e for e in found if e["id"] == "sample")
    assert sample["name"] == "Sample Extension"
    assert sample["version"] == "1.0.0"
