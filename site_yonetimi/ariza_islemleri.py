"""Arıza kaydının kuralları: değerlendirme, açma ve kapatma.

Öncelik, hedef tarih, görevli seçimi ve "bu arıza zaten açık mı" kararı burada, kodla verilir; aynı girdi hep aynı
sonucu verir. Model yalnızca türü ve yeri söyler.

Model kayıt açamaz. ariza_degerlendir bir ön kayıt hazırlar ve numarasını (ON...) döner; model bu numarayı önerir,
yönetici onaylarsa akış kodu ariza_kaydi_ac'ı çağırır. Böylece onaylanan içerik ile kaydedilen içerik aynıdır.
"""

import re
import uuid
from datetime import timedelta
from typing import Literal

from asistan.alan import gecerli_gun
from asistan.islemler import model_gorur, onayla_calisir
from depo import ACIK_DURUMLAR, baglan, mesaj_yaz, veri_oku

ArizaTuru = Literal["asansor", "su", "isinma", "elektrik", "aydinlatma", "diyafon", "kapi", "diger"]
YUKSEK_ONCELIKLI = {"asansor", "su", "isinma", "kapi"}
HEDEF_GUN = {"yuksek": 3, "normal": 5}   # prosedurler/ariza/ariza_bildirimi.md ile aynı olmalı
YER_KALIBI = re.compile(r"\b([A-Z])[\s-]*(?:blok\w*)?[\s,-]*(?:daire\s*|no\s*)?(\d{1,3})?\b", re.IGNORECASE)


# --- Kişiler ve yer ---------------------------------------------------------

def calisan(kullanici_no: str) -> dict | None:
    return next((c for c in veri_oku("vardiyalar.json") if c["kullanici_no"] == kullanici_no), None)


def daire_of(kullanici_no: str) -> str:
    """Sakinin dairesi, ör. "B Blok 12". Bulunamazsa boş metin."""
    return next((k["daire"] for k in veri_oku("aidatlar.json") if k["kullanici_no"] == kullanici_no), "")


def dairede_oturan(yer: str) -> str:
    return next((k["kullanici_no"] for k in veri_oku("aidatlar.json") if k["daire"] == yer), "")


def blok_of(yer: str) -> str:
    return " ".join(yer.split()[:2])


def yeri_coz(kullanici_no: str, yer: str) -> str:
    """Serbest yazılmış yeri "B Blok" ya da "B Blok 12" biçimine getirir.
    Sakin yer yazmadıysa kendi dairesi alınır; başka bir daire adına kayıt açtıramaz."""
    kendi = daire_of(kullanici_no)
    eslesme = next((m for m in YER_KALIBI.finditer(yer) if m.group(2) or "blok" in m.group(0).lower()), None)
    if not eslesme:
        if kendi:
            return blok_of(kendi) if re.search(r"ortak|koridor|giriş|merdiven|asans", yer.lower()) else kendi
        raise ValueError("yer anlaşılamadı; blok ve varsa daire numarası gerekli (ör. 'C Blok 8')")
    cozulen = f"{eslesme.group(1).upper()} Blok" + (f" {int(eslesme.group(2))}" if eslesme.group(2) else "")
    if kendi and len(cozulen.split()) == 3 and cozulen != kendi:
        raise ValueError(f"sakin yalnızca kendi dairesi ({kendi}) ya da ortak alan için bildirim yapabilir; "
                         "yer alanına 'dairem' ya da 'ortak alan' yaz")
    return cozulen


AYLAR = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")


def okunur_tarih(iso: str) -> str:
    _, ay, gun = iso.split("-")
    return f"{int(gun)} {AYLAR[int(ay) - 1]}"


# --- Okuma araçları ---------------------------------------------------------

GORUNEN = "a.kayit_no, a.yer, a.tur, a.aciklama, a.acilis, a.oncelik, a.hedef_tarih, a.durum, a.gorevli_notu"


@model_gorur("ariza")
def ariza_kayitlari(kullanici_no: str) -> list[dict]:
    """Sakin: kendi bildirdikleri, dairesi ve bloğunun ortak alanı. Çalışan: bütün açık kayıtlar."""
    isaret = ",".join("?" * len(ACIK_DURUMLAR))
    with baglan() as db:
        if calisan(kullanici_no):
            satirlar = db.execute(f"SELECT {GORUNEN} FROM arizalar a WHERE durum IN ({isaret})", ACIK_DURUMLAR)
        else:
            daire = daire_of(kullanici_no)
            satirlar = db.execute(
                f"SELECT DISTINCT {GORUNEN} FROM arizalar a LEFT JOIN bildirenler b USING (kayit_no) "
                "WHERE b.kullanici_no = ? OR a.yer IN (?, ?)", (kullanici_no, daire, blok_of(daire)))
        return [dict(s) for s in satirlar]


