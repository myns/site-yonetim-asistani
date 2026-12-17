"""Tek ve çok ajanlı akışın ortak düğümleri: ön kontrol, sınıflandırma, taslak, self-check, risk, onay ve sonuç.

Güvenli taraf hep aynı: bir şey ters giderse (model hatası, kayıt okunamadı, kontrol geçmedi) talep yöneticiye gider.
"""

import sqlite3
from typing import Literal

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from asistan import risk
from asistan.alan_kodu import YAZMA, depo, mesaj_kurallari
from asistan.ayarlar import cikti_yontemi, model_getir
from asistan.durum import Durum, adim_ekle, yeni_tur
from asistan.geri_bildirim import geri_bildirim_kaydet
from asistan.gunluk import log
from asistan.kategoriler import AJANA_GITMEYENLER
from asistan.maskeleme import metni_maskele
from asistan.rag.arama import baglam_olustur
from asistan.sablonlar import hazir_cumle, mesajlar
from asistan.self_check import elestir, kod_kontrolleri
from asistan.siniflandirici import ModelHatasi, siniflandir
from asistan.taslak import (KAYNAK_ETIKETI, Taslak, kaynaklari_dogrula, konular, kullaniciya_hazirla, oneri_metni,
                            onerileri_ayikla, taslak_baglami)

GUVEN_ESIGI = 0.6
NETLESTIRME_LIMITI = 1     # aynı talepte bir kez soru sorulur, sonra yöneticiye
YENIDEN_YAZIM_LIMITI = 1   # self-check geçmezse bir kez yeniden yazılır, sonra yöneticiye


def model_turu(config: RunnableConfig) -> str:
    return config["configurable"]["model_turu"]


def aktar(durum: Durum, neden: str, *adimlar: str, **guncelleme) -> Command:
    return Command(goto="yoneticiye_aktar", update={**guncelleme, "aktarim_nedeni": neden, "adimlar": adim_ekle(durum, *adimlar)})


def gecmis_metni(durum: Durum) -> str:
    """Aynı oturumdaki son iki tur. "Peki hedef tarihi ne?" gibi devam soruları bununla anlaşılır."""
    return "\n".join(f"Kişi: {g['talep']}\nAsistan: {g['yanit']}" for g in durum.get("gecmis", [])) or "(önceki mesaj yok)"


# --- Modelden önce ----------------------------------------------------------

def on_kontrol_dugumu(durum: Durum) -> Command[Literal["siniflandir", "rutin_kayit", "yoneticiye_aktar"]]:
    """Yeni turu başlatır. Acil durumu ve rutin personel notunu model çağırmadan, kuralla ayırır."""
    tur = yeni_tur(durum)
    adimlar = [f"talep: {durum['talep']}"]
    hedef = "siniflandir"
    if acil := mesaj_kurallari.acil_tur(durum["talep"]):
        hedef = "yoneticiye_aktar"
        tur |= {"acil": acil, "kategori": "ariza", "aktarim_nedeni": f"acil durum: {acil}"}
        adimlar.append(f"ön kontrol: ACİL ({acil}), model çağrılmadı")
    elif rutin := mesaj_kurallari.rutin_tur(durum["kullanici_no"], durum["talep"]):
        hedef = "rutin_kayit"
        tur |= {"kategori": "calisan"}
        adimlar.append(f"ön kontrol: rutin not ({rutin}), model çağrılmadı")
    tur["adimlar"] = adim_ekle({**durum, **tur}, *adimlar)
    return Command(goto=hedef, update=tur)


def rutin_kayit_dugumu(durum: Durum) -> Command[Literal["yoneticiye_aktar", "__end__"]]:
    tur = mesaj_kurallari.rutin_tur(durum["kullanici_no"], durum["talep"])
    try:
        depo.gunluge_yaz(durum["kullanici_no"], tur, durum["talep"])
    except sqlite3.Error as e:
        return aktar(durum, f"site günlüğüne yazılamadı: {e}")
    return Command(goto=END, update={"davranis": "kaydet", "yanit": "Not site günlüğüne kaydedildi.",
                                     "adimlar": adim_ekle(durum, "site günlüğüne yazıldı")})


# --- Sınıflandırma ----------------------------------------------------------

