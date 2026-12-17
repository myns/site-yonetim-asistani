"""Akışın model gerektirmeyen davranışları. Model çağrıları sahte nesnelerle değiştirilir."""

import sqlite3

import pytest
from langchain_core.messages import AIMessage

from asistan import arac_dongusu, araclar, cok_ajan, dugumler
from asistan.alan_kodu import depo
from asistan.self_check import SelfCheck, kod_kontrolleri
from asistan.servis import cevapla, onayla
from asistan.siniflandirici import ModelHatasi, Siniflandirma
from asistan.taslak import Taslak, kaynaklari_dogrula, onerileri_ayikla

GECTI = SelfCheck(gerekce="sorun yok", kaynakla_tutarli=True, soruyu_cevapliyor=True, usluba_uygun=True, uydurma_var=False, taahhut="hayir")


class SahteModel:
    """Sırayla verilen yanıtları döner."""

    def __init__(self, yanitlar):
        self.yanitlar = list(yanitlar)

    def bind_tools(self, _):
        return self

    def invoke(self, *_, **__):
        return self.yanitlar.pop(0)


def arac(ad, **args):
    return AIMessage("", tool_calls=[{"name": ad, "args": args, "id": f"c-{ad}"}])


@pytest.fixture
def senaryo(monkeypatch):
    """senaryo(kategori, model_yanitlari, taslak_uret): akışı sahte modelle kurar."""
    def kur(kategori, yanitlar=(), taslak=None, guven=0.95):
        monkeypatch.setattr(dugumler, "siniflandir", lambda *a: Siniflandirma(gerekce="-", kategori=kategori, ikinci_konu="yok", guven=guven))
        model = SahteModel(yanitlar)
        monkeypatch.setattr(arac_dongusu, "model_getir", lambda _: model)
        monkeypatch.setattr(dugumler, "_taslak_uret", lambda istem, tur: taslak(istem) if callable(taslak) else taslak)
        monkeypatch.setattr(dugumler, "elestir", lambda *a, **k: GECTI)
        monkeypatch.setattr(dugumler, "geri_bildirim_kaydet", lambda **k: None)
    return kur


def modelsiz(monkeypatch):
    def patla(*_):
        raise AssertionError("model çağrılmamalıydı")
    monkeypatch.setattr(dugumler, "siniflandir", patla)


def test_acil_mesaj_model_cagirmadan_yoneticiye_gider(monkeypatch):
    modelsiz(monkeypatch)
    sonuc = cevapla("asansörde kaldık", "S0001")
    assert sonuc["davranis"] == "temsilciye_aktar" and "112" in sonuc["yanit"]
    assert depo.tablo_oku("yonetici_kuyrugu")[0]["acil"] == 1


def test_rutin_not_model_cagirmadan_gunluge_yazilir(monkeypatch):
    modelsiz(monkeypatch)
    assert cevapla("01:00 devriyesi atıldı sorun yok", "C0002")["davranis"] == "kaydet"
    assert depo.tablo_oku("gunluk")[0]["tur"] == "devriye"


def test_model_servisi_calismiyorsa_soru_sormak_yerine_yoneticiye_gider(monkeypatch):
    def hata(*_):
        raise ModelHatasi("model servisi yanıt vermedi")
    monkeypatch.setattr(dugumler, "siniflandir", hata)
    assert cevapla("aidatım ödendi mi", "S0001")["davranis"] == "temsilciye_aktar"


