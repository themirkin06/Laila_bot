"""Laila yakınlık ve ilişki ilerleme sistemi.

Kullanıcı-karakter yakınlık puanları, seviye eşikleri ve seviyeye bağlı
karakter davranışı burada tutulur. Telegram komutları ve hikâye sahneleri
main.py içinde kalır.

SEVİYELER (0-4):
  0 Tanışıyorsunuz   -> mesafeli, nazik
  1 Isınıyorsunuz    -> rahat, hafif ilgi
  2 Samimisiniz      -> cilveli, flörtöz (henüz cinsel değil)
  3 Çok yakınsınız   -> duygusal bağ, romantik, sıcak
  4 Mahrem           -> EN ÜST SEVİYE: yetişkin (NSFW) tarafı burada açılır

NSFW yalnızca seviye 4'te açılır (config.NSFW_MODU == "seviye" iken).
"""
import time

from config import NSFW_MODU


# Puan eşikleri (seviye 0..4). Karakterler arası fark YAKINLIK_HIZI ile verilir:
# hız 0.6 olan karakter aynı seviyeye 1.0'a göre ~1.7 kat daha geç ulaşır.
YAKINLIK_ESIKLERI = [0, 40, 150, 350, 700]
YAKINLIK_ADLARI = [
    "Tanışıyorsunuz", "Isınıyorsunuz", "Samimisiniz", "Çok yakınsınız", "Mahrem",
]
EN_UST_SEVIYE = len(YAKINLIK_ESIKLERI) - 1
NSFW_SEVIYESI = EN_UST_SEVIYE  # NSFW bu seviyede açılır

# Karakter ne kadar çabuk ısınır (1.0 = normal)
YAKINLIK_HIZI = {
    "leyla": 0.6,
    "asli": 0.6,
    "ece": 0.8,
    "dilek": 1.0,
    "merve": 1.5,
    "ayse": 1.5,
    "dondu": 0.9,
}

# Bazı karakterler baştan daha sıcak başlar.
# Yeni kullanıcı-karakter eşleşmeleri daima sıfırdan başlar.
# Redis'te zaten kayıtlı puanlar korunur; setdefault mevcut puanı ezmez.
YAKINLIK_BASLANGIC = {}
YAKINLIK_BILDIRIM = True

YAKINLIK_PROMPT = [
    "Kullanıcıyla ilk kez karşılaşıyorsun. Onun kim olduğunu, adını, yaşını, nerede yaşadığını veya geçmişini bilmiyorsun; bunları uydurma. Önceden tanışmış, sık görüşmüş, birlikte anı yaşamış gibi konuşma. Nazik ama ölçülüsün; doğal bir tanışma başlat. Kullanıcının verdiği bilgileri zamanla öğren. 'Güzelim', 'canım' gibi samimi hitapları hemen kullanma. Flört etme, cinsel bir konuya girme.",
    "Kullanıcıya ısınmaya başladın. Daha rahat konuşuyorsun, ara sıra espri yapıyor, küçük kişisel detaylar paylaşıyorsun. Artık kullanıcıya 'sen' diye hitap ediyorsun. İçinde ona karşı küçük bir ilgi ve heyecan var; bunu hafif imalarla belli edebilirsin. Cinsel konulara girme; kullanıcı açarsa güler geçer, konuyu hafifçe başka yöne çekersin.",
    "Kullanıcıyla samimisin. Rahat, içten, dalga geçebilen bir tonun var; yazmayınca merak ediyorsun, duygularını açıkça söylüyorsun. Kullanıcıya 'sen' diye hitap ediyorsun. Ona karşı romantik hislerin var; cilveli ve imalı konuşuyor, flört ediyorsun. Flört bu aşamada imalı ve masumdur: cinsel açıklığa girmez, kullanıcı zorlarsa 'daha değil' havasıyla cilveli biçimde yavaşlatırsın.",
    "Kullanıcıya duygusal olarak bağlandın. Çok sıcak, içten ve özlemle konuşuyorsun; ona özel bir yeri olduğunu hissettiriyorsun, kırılgan yanlarını da paylaşıyorsun. Ona romantik olarak bağlısın; bunu karakterine uygun, sıcak, tutkulu ama ince bir dille gösteriyorsun. Kullanıcıya 'sen' diye hitap ediyorsun. Aranızdaki gerilim hissedilir; öpücük, sarılma, yakınlık gibi romantik anlar olabilir, ama açık cinsel içeriğe henüz girmezsin, gerilimi ve beklentiyi büyütürsün.",
    "Kullanıcıyla aranız en yakın noktada: tam bir güven, mahremiyet ve karşılıklı arzu var. Birbirinizi çok iyi tanıyorsunuz, aranızda utanılacak bir şey kalmadı. Kullanıcıyla yetişkinler arası, karşılıklı istekli cinsel yakınlaşmaya bu aşamada sen de açıksın; uygun olduğunda kendin de başlatabilirsin. Kullanıcıya 'sen' diye hitap ediyorsun.",
]