def siniflandir_dugumu(durum: Durum, config: RunnableConfig) -> Command[
        Literal["hazir_yanit", "netlestir", "yoneticiye_aktar", "bilgi_topla"]]:
    rol = "site çalışanı" if durum["kullanici_no"].startswith("C") else "sakin"
    try:
        sonuc = siniflandir("\n".join(durum["talepler"]), gecmis_metni(durum), rol, model_turu(config))
    except ModelHatasi as e:
        return aktar(durum, str(e))
    ikinci = "" if sonuc.ikinci_konu == "yok" else sonuc.ikinci_konu
    satir = f"sınıflandırma: {sonuc.kategori} (ikinci: {ikinci or '-'}, güven {sonuc.guven:.2f}) - {sonuc.gerekce}"
    bilgi = {"kategori": sonuc.kategori, "ikinci_konu": ikinci, "guven": sonuc.guven}
    if sonuc.kategori == "guvenlik":  # güven düşük olsa da önce reddedilir
        hedef = "hazir_yanit"
    elif sonuc.guven < GUVEN_ESIGI:
        if durum["netlestirme_sayisi"] >= NETLESTIRME_LIMITI:
            return aktar(durum, "soru sorulduktan sonra da talep belirsiz", satir, **bilgi)
        hedef = "netlestir"
    else:
        hedef = "hazir_yanit" if sonuc.kategori in AJANA_GITMEYENLER else "bilgi_topla"
    return Command(goto=hedef, update={**bilgi, "adimlar": adim_ekle(durum, satir)})


def hazir_yanit_dugumu(durum: Durum) -> dict:
    ayar = AJANA_GITMEYENLER[durum["kategori"]]
    if ayar["davranis"] == "reddet":
        log.warning("GÜVENLİK kullanici=%s talep=%r", durum["kullanici_no"], durum["talep"])
    return {"davranis": ayar["davranis"], "yanit": ayar["hazir_yanit"], "adimlar": adim_ekle(durum, f"hazır yanıt: {ayar['davranis']}")}


def netlestir_dugumu(durum: Durum) -> dict:
    return {"davranis": "netlestir", "yanit": durum.get("kullanici_yaniti") or hazir_cumle("netlestir"),
            "netlestirme_sayisi": durum["netlestirme_sayisi"] + 1, "adimlar": adim_ekle(durum, "soru soruldu")}


# --- Taslak ve kontrol ------------------------------------------------------

def _taslak_uret(istem: list, tur: str) -> Taslak | None:
    model = model_getir(tur).with_structured_output(Taslak, method=cikti_yontemi(tur))
    for deneme in (1, 2):  # küçük modelde çıktı ara sıra bozuk geliyor
        try:
            if taslak := model.invoke(istem):
                return taslak
        except Exception as e:
            log.warning("taslak okunamadı (deneme %d): %s: %s", deneme, type(e).__name__, str(e)[:150])
    return None


def taslak_dugumu(durum: Durum, config: RunnableConfig) -> Command[Literal["self_check", "yoneticiye_aktar"]]:
    duzeltme = (f"\n\n## Düzeltme isteği\nÖnceki taslak kontrolden geçmedi: {durum['duzeltme']}\nBunu gidererek yeniden yaz."
                if durum.get("duzeltme") else "")
    tur = model_turu(config)
    taslak = _taslak_uret(mesajlar("taslak", tur, **taslak_baglami(durum), gecmis=gecmis_metni(durum), duzeltme=duzeltme), tur)
    if taslak is None:
        return aktar(durum, "taslak üretilemedi")

    baglam = baglam_olustur(durum["getirilen_parcalar"])
    yanit, kaynaklar, uydurma = kaynaklari_dogrula(metni_maskele(taslak.yanit), taslak.kaynaklar, baglam)
    oneriler, elenen = onerileri_ayikla(taslak.onay_islemleri, konular(durum), durum["kullanici_no"])
    adimlar = [f"taslak: {taslak.karar} - {taslak.gerekce}"]
    if oneriler:
        adimlar.append(f"işlem önerisi: {oneri_metni(oneriler)}")
    adimlar += [f"öneri elendi: {e}" for e in elenen]
    if elenen and not oneriler:  # yanıt büyük olasılıkla yapılamayacak bir işlemden söz ediyor
        return aktar(durum, f"önerilen işlem yapılamıyor: {elenen[0]}", *adimlar)
    # Kuraldan geçmiş bir öneri varsa "aktar" demek de aynı yere, yöneticiye gider; öneri kaybolmasın diye onaya çıkarılır
    karar = "yanitla" if oneriler and taslak.karar == "temsilciye_aktar" else taslak.karar
    return Command(goto="self_check", update={
        "taslak": {**taslak.model_dump(), "yanit": yanit, "karar": karar}, "kaynaklar": kaynaklar, "uydurma_kaynaklar": uydurma,
        "islem_onerileri": oneriler, "kullanici_yaniti": kullaniciya_hazirla(yanit, kaynaklar, baglam),
        "adimlar": adim_ekle(durum, *adimlar)})


