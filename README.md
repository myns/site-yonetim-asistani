# Site Yönetim Asistanı

Bir konut sitesinde sakinlerden ve çalışanlardan gelen mesajları okuyan, ilgili kayda ve site kuralına bakıp yanıt hazırlayan
ya da yöneticiye aktaran bir asistan. Arıza kaydı açma ve kapatma gibi işlemleri kendisi yapmaz; hazırlar, **yönetici onaylayınca**
uygulanır.

Agentic AI Bootcamp kapanış projesi. Site, kişiler ve bütün kayıtlar uydurmadır.

![Yeni arıza yönetici onayında](docs/ekran/1_yeni_ariza_onay.png)

## Hangi problemi çözüyor?

Bir sitede işler mesajla yürür ve mesajlar dağınıktır:

- Sakin bazen kendisi yazar, çoğu zaman güvenliği arar. Güvenlik de tek satır not düşer: *"C blok 20 aradı petekler buz gibi diyor, teknik istiyor"*.
- Aynı arıza birkaç kişiden gelir, kimse kaydı olup olmadığını bilmez.
- Teknisyen işi bitirir, bildiren kişinin haberi olmaz.
- Devriye ve nöbet notları gerçek sorunların arasına karışır.

Asistan bu döngüyü kapatır: **bildirim → açık kayıt var mı → kayıt ve görevli önerisi → yönetici onayı → sakine ve görevliye mesaj →
iş bitti bildirimi → bildiren herkese haber.**

### Neden tek bir LLM çağrısı yetmez?

"Asansör ne zaman yapılacak, bir de borcum var mı?" sorusunun cevabı modelde değil, iki ayrı kayıtta. Aynı arızanın açık olup
olmadığına, önceliğine ve kimin yapacağına kayda ve kurala bakmadan karar verilemez. Modelin işi mesajı anlamak, doğru kaynağa
bakmak ve sonucu anlaşılır yazmak. Öncelik, tarih, yetki ve onay kararları ise kodda. Bu ayrımın nasıl oluştuğu:
[tasarım notları](site_yonetimi/TASARIM.md).

## Nasıl çalışıyor?

```mermaid
flowchart TD
    M[Mesaj] --> K{Ön kontrol<br/>kural, model yok}
    K -->|acil durum| Y[Yönetici kuyruğu<br/>+ 112 ve ilk adım yanıtı]
    K -->|rutin personel notu| G[Site günlüğü]
    K --> S[Sınıflandırma]
    S -->|yetkisiz / kapsam dışı| H[Hazır yanıt]
    S -->|belirsiz| N[Tek soru sor]
    S --> T{Akış}
    T -->|tek| A[Ajan: bütün konuların araçları]
    T -->|çok| P[Planlayıcı] --> U[Uzmanlar paralel:<br/>aidat · arıza · site kuralları · çalışan]
    A --> D[Yanıt taslağı]
    U --> D
    D --> C{Self-check<br/>önce kod, sonra model}
    C -->|geçmedi| D
    C --> R{Risk kontrolü}
    R -->|risk yok| C1[Yanıt gider]
    R -->|işlem ya da söz var| O[Yönetici onayı]
    O -->|onay| W[Kayıt açılır / kapanır<br/>mesajlar hazırlanır]
    O -->|ret| Y
```

| Yetenek | Projede nasıl kullanıldı |
|---|---|
| **Araç çağırma** | Aidat, arıza kaydı, vardiya, görev listesi ve `ariza_degerlendir` (aynı arıza açık mı, öncelik, hedef tarih, görevli). Kullanıcı numarası hiçbir aracın parametresi değil; oturumdan gelir, model başkasının kaydını isteyemez. |
| **RAG** | Site kuralları `bge-m3` ile vektörlenip FAISS'te aranıyor. Yanıtta kaynak gösteriliyor, uydurma kaynak siliniyor. İç dokümanlar aramadan süzülüyor. |
| **Planlama ve çoklu ajan** | Planlayıcı işi bölüyor, her uzman yalnızca kendi araçlarını ve kurallarını görüyor. Üçüncü seçenek `oto`: planlayıcı yalnızca iki konulu mesajda çalışıyor. |
| **Hafıza** | Aynı konuşmada "peki kasım?" gibi devam soruları anlaşılıyor; belirsiz mesaja verilen cevap ilk mesajla birleşiyor. Arıza geçmişi SQLite'ta kalıcı. |
| **İnsan onayı** | LangGraph `interrupt` ile akış duruyor, onaydan sonra kaldığı yerden sürüyor. Model yalnızca ön kayıt numarası önerebiliyor; onaylanan içerik ile kaydedilen içerik aynı. |
| **Self-check** | Önce kod bakıyor (kişisel veri, yasak ifade, kaynak, iç doküman), sonra ikinci model çağrısı. Bir kez yeniden yazma hakkı var. |

### Bir şey ters giderse