def test_api_anahtari_yoksa_talep_kaybolmaz(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    assert cevapla("aidatım ödendi mi", "S0001", "bulut")["davranis"] == "temsilciye_aktar"
    assert depo.tablo_oku("yonetici_kuyrugu")[0]["kullanici_no"] == "S0001"


def ariza_senaryosu(senaryo):
    """Yeni arıza: model önce kayıtlara bakar, sonra değerlendirir; taslak dönen ön kaydı önerir."""
    def taslak(istem):
        on_no = istem[1][1].split("ariza_kaydi:")[-1][:8]
        return Taslak(gerekce="-", karar="yanitla", yanit="Kaydınız hazırlandı, yönetici onayına iletildi.", onay_islemleri=[f"ariza_kaydi:{on_no}"])
    senaryo("ariza", [arac("ariza_kayitlari"), arac("ariza_degerlendir", tur="su", yer="dairem", aciklama="Tavandan su"), AIMessage("not")], taslak)


def test_ariza_kaydi_ancak_onaydan_sonra_acilir(senaryo):
    ariza_senaryosu(senaryo)
    sonuc = cevapla("banyo tavanından su sızıyor", "S0002")
    assert sonuc["onay_bekliyor"] and len(depo.tablo_oku("arizalar")) == 3
    sonuc = onayla(sonuc["oturum_id"], True, "Yönetici")
    assert sonuc["davranis"] == "insan_onayi" and depo.tablo_oku("arizalar")[0]["kayit_no"] == "A1045"


def test_reddedilen_oneri_kayit_acmaz(senaryo):
    ariza_senaryosu(senaryo)
    sonuc = onayla(cevapla("banyo tavanından su sızıyor", "S0002")["oturum_id"], False, "Yönetici", "önce yerinde bakılsın")
    assert sonuc["davranis"] == "temsilciye_aktar" and len(depo.tablo_oku("arizalar")) == 3


def test_kayit_sistemi_okunamazsa_yoneticiye_gider(senaryo, monkeypatch):
    def bozuk(*_):
        raise sqlite3.OperationalError("disk I/O error")
    monkeypatch.setattr("ariza_islemleri.baglan", bozuk)
    senaryo("ariza", [arac("ariza_kayitlari")])
    sonuc = cevapla("lamba yanmıyor", "S0001")
    assert sonuc["davranis"] == "temsilciye_aktar" and "ariza_kayitlari çalışmadı" in sonuc["adimlar"][-1]


def test_izinsiz_arac_calistirilmaz_ve_adim_limiti_durdurur(senaryo):
    senaryo("aidat", [arac("gorev_listesi", deneme=i) for i in range(6)])
    sonuc = cevapla("borcum var mı", "S0001")
    assert sonuc["kullanilan_araclar"] == [] and "adım limiti" in sonuc["adimlar"][-1]


def test_netlestirme_bir_kez_sorulur_sonra_yoneticiye_gider(senaryo):
    senaryo("diger", guven=0.2)
    ilk = cevapla("bir sorun var", "S0001")
    ikinci = cevapla("işte o şey", "S0001", oturum_id=ilk["oturum_id"])
    assert (ilk["davranis"], ikinci["davranis"]) == ("netlestir", "temsilciye_aktar")


def test_ayni_oturumdaki_yeni_mesaj_onceki_konusmayi_gorur(senaryo):
    gorulen = []

    def taslak(istem):
        gorulen.append(istem[1][1])
        return Taslak(gerekce="-", karar="yanitla", yanit="Aralık aidatınız ödenmiş.")
    senaryo("aidat", [AIMessage("not"), AIMessage("not")], taslak)
    ilk = cevapla("aralık aidatım ödendi mi", "S0001")
    cevapla("peki kasım", "S0001", oturum_id=ilk["oturum_id"])
    assert "Aralık aidatınız ödenmiş." in gorulen[1]


def test_modele_giden_kayitta_ad_soyad_maskelidir():
    with araclar.kullanici_oturumu("S0001"):
        metin = araclar.OKUMA_ARACLARI["aidat_durumu"].invoke({})
    assert "Derya" not in metin and "[AD_1]" in metin and "S0002" not in metin


def test_model_kullanici_numarasini_parametre_olarak_gormez():
    assert all("kullanici_no" not in a.args for a in araclar.OKUMA_ARACLARI.values())


def test_uydurma_kaynak_silinir_ve_yasak_ifade_yakalanir():
    baglam = [{"kaynak": "aidat/a.md#Gecikme", "dosya": "aidat/a.md"}]
    yanit, gecerli, uydurma = kaynaklari_dogrula("Oran %5 [kaynak: aidat/a.md#Gecikme]. Faiz yok [kaynak: yok.md#x].", [], baglam)
    assert gecerli == ["aidat/a.md#Gecikme"] and uydurma == ["yok.md#x"] and "yok.md" not in yanit
    assert kod_kontrolleri("Merak etmeyin, 0555 111 22 33 arayın", uydurma) and not kod_kontrolleri("Aidatınız ödenmiş.", [])


def test_konusuna_ait_olmayan_islem_onerisi_elenir():
    oneriler, elenen = onerileri_ayikla(["ariza_kapat:A1042", "ariza_kaydi:ON000000"], ["ariza"], "C0001")
    assert oneriler == [] and len(elenen) == 2


def test_plan_okunamasa_da_siniflandiricinin_konulari_calisir():
    assert [g["uzman"] for g in cok_ajan.plani_duzelt(None, "ariza", "aidat")] == ["ariza", "aidat"]


@pytest.mark.parametrize("mod, planlayici", [("oto", 0), ("cok", 1)])
def test_oto_modda_tek_konulu_talep_planlayiciya_gitmez(senaryo, monkeypatch, mod, planlayici):
    cagri = []
    monkeypatch.setattr(cok_ajan, "_plan_iste", lambda *a: cagri.append(1) or (None, "-"))
    senaryo("aidat", [AIMessage("not")], Taslak(gerekce="-", karar="yanitla", yanit="Aidatınız ödenmiş."))
    sonuc = cevapla("aidatım ödendi mi", "S0001", mod=mod)
    assert (len(cagri), sonuc["uzmanlar"], sonuc["davranis"]) == (planlayici, ["aidat"], "yanitla")


def test_denetci_takilsa_da_gecerli_oneri_notuyla_onaya_gider(senaryo, monkeypatch):
    ariza_senaryosu(senaryo)
    monkeypatch.setattr(dugumler, "elestir", lambda *a, **k: GECTI.model_copy(update={"uydurma_var": True, "gerekce": "şu cümle çıksın"}))
    sonuc = cevapla("banyo tavanından su sızıyor", "S0002")
    assert sonuc["onay_bekliyor"] and sonuc["self_check"]["sorunlar"] == ["şu cümle çıksın"]


def test_kod_kontrolunden_gecmeyen_metin_oneri_olsa_da_onaya_gitmez(senaryo, monkeypatch):
    ariza_senaryosu(senaryo)
    monkeypatch.setattr(dugumler, "kod_kontrolleri", lambda *a: ["yanıtta tam kişisel veri var: TEL"])
    assert cevapla("banyo tavanından su sızıyor", "S0002")["davranis"] == "temsilciye_aktar"
