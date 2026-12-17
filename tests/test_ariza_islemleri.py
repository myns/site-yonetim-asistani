import pytest

import ariza_islemleri as islem
from depo import tablo_oku


def on_kayit(kullanici="S0002", tur="su", yer="dairem", aciklama="Banyo tavanı ıslak"):
    sonuc = islem.ariza_degerlendir(kullanici, tur, yer, aciklama)
    return sonuc["hazir_oneri"].split(":")[1]


def test_yeni_ariza_oncelik_ve_hedef_tarihi_kuraldan_gelir():
    su = islem.ariza_degerlendir("S0002", "su", "dairem", "Tavandan su sızıyor")
    lamba = islem.ariza_degerlendir("S0002", "aydinlatma", "koridor", "Lamba yanmıyor")
    assert (su["yer"], su["oncelik"], su["hedef_tarih"]) == ("A Blok 5", "yuksek", "2026-12-20")
    assert (lamba["yer"], lamba["oncelik"], lamba["hedef_tarih"]) == ("A Blok", "normal", "2026-12-22")


def test_ayni_ariza_icin_ikinci_kayit_onerilmez():
    """B bloktaki asansör zaten kayıtlı; güvenlik daire numarasıyla yazsa da aynı kayıt bulunur."""
    sonuc = islem.ariza_degerlendir("C0002", "asansor", "B blok 7", "Asansör çalışmıyor")
    assert sonuc["yeni_kayit_gerekli"] is False
    assert sonuc["mevcut_kayit"]["kayit_no"] == "A1042"


def test_sakin_baska_daire_adina_kayit_actiramaz():
    with pytest.raises(ValueError, match="kendi dairesi"):
        islem.ariza_degerlendir("S0001", "su", "C Blok 20", "Su akıyor")


def test_calisan_yer_yazmazsa_hata():
    with pytest.raises(ValueError, match="yer anlaşılamadı"):
        islem.ariza_degerlendir("C0002", "isinma", "bir daire", "Petek soğuk")


def test_kayit_acilinca_gorevliye_ve_dairede_oturana_mesaj_gider():
    """Notu güvenlik yazdı ama haber o dairede oturan sakine de gitmeli."""
    sonuc = islem.ariza_kaydi_ac("C0002", on_kayit("C0002", "isinma", "C blok 20", "Petekler soğuk"), "Yönetici")
    assert sonuc.startswith("A1045 açıldı")
    assert {m["alici_no"] for m in tablo_oku("mesajlar")} == {"C0002", "S0003", "C0001"}


def test_on_kayit_bir_kez_ve_yalniz_sahibi_icin_kullanilir():
    no = on_kayit()
    with pytest.raises(ValueError, match="bulunamadı"):
        islem.ariza_kaydi_ac("S0001", no, "Yönetici")
    islem.ariza_kaydi_ac("S0002", no, "Yönetici")
    with pytest.raises(ValueError, match="daha önce kullanılmış"):
        islem.ariza_kaydi_ac("S0002", no, "Yönetici")


def test_onay_beklerken_ayni_ariza_acildiysa_ikinci_kayit_acilmaz():
    ilk, ikinci = on_kayit(), on_kayit()
    islem.ariza_kaydi_ac("S0002", ilk, "Yönetici")
    with pytest.raises(ValueError, match="açık kayıt var"):
        islem.ariza_kaydi_ac("S0002", ikinci, "Yönetici")


def test_onaylayan_olmadan_yazma_yapilmaz():
    with pytest.raises(ValueError, match="onaylayan"):
        islem.ariza_kaydi_ac("S0002", on_kayit(), " ")
    with pytest.raises(ValueError, match="onaylayan"):
        islem.ariza_kapat("C0001", "A1044", "")
    assert len(tablo_oku("arizalar")) == 3


def test_is_kapaninca_bildiren_herkese_haber_gider():
    islem.ariza_kapat("C0001", "A1042", "Yönetici")
    assert {m["alici_no"] for m in tablo_oku("mesajlar")} == {"S0001", "S0004"}
    with pytest.raises(ValueError, match="zaten kapalı"):
        islem.ariza_kapat("C0001", "A1042", "Yönetici")


def test_calisan_baskasinin_isini_kapatamaz():
    with pytest.raises(ValueError, match="atanmış"):
        islem.ariza_kapat("C0003", "A1042", "Yönetici")


def test_sakin_yalniz_kendi_blogunun_kayitlarini_gorur():
    assert {k["kayit_no"] for k in islem.ariza_kayitlari("S0001")} == {"A1042"}
    assert {k["kayit_no"] for k in islem.ariza_kayitlari("S0002")} == set()


def test_hedef_sureler_prosedurle_ayni():
    metin = (islem.veri_oku.__globals__["KLASOR"] / "prosedurler/ariza/ariza_bildirimi.md").read_text(encoding="utf-8")
    assert f"Hedef {islem.HEDEF_GUN['yuksek']} gün" in metin
    assert f"Hedef {islem.HEDEF_GUN['normal']} gün" in metin
