"""Alan tanımını (alan.yaml) okur: kurum, konular, araçlar ve dosya yolları."""

import os
from datetime import date
from pathlib import Path

import yaml

from asistan.ayarlar import PROJE_KOKU

VARSAYILAN_ALAN = "site_yonetimi/alan.yaml"
ZORUNLU = ("ad", "kurum", "kurum_in", "kurallar", "uslup", "prosedur_klasoru", "test_seti", "kategoriler", "ajana_gitmeyenler",
           "islem_dosyasi")


def alan_yukle() -> dict:
    """Yollar YAML'ın bulunduğu klasöre göre çözülür. Eksik alan varsa açıklayıcı hata verir."""
    dosya = PROJE_KOKU / (os.getenv("ALAN", "").strip() or VARSAYILAN_ALAN)  # mutlak yol verilirse o kullanılır
    if not dosya.exists():
        raise RuntimeError(f"Alan dosyası bulunamadı: {dosya} (.env'deki ALAN ayarını kontrol edin)")
    tanim = yaml.safe_load(dosya.read_text(encoding="utf-8"))
    if eksik := [a for a in ZORUNLU if not tanim.get(a)]:
        raise RuntimeError(f"{dosya}: eksik alan: {', '.join(eksik)}")
    klasor: Path = dosya.parent
    for ad in ("kurallar", "uslup", "prosedur_klasoru", "test_seti"):
        tanim[ad] = klasor / tanim[ad]
    for arac in (tanim.get("araclar") or {}).values():
        arac["veri"] = klasor / arac["veri"]
    tanim["klasor"] = klasor
    return tanim


ALAN = alan_yukle()  # süreç başında bir kez okunur
KURUM, KURUM_IN = ALAN["kurum"], ALAN["kurum_in"]


def gecerli_gun() -> date:
    """Asistanın "bugün" saydığı gün. Örnek kayıtlar belli bir güne ait olduğu için alan.yaml'da ornek_gun varsa o."""
    return ALAN.get("ornek_gun") or date.today()
