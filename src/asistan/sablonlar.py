"""İstem şablonlarını prompts/<ad>/<sürüm>.md dosyalarından okur ve {yer_tutucu}ları doldurur.
"=== KULLANICI MESAJI ===" satırının üstü sistem mesajı, altı kullanıcı mesajıdır.
Sürüm .env'den değişir (SABLON_TASLAK=v2). Yerel model için "<sürüm>_yerel.md" varsa o kullanılır.
"""

import os
import re

from asistan.alan import ALAN, KURUM, KURUM_IN, gecerli_gun
from asistan.ayarlar import PROJE_KOKU
from asistan.izleme import iz_alanina_ekle

SABLON_KLASORU = PROJE_KOKU / "prompts"
AYIRAC = "=== KULLANICI MESAJI ==="
VARSAYILAN_SURUM = "v1"
YER_TUTUCU = re.compile(r"\{([a-z_]+)\}")
YORUM = re.compile(r"<!--.*?-->\n?", re.DOTALL)
GUNLER = ("pazartesi", "salı", "çarşamba", "perşembe", "cuma", "cumartesi", "pazar")


def dosya_oku(yol) -> str:
    """Markdown'ı <!-- --> yorumları çıkarılmış olarak okur; yorumlar modele gitmez."""
    return YORUM.sub("", yol.read_text(encoding="utf-8")).strip()


def surum_sec(ad: str, model_turu: str) -> str:
    surum = os.getenv(f"SABLON_{ad.upper()}", "").strip() or VARSAYILAN_SURUM
    yerel = f"{surum}_yerel"
    return yerel if model_turu == "yerel" and (SABLON_KLASORU / ad / f"{yerel}.md").exists() else surum


def doldur(metin: str, degerler: dict) -> str:
    """Değeri verilmeyen yer tutucu varsa hata verir: model eksik bilgiyle çağrılmasın."""
    if eksik := sorted(set(YER_TUTUCU.findall(metin)) - set(degerler)):
        raise ValueError(f"Şablonda değeri verilmeyen yer tutucu var: {eksik}")
    return YER_TUTUCU.sub(lambda m: str(degerler[m.group(1)]), metin)


def kurallar_metni() -> str:
    return dosya_oku(ALAN["kurallar"]).split("## Hazır cümleler")[0].strip()


def hazir_cumle(ad: str) -> str:
    """kurallar.md'deki hazır cümle: temsilci, netlestir, reddet, kapsam_disi."""
    bolum = dosya_oku(ALAN["kurallar"]).split("## Hazır cümleler")[1]
    eslesme = re.search(rf"^### {ad}\n(.+?)$", bolum, re.MULTILINE)
    if not eslesme:
        raise KeyError(f"kurallar.md içinde hazır cümle yok: {ad}")
    return eslesme.group(1).strip()


def yasak_ifadeler() -> list[str]:
    bolum = dosya_oku(ALAN["uslup"]).split("### Yasak ifadeler")[1].split("###")[0]
    return [satir[2:].strip() for satir in bolum.splitlines() if satir.startswith("- ")]


def mesajlar(ad: str, model_turu: str, **degerler) -> list[tuple[str, str]]:
    """Şablonu doldurur: [("system", ...), ("human", ...)]. Kullanılan sürüm ize yazılır."""
    surum = surum_sec(ad, model_turu)
    iz_alanina_ekle("sablonlar", ad, surum)
    gun = gecerli_gun()
    ortak = {"kurallar": kurallar_metni(), "uslup": dosya_oku(ALAN["uslup"]), "kurum": KURUM, "kurum_in": KURUM_IN,
             "bugun": f"{gun.isoformat()} {GUNLER[gun.weekday()]}"}
    metin = doldur(dosya_oku(SABLON_KLASORU / ad / f"{surum}.md"), {**ortak, **degerler})
    sistem, _, kullanici = metin.partition(AYIRAC)
    return [("system", sistem.strip()), ("human", kullanici.strip())]