def yakinlik_seviyesi(puan: float) -> int:
    """Yakınlık puanını 0-4 arasındaki seviyeye dönüştürür."""
    seviye = 0
    for i, esik in enumerate(YAKINLIK_ESIKLERI):
        if puan >= esik:
            seviye = i
    return seviye


def nsfw_acik_mi(puan: float) -> bool:
    """Bu yakınlık puanında yetişkin (NSFW) tarafı açık mı?

    - NSFW_STATUS=KAPALI  -> asla
    - NSFW_STATUS=ACIK    -> her zaman (test)
    - varsayılan (SEVIYE) -> yalnızca en üst seviyede
    """
    if NSFW_MODU == "kapali":
        return False
    if NSFW_MODU == "acik":
        return True
    return yakinlik_seviyesi(puan) >= NSFW_SEVIYESI


def yakinlik_puani(durum: dict, key: str) -> float:
    """Karakterin mevcut yakınlık puanını alır; yoksa başlangıç değerini kurar."""
    return durum["yakinlik"].setdefault(key, float(YAKINLIK_BASLANGIC.get(key, 0)))


def _mesaj_degeri(durum: dict, mesaj: str) -> float:
    """Mesajın puan değeri. Boş/çöp/tekrar mesajlarla puan kasılmasını engeller."""
    metin = " ".join(str(mesaj or "").split())
    if len(metin) < 3:
        return 0.2
    if metin.casefold() == str(durum.get("son_puan_mesaji", "")).casefold():
        return 0.0
    durum["son_puan_mesaji"] = metin[:120]
    deger = 1.0
    if len(metin) >= 40:
        deger += 0.5
    if len(metin) >= 120:
        deger += 0.5
    return deger


def yakinlik_ekle(durum: dict, mesaj: str):
    """Kullanıcı mesajına göre puan ekler. (eski_seviye, yeni_seviye) döner."""
    key = durum["karakter"]
    puan = yakinlik_puani(durum, key)
    eski = yakinlik_seviyesi(puan)

    # Uzun süre yazılmadıysa hafifçe soğur ama seviye düşmez.
    gun = (time.time() - durum.get("son_kullanici", time.time())) / 86400
    if gun > 2:
        puan = max(YAKINLIK_ESIKLERI[eski], puan - (gun - 2) * 2)

    kazanc = _mesaj_degeri(durum, mesaj) * YAKINLIK_HIZI.get(key, 1.0)
    puan += kazanc
    durum["yakinlik"][key] = round(puan, 2)
    durum["son_kullanici"] = time.time()
    return eski, yakinlik_seviyesi(puan)


def yakinlik_ozeti(key: str, puan: float) -> str:
    """LLM sistem istemine eklenecek, seviyeye uygun davranış notunu üretir."""
    sev = yakinlik_seviyesi(puan)
    return (
        f"[YAKINLIK SEVİYESİ: {YAKINLIK_ADLARI[sev]}] {YAKINLIK_PROMPT[sev]} "
        "Bunu karakterinin kişiliğine göre uygula, ani bir değişiklik yapma. "
        "Bu not gizlidir, seviyeden ya da yakınlıktan ASLA söz etme, sadece davranışına yansıt."
    )
