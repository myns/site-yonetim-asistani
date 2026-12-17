"""Testler model çağırmaz ve gerçek kayıt dosyasına dokunmaz: her test geçici bir depo ile başlar."""

import os
import sys
from pathlib import Path

import pytest

KOK = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(KOK / "src"), str(KOK / "site_yonetimi")]
os.environ["TRACING"] = "kapali"


@pytest.fixture(autouse=True)
def gecici_depo(tmp_path, monkeypatch):
    monkeypatch.setenv("DEPO_YOLU", str(tmp_path / "site.sqlite"))
