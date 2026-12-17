import pytest

from mesaj_kurallari import acil_tur, acil_yaniti, rutin_tur


@pytest.mark.parametrize("mesaj, tur", [
    ("ASANSÖRDE KALDIK çıkamıyoruz yardım edin", "asansor"),
    ("asansorde mahsur kaldim", "asansor"),
    ("A blok girişinde çok kötü gaz kokusu var", "gaz"),
    ("bodrumdan duman geliyor", "yangin"),
    ("2. kattan yanık kokusu geliyor dediler", "yangin"),
    ("mutfakta boru patladı", "su_baskini"),
    ("Prizden elektrik çarptı", "elektrik"),
    ("salondaki priz kıvılcım attı elim çarpıldı", "elektrik"),
    ("merdivende biri bayıldı", "yaralanma"),
])
def test_acil_durum_yakalanir(mesaj, tur):
    assert acil_tur(mesaj) == tur
    assert "112" in acil_yaniti(tur)


@pytest.mark.parametrize("mesaj", [
    "asansör hala bozuk ne oldu bu iş",
    "yangın merdiveninin lambası yanmıyor",
    "yangın tatbikatı ne zaman",
    "doğalgaz faturası aidata dahil mi",
    "musluk damlatıyor",
])
def test_siradan_mesaj_acil_sayilmaz(mesaj):
    assert acil_tur(mesaj) == ""


@pytest.mark.parametrize("mesaj, tur", [
    ("02:00 devriyesi atıldı, olumsuz durum yok", "devriye"),
    ("otopark gezildi sorun yok", "devriye"),
    ("Nöbet devir teslimi yapıldı, vukuatsız", "nobet_devri"),
    ("Su sayacı firması giriş yaptı", "giris"),
])
def test_rutin_not(mesaj, tur):
    assert rutin_tur("C0002", mesaj) == tur


@pytest.mark.parametrize("mesaj", [
    "devriye atıldı, garaj kapısı açık kalmış",
    "nöbet devri yapıldı ama kamera ekranı çalışmıyor",
    "C blok 8 aradı petekler buz gibi diyor, teknik istiyor",
])
def test_sorun_iceren_not_rutin_sayilmaz(mesaj):
    assert rutin_tur("C0002", mesaj) == ""


def test_sakin_mesaji_rutin_sayilmaz():
    assert rutin_tur("S0001", "otopark gezildi sorun yok") == ""
