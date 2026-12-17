"""Yanıt taslağı: modelin doldurduğu şema, kaynak doğrulama, işlem önerisi kontrolü ve kullanıcıya hazırlama."""

import json
import re
from typing import Literal

from langchain_core.messages import AIMessage, ToolMessage
from pydantic import BaseModel, Field, field_validator, model_validator

from asistan.alan_kodu import YAZMA
from asistan.durum import Durum
from asistan.kategoriler import KATEGORILER, onerilebilir_islemler
from asistan.maskeleme import geri_cevir, metni_maskele
from asistan.rag.arama import baglam_olustur

KAYIT_ARACLARI = {a for k in KATEGORILER.values() for a in k["araclar"]} - {"prosedur_ara"}
KAYNAK_ETIKETI = re.compile(r"\s*\[kaynak:\s*([^\]]+)\]")


class Taslak(BaseModel):
    """Toplanan bilgiden üretilen karar ve yanıt taslağı."""

    gerekce: str = Field(description="Kararın tek cümlelik gerekçesi")
    karar: Literal["yanitla", "netlestir", "temsilciye_aktar"] = Field(description="Kurallara göre karar")
    yanit: str = Field(description="Kişiye gidecek yanıt (Türkçe, en fazla 4 cümle). Prosedürden alınan her bilginin "
                                   "arkasında [kaynak: dosya#başlık] etiketi olmalı")
    kaynaklar: list[str] = Field(default_factory=list, description="Yanıtta kullanılan prosedür kaynakları, etiketten aynen. Yoksa boş")
    onay_islemleri: list[str] = Field(default_factory=list, description=(
        "Yönetici onayına gidecek işlemler, 'islem:kayit_no' biçiminde (ör. 'ariza_kaydi:ON12AB34'). Yoksa boş liste"))

    @model_validator(mode="before")
    @classmethod
    def onay_kararini_cevir(cls, veri):
        """Model bazen karar alanına "insan_onayi" yazıyor. Onayı kod verir: önerisi varsa yanıt sayılır ve onaya gider,
        yoksa yöneticiye aktarılır."""
        if isinstance(veri, dict) and "onay" in str(veri.get("karar", "")).lower():
            veri = {**veri, "karar": "yanitla" if veri.get("onay_islemleri") else "temsilciye_aktar"}
        return veri

    @field_validator("kaynaklar", "onay_islemleri", mode="before")
    @classmethod
    def metni_listeye_cevir(cls, deger):
        """Küçük modeller listeyi bazen düz metin olarak yazar; hata vermek yerine listeye çeviriyoruz."""
        if isinstance(deger, str):
            try:
                deger = json.loads(deger)
            except json.JSONDecodeError:
                deger = deger.split(",")
        return [str(x).strip() for x in deger if str(x).strip()] if isinstance(deger, list) else []


def konular(durum: Durum) -> list[str]:
    """Talebin kapsadığı konular: çok ajanda çalışan uzmanlar, tek ajanda ana ve ikinci konu."""
    return durum.get("uzmanlar") or [k for k in (durum["kategori"], durum.get("ikinci_konu")) if k in KATEGORILER]


def kaynaklari_dogrula(yanit: str, beyan: list[str], baglam: list[dict]) -> tuple[str, list[str], list[str]]:
    """Modelin gösterdiği kaynak gerçekten kendisine verilmiş mi? Verilmemiş olan yanıttan silinir. Küçük modeller araç
    adını kaynak diye yazabiliyor ("[kaynak: aidat_durumu]"): bilgi kayıttan geldiği için uydurma sayılmaz, yalnızca silinir.
    Döner: (yanıt, geçerli kaynaklar, uydurma kaynaklar)."""
    verilen = {p["kaynak"] for p in baglam} | {p["dosya"] for p in baglam}
    gecerli, uydurma = [], []

    def kontrol_et(eslesme: re.Match) -> str:
        kaynak = eslesme.group(1).strip()
        if kaynak in verilen:
            gecerli.append(kaynak)
            return eslesme.group(0)
        if kaynak.split("#")[0] not in KAYIT_ARACLARI:
            uydurma.append(kaynak)
        return ""

    yanit = KAYNAK_ETIKETI.sub(kontrol_et, yanit)
    if not gecerli:  # etiketi metne koymayı unutmuş olabilir: beyan ettiği kaynaklara bak
        gecerli = [k for k in beyan if k in verilen]
    return yanit, list(dict.fromkeys(gecerli)), list(dict.fromkeys(uydurma))


