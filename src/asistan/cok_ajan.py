"""Çok ajan: planlayıcı talebi alt görevlere böler, her uzman yalnızca kendi konusunun araçlarını ve kurallarını görür.

  sınıflandır -> planla (bilgi_topla) -> uzman, uzman (paralel) -> birleştir -> taslak -> self-check -> risk -> onay

"oto" modunda planlayıcı yalnızca iki konulu taleplerde çağrılır; tek konuda bölünecek iş yoktur, talep doğrudan uzmana gider.
"""

from typing import Literal

from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command, Send
from pydantic import BaseModel, Field

from asistan.arac_dongusu import bilgi_topla
from asistan.ayarlar import cikti_yontemi, model_getir
from asistan.dugumler import aktar, gecmis_metni, model_turu, ortak_graf
from asistan.durum import Durum, adim_ekle
from asistan.gunluk import log
from asistan.izleme import olay_ekle
from asistan.kategoriler import KATEGORILER
from asistan.sablonlar import mesajlar

UZMAN_ADIM_LIMITI = 4
TOPLAM_ADIM_LIMITI = 10  # uzman sayısı artınca uzman başına adım azalır, maliyet sınırlı kalır
EN_FAZLA_UZMAN = 3


class AltGorev(BaseModel):
    uzman: Literal[tuple(KATEGORILER)] = Field(description="Bu alt görevi yapacak uzman")
    gorev: str = Field(description="Uzmanın neyi bulması gerektiği, tek cümle")


class Plan(BaseModel):
    gerekce: str = Field(description="Talebin hangi konuları içerdiği, tek cümle")
    alt_gorevler: list[AltGorev] = Field(description="Her konu için bir alt görev")


def plani_duzelt(plan: Plan | None, kategori: str, ikinci_konu: str) -> list[dict]:
    """Planı kurallara uydurur: sınıflandırıcının konuları mutlaka planda, her uzman bir kez, en fazla EN_FAZLA_UZMAN.
    Plan okunamadıysa sınıflandırıcının konularıyla basit bir plan kurulur."""
    gorevler = {}
    for alt in plan.alt_gorevler if plan else []:
        gorevler.setdefault(alt.uzman, alt.gorev)
    zorunlu = [k for k in (kategori, ikinci_konu) if k in KATEGORILER]
    for konu in zorunlu:
        gorevler.setdefault(konu, f"Talebin {konu} ile ilgili kısmı için bilgi topla")
    sira = zorunlu + [u for u in gorevler if u not in zorunlu]
    return [{"uzman": u, "gorev": gorevler[u]} for u in sira][:EN_FAZLA_UZMAN]


def _plan_iste(durum: Durum, tur: str) -> tuple[Plan | None, str]:
    uzmanlar = "\n".join(f"- {ad}: {k['aciklama']} Araçları: {', '.join(k['araclar'])}." for ad, k in KATEGORILER.items())
    istem = mesajlar("planlayici", tur, uzmanlar=uzmanlar, en_fazla=EN_FAZLA_UZMAN, talep="\n".join(durum["talepler"]),
                     gecmis=gecmis_metni(durum), kategori=durum["kategori"], ikinci_konu=durum["ikinci_konu"] or "yok")
    try:
        plan = model_getir(tur).with_structured_output(Plan, method=cikti_yontemi(tur)).invoke(istem)
        return plan, plan.gerekce
    except Exception as e:
        log.warning("plan okunamadı: %s: %s", type(e).__name__, str(e)[:150])
        return None, "plan okunamadı, sınıflandırıcının konuları kullanıldı"


def planla_dugumu(durum: Durum, config: RunnableConfig) -> Command[Literal["uzman"]]:
    if config["configurable"]["mod"] == "oto" and not durum["ikinci_konu"]:
        plan, gerekce = None, "tek konu, planlayıcı çağrılmadı"
    else:
        plan, gerekce = _plan_iste(durum, model_turu(config))
    gorevler = plani_duzelt(plan, durum["kategori"], durum["ikinci_konu"])
    limit = min(UZMAN_ADIM_LIMITI, TOPLAM_ADIM_LIMITI // len(gorevler))
    olay_ekle("plan", gerekce=gerekce, gorevler=gorevler, uzman_adim_limiti=limit)
    ortak = {"limit": limit, "talepler": durum["talepler"], "gecmis": durum.get("gecmis", []), "kullanici_no": durum["kullanici_no"]}
    return Command(goto=[Send("uzman", {**g, **ortak}) for g in gorevler], update={
        "plan": {"gerekce": gerekce, "gorevler": gorevler}, "uzmanlar": [g["uzman"] for g in gorevler],
        "adimlar": adim_ekle(durum, f"plan: {gerekce} -> " + "; ".join(f"{g['uzman']}: {g['gorev']}" for g in gorevler))})


def uzman_dugumu(girdi: dict, config: RunnableConfig) -> dict:
    """Paralel çalışır; sonucunu ortak listeye ekler (durum.sonuclari_topla)."""
    uzman, tur = girdi["uzman"], model_turu(config)
    istem = mesajlar("uzman", tur, uzman=uzman, gorev=girdi["gorev"], adim_limiti=girdi["limit"],
                     talep="\n".join(girdi["talepler"]), gecmis=gecmis_metni(girdi))
    sonuc = bilgi_topla(istem, KATEGORILER[uzman]["araclar"], [uzman], girdi["kullanici_no"], tur, girdi["limit"], f"{uzman} uzmanı")
    olay_ekle("uzman", ad=uzman, durum=sonuc["durum"], adim=sonuc["adim_sayisi"], araclar=sonuc["kullanilan"])
    return {"uzman_sonuclari": [{"uzman": uzman, **sonuc}]}


def birlestir_dugumu(durum: Durum) -> Command[Literal["taslak", "yoneticiye_aktar"]]:
    """Uzmanların kayıtlarını ve notlarını toplar. Biri işini bitiremediyse yarım bilgiyle yanıt yazılmaz."""
    sonuclar = sorted(durum["uzman_sonuclari"], key=lambda s: durum["uzmanlar"].index(s["uzman"]))
    tamam = [s for s in sonuclar if s["durum"] == "tamam"]
    notlar = "\n\n".join(f"## {s['uzman']} uzmanının bulguları\n{s['mesajlar'][-1].text}" for s in tamam)
    bilgi = {"mesajlar": [m for s in tamam for m in s["mesajlar"][:-1]] + [AIMessage(notlar)],
             "kullanilan_araclar": [a for s in sonuclar for a in s["kullanilan"]],
             "getirilen_parcalar": [p for s in sonuclar for p in s["getirilen"]],
             "adim_sayisi": sum(s["adim_sayisi"] for s in sonuclar)}
    adimlar = [a for s in sonuclar for a in s["adimlar"]]
    if eksik := [f"{s['uzman']} ({s['hata'] or 'adım limiti'})" for s in sonuclar if s["durum"] != "tamam"]:
        return aktar(durum, f"uzman tamamlayamadı: {', '.join(eksik)}", *adimlar, **bilgi)
    return Command(goto="taslak", update={**bilgi, "adimlar": adim_ekle(durum, *adimlar, f"birleştirildi: {len(sonuclar)} uzman")})


def graf_olustur():
    g = ortak_graf()
    g.add_node("bilgi_topla", planla_dugumu)
    g.add_node("uzman", uzman_dugumu)
    g.add_node("birlestir", birlestir_dugumu)
    g.add_edge("uzman", "birlestir")  # bütün uzmanlar bitince bir kez çalışır
    return g.compile(checkpointer=InMemorySaver())


GRAF = graf_olustur()
