"""Model -> araç -> model döngüsü. Tek ajan ve çok ajandaki uzmanlar aynı döngüyü kullanır."""

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from asistan.araclar import OKUMA_ARACLARI, AracHatasi, kullanici_oturumu
from asistan.ayarlar import model_getir


def _cagriyi_calistir(cagri: dict, araclar: dict, onceki: set, sonuc: dict) -> str:
    """Tek bir araç çağrısı. Modelin hatası (olmayan araç, yanlış parametre) modele geri bildirilir; AracHatasi yukarı çıkar."""
    ad = cagri["name"]
    if (ad, str(cagri["args"])) in onceki:
        return "Bu aracı aynı parametrelerle zaten çağırdın; sonucu yukarıda. Bulgularını yaz."
    if ad not in araclar:
        sonuc["adimlar"].append(f"geçersiz araç reddedildi: {ad}")
        return f"HATA: '{ad}' adında izinli araç yok. Kullanabileceklerin: {', '.join(araclar)}."
    try:
        mesaj = araclar[ad].invoke({**cagri, "type": "tool_call"})
    except AracHatasi:
        raise
    except Exception as e:  # eksik parametre ya da aracın kendi ValueError'ı
        sonuc["adimlar"].append(f"{ad} reddetti: {str(e)[:120]}")
        return f"HATA: {str(e)[:300]}. Düzeltip tekrar dene ya da bulgularını yaz."
    sonuc["kullanilan"].append(ad)
    if ad == "prosedur_ara":
        parcalar = mesaj.artifact or []
        sonuc["getirilen"] += parcalar
        sonuc["adimlar"].append("prosedur_ara: " + (", ".join(p["kaynak"] for p in parcalar) or "ilgili kural yok"))
    return mesaj.content


def bilgi_topla(istem: list, arac_adlari: list[str], kategoriler: list[str], kullanici_no: str, model_turu: str,
                limit: int, etiket: str) -> dict:
    """Model araç istemeyi bırakana ya da limit dolana kadar döner.
    Döner: {"durum": tamam|adim_limiti|hata, "hata", "mesajlar", "kullanilan", "getirilen", "adimlar", "adim_sayisi"}."""
    araclar = {ad: OKUMA_ARACLARI[ad] for ad in arac_adlari}
    sonuc = {"durum": "adim_limiti", "hata": "", "mesajlar": [], "kullanilan": [], "getirilen": [], "adimlar": [], "adim_sayisi": 0}
    sohbet, onceki = list(istem), set()
    model = model_getir(model_turu).bind_tools(list(araclar.values()))
    for adim in range(1, limit + 1):
        sonuc["adim_sayisi"] = adim
        if adim == limit and adim > 1:  # küçük modeller araç çağırmayı bırakmayabiliyor
            sohbet.append(HumanMessage("Bu son adımın. Araç çağırma; topladıklarınla bulgularını yaz."))
        try:
            cevap: AIMessage = model.invoke(sohbet, config={"metadata": {"uzman": etiket}})
        except Exception as e:
            return sonuc | {"durum": "hata", "hata": f"model hatası: {type(e).__name__}"}
        sohbet.append(cevap)
        sonuc["mesajlar"].append(cevap)
        if not (cevap.tool_calls or cevap.invalid_tool_calls):
            sonuc["adimlar"].append(f"{etiket} adım {adim}: bulgular yazıldı")
            return sonuc | {"durum": "tamam"}
        sonuc["adimlar"].append(f"{etiket} adım {adim}: " + ", ".join(f"{c['name']}({c['args'] or ''})" for c in cevap.tool_calls))
        yanitlar = []
        try:
            with kullanici_oturumu(kullanici_no, kategoriler):
                for cagri in cevap.tool_calls:
                    icerik = _cagriyi_calistir(cagri, araclar, onceki, sonuc)
                    onceki.add((cagri["name"], str(cagri["args"])))
                    yanitlar.append(ToolMessage(content=icerik, tool_call_id=cagri["id"], name=cagri["name"]))
        except AracHatasi as e:
            return sonuc | {"durum": "hata", "hata": str(e)}
        yanitlar += [ToolMessage(content="HATA: araç çağrın okunamadı, geçerli parametrelerle tekrar çağır.",
                                 tool_call_id=c.get("id") or f"okunamadi-{i}", name=c.get("name") or "bilinmiyor")
                     for i, c in enumerate(cevap.invalid_tool_calls)]
        sohbet += yanitlar
        sonuc["mesajlar"] += yanitlar
    return sonuc