def onerileri_ayikla(metinler: list[str], konu_listesi: list[str], kullanici_no: str) -> tuple[list[dict], list[str]]:
    """"islem:kayit_no" metinlerini doğrular. Bu konuda izinli olmayan ya da kuraldan geçmeyen öneri elenir:
    yöneticinin önüne uygulanamayacak bir işlem gelmez. Döner: (öneriler, elenme nedenleri)."""
    izinli = onerilebilir_islemler(konu_listesi)
    oneriler, elenen = {}, []
    for metin in metinler:
        islem, _, kayit_no = (p.strip() for p in metin.partition(":"))
        kayit_no = kayit_no.upper()
        if islem not in izinli:
            elenen.append(f"{metin}: bu konuda izinli değil")
            continue
        try:
            ayrinti = YAZMA[islem].on_izleme(kullanici_no, kayit_no)
        except ValueError as e:
            elenen.append(f"{metin}: {e}")
            continue
        oneriler[(islem, kayit_no)] = {"islem": islem, "kayit_no": kayit_no, "ayrinti": ayrinti}
    return list(oneriler.values()), elenen


def oneri_metni(oneriler: list[dict]) -> str:
    if not oneriler:
        return "yok"
    return "; ".join(f"{o['islem']} {o['kayit_no']} {json.dumps(o['ayrinti'], ensure_ascii=False)}" for o in oneriler)


def taslak_baglami(durum: Durum) -> dict:
    """Taslak ve self-check aynı (maskeli) bilgiyi görür; denetçi yazandan fazlasını ya da azını bilmez."""
    kayitlar = [m.text for m in durum["mesajlar"] if isinstance(m, ToolMessage) and m.name != "prosedur_ara"]
    parcalar = baglam_olustur(durum.get("getirilen_parcalar", []))
    prosedur = "\n\n".join(f'<prosedur kaynak="{p["kaynak"]}">\n{metni_maskele(p["metin"])}\n</prosedur>' for p in parcalar)
    son = durum["mesajlar"][-1]
    islemler = [f"- {ad}: {YAZMA[ad].ne_zaman}" for ad in onerilebilir_islemler(konular(durum))]
    return {"talep": "\n".join(durum["talepler"]), "kategori": durum["kategori"], "ikinci_konu": durum.get("ikinci_konu") or "yok",
            "kayitlar": "\n".join(kayitlar) or "(kayıt toplanmadı)",
            "prosedur_parcalari": prosedur or "(ilgili kural bulunamadı: kural, ücret, süre iddia etme)",
            "ajan_notu": metni_maskele(son.text) if isinstance(son, AIMessage) and son.text else "(not yok)",
            "onerilebilir_islemler": "\n".join(islemler) or "yok"}


def kullaniciya_hazirla(yanit: str, kaynaklar: list[str], baglam: list[dict]) -> str:
    """Kaynak etiketleri okunur satıra ("Kaynak: Aidat ve Gecikme – Gecikme tazminatı"), takma adlar güvenli gösterime döner."""
    okunur = {p["dosya"]: p["dokuman"] for p in baglam} | {p["kaynak"]: f"{p['dokuman']} – {p['baslik']}" for p in baglam}
    satirlar = list(dict.fromkeys(f"Kaynak: {okunur[k]}" for k in kaynaklar if k in okunur))
    metin = geri_cevir(KAYNAK_ETIKETI.sub("", yanit)).strip()
    return metin + ("\n\n" + "\n".join(satirlar) if satirlar else "")
