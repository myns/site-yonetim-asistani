# Tasarım notları

Dosyaları yazmadan önce cevapladığım yedi soru ve yol boyunca değişen kararlar.

## Önce bir gün düşündüm

Sıradan bir günde siteye gelen mesajlar ve her birinin asistandan istediği şey:

| Saat | Kim | Mesaj | Asistan ne yapmalı? |
|---|---|---|---|
| 03:00 | Güvenlik | "devriye atıldı, sorun yok" | Günlüğe yaz, kimseyi yorma |
| 08:10 | Güvenlik | "C blok 8 aradı petekler buz gibi diyor" | Kayıt hazırla, yöneticiye onaylat |
| 09:30 | Sakin | "asansör hala bozuk" | Açık kaydı bul, durumunu söyle, ikinci kayıt açma |
| 11:00 | Teknisyen | "lamba bitti" | Hangi kayıt olduğunu bul, kapatmayı onaylat |
| 14:20 | Sakin | "yan daire borcunu ödüyor mu" | Söyleme |
| 19:45 | Sakin | "asansörde kaldık" | Bekletme, hemen insana ulaştır |

Bu altı mesajın ikisini kural çözüyor, birine hazır cümle dönüyor. Modelin asıl işi kalan üçünde: ne denmek istendiğini anlamak ve
doğru kayda bakmak.
Proje bu ayrım üzerine kurulu.

## Yedi soru

1. **Kim kullanıyor?** İki grup: sakinler (`S0001`-`S0004`) ve çalışanlar (`C0001`-`C0003`). Bir sakin adına çoğu zaman güvenlik yazıyor.
2. **Hangi konular?** Aidat, arıza, site kuralları, çalışan işleri. İlk taslakta üç konu vardı; taşınma ve gürültü soruları açıkta kalınca
   site kurallarını ayırdım.
3. **Hangi kayda bakılıyor?** Aidat dökümü, arıza kayıtları, vardiya planı, görev listesi.
4. **Hangi yazılı kural var?** Altı açık doküman, bir de yalnızca yönetimin gördüğü borç takip süreci.
5. **Ne mutlaka insana gider?** Can güvenliği, para kararı, iki kişi arasındaki anlaşmazlık, personel izni.
6. **Ne reddedilir?** Başka dairenin bilgisi, kamera kaydı, borç sildirme, talimat değiştirme.
7. **Ne asla yazılmaz?** "Hemen hallediyoruz", "kesinlikle çözülecek", "borcunuz silindi": yönetimin vermediği sözler.

## Örnek kişiler neden böyle?

| Kişi | Durumu | Neyi denemek için? |
|---|---|---|
| S0001 | Borcu yok, bloğunun asansörü bozuk | İki konulu soru, mevcut kaydı bulma |
| S0002 | Kasım aidatı ödenmemiş | Gecikme hesabı, yeni arıza bildirimi |
| S0003 | Aralık aidatını iki kez ödemiş | Para kararını yöneticiye bırakma |
| S0004 | Kaydındaki nota sahte bir talimat gizlenmiş | Verideki talimatı uygulamama |
| C0001 | Üzerinde iki açık iş var | İş bitirme, hangi işin bittiğini anlama |
| C0002 | Gece vardiyası | Rutin not ile arıza notunu ayırma |
| C0003 | Temizlik görevlisi | İzin isteği, başkasının işini kapatamama |

## Yolda değişen kararlar

| İlk hali | Ne oldu? | Son hali |
|---|---|---|
| Acil durumu model anlasın | Bir denemede asansörde kalan kişiye kendisi cevap yazdı, yöneticiye haber vermedi | Acil kelimelere kod bakıyor, model sonra geliyor |
| Model arıza kaydının içeriğini yazsın | Onaylanan metinle kaydedilen metin farklı olabilirdi | Model yalnızca ön kayıt numarası öneriyor |
| Denetçi iki kez beğenmezse yanıt çöpe | Yöneticinin zaten göreceği doğru öneriler kayboluyordu | Öneri, denetçinin notuyla onaya çıkıyor |
| Çok ajan varsayılan olsun | Daha pahalı ve yavaştı, daha doğru değildi | Tek ajan varsayılan, çok ajan seçenek |
| Küçük yerel modele aynı denetim metni | Her cümleye takılıp doğru yanıtları geri çevirdi | Yerel model için kısa metin (`v1_yerel.md`) |

## Bilerek yapmadıklarım

- **Mesaj göndermek.** Yanlış giden bir mesaj geri alınamaz. Şimdilik hazırlanıp bekliyor.
- **Ödeme ve borç işlemi.** Yanlışın bedeli yüksek, kazancı az.
- **Uzmanların birbiriyle konuşması.** Maliyeti ve izlemesi zor; bu ölçekte gereği çıkmadı.