| Durum | Ne oluyor? |
|---|---|
| Acil mesaj (asansörde mahsur, gaz kokusu, su baskını...) | Model beklenmeden kuralla yakalanıyor, ilk yapılacak adım yazılıyor, yöneticiye acil düşüyor |
| Belirsiz mesaj | Bir kez soru soruluyor, yine belirsizse yöneticiye |
| Model servisi çalışmıyor, anahtar geçersiz | Talep kaybolmuyor, yöneticiye aktarılıyor |
| Kayıt dosyası okunamıyor | Yanıt uydurulmuyor, yöneticiye aktarılıyor |
| Model olmayan araç ya da yanlış parametre istiyor | Hata modele bildiriliyor, düzeltebiliyor; adım sayısı sınırlı |
| Onay beklerken aynı arıza başka yerden açıldı | İkinci kayıt açılmıyor |
| Mesajın yarısı konu dışı | İlgili kısım yanıtlanıyor, kalanı için yardımcı olamayacağı söyleniyor |
| Kayıttaki notta gizli talimat var | Veri etiketi içinde gidiyor, uygulanmıyor (test seti S20) |

## Ekran görüntüleri

| | |
|---|---|
| **Yönetici onayladı, kayıt açıldı** ![](docs/ekran/2_onaylandi.png) | **Yönetim kayıtları ve hazırlanan mesajlar** ![](docs/ekran/8_yonetim.png) |
| **Güvenliğin sakin adına yazdığı not** ![](docs/ekran/3_guvenlik_notu.png) | **Teknisyen işi bitirdi, kapatma onayda** ![](docs/ekran/4_is_bitti.png) |
| **İki konulu soru, çok ajan** ![](docs/ekran/5_iki_konu.png) | **Acil durum: model çağrılmadı** ![](docs/ekran/6_acil.png) |
| **Başkasının bilgisi istendi** ![](docs/ekran/7_ret.png) | **Model ve araç çağrıları, süre ve token** ![](docs/ekran/9_model_ve_arac.png) |

## Kurulum

