"""Modele gitmeden önce bakılan iki şey: acil durum mu, rutin personel notu mu?

Acil durum tespitini dil modeline bırakmıyoruz: kaçırmanın bedeli yüksek. Kelime kuralı gereksiz yere tetiklenirse
olan tek şey yöneticinin fazladan bir mesaj görmesi. Kuralın kaçırdığını kurallar.md'deki acil durum maddesi yakalar.

Rutin notlar (devriye, nöbet devri, firma girişi) her gün aynı kalıpla gelir. Bunlar için model çağırmak boşa para;
kalıba uyuyorsa ve içinde sorun anlatan bir kelime yoksa doğrudan site günlüğüne yazılır.
"""

import re

_SADE = str.maketrans("çğıöşüâîû", "cgiosuaiu")


def sadelestir(metin: str) -> str:
    """Küçük harf, Türkçe karaktersiz, tek boşluklu hal. "ASANSÖRDE  KALDIK" ile "asansorde kaldik" aynı olur."""
    metin = metin.replace("İ", "i").replace("I", "ı").lower().translate(_SADE)
    return re.sub(r"\s+", " ", metin).strip()


ACIL_KALIPLARI = {
    "asansor": r"asansor\w* (\w+ ){0,3}(kaldi|kaldik|mahsur|sikis)|mahsur kal",
    "gaz": r"gaz (\w+ ){0,2}kok|gaz kaca|dogalgaz (\w+ ){0,2}(kok|sizi)",
    "yangin": r"yangin(?! (merdiven|tup|kapi|tatbikat|dolab|sondur|alarm))|duman (cik|var|gel)|alev|yanik kok",
    "su_baskini": r"su bast|su baskin|boru (\w+ )?patla|sel gibi",
    "elektrik": r"elektrik (\w+ )?carp|carpildi|kivilcim|kablo\w* (\w+ )?yan",
    "yaralanma": r"yarala|bayil|nefes al(a)?m|kanama|kalp krizi|bicak|silah",
}

ILK_ADIM = {
    "asansor": "Kapıyı zorlamayın, kabindeki alarm düğmesine basın ve sakin kalın.",
    "gaz": "Elektrik düğmelerine dokunmayın, pencereyi açın ve binadan çıkın.",
    "yangin": "Asansörü kullanmadan binadan çıkın.",
    "su_baskini": "Ulaşabiliyorsanız dairenin ana su vanasını kapatın.",
    "elektrik": "Kabloya ve ıslak zemine dokunmayın, uzak durun.",
    "yaralanma": "Yaralıyı yerinden oynatmayın.",
}

RUTIN_KALIPLARI = {
    "devriye": r"devriye\w* (\w+ )?(atildi|yapildi|tamamlandi)|(otopark|garaj|bahce)\w* (gezildi|kontrol edildi)",
    "nobet_devri": r"(nobet|vardiya)\w* (\w+ )?(devir|devri|teslim|devral)",
    "giris": r"(servis|firma|kargo|kurye|usta|gorevli|sayac)\w*.* (giris|cikis) yapti",
}
# Rutin kalıba uysa bile bunlardan biri geçiyorsa not normal akışa girer
SORUN_KALIBI = re.compile(r"ariza|bozuk|calismiyor|yanmiyor|kirik|kirilmis|acik kal|kok|sizinti|su ak|damla|supheli|kavga|"
                          r"sikayet|istiyor|istedi|talep|hasar|zarar|\?")
SORUNSUZ_KALIBI = re.compile(r"(olumsuz|olagandisi|supheli)\w* (bir )?(durum|sey) yok|sorun yok|vukuat\w*( yok)?|sorunsuz")


def acil_tur(metin: str) -> str:
    """Acil durumun türü ya da boş metin."""
    sade = sadelestir(metin)
    return next((tur for tur, kalip in ACIL_KALIPLARI.items() if re.search(kalip, sade)), "")


def acil_yaniti(tur: str) -> str:
    return f"Hemen 112'yi, ardından güvenlik kulübesini arayın. {ILK_ADIM[tur]} Yöneticiye acil bildirim gönderildi."


def rutin_tur(kullanici_no: str, metin: str) -> str:
    """Çalışanın rutin notuysa türü ("devriye", "nobet_devri", "giris"), değilse boş metin. Sakinler için hep boş."""
    if not kullanici_no.startswith("C"):
        return ""
    sade = SORUNSUZ_KALIBI.sub("", sadelestir(metin))
    if SORUN_KALIBI.search(sade):
        return ""
    return next((tur for tur, kalip in RUTIN_KALIPLARI.items() if re.search(kalip, sade)), "")
