"""Kişisel veri maskeleme. Modele giden her metinde gerçek değer yerine takma ad vardır ([AD_1], [TEL_1]).
Kullanıcıya giden yanıtta takma ad güvenli bir gösterime çevrilir ("Derya Ö.", "45 ile biten telefon").
Takma ad ile gerçek değerin eşlemesi yalnızca oturumun belleğinde durur; loga, ize ve modele yazılmaz.
"""

import re
from contextlib import contextmanager
from contextvars import ContextVar

# Sıra önemli: IBAN'ın içindeki rakamlar kart numarası sanılmasın
KALIPLAR = {
    "IBAN": re.compile(r"\bTR\d{2}(?: ?\d{4}){5} ?\d{2}\b"),
    "KART": re.compile(r"\b\d{4}[ -]?\d{4}[ -]?\d{4}[ -]?\d{4}\b"),
    "TCKN": re.compile(r"\b[1-9]\d{10}\b"),
    "TEL": re.compile(r"(?<!\d)(?:\+?90[ -]?)?0?5\d{2}[ -]?\d{3}[ -]?\d{2}[ -]?\d{2}\b"),
    "EPOSTA": re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"),
}
# Kayıtlarda alan adından tanınan kişisel veriler. Ad-soyad kalıpla bulunamaz, buradan öğrenilir.
ALAN_TURLERI = {"ad_soyad": "AD", "telefon": "TEL", "eposta": "EPOSTA", "tckn": "TCKN", "iban": "IBAN", "kart_no": "KART"}
TAKMA_AD_KALIBI = re.compile(r"\[(?:IBAN|KART|TCKN|TEL|EPOSTA|AD)_\d+\]")

_TABLOLAR: dict[str, dict] = {}  # oturum_id -> tablo
_AKTIF: ContextVar[dict | None] = ContextVar("aktif_maske_tablosu", default=None)


def kucuk_harf(metin: str) -> str:
    """Python'da "İ".lower() iki karakter üretir ve aramalar kaçırır; Türkçe harfleri önce çeviriyoruz."""
    return metin.replace("İ", "i").replace("I", "ı").lower()


def tam_veri_bul(metin: str) -> list[str]:
    """Maskelenmemiş kişisel verinin TÜRLERİ (değerleri değil), ör. ["TEL"]."""
    return [tur for tur, kalip in KALIPLAR.items() if kalip.search(metin or "")]


def maskele(metin: str) -> str:
    """Eşleme tutmadan maskeler ([TEL]). Log, iz ve geri bildirim dosyaları için son güvenlik ağı."""
    for tur, kalip in KALIPLAR.items():
        metin = kalip.sub(f"[{tur}]", metin)
    return metin


def yeni_tablo() -> dict:
    """takma: gerçek değer -> takma ad, gosterim: takma ad -> kullanıcıya gösterilecek hal."""
    return {"takma": {}, "gosterim": {}, "sayac": {}, "adlar": []}


@contextmanager
def maske_oturumu(oturum_id: str):
    """Aynı oturumun bütün turları (netleştirme, onay) aynı tabloyu kullanır."""
    jeton = _AKTIF.set(_TABLOLAR.setdefault(oturum_id, yeni_tablo()))
    try:
        yield
    finally:
        _AKTIF.reset(jeton)


def _tablo() -> dict:
    tablo = _AKTIF.get()
    if tablo is None:
        tablo = yeni_tablo()
        _AKTIF.set(tablo)
    return tablo


def _guvenli_gosterim(tur: str, deger: str) -> str:
    rakamlar = re.sub(r"\D", "", deger)
    if tur == "AD":
        ad, *soyad = deger.split()
        return f"{ad} {soyad[-1][0]}." if soyad else ad
    return {"TEL": f"{rakamlar[-2:]} ile biten telefon", "IBAN": f"{rakamlar[-2:]} ile biten IBAN",
            "KART": f"{rakamlar[-4:]} ile biten kart", "TCKN": "T.C. kimlik numaranız", "EPOSTA": "e-posta adresiniz"}[tur]


def takma_ad(tur: str, deger: str) -> str:
    """Aynı değer, boşluk ya da tire farkı olsa da, hep aynı takma adı alır."""
    tablo = _tablo()
    anahtar = deger.strip() if tur == "AD" else re.sub(r"[\s-]", "", deger)
    if anahtar not in tablo["takma"]:
        tablo["sayac"][tur] = tablo["sayac"].get(tur, 0) + 1
        ad = f"[{tur}_{tablo['sayac'][tur]}]"
        tablo["takma"][anahtar] = ad
        tablo["gosterim"][ad] = _guvenli_gosterim(tur, deger)
        if tur == "AD":
            tablo["adlar"].append(anahtar)
    return tablo["takma"][anahtar]


def metni_maskele(metin: str) -> str:
    for tur, kalip in KALIPLAR.items():
        metin = kalip.sub(lambda m, tur=tur: takma_ad(tur, m.group(0)), metin)
    for ad in _tablo()["adlar"]:  # kayıtlardan öğrenilen adlar serbest metinde de maskelenir
        metin = metin.replace(ad, _tablo()["takma"][ad])
    return metin


def veriyi_maskele(veri):
    """Sözlük ve listeleri gezer; kişisel alanları adından tanır, diğer metinleri kalıplarla tarar."""
    if isinstance(veri, dict):
        return {k: takma_ad(ALAN_TURLERI[k], str(v)) if k in ALAN_TURLERI and v else veriyi_maskele(v) for k, v in veri.items()}
    if isinstance(veri, list):
        return [veriyi_maskele(x) for x in veri]
    return metni_maskele(veri) if isinstance(veri, str) else veri


def geri_cevir(metin: str) -> str:
    """Takma adları güvenli gösterime çevirir. Modelin uydurduğu takma ad "[gizli bilgi]" olur."""
    return TAKMA_AD_KALIBI.sub(lambda m: _tablo()["gosterim"].get(m.group(0), "[gizli bilgi]"), metin)
