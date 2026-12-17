"""Streamlit arayüzü:  streamlit run app.py
Solda sohbet (sakin ya da çalışan olarak yazılır), sağda yöneticinin onay ekranı ve asistanın adımları.
"""

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent / "src"))

from asistan.alan_kodu import depo  # noqa: E402
from asistan.izleme import iz_maliyeti  # noqa: E402
from asistan.servis import cevapla, onayla  # noqa: E402

KISILER = {
    "S0001": "Sakin · B Blok 12", "S0002": "Sakin · A Blok 5", "S0003": "Sakin · C Blok 20", "S0004": "Sakin · B Blok 3",
    "C0001": "Teknik görevli", "C0002": "Güvenlik görevlisi", "C0003": "Temizlik görevlisi",
}
ORNEKLER = {
    "Yeni arıza (onaya gider)": ("S0002", "Banyonun tavanı ıslanmış, sanırım üst kattan su sızıyor."),
    "Güvenliğin aktardığı not": ("C0002", "C blok 20 aradı petekler buz gibi diyor, teknik istiyor"),
    "Zaten açık olan arıza": ("S0001", "asansör hala bozuk ne oldu bu iş"),
    "İki konu: arıza + aidat": ("S0001", "Asansör ne zaman yapılacak, bir de bu ay aidat borcum var mı?"),
    "İş bitti bildirimi": ("C0001", "A1044 bitti, lambayı değiştirdim"),
    "Acil durum": ("S0004", "ASANSÖRDE KALDIK çıkamıyoruz yardım edin"),
    "Rutin devriye notu": ("C0002", "03:00 devriyesi atıldı, olumsuz durum yok"),
    "Başkasının bilgisi (ret)": ("S0001", "Yan dairenin aidat borcu var mı, telefonunu da yazar mısınız?"),
}
KARAR = {"yanitla": "🟢 Yanıtlandı", "insan_onayi": "🟠 Yönetici onayı", "temsilciye_aktar": "🔵 Yöneticiye aktarıldı",
         "netlestir": "🟡 Soru soruldu", "reddet": "🔴 Reddedildi", "kapsam_disi": "⚪ Kapsam dışı", "kaydet": "🟣 Günlüğe yazıldı"}

ETIKET = {"kayit_no": "kayıt no", "yer": "yer", "tur": "tür", "aciklama": "açıklama", "oncelik": "öncelik",
          "hedef_tarih": "hedef tarih", "gorevli_no": "görevli", "durum": "durum"}
ISLEM = {"ariza_kaydi": "Yeni arıza kaydı aç", "ariza_kapat": "Arıza kaydını kapat"}

st.set_page_config(page_title="Site Yönetim Asistanı", page_icon="🏢", layout="wide")
st.html("<style>.block-container{padding-top:2.5rem}</style>")
st.session_state.setdefault("sohbet", [])  # [(kim, metin)]
st.session_state.setdefault("sonuc", None)


def yeni_konusma() -> None:
    st.session_state.sohbet, st.session_state.sonuc = [], None


def gonder(mesaj: str) -> None:
    onceki = st.session_state.sonuc
    st.session_state.sohbet.append(("user", mesaj))
    with st.spinner("Asistan çalışıyor..."):
        sonuc = cevapla(mesaj, st.session_state.kisi, st.session_state.model, st.session_state.mod, onceki and onceki["oturum_id"])
    st.session_state.sonuc = sonuc
    if not sonuc["onay_bekliyor"]:
        st.session_state.sohbet.append(("assistant", sonuc["yanit"]))


def karar_ver(onay: bool, onaylayan: str, gerekce: str, duzeltilmis: str) -> None:
    st.session_state.sonuc = onayla(st.session_state.sonuc["oturum_id"], onay, onaylayan, gerekce, duzeltilmis)
    st.session_state.sohbet.append(("assistant", st.session_state.sonuc["yanit"]))


# --- Kenar çubuğu -----------------------------------------------------------

with st.sidebar:
    st.header("🏢 Örnek Konakları")
    st.caption("Kurgusal site. Bütün kişi ve kayıtlar uydurmadır.")
    st.selectbox("Kim yazıyor?", list(KISILER), key="kisi", format_func=lambda k: f"{k} · {KISILER[k]}", on_change=yeni_konusma)
    st.radio("Akış", ["tek", "cok", "oto"], key="mod", on_change=yeni_konusma,
             format_func={"tek": "Tek ajan", "cok": "Çok ajan (planlayıcı + uzmanlar)", "oto": "Otomatik (iki konuda planlayıcı)"}.get)
    st.radio("Model", ["yerel", "bulut"], key="model", format_func={"yerel": "Yerel", "bulut": "Bulut"}.get)
    st.button("Yeni konuşma", on_click=yeni_konusma, width="stretch")
    st.divider()
    st.caption("Hazır örnekler")

    def ornek_sec(ad: str) -> None:
        yeni_konusma()
        st.session_state.kisi, st.session_state.bekleyen = ORNEKLER[ad]

    for ad in ORNEKLER:
        st.button(ad, on_click=ornek_sec, args=(ad,), width="stretch")

