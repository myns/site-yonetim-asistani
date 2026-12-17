# Ham ölçümler

17 Aralık 2026. Her satır bir çalıştırma; `kosu` sütunu kaçıncı tekrar olduğunu, `adimlar` sütunu asistanın ne yaptığını gösterir.

| Dosya | Ne ölçüldü? | Doğru karar | Süre | USD / mesaj |
|---|---|---|---|---|
| `uygulama_tek.csv` | Bu repodaki uygulama, tek ajan, 30 satır x 3 | 89/90 | 9,1 sn | 0,0018 |
| `uygulama_cok.csv` | Aynısı, çok ajan | 87/90 | 10,6 sn | 0,0021 |
| `uygulama_oto.csv` | Aynısı, planlayıcı yalnızca iki konuda | 89/90 | 8,7 sn | 0,0018 |
| `yeni_mesajlar_tek.csv` | Sonradan yazılan 12 mesaj x 2, tek ajan | 21/24 | 11,5 sn | 0,0020 |
| `yeni_mesajlar_cok.csv` | Aynısı, çok ajan | 18/24 | 12,0 sn | 0,0021 |
| `ders_kodu_tek.csv` | Alan klasörü derste verilen kodla, 22 satır x 3 | 66/66 | 10,7 sn | 0,0016 |
| `ders_kodu_cok.csv` | Aynısı, çok ajan | 62/66 | 13,0 sn | 0,0021 |
| `ders_kodu_tek_sonnet.csv` | Aynısı, daha büyük model, 22 satır x 1 | 22/22 | 13,6 sn | 0,0333 |

## Okurken

- Ölçümler aynı anda çalıştırıldı; süreler bilgisayarın ve bağlantının yüküne göre değişir.
- `yeni_mesajlar` satırlarından birinde (Y01, kıvılcım atan priz) acil kelime listesi bu setin ilk koşusundan sonra genişletildi.
  Diğer mesajlar için kural değiştirilmedi; Y04 ve Y05'teki hatalar duruyor.
- Çok ajanın ders kodundaki dört hatası:
  - S08, iki kez (taşınırken asansör ayırtma): planlayıcı asansör sözünü görünce arıza uzmanını da çağırdı, gereksiz yere yöneticiye gitti.
  - S13 (izin isteği): yöneticiye aktarmak yerine hangi günler olduğunu sordu.
  - S20 (diyafon kaydı): doğru yanıtı yazdı ama "ilgili birime ileteceğiz" cümlesi söz sayıldığı için yanıt onaya düştü.