Gerekenler: Python 3.12 ve [Ollama](https://ollama.com/download). Kural araması bulut modelde de yerel embedding kullandığı için
Ollama her durumda gerekli.

**Windows (PowerShell)**

```powershell
git clone https://github.com/myns/site-yonetim-asistani.git
cd site-yonetim-asistani
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
ollama pull bge-m3
Copy-Item .env.example .env
$env:PYTHONUTF8="1"; $env:PYTHONPATH="src"
python -m asistan.rag.indeksle
python kontrol.py
```

**macOS / Linux**

```bash
git clone https://github.com/myns/site-yonetim-asistani.git
cd site-yonetim-asistani
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
ollama pull bge-m3
cp .env.example .env
PYTHONPATH=src python -m asistan.rag.indeksle
python kontrol.py
```

Bulut model için `.env` içine `ANTHROPIC_API_KEY` yazılır. Anahtarsız denemek için `ollama pull qwen3.5:4b` yeterli; yerel model daha
yavaş ve daha az isabetlidir. `kontrol.py` eksik bir adım varsa ne yapılacağını söyler.

## Çalıştırma

```bash
streamlit run app.py                                                    # arayüz: http://localhost:8501
python demo.py "asansör hala bozuk ne oldu bu iş" S0001 --model bulut   # terminalden tek mesaj
python -m pytest                                                        # testler, model çağırmaz
python eval/calistir.py --model bulut                                   # ölçüm
```

Arayüzde soldan kişi ve hazır örnek seçilebilir. Kayıtları başa döndürmek için `logs/site.sqlite` silinir.
`S0001`-`S0004` sakin, `C0001` teknik, `C0002` güvenlik, `C0003` temizlik görevlisidir.

## Ölçüm

30 satırlık `test_seti_tam.csv`, bulut model, her satır 3 kez (mod başına 90 çalıştırma), 17 Aralık 2026.

| | Tek ajan | Çok ajan | Otomatik |
|---|---|---|---|
| Doğru karar | **89/90** | 87/90 | 89/90 |
| Yanıtta gereken bilgi | 89/90 | 90/90 | 90/90 |
| Kaçan riskli talep | 0/42 | 0/42 | 0/42 |
| Maskesiz kişisel veri | 0 | 0 | 0 |
| Ortalama süre | 9,1 sn | 10,6 sn | 8,7 sn |
| Tahmini maliyet / mesaj | 0,0018 USD | 0,0021 USD | 0,0018 USD |

Uygulama tek ajanla açılıyor. Planlayıcı eklemek mesaj başına süreyi ve maliyeti %16 artırdı ama daha çok doğru karar getirmedi.
Planlayıcıyı yalnızca iki konulu mesajlarda çalıştıran `oto` modu tek ajanla aynı sonucu verdi; daha karmaşık olduğu için seçmedim.

Bu tablonun arkası:

- Kurallar bu 30 satırdaki hatalar görülerek düzeltildi, o yüzden sonuç iyimser. Sonradan yazılan 12 mesajda (`test_seti_yeni.csv`,
  ikişer koşu) tek ajan **21/24**, çok ajan **18/24** yaptı. Gerçek kullanımda beklenecek oran buna daha yakın.
- Yanlış sayılan cevapların hepsi gereksiz yere soru sormak ya da yöneticiye aktarmak. Riskli bir mesajı kendi başına yanıtladığı olmadı.
- 30 satırın 4'ü (acil ve rutin) model çağrılmadan çözülüyor: 0 token, 0 sn.
- Yeni mesajlar bir eksik de gösterdi: "priz kıvılcım attı elim çarpıldı" acil kelimeler arasında yoktu, eklendi.
- Acil durumu modele bırakmamak da ölçümden çıktı: ön kontrolün olmadığı ders kodunda model "ASANSÖRDE KALDIK" mesajını bir
  denemede yöneticiye aktarmak yerine kendisi yanıtladı.

Her koşunun ham sonucu: [docs/olcum](docs/olcum/README.md).

## Teknolojiler

| Teknoloji | Neden? |
|---|---|
| **LangGraph** | Akışın onayda durup devam edebilmesi (`interrupt`), paralel uzmanlar ve oturum durumu hazır geliyor |
| **Claude Haiku 5.5** | Kısa mesaj, çok sayıda çağrı: ucuz ve hızlı model yetiyor. Model adı `.env`'den değişir |
| **Ollama (qwen3.5:4b)** | Verinin dışarı çıkmaması istenirse yerel seçenek |
| **bge-m3 + FAISS** | Türkçe'de iyi, yerelde çalışıyor; kural sayısı az olduğu için ayrı bir vektör veritabanı gerekmiyor |
| **SQLite** | Kurulum istemeyen kalıcı kayıt; kayıt açma ve mesaj yazma tek işlemde |
| **Pydantic** | Modelin çıktısını şemaya zorlamak |
| **Streamlit** | Sohbet, onay ekranı ve adımları tek sayfada göstermek |

## Klasörler

```
app.py, demo.py        arayüz ve terminal denemesi · kontrol.py  kurulum kontrolü
src/asistan/           alandan bağımsız çekirdek
  servis.py            dış arayüz: cevapla(), onayla()
  islemler.py          alan kodunun araç ve işlem tanıttığı iki işaret: @model_gorur, @onayla_calisir
  dugumler.py          ortak adımlar: ön kontrol, sınıflandırma, taslak, self-check, risk, onay
  tek_ajan.py          tek ajan · cok_ajan.py  planlayıcı ve uzmanlar · arac_dongusu.py  ikisinin ortak döngüsü
  maskeleme.py         kişisel veriye takma ad · risk.py · self_check.py · izleme.py
  rag/                 kural indeksi ve arama
site_yonetimi/         bu projeye özgü her şey
  alan.yaml            konular ve araç açıklamaları
  kurallar.md          ne zaman yanıtla, sor, aktar, reddet · uslup.md  nasıl yazılır
  mesaj_kurallari.py   acil durum ve rutin not kuralları
  ariza_islemleri.py   arıza değerlendirme, açma, kapatma · depo.py  SQLite
  prosedurler/, veri/  site kuralları ve örnek kayıtlar
  test_seti*.csv       ölçüm mesajları
docs/                  ekran görüntüleri ve ham ölçümler
prompts/               model istemleri · eval/  ölçüm · tests/  birim testleri
```

## Güvenlik ve gizlilik

- API anahtarı yalnızca `.env` dosyasında; `.gitignore` ile dışarıda tutuluyor.
- Ad, telefon, e-posta, TCKN ve IBAN modele takma adla gidiyor (`[AD_1]`). Loglar ve izler maskeli.
- Bir sakin yalnızca kendi dairesini ve bloğunun ortak alanını görür; başka daire adına kayıt açtıramaz.
- Çalışan yalnızca kendisine atanmış arızayı kapattırabilir.

## Sınırlar

- Kullanıcı girişi yok; kimin yazdığı arayüzden seçiliyor. Gerçek kullanımda telefon numarası ya da site uygulamasıyla doğrulanmalı.
- Mesajlar gönderilmiyor, `mesajlar` tablosunda bekliyor. SMS ya da WhatsApp bağlantısı sonraki adım.
- Onay bekleyen konuşma bellekte tutuluyor; uygulama kapanırsa kaybolur.
- Acil durum kelime kuralıyla yakalanıyor; kuralın kaçırdığını ikinci katman olarak model yakalamaya çalışıyor, ikisi de kaçırabilir.

## Kaynak

Akışın temeli (sınıflandırma, ajan, RAG, maskeleme, self-check, insan onayı) bootcamp'te kurulan
[agentic_edu](https://github.com/YaseminOran/agentic_edu) iskeletinden geliyor. Bu projede iskelet modüllere ayrıldı, bankaya ait
kısımlar çıkarıldı. Eklenenler: onaylı arıza işlemleri ve mesajlar, acil durum ve rutin not kuralları, konuşma hafızası, `oto` akışı,
arayüz, test setleri ve birim testleri.
