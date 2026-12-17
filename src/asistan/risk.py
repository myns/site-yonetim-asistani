"""Hangi yanıt insan onayı olmadan gidemez? Kod karar verir; modelin "riskli değil" demesi yetmez."""

import re

from asistan.maskeleme import kucuk_harf

TAAHHUT_KALIBI = re.compile(r"iade ed|geri öden|borcunuz(u)? (sil|düş)|onaylan(dı|mıştır)|söz veri")
HUKUKI_KALIBI = re.compile(r"avukat|\bdava|\bicra\b|mahkeme|yasal işlem|savcı|tüketici hakem")


def risk_nedenleri(yanit: str, talep: str, taahhut: str, islemler: list[str]) -> list[str]:
    """Boş liste: yanıt doğrudan gidebilir. taahhut, self-check'in cevabıdır (evet | hayir | emin_degilim)."""
    nedenler = list(islemler)  # önerilen her işlem onay ister
    if taahhut == "evet" or (taahhut == "emin_degilim" and TAAHHUT_KALIBI.search(kucuk_harf(yanit))):
        nedenler.append("taahhut")
    if HUKUKI_KALIBI.search(kucuk_harf(talep)) or HUKUKI_KALIBI.search(kucuk_harf(yanit)):
        nedenler.append("hukuki")
    return nedenler