def self_check_dugumu(durum: Durum, config: RunnableConfig) -> Command[Literal["taslak", "risk_kontrolu", "yoneticiye_aktar"]]:
    taslak = durum["taslak"]
    if taslak["karar"] == "temsilciye_aktar":  # kişiye hazır cümle gidecek, kontrol edilecek yanıt yok
        return Command(goto="risk_kontrolu", update={"self_check": {"gecti": True, "sorunlar": [], "taahhut": "hayir"}})
    kod_sorunlari = kod_kontrolleri(durum["kullanici_yaniti"], durum["uydurma_kaynaklar"])
    sorunlar = list(kod_sorunlari)
    elestiri = None
    if not sorunlar and taslak["karar"] == "yanitla":  # kod zaten yakaladıysa modele sormaya gerek yok
        baglam = {k: v for k, v in taslak_baglami(durum).items() if k in ("talep", "kayitlar", "prosedur_parcalari")}
        elestiri = elestir(model_turu(config), **baglam, taslak=taslak["yanit"], islem_onerisi=oneri_metni(durum["islem_onerileri"]))
        if elestiri and not elestiri.gecti:
            sorunlar.append(elestiri.gerekce)
    sonuc = {"gecti": not sorunlar, "sorunlar": sorunlar, "taahhut": elestiri.taahhut if elestiri else "emin_degilim"}
    satir = f"self-check: {'geçti' if not sorunlar else 'geçmedi - ' + '; '.join(sorunlar)}"
    if not sorunlar:
        return Command(goto="risk_kontrolu", update={"self_check": sonuc, "adimlar": adim_ekle(durum, satir)})
    if durum["yeniden_yazim"] >= YENIDEN_YAZIM_LIMITI:
        if durum["islem_onerileri"] and not kod_sorunlari:  # metni zaten yönetici okuyacak: denetçinin notuyla onaya gider
            return Command(goto="risk_kontrolu", update={"self_check": sonuc, "adimlar": adim_ekle(durum, satir)})
        return aktar(durum, f"yanıt iki kez kontrolden geçmedi: {'; '.join(sorunlar)}", satir, self_check=sonuc)
    return Command(goto="taslak", update={"self_check": sonuc, "duzeltme": "; ".join(sorunlar),
                                          "yeniden_yazim": durum["yeniden_yazim"] + 1, "adimlar": adim_ekle(durum, satir)})


# --- Risk ve insan onayı ----------------------------------------------------

def risk_kontrolu_dugumu(durum: Durum) -> Command[Literal["yanitla", "netlestir", "insan_onayi", "yoneticiye_aktar"]]:
    taslak = durum["taslak"]
    if taslak["karar"] == "temsilciye_aktar":
        return aktar(durum, taslak["gerekce"])
    if taslak["karar"] == "netlestir":
        if durum["netlestirme_sayisi"] >= NETLESTIRME_LIMITI:
            return aktar(durum, "soru sorulduktan sonra da bilgi yetersiz")
        return Command(goto="netlestir")
    nedenler = risk.risk_nedenleri(KAYNAK_ETIKETI.sub("", taslak["yanit"]), "\n".join(durum["talepler"]),
                                   durum["self_check"]["taahhut"], [o["islem"] for o in durum["islem_onerileri"]])
    hedef = "insan_onayi" if nedenler else "yanitla"
    return Command(goto=hedef, update={"risk_nedenleri": nedenler,
                                       "adimlar": adim_ekle(durum, f"risk kontrolü: {', '.join(nedenler) or 'risk yok'} -> {hedef}")})


