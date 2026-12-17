"""Yöneticinin ret, düzeltme ve not gerekçelerini eval/geri_bildirim.csv dosyasına ekler.
Bu satırlar yeni test satırı yazarken kullanılır."""

import csv
from datetime import datetime

from asistan.ayarlar import PROJE_KOKU
from asistan.gunluk import log
from asistan.maskeleme import maskele

DOSYA = PROJE_KOKU / "eval" / "geri_bildirim.csv"
ALANLAR = ["zaman", "kullanici_no", "talep", "asistan_yaniti", "karar", "gerekce", "duzeltilmis_yanit", "onaylayan"]


def geri_bildirim_kaydet(**satir) -> None:
    satir = {alan: maskele(str(satir.get(alan, ""))) for alan in ALANLAR}
    satir["zaman"] = datetime.now().isoformat(timespec="seconds")
    try:
        yeni = not DOSYA.exists()
        with open(DOSYA, "a", newline="", encoding="utf-8") as f:
            yazici = csv.DictWriter(f, fieldnames=ALANLAR)
            if yeni:
                yazici.writeheader()
            yazici.writerow(satir)
    except OSError as e:  # dosya açık ya da kilitli olabilir; onay akışı bunun yüzünden durmasın
        log.warning("geri bildirim yazılamadı: %s", e)
