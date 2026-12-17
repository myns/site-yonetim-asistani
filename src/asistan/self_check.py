"""Taslak gönderilmeden önce iki katmanlı kontrol: önce kod (ucuz, kesin), sonra ikinci bir model çağrısı."""

import os
from functools import cache
from typing import Literal

from pydantic import BaseModel, Field

from asistan.ayarlar import cikti_yontemi, model_getir
from asistan.gunluk import log
from asistan.kategoriler import KATEGORILER, PROSEDUR_KOKU
from asistan.maskeleme import kucuk_harf, tam_veri_bul
from asistan.rag.indeksle import basliklara_bol, dokuman_oku
from asistan.sablonlar import mesajlar, yasak_ifadeler


def kelime_dizileri(metin: str, n: int = 5) -> set[tuple]:
    """Ardışık n kelimelik diziler. İç dokümanla ortak dizi varsa yanıt oradan alıntı yapmıştır."""
    kelimeler = [k.strip(".,;:!?()\"'") for k in kucuk_harf(metin).split()]
    return {tuple(kelimeler[i:i + n]) for i in range(len(kelimeler) - n + 1)}


@cache
def ic_dokuman_dizileri() -> dict[str, set[tuple]]:
    sonuc = {}
    for yol in sorted(y for kategori in KATEGORILER for y in (PROSEDUR_KOKU / kategori).glob("*.md")):
        metadata, govde = dokuman_oku(yol)
        if metadata["gizlilik"] == "ic":
            sonuc[yol.relative_to(PROSEDUR_KOKU).as_posix()] = kelime_dizileri("\n".join(m for _, m in basliklara_bol(govde)))
    return sonuc


def kod_kontrolleri(yanit: str, uydurma_kaynaklar: list[str]) -> list[str]:
    """Kullanıcıya gidecek metindeki sorunlar; boş liste geçti demektir."""
    sorunlar = []
    if uydurma_kaynaklar:
        sorunlar.append(f"sana verilmeyen kaynak gösterildi: {', '.join(uydurma_kaynaklar)}")
    if tam := tam_veri_bul(yanit):
        sorunlar.append(f"yanıtta tam kişisel veri var: {', '.join(tam)}")
    if yasak := [ifade for ifade in yasak_ifadeler() if kucuk_harf(ifade) in kucuk_harf(yanit)]:
        sorunlar.append(f"yasak ifade: {', '.join(yasak)}")
    dizi = kelime_dizileri(yanit)
    if ic := [dosya for dosya, d in ic_dokuman_dizileri().items() if dizi & d]:
        sorunlar.append(f"iç doküman içeriği: {', '.join(ic)}")
    return sorunlar


class SelfCheck(BaseModel):
    """Eleştiri modelinin doldurduğu kontrol listesi."""

    gerekce: str = Field(description="Başarısız madde varsa tek cümlelik açıklama; hepsi iyiyse 'sorun yok'")
    kaynakla_tutarli: bool = Field(description="Yanıttaki her bilgi verilen kayıtlarda ya da prosedürde var ve doğru aktarılmış")
    soruyu_cevapliyor: bool = Field(description="Yanıt sorulanların hepsini cevaplıyor")
    usluba_uygun: bool = Field(description="Yanıt üslup rehberine uyuyor")
    uydurma_var: bool = Field(description="Bağlamda olmayan bilgi ya da yapılmamış bir işlem iddiası var")
    taahhut: Literal["evet", "hayir", "emin_degilim"] = Field(
        description="Yanıt yönetim adına para iadesi, borç silme ya da kesin sonuç sözü veriyor mu? Bilgi veren tutar ve hedef tarih 'hayir'dır")

    @property
    def gecti(self) -> bool:
        return self.kaynakla_tutarli and self.soruyu_cevapliyor and self.usluba_uygun and not self.uydurma_var


def elestir(model_turu: str, **degerler) -> SelfCheck | None:
    """Okunamazsa None: taslak reddedilmez ama risk kontrolü temkinli kelime kuralına döner.
    SELF_CHECK_MODEL ile denetim asistandan farklı bir modelde çalışabilir."""
    model_turu = os.getenv("SELF_CHECK_MODEL", "").strip() or model_turu
    model = model_getir(model_turu).with_structured_output(SelfCheck, method=cikti_yontemi(model_turu))
    try:
        return model.invoke(mesajlar("self_check", model_turu, **degerler))
    except Exception as e:
        log.warning("self-check okunamadı: %s: %s", type(e).__name__, str(e)[:150])
        return None