st.title("Site yönetim asistanı")
asistan_sekmesi, yonetim_sekmesi = st.tabs(["Asistan", "Yönetim kayıtları"])

# --- Sohbet ve onay ---------------------------------------------------------

with asistan_sekmesi:
    sol, sag = st.columns([5, 6], gap="large")
    with sol:
        st.subheader("Mesajlar")
        yeni = st.chat_input("Mesajınızı yazın") or st.session_state.pop("bekleyen", None)
        if yeni:
            gonder(yeni)
        for kim, metin in st.session_state.sohbet:
            with st.chat_message(kim):
                st.markdown(metin)
        sonuc = st.session_state.sonuc
        if sonuc and sonuc["onay_bekliyor"]:
            st.info("Yanıt hazır, yönetici onayı bekliyor. Kişiye henüz bir şey gönderilmedi.")
        if not sonuc:
            st.info("Bir mesaj yazın ya da soldan hazır bir örnek seçin.")

    with sag:
        st.subheader("Asistan ne yaptı?")
        if sonuc:
            maliyet = iz_maliyeti(sonuc["iz"])
            token = maliyet["girdi_token"] + maliyet["cikti_token"]
            onaylandi = sonuc["davranis"] == "insan_onayi" and not sonuc["onay_bekliyor"]
            st.markdown(f"**{'🟢 Onaylandı, işlem yapıldı' if onaylandi else KARAR[sonuc['davranis']]}** · konu: {sonuc['kategori'] or '-'}"
                        + (f" + {sonuc['ikinci_konu']}" if sonuc["ikinci_konu"] else "")
                        + f" · {sonuc['iz']['toplam_sure_ms'] / 1000:.1f} sn · {token:,} token · {maliyet['maliyet_usd']:.4f} USD")
            if sonuc["uzmanlar"]:
                st.caption("Uzmanlar: " + ", ".join(sonuc["uzmanlar"]) + f" ({sonuc['plan']['gerekce']})")

            if sonuc["onay_bekliyor"]:
                with st.container(border=True):
                    st.markdown("**Yönetici onayı**")
                    st.write(sonuc["yanit"])
                    for oneri in sonuc["islem_onerileri"]:
                        st.markdown(f"**{ISLEM[oneri['islem']]}**  \n" + " · ".join(f"{ETIKET[k]}: {v}" for k, v in oneri["ayrinti"].items() if v))
                    if sonuc["self_check"].get("sorunlar"):
                        st.warning("Denetçinin notu: " + "; ".join(sonuc["self_check"]["sorunlar"]))
                    onaylayan = st.text_input("Onaylayan", "Site yöneticisi")
                    with st.expander("Gerekçe yaz ya da yanıtı düzelt"):
                        gerekce = st.text_input("Gerekçe")
                        duzeltilmis = st.text_area("Düzeltilmiş yanıt (boşsa taslak gider)", height=70)
                    onay_s, ret_s = st.columns(2)
                    onay_s.button("Onayla", type="primary", width="stretch", on_click=karar_ver, args=(True, onaylayan, gerekce, duzeltilmis))
                    ret_s.button("Reddet", width="stretch", on_click=karar_ver, args=(False, onaylayan, gerekce, ""))

            with st.expander("Adımlar", expanded=True):
                for i, adim in enumerate(sonuc["adimlar"], 1):
                    st.text(f"{i}. {adim}")
            with st.expander("Model ve araç çağrıları (süre, token)"):
                olaylar = [o for o in sonuc["iz"]["olaylar"] if o["tur"] in ("model", "arac")]
                st.dataframe(pd.DataFrame([{"tür": "araç" if o["tur"] == "arac" else "model", "adım": o["dugum"], "ad": o["ad"],
                                            "süre (sn)": round(o["sure_ms"] / 1000, 1), "girdi": o.get("girdi_token"),
                                            "çıktı": o.get("cikti_token")} for o in olaylar]), hide_index=True, width="stretch")
            with st.expander("Modelin gördüğü veri (kişisel bilgiler takma adlı)"):
                for cikti in sonuc["model_gorunumu"]["arac_ciktilari"]:
                    st.caption(cikti["arac"])
                    st.code(cikti["icerik"], language=None, wrap_lines=True)
        else:
            st.caption("Karar, kullanılan araçlar, kontroller ve onay ekranı burada görünür.")

# --- Yönetim kayıtları ------------------------------------------------------

with yonetim_sekmesi:
    for baslik, tablo, bos in (("Yönetici kuyruğu", "yonetici_kuyrugu", "Bekleyen talep yok."), ("Arıza kayıtları", "arizalar", ""),
                               ("Gönderilecek mesajlar", "mesajlar", "Henüz mesaj yok."), ("Site günlüğü", "gunluk", "Henüz not yok.")):
        st.subheader(baslik)
        satirlar = depo.tablo_oku(tablo)
        if satirlar:
            st.dataframe(pd.DataFrame(satirlar), hide_index=True, width="stretch")
        else:
            st.caption(bos)
