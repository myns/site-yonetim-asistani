"""Talebin konusunu, varsa ikinci konusunu ve güveni tek model çağrısıyla belirler."""

from typing import Literal

from langchain_core.exceptions import OutputParserException
from pydantic import BaseModel, Field, ValidationError

from asistan.ayarlar import cikti_yontemi, model_getir
from asistan.gunluk import log
from asistan.kategoriler import TUM_KATEGORILER
from asistan.sablonlar import mesajlar

KategoriAdi = Literal[tuple(TUM_KATEGORILER)]
IkinciKonu = Literal[tuple(TUM_KATEGORILER) + ("yok",)]


class ModelHatasi(RuntimeError):
    """Model servisine ulaşılamadı (anahtar geçersiz, bağlantı yok, kota). Soru sormak çözmez; talep yöneticiye gider."""


class Siniflandirma(BaseModel):
    """Alan açıklamaları modele gider. Gerekçe başta: model önce düşünüp sonra etiket seçer."""

    gerekce: str = Field(description="Kategori seçiminin tek cümlelik gerekçesi")
    kategori: KategoriAdi = Field(description="Talebin ana konusu")
    ikinci_konu: IkinciKonu = Field(description="Talepte başka kategoride ikinci bir konu varsa o; yoksa 'yok'")
    guven: float = Field(description="Kategoriden ne kadar eminsin, 0 ile 1 arası")


def siniflandir(talep: str, gecmis: str, rol: str, model_turu: str) -> Siniflandirma:
    """Çıktı okunamazsa güven 0 döner; akış bunu belirsiz sayıp soru sorar."""
    kategoriler = "\n".join(f"- {ad}: {aciklama}" for ad, aciklama in TUM_KATEGORILER.items())
    try:
        model = model_getir(model_turu).with_structured_output(Siniflandirma, method=cikti_yontemi(model_turu))
        sonuc = model.invoke(mesajlar("siniflandirma", model_turu, kategoriler=kategoriler, talep=talep, gecmis=gecmis, rol=rol))
    except (ValidationError, OutputParserException) as e:
        log.warning("sınıflandırma okunamadı: %s: %s", type(e).__name__, str(e)[:150])
        sonuc = None
    except Exception as e:
        log.error("model servisi çalışmıyor: %s: %s", type(e).__name__, str(e)[:200])
        raise ModelHatasi(f"model servisi yanıt vermedi ({type(e).__name__})") from e
    if sonuc is None:
        return Siniflandirma(gerekce="sınıflandırma çıktısı alınamadı", kategori="diger", ikinci_konu="yok", guven=0.0)
    if sonuc.guven > 1:  # küçük modeller bazen 85 gibi yüzde yazıyor
        sonuc.guven /= 100
    sonuc.guven = max(0.0, min(sonuc.guven, 1.0))
    if sonuc.ikinci_konu == sonuc.kategori:
        sonuc.ikinci_konu = "yok"
    return sonuc
