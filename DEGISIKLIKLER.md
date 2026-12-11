# Yapılan değişiklikler

## 1) Hafıza
Sorunun nedeni: Horde bağlamı ~9000 karakter; sistem prompt'u büyük olunca sohbet geçmişi çok kısalıyor, hafıza notları da "en uzun paragrafı sil" kuralıyla atılıyordu. Ayrıca Upstash yoksa her yeniden başlatmada her şey siliniyordu.
- Hafıza bloğu (`memory.hafiza_blogu`) artık kısaltmadan SONRA eklenir, asla atılmaz.
- Taşan eski mesajlar silinmez, kayan özete (`konusma_ozeti`) işlenir (LLM başarısız olsa bile).
- Özet her 5 mesajda bir; hem kalıcı bilgiler hem kayan özet çıkarır.
- Kullanıcı profili: meslek, yaşadığı yer, evcil hayvan, doğum günü de öğrenilir.
- Başlangıçta Upstash yoksa net uyarı verir. **Render'da UPSTASH_REDIS_REST_URL ve _TOKEN mutlaka tanımlı olsun.**
- Daha fazla bağlam istersen (model destekliyorsa): `AI_HORDE_CONTEXT=8192`, `AI_HORDE_PROMPT_BUTCE=17000`.

## 2) Seviyeler + NSFW kilidi
5 seviye: Tanışıyorsunuz → Isınıyorsunuz → Samimisiniz → Çok yakınsınız → **Mahrem (en üst)**.
- Eşikler `relationship.py` (0/40/150/350/700), karakter hızı `YAKINLIK_HIZI` (Leyla/Aslı yavaş, Merve/Ayşe hızlı).
- NSFW yalnızca Mahrem'de açılır. Altındaki seviyelerde karakterin cinsel prompt'u modele HİÇ gönderilmez; flört serbest ama açık içerik yok, karakter cilveyle yavaşlatır.
- `NSFW_STATUS`: `SEVIYE` (varsayılan), `ACIK` (test, hep açık), `KAPALI`.
- Spam ile puan kasılamaz (aynı mesaj 0 puan, çok kısa mesaj az puan).
- `/yakinlik` kilit durumunu gösterir (🔒/🔓).

## 3) Cinsel eğilim promptları
Hiçbiri silinmedi: `characters.py` içinde `KARAKTER_NSFW_PROMPTLARI` altında, mevcut metinlerin taşınmış hâli. Dilek, Ece, Asena için eski prompt'lardaki yönü kısa bir katman olarak yazdım; istediğin gibi düzenle.

## 4) Doğal konuşma
- Ortak kural baştan yazıldı (kısa mesaj, tepki önce, soru yağmuru yok, asistan kalıpları yok, `|||` ile çift mesaj).
- Her karaktere kendi konuşma tikleri (`KARAKTER_SES`), örnek diyaloglar yenilendi.
- Sıcaklık 0.45→0.75.
- `ai.dogallastir`: "Elbette," gibi açılışları siler, art arda soruları keser, fazla *hareket* satırlarını temizler.
- Varsayılan stil `mesaj` oldu (mevcut kullanıcılar bir kez buna geçer; `/stil hikaye` ile dönülür).

## Testler
`tests/test_levels_nsfw_memory.py` (26 test, hepsi geçiyor). Orijinal projedeki 21 eski test zaten bayattı; yeni kırılma yok.

## 5) Konuklar
Sohbette "Pelin geldi", "arkadaşım Kerem de geldi", "yanımda Ahmet Abi var" gibi cümlelerdeki herhangi bir kişi otomatik konuk olur ve `{Ad}` etiketiyle ayrı mesajla konuşur (yaklaşık 10 tur; adını anarsan uzar, "X gitti" derse ayrılır). Detaylar `world.py` sonunda.
