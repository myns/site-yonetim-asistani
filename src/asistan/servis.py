"""Asistanın dış arayüzü: cevapla() bir mesajı işler, onayla() onay bekleyen talebi sonuçlandırır.
Streamlit arayüzü, demo ve ölçüm yalnızca bu iki fonksiyonu kullanır."""

import json
import uuid

from langchain_core.messages import ToolMessage
from langgraph.types import Command

from asistan import cok_ajan, tek_ajan
from asistan.izleme import IzToplayici, iz_kaydi
from asistan.maskeleme import maske_oturumu, maskele, metni_maskele

GRAFLAR = {"tek": tek_ajan.GRAF, "cok": cok_ajan.GRAF, "oto": cok_ajan.GRAF}
_OTURUM_MODU: dict[str, str] = {}  # onay ve ikinci mesaj, oturumun başladığı grafa gitmeli


def _sonuc(durum: dict, oturum_id: str, mod: str) -> dict:
    bekliyor = "__interrupt__" in durum
    araclar = [m for m in durum.get("mesajlar", []) if isinstance(m, ToolMessage)]
    return {
        "kategori": durum.get("kategori", ""), "ikinci_konu": durum.get("ikinci_konu", ""),
        "davranis": "insan_onayi" if bekliyor else durum.get("davranis", ""),
        "yanit": durum.get("kullanici_yaniti", "") if bekliyor else durum.get("yanit", ""),
        "kullanilan_araclar": list(dict.fromkeys(durum.get("kullanilan_araclar", []))),
        "kaynaklar": durum.get("kaynaklar", []),
        "getirilen_kaynaklar": list(dict.fromkeys(p["kaynak"] for p in durum.get("getirilen_parcalar", []))),
        "adimlar": durum.get("adimlar", []), "oturum_id": oturum_id, "mod": mod, "onay_bekliyor": bekliyor,
        "acil": durum.get("acil", ""), "islem_onerileri": durum.get("islem_onerileri", []),
        "uzmanlar": durum.get("uzmanlar", []), "plan": durum.get("plan", {}),
        "self_check": durum.get("self_check", {}), "risk_nedenleri": durum.get("risk_nedenleri", []),
        "model_gorunumu": {"talep": "\n".join(durum.get("talepler", [])), "taslak": (durum.get("taslak") or {}).get("yanit", ""),
                           "arac_ciktilari": [{"arac": m.name, "icerik": m.text} for m in araclar]},
    }


def _calistir(islem: str, girdi, oturum_id: str, mod: str, model_turu: str, **iz_bilgisi) -> dict:
    config = {"configurable": {"thread_id": oturum_id, "model_turu": model_turu, "mod": mod}, "callbacks": [IzToplayici()]}
    with iz_kaydi(islem, oturum_id=oturum_id, mod=mod, model_turu=model_turu, **iz_bilgisi) as iz:
        sonuc = _sonuc(GRAFLAR[mod].invoke(girdi, config), oturum_id, mod)
        iz["sonuc"] = {k: sonuc[k] for k in ("kategori", "davranis", "kullanilan_araclar", "kaynaklar", "yanit", "adimlar")}
    sonuc["iz"] = json.loads(maskele(json.dumps(iz, ensure_ascii=False, default=str)))
    return sonuc


def cevapla(talep: str, kullanici_no: str, model_turu: str = "yerel", mod: str = "tek", oturum_id: str | None = None) -> dict:
    """Mesajı maskeleyip akıştan geçirir. Aynı oturum_id ile gelen mesaj önceki konuşmayı hatırlar.
    mod: "tek" (bir ajan), "cok" (planlayıcı ve uzmanlar) ya da "oto" (planlayıcı yalnızca iki konulu taleplerde)."""
    if not talep.strip() or not kullanici_no.strip():
        raise ValueError("talep ve kullanıcı numarası boş olamaz")
    oturum_id = oturum_id or uuid.uuid4().hex[:8]
    mod = _OTURUM_MODU.setdefault(oturum_id, mod)
    with maske_oturumu(oturum_id):
        maskeli = metni_maskele(talep.strip())
        return _calistir("cevapla", {"talep": maskeli, "kullanici_no": kullanici_no}, oturum_id, mod, model_turu,
                         kullanici_no=kullanici_no, talep=maskeli)


def onayla(oturum_id: str, onay: bool, onaylayan: str, gerekce: str = "", duzeltilmis_yanit: str = "") -> dict:
    """Yönetici kararını uygular. Ret ve düzeltme gerekçesi eval/geri_bildirim.csv'ye yazılır."""
    if oturum_id not in _OTURUM_MODU:
        raise ValueError(f"onay bekleyen oturum yok: {oturum_id}")
    if not onaylayan.strip():
        raise ValueError("onaylayanın adı yazılmalı")
    karar = {"onay": onay, "onaylayan": onaylayan.strip(), "gerekce": gerekce.strip(), "duzeltilmis_yanit": duzeltilmis_yanit.strip()}
    with maske_oturumu(oturum_id):
        return _calistir("onayla", Command(resume=karar), oturum_id, _OTURUM_MODU[oturum_id], "-", onay=onay)