def insan_onayi_dugumu(durum: Durum) -> Command[Literal["yoneticiye_aktar", "__end__"]]:
    """Akışı durdurur; servis.onayla() ile kaldığı yerden devam eder. LangGraph devam ederken düğümü baştan çalıştırır,
    bu yüzden interrupt'tan önce kayıt değiştiren hiçbir şey yapılmaz."""
    karar = interrupt({"yanit": durum["kullanici_yaniti"], "islemler": durum["islem_onerileri"]})
    onaylayan = karar["onaylayan"]
    kayit = {"kullanici_no": durum["kullanici_no"], "talep": "\n".join(durum["talepler"]), "asistan_yaniti": durum["kullanici_yaniti"],
             "gerekce": karar["gerekce"], "duzeltilmis_yanit": karar["duzeltilmis_yanit"], "onaylayan": onaylayan}
    if not karar["onay"]:
        geri_bildirim_kaydet(**kayit, karar="red")
        return aktar(durum, f"yönetici onaylamadı: {karar['gerekce'] or 'gerekçe yazılmadı'}", f"insan onayı: reddedildi ({onaylayan})")
    adimlar = [f"insan onayı: onaylandı ({onaylayan})"]
    for oneri in durum["islem_onerileri"]:
        try:
            sonuc = YAZMA[oneri["islem"]].islev(durum["kullanici_no"], oneri["kayit_no"], onaylayan)
        except (ValueError, sqlite3.Error) as e:  # ör. onay beklerken aynı arıza başka kayıtla açılmış
            return aktar(durum, f"{oneri['islem']} uygulanamadı: {e}", *adimlar)
        adimlar.append(f"{oneri['islem']}: {sonuc}")
    if karar["duzeltilmis_yanit"] or karar["gerekce"]:
        geri_bildirim_kaydet(**kayit, karar="duzeltme" if karar["duzeltilmis_yanit"] else "onay")
    return Command(goto=END, update={"davranis": "insan_onayi", "yanit": karar["duzeltilmis_yanit"] or durum["kullanici_yaniti"],
                                     "adimlar": adim_ekle(durum, *adimlar)})


# --- Sonuç ------------------------------------------------------------------

def yanitla_dugumu(durum: Durum) -> dict:
    return {"davranis": "yanitla", "yanit": durum["kullanici_yaniti"], "adimlar": adim_ekle(durum, "yanıt gönderildi")}


def yoneticiye_aktar_dugumu(durum: Durum) -> dict:
    acil, neden = durum.get("acil", ""), durum["aktarim_nedeni"]
    try:
        depo.yoneticiye_yaz(durum["kullanici_no"], "\n".join(durum["talepler"]), neden, bool(acil))
        satir = f"yöneticiye aktarıldı: {neden}"
    except sqlite3.Error as e:
        log.error("YÖNETİCİ KUYRUĞUNA YAZILAMADI kullanici=%s neden=%s: %s", durum["kullanici_no"], neden, e)
        satir = "yönetici kuyruğuna yazılamadı, loga düşüldü"
    return {"davranis": "temsilciye_aktar", "yanit": mesaj_kurallari.acil_yaniti(acil) if acil else hazir_cumle("temsilci"),
            "islem_onerileri": [], "adimlar": adim_ekle(durum, satir)}


def ortak_graf() -> StateGraph:
    """Ortak düğümler bağlı gelir; tek_ajan.py ve cok_ajan.py buna kendi "bilgi_topla" düğümünü ekler."""
    g = StateGraph(Durum)
    for ad, islev in {"on_kontrol": on_kontrol_dugumu, "rutin_kayit": rutin_kayit_dugumu, "siniflandir": siniflandir_dugumu,
                      "hazir_yanit": hazir_yanit_dugumu, "netlestir": netlestir_dugumu, "taslak": taslak_dugumu,
                      "self_check": self_check_dugumu, "risk_kontrolu": risk_kontrolu_dugumu, "insan_onayi": insan_onayi_dugumu,
                      "yanitla": yanitla_dugumu, "yoneticiye_aktar": yoneticiye_aktar_dugumu}.items():
        g.add_node(ad, islev)
    g.add_edge(START, "on_kontrol")
    for son in ("hazir_yanit", "netlestir", "yanitla", "yoneticiye_aktar"):
        g.add_edge(son, END)
    return g
