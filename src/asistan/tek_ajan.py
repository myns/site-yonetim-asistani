"""Tek ajan: talebin bütün konularının araçlarını tek model döngüsü kullanır."""

from typing import Literal

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from asistan.arac_dongusu import bilgi_topla
from asistan.dugumler import aktar, gecmis_metni, model_turu, ortak_graf
from asistan.durum import Durum, adim_ekle
from asistan.kategoriler import KATEGORILER
from asistan.sablonlar import mesajlar
from asistan.taslak import konular

ADIM_LIMITI = 6


def bilgi_topla_dugumu(durum: Durum, config: RunnableConfig) -> Command[Literal["taslak", "yoneticiye_aktar"]]:
    konu_listesi = konular(durum)
    araclar = list(dict.fromkeys(a for k in konu_listesi for a in KATEGORILER[k]["araclar"]))
    istem = mesajlar("ajan", model_turu(config), kategori=durum["kategori"], ikinci_konu=durum["ikinci_konu"] or "yok",
                     talep="\n".join(durum["talepler"]), gecmis=gecmis_metni(durum))
    sonuc = bilgi_topla(istem, araclar, konu_listesi, durum["kullanici_no"], model_turu(config), ADIM_LIMITI, "ajan")
    bilgi = {"mesajlar": sonuc["mesajlar"], "kullanilan_araclar": sonuc["kullanilan"], "getirilen_parcalar": sonuc["getirilen"],
             "adim_sayisi": sonuc["adim_sayisi"]}
    if sonuc["durum"] != "tamam":
        return aktar(durum, sonuc["hata"] or f"adım limiti ({ADIM_LIMITI}) doldu", *sonuc["adimlar"], **bilgi)
    return Command(goto="taslak", update={**bilgi, "adimlar": adim_ekle(durum, *sonuc["adimlar"])})


def graf_olustur():
    g = ortak_graf()
    g.add_node("bilgi_topla", bilgi_topla_dugumu)
    return g.compile(checkpointer=InMemorySaver())  # onay ve netleştirme için durumu oturum bazında saklar


GRAF = graf_olustur()
