"""Akışın durumu: LangGraph düğümleri arasında taşınan sözlük."""

from typing import Annotated, TypedDict

from asistan.gunluk import log


def sonuclari_topla(eski: list | None, yeni: list | None) -> list:
    """Paralel uzmanların sonuçlarını ekleyerek birleştirir. None gelirse liste sıfırlanır (yeni tur)."""
    return [] if yeni is None else (eski or []) + yeni


class Durum(TypedDict, total=False):
    talep: str                  # bu turdaki mesaj (maskeli)
    gecmis: list[dict]          # aynı oturumda biten son iki tur: [{"talep", "yanit"}]
    talepler: list[str]         # netleştirme turu dahil aynı talebin mesajları
    kullanici_no: str
    kategori: str
    ikinci_konu: str
    guven: float
    netlestirme_sayisi: int
    plan: dict                  # çok ajan: planlayıcının gerekçesi ve alt görevleri
    uzmanlar: list[str]         # çok ajan: çalışan uzmanlar
    uzman_sonuclari: Annotated[list[dict], sonuclari_topla]
    mesajlar: list              # araç döngüsünün mesajları
    adim_sayisi: int
    kullanilan_araclar: list[str]
    getirilen_parcalar: list[dict]
    taslak: dict                # modelin gördüğü, takma adlı hal
    kaynaklar: list[str]
    uydurma_kaynaklar: list[str]
    islem_onerileri: list[dict]  # [{"islem", "kayit_no", "ayrinti"}]
    kullanici_yaniti: str       # kullanıcıya gidecek hal
    self_check: dict
    duzeltme: str
    yeniden_yazim: int
    risk_nedenleri: list[str]
    aktarim_nedeni: str
    acil: str                   # acil durum türü ya da boş
    davranis: str
    yanit: str
    adimlar: list[str]          # okunur iz


def adim_ekle(durum: Durum, *metinler: str) -> list[str]:
    """Adımları loga yazar ve durumdaki listeye eklenmiş yeni listeyi döner."""
    for metin in metinler:
        log.info("[%s] %s", durum.get("kullanici_no", "?"), metin)
    return durum.get("adimlar", []) + list(metinler)


def yeni_tur(durum: Durum) -> Durum:
    """Önceki turdan kalan alanları sıfırlar. Önceki tur soruyla bittiyse yeni mesaj aynı talebin devamıdır."""
    devam = durum.get("davranis") == "netlestir"
    onceki = durum.get("talepler", []) if devam else []
    gecmis = durum.get("gecmis", [])
    if durum.get("davranis") and not devam:
        gecmis = (gecmis + [{"talep": " ".join(durum["talepler"]), "yanit": durum["yanit"]}])[-2:]
    return {"gecmis": gecmis,
            "talepler": onceki + [durum["talep"]], "netlestirme_sayisi": durum.get("netlestirme_sayisi", 0) if onceki else 0,
            "kategori": "", "ikinci_konu": "", "plan": {}, "uzmanlar": [], "uzman_sonuclari": None, "mesajlar": [],
            "adim_sayisi": 0, "kullanilan_araclar": [], "getirilen_parcalar": [], "taslak": {}, "kaynaklar": [],
            "uydurma_kaynaklar": [], "islem_onerileri": [], "kullanici_yaniti": "", "self_check": {}, "duzeltme": "",
            "yeniden_yazim": 0, "risk_nedenleri": [], "aktarim_nedeni": "", "acil": "", "davranis": "", "yanit": "",
            "adimlar": []}