@model_gorur("calisan")
def gorev_listesi(kullanici_no: str) -> list[dict]:
    """Çalışana atanmış açık arızalar ve arıza dışı günlük işler."""
    isaret = ",".join("?" * len(ACIK_DURUMLAR))
    with baglan() as db:
        arizalar = [dict(s) for s in db.execute(
            f"SELECT {GORUNEN} FROM arizalar a WHERE gorevli_no = ? AND durum IN ({isaret})", (kullanici_no, *ACIK_DURUMLAR))]
        bilinen = {s["kayit_no"] for s in db.execute("SELECT kayit_no FROM arizalar")}
    diger = [g for g in veri_oku("gorevler.json") if g["kullanici_no"] == kullanici_no and g["kayit_no"] not in bilinen]
    return arizalar + diger


def _ayni_ariza(db, yer: str, tur: str) -> dict | None:
    """Aynı yerde aynı türde açık kayıt. Asansör bloğa aittir: daireden bildirilse de blok kaydıyla eşleşir."""
    if tur == "asansor":
        yer = blok_of(yer)
    isaret = ",".join("?" * len(ACIK_DURUMLAR))
    satir = db.execute(f"SELECT kayit_no, durum, hedef_tarih, gorevli_notu FROM arizalar "
                       f"WHERE yer = ? AND tur = ? AND durum IN ({isaret})", (yer, tur, *ACIK_DURUMLAR)).fetchone()
    return dict(satir) if satir else None


@model_gorur("ariza")
def ariza_degerlendir(kullanici_no: str, tur: ArizaTuru, yer: str, aciklama: str) -> dict:
    """Yeni bir arıza bildirimini site kurallarına göre değerlendirir. Aynı arıza için açık kayıt varsa onu, yoksa öncelik,
    hedef tarih ve hazir_oneri döner.

    Ne zaman kullan: ariza_kayitlari'nda bulunmayan yeni bir arıza bildirildiyse MUTLAKA.
    Ne zaman KULLANMA: yalnızca mevcut kaydın durumu soruluyorsa.

    tur: arızanın türü (su = kaçak, sızıntı; isinma = petek, sıcak su; aydinlatma = lamba; elektrik = priz, sigorta).
    yer: mesajda blok ve daire yazıyorsa AYNEN o; yazmıyorsa sakinin kendi dairesi için 'dairem', ortak alan için 'ortak alan'.
    aciklama: arızanın kısa, kişisel bilgi içermeyen özeti.
    """
    cozulen = yeri_coz(kullanici_no, yer)
    if tur == "asansor":
        cozulen = blok_of(cozulen)
    with baglan() as db:
        mevcut = _ayni_ariza(db, cozulen, tur)
        if mevcut:
            return {"yeni_kayit_gerekli": False, "mevcut_kayit": mevcut, "hazir_oneri": ""}
        oncelik = "yuksek" if tur in YUKSEK_ONCELIKLI else "normal"
        hedef = (gecerli_gun() + timedelta(days=HEDEF_GUN[oncelik])).isoformat()
        gorevli = next((c["kullanici_no"] for c in veri_oku("vardiyalar.json") if tur in c["uzmanlik"]), "")
        on_no = f"ON{uuid.uuid4().hex[:6].upper()}"
        db.execute("INSERT INTO on_kayitlar VALUES (?,?,?,?,?,?,?,?,0)",
                   (on_no, kullanici_no, cozulen, tur, aciklama.strip()[:200], oncelik, hedef, gorevli))
    return {"yeni_kayit_gerekli": True, "yer": cozulen, "tur": tur, "oncelik": oncelik, "hedef_tarih": hedef,
            "hazir_oneri": f"ariza_kaydi:{on_no}"}


# --- Yöneticiye gösterilen ön izleme ve yazma işlemleri ---------------------

def _on_kayit(db, kullanici_no: str, on_no: str) -> dict:
    satir = db.execute("SELECT * FROM on_kayitlar WHERE on_no = ? AND kullanici_no = ?", (on_no, kullanici_no)).fetchone()
    if satir is None:
        raise ValueError(f"ön kayıt bulunamadı: {on_no}")
    if satir["kullanildi"]:
        raise ValueError(f"ön kayıt daha önce kullanılmış: {on_no}")
    if mevcut := _ayni_ariza(db, satir["yer"], satir["tur"]):
        raise ValueError(f"bu arıza için açık kayıt var: {mevcut['kayit_no']}")
    return dict(satir)


