"""Konular ve her konunun araçları. Konular alan.yaml'dan, koddaki araçlar alan_kodu.py'den gelir; çok ajanlı modda her konu bir uzmandır."""

from asistan.alan import ALAN
from asistan.alan_kodu import OKUMA, YAZMA
from asistan.sablonlar import hazir_cumle

PROSEDUR_KOKU = ALAN["prosedur_klasoru"]


def _konu(ad: str, tanim: dict) -> dict:
    ek_araclar = [a for a, arac in OKUMA.items() if arac.konu == ad and a not in tanim["araclar"]]
    return {"aciklama": tanim["aciklama"], "araclar": tanim["araclar"] + ek_araclar, "prosedur_klasoru": PROSEDUR_KOKU / ad,
            "onayli_islemler": [i for i, islem in YAZMA.items() if islem.konu == ad]}


# Ajana giden konular
KATEGORILER = {ad: _konu(ad, tanim) for ad, tanim in ALAN["kategoriler"].items()}

# Ajana gitmeyenler: araç çağrılmaz, hazır yanıt döner
AJANA_GITMEYENLER = {ad: {"aciklama": t["aciklama"], "davranis": t["davranis"], "hazir_yanit": hazir_cumle(t["davranis"])}
                     for ad, t in ALAN["ajana_gitmeyenler"].items()}

TUM_KATEGORILER = {ad: k["aciklama"] for ad, k in {**KATEGORILER, **AJANA_GITMEYENLER}.items()}


def onerilebilir_islemler(kategoriler: list[str]) -> list[str]:
    """Bu konularda önerilebilecek onaylı işlemler, tekrarsız."""
    return list(dict.fromkeys(i for k in kategoriler if k in KATEGORILER for i in KATEGORILER[k]["onayli_islemler"]))