def _acik_gorev(db, kullanici_no: str, kayit_no: str) -> dict:
    satir = db.execute("SELECT * FROM arizalar WHERE kayit_no = ?", (kayit_no,)).fetchone()
    if satir is None or satir["gorevli_no"] != kullanici_no:
        raise ValueError(f"{kayit_no or 'kayıt'} bu çalışana atanmış bir arıza değil")
    if satir["durum"] not in ACIK_DURUMLAR:
        raise ValueError(f"{kayit_no} zaten kapalı")
    return dict(satir)


def _kayit_on_izleme(kullanici_no: str, kayit_no: str) -> dict:
    with baglan() as db:
        k = _on_kayit(db, kullanici_no, kayit_no)
    return {a: k[a] for a in ("yer", "tur", "aciklama", "oncelik", "hedef_tarih", "gorevli_no")}


def _kapatma_on_izleme(kullanici_no: str, kayit_no: str) -> dict:
    with baglan() as db:
        k = _acik_gorev(db, kullanici_no, kayit_no)
    return {a: k[a] for a in ("kayit_no", "yer", "tur", "aciklama", "durum")}


def _onaylayan_zorunlu(onaylayan: str) -> None:
    if not onaylayan.strip():
        raise ValueError("onaylayanın adı yazılmalı")


@onayla_calisir("ariza_kaydi", konu="ariza", on_izleme=_kayit_on_izleme,
                ne_zaman="yeni arıza kaydı açılması gerekiyor: ariza_degerlendir'in döndüğü hazir_oneri metnini AYNEN yaz, "
                         "ör. ariza_kaydi:ON12AB34")
def ariza_kaydi_ac(kullanici_no: str, kayit_no: str, onaylayan: str) -> str:
    """Ön kaydı arıza kaydına çevirir; bildirene ve görevliye mesaj hazırlar."""
    _onaylayan_zorunlu(onaylayan)
    with baglan() as db:
        k = _on_kayit(db, kullanici_no, kayit_no)
        son = db.execute("SELECT MAX(CAST(SUBSTR(kayit_no, 2) AS INTEGER)) FROM arizalar").fetchone()[0]
        yeni_no = f"A{son + 1}"
        db.execute("INSERT INTO arizalar VALUES (?,?,?,?,?,?,?,?,?,'',?)",
                   (yeni_no, k["yer"], k["tur"], k["aciklama"], gecerli_gun().isoformat(), k["oncelik"], k["hedef_tarih"],
                    "atandi" if k["gorevli_no"] else "acik", k["gorevli_no"], onaylayan))
        db.execute("UPDATE on_kayitlar SET kullanildi = 1 WHERE on_no = ?", (kayit_no,))
        # Güvenlik bir daire adına yazdıysa haber o dairede oturana da gider
        for bildiren in filter(None, {kullanici_no, dairede_oturan(k["yer"])}):
            db.execute("INSERT OR IGNORE INTO bildirenler VALUES (?,?)", (yeni_no, bildiren))
            mesaj_yaz(db, bildiren, yeni_no, f"{k['yer']} için arıza kaydı açıldı. Kayıt no {yeni_no}, hedef tarih {okunur_tarih(k['hedef_tarih'])}.")
        if k["gorevli_no"]:
            mesaj_yaz(db, k["gorevli_no"], yeni_no,
                      f"Yeni iş {yeni_no} ({'yüksek' if k['oncelik'] == 'yuksek' else 'normal'} öncelik): {k['yer']}, {k['aciklama']}. Hedef {okunur_tarih(k['hedef_tarih'])}.")
    return f"{yeni_no} açıldı, görevli {k['gorevli_no'] or 'atanmadı'}"


@onayla_calisir("ariza_kapat", konu="calisan", on_izleme=_kapatma_on_izleme,
                ne_zaman="çalışan kendi listesindeki bir arızayı BİTİRDİĞİNİ yazıyor: kayıt numarasıyla yaz, ör. "
                         "ariza_kapat:A1042. Hangi iş olduğu belirsizse önerme, netleştir")
def ariza_kapat(kullanici_no: str, kayit_no: str, onaylayan: str) -> str:
    """Çalışanın bitirdiği arızayı kapatır; bildirenlere haber hazırlar."""
    _onaylayan_zorunlu(onaylayan)
    with baglan() as db:
        k = _acik_gorev(db, kullanici_no, kayit_no)
        db.execute("UPDATE arizalar SET durum = 'tamamlandi', onaylayan = ? WHERE kayit_no = ?", (onaylayan, kayit_no))
        bildirenler = [s["kullanici_no"] for s in db.execute("SELECT kullanici_no FROM bildirenler WHERE kayit_no = ?", (kayit_no,))]
        for bildiren in bildirenler:
            mesaj_yaz(db, bildiren, kayit_no, f"{kayit_no} numaralı arıza kaydı ({k['yer']}) tamamlandı. Sorun sürüyorsa bize yazın.")
    return f"{kayit_no} kapatıldı, {len(bildirenler)} kişiye haber hazırlandı"
