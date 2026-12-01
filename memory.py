"""Laila sohbet hafızası, kullanıcı profili, uzun süreli anılar ve günlük kayıtları.

Telegram akışı main.py'de kalır. Bu modül:
- Karakter başına ayrı kısa sohbet geçmişi tutar.
- Kullanıcı profilini karakterlerden bağımsız saklar.
- Karaktere özel uzun süreli anıları ve günlük kayıtlarını yönetir.
- Upstash Redis üzerinden kullanıcı durumunu kalıcılaştırır.

Mevcut main.py ile geriye dönük uyumluluk için eski fonksiyon adları korunmuştur.
"""

import asyncio
import json
import logging
import re
import time
import urllib.request
from datetime import datetime, timezone
from typing import Any

from config import (
    DB_AKTIF,
    DB_ANAHTAR_ONEK,
    HAFIZA_LIMITI,
    UPSTASH_TOKEN,
    UPSTASH_URL,
)

kullanici_durumu: dict[int, dict] = {}

# Her karakter için tutulabilecek uzun süreli anı sayısı.
UZUN_HAFIZA_LIMITI = 100
GUNLUK_LIMITI = 100
PROFIL_BILGI_LIMITI = 30
OZET_MAX_KARAKTER = 900   # kayan sohbet özetinin azami uzunluğu
REDIS_TIMEOUT = 15


def redis_komut(*args):
    """Upstash Redis REST üzerinden tek komut çalıştırır."""
    if not UPSTASH_URL or not UPSTASH_TOKEN:
        raise RuntimeError("Upstash URL veya token ayarlanmamış.")

    req = urllib.request.Request(
        UPSTASH_URL,
        data=json.dumps(list(args), ensure_ascii=False).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {UPSTASH_TOKEN}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=REDIS_TIMEOUT) as response:
        cevap = json.loads(response.read().decode("utf-8"))

    if isinstance(cevap, dict) and cevap.get("error"):
        raise RuntimeError(cevap["error"])
    return cevap.get("result") if isinstance(cevap, dict) else cevap


def durumlari_yukle_sync(durum_tamamla_fn) -> dict:
    """Redis kullanıcı durumlarını SCAN ile yükler; eski kayıtları tamamlar."""
    if not DB_AKTIF:
        return {}

    sonuc: dict[int, dict] = {}
    cursor = "0"
    onek = f"{DB_ANAHTAR_ONEK}*"

    try:
        while True:
            cevap = redis_komut("SCAN", cursor, "MATCH", onek, "COUNT", 100)
            if not isinstance(cevap, (list, tuple)) or len(cevap) != 2:
                logging.error("Redis SCAN beklenmeyen cevap döndürdü.")
                break

            cursor, anahtarlar = str(cevap[0]), cevap[1] or []
            for anahtar in anahtarlar:
                try:
                    veri = redis_komut("GET", anahtar)
                    if not veri:
                        continue
                    user_id = int(str(anahtar).rsplit(":", 1)[-1])
                    durum = json.loads(veri)
                    if isinstance(durum, dict):
                        sonuc[user_id] = durum_tamamla_fn(durum)
                except Exception:
                    logging.exception("Kullanıcı hafızası yüklenemedi: %s", anahtar)

            if cursor == "0":
                break
    except Exception:
        logging.exception("Redis hafızaları yüklenirken hata oluştu.")

    return sonuc


async def durum_kaydet(user_id: int):
    """Kullanıcının güncel durumunu Redis'e kaydeder."""
    if not DB_AKTIF:
        return

    durum = kullanici_durumu.get(user_id)
    if not isinstance(durum, dict):
        return

    try:
        veri = json.dumps(durum, ensure_ascii=False, separators=(",", ":"))
        await asyncio.to_thread(
            redis_komut, "SET", f"{DB_ANAHTAR_ONEK}{user_id}", veri
        )
    except Exception:
        logging.exception("Hafıza kaydedilemedi (user_id=%s).", user_id)


def hafiza_al(durum: dict) -> list:
    """Seçili karakterin ayrı kısa sohbet geçmişini döndürür."""
    hafizalar = durum.setdefault("hafizalar", {})
    if not isinstance(hafizalar, dict):
        hafizalar = {}
        durum["hafizalar"] = hafizalar

    karakter = str(durum.get("karakter") or "leyla")
    gecmis = hafizalar.setdefault(karakter, [])
    if not isinstance(gecmis, list):
        gecmis = []
        hafizalar[karakter] = gecmis
    return gecmis


def hafiza_kaydi(dusunce: str, cevap: str) -> str:
    """Geriye dönük uyumluluk: sohbet geçmişine gönderilen cevabı döndürür."""
    return str(cevap or "")


def hafizayi_kirp(hafiza: list, durum: dict | None = None):
    """Kısa sohbet geçmişini sınırda tutar; taşan eski mesajlar SİLİNMEZ, kayan özete işlenir.

    durum verilirse, kırpılan mesajlardan kısa bir özet satırı üretilip karakterin kayan
    sohbet özetine eklenir (LLM çağrısı gerekmez). Böylece model çağrısı başarısız olsa bile
    eski konuşmaların izi kalır.
    """
    try:
        limit = max(2, int(HAFIZA_LIMITI))
    except (TypeError, ValueError):
        limit = 40

    if len(hafiza) > limit:
        tasan = hafiza[:-limit]
        del hafiza[:-limit]
        if durum is not None:
            try:
                _tasani_ozete_isle(durum, tasan)
            except Exception:
                logging.exception("Taşan mesajlar özete işlenemedi.")


def konusma_ozeti_al(durum: dict, karakter: str | None = None) -> str:
    """Karakterle olan eski konuşmaların kayan özetini döndürür."""
    karakter = _karakter_anahtari(durum, karakter)
    alan = durum.setdefault("konusma_ozeti", {})
    if not isinstance(alan, dict):
        alan = durum["konusma_ozeti"] = {}
    return str(alan.get(karakter, "") or "")


def konusma_ozeti_yaz(durum: dict, metin: str, karakter: str | None = None) -> None:
    """Kayan özeti yazar; azami uzunluğu aşarsa en eski kısmı atar."""
    karakter = _karakter_anahtari(durum, karakter)
    alan = durum.setdefault("konusma_ozeti", {})
    if not isinstance(alan, dict):
        alan = durum["konusma_ozeti"] = {}
    metin = " ".join(str(metin or "").split())
    if len(metin) > OZET_MAX_KARAKTER:
        kesik = metin[-OZET_MAX_KARAKTER:]
        ilk_bosluk = kesik.find(" ")
        metin = "…" + (kesik[ilk_bosluk:].strip() if 0 <= ilk_bosluk < 60 else kesik)
    alan[karakter] = metin


def _tasani_ozete_isle(durum: dict, tasan: list) -> None:
    """Hafızadan çıkan mesajlardan kullanıcının söylediği anlamlı cümleleri kısa notlarla özete ekler."""
    notlar = []
    for m in tasan:
        if not isinstance(m, dict) or m.get("role") != "user":
            continue
        metin = " ".join(str(m.get("content", "")).split())
        if len(metin) < 25 or metin.startswith("("):
            continue
        notlar.append(metin[:110].rstrip(" ,.;") + ("…" if len(metin) > 110 else ""))
    if not notlar:
        return
    onceki = konusma_ozeti_al(durum)
    eklenecek = "Eskiden kullanıcı şunları söylemişti: " + " / ".join(notlar[-4:]) + ". "
    konusma_ozeti_yaz(durum, (onceki + " " + eklenecek).strip())


def kullanici_profili_al(durum: dict) -> dict:
    """Kullanıcının açıkça söylediği, hassas olmayan bilgileri döndürür."""
    profil = durum.setdefault("kullanici_profili", {})
    if not isinstance(profil, dict):
        profil = {}
        durum["kullanici_profili"] = profil

    profil.setdefault("ad", "")
    profil.setdefault("yas", None)
    profil.setdefault("bilgiler", [])
    if not isinstance(profil["bilgiler"], list):
        profil["bilgiler"] = []
    return profil


def kullanici_bilgisi_ogren(durum: dict, mesaj: str):
    """Açık öz tanıtım ve düşük hassasiyetli tercihleri kaydeder; tahmin etmez."""
    profil = kullanici_profili_al(durum)
    metin = str(mesaj or "").strip()
    if not metin:
        return profil

    # İsim yalnızca açık tanıtım kalıplarıyla alınır; "ben mutluyum" ad sayılmaz.
    ad_eslesme = re.search(
        r"\b(?:benim adım|adım|ismim)\s+"
        r"([A-ZÇĞİÖŞÜ][a-zçğıöşü]+(?:\s+[A-ZÇĞİÖŞÜ][a-zçğıöşü]+)?)\b",
        metin,
        re.IGNORECASE,
    )
    if ad_eslesme:
        aday = ad_eslesme.group(1).strip()
        if aday.casefold() not in {
            "iyiyim", "bilmiyorum", "buradayım", "geldim", "sadece",
            "mutluyum", "üzgünüm",
        }:
            profil["ad"] = aday

    yas_eslesme = re.search(
        r"\b(?:ben\s+)?(\d{1,2})\s+yaş(?:ındayım|indayım|ındayim|im)?\b"
        r"|\byaşım\s+(\d{1,2})\b",
        metin,
        re.IGNORECASE,
    )
    if yas_eslesme:
        sayi = next((x for x in yas_eslesme.groups() if x), None)
        if sayi:
            yas = int(sayi)
            if 18 <= yas <= 100:
                profil["yas"] = yas

    # Meslek, yaşadığı yer, evcil hayvan gibi açıkça söylenen, düşük hassasiyetli bilgiler.
    ek_kaliplar = (
        (r"(?i:\b(?:bir\s+)?([\wçğıöşü]+(?:\s+[\wçğıöşü]+)?)\s+olarak\s+çalışıyorum\b)", "Mesleği/işi: {}"),
        (r"\b([A-ZÇĞİÖŞÜ][a-zçğıöşü]+)['’]?(?i:da|de|ta|te)\s+(?i:yaşıyorum|oturuyorum|kalıyorum)\b", "Yaşadığı yer: {}"),
        (r"(?i:\b(?:kedimin|köpeğimin|kedimizin)\s+adı)\s+([A-ZÇĞİÖŞÜ][\wçğıöşü]+)", "Evcil hayvanının adı: {}"),
        (r"(?i:\bdoğum günüm)\s+([^.!?\n]{3,30})", "Doğum günü: {}"),
        (r"(?i:\b(?:mesleğim|işim))\s+([^.!?\n]{3,40})", "Mesleği/işi: {}"),
    )
    gereksiz_basi = {"ve", "ben", "bir", "şu", "an", "şimdi", "de", "da", "hem", "ama"}
    if not any(t in metin.casefold() for t in ("şifre", "sifre", "parola", "tc kimlik", "adresim")):
        for kalip, sablon in ek_kaliplar:
            m = re.search(kalip, metin)
            if not m:
                continue
            kelimeler = m.group(1).split()
            while kelimeler and kelimeler[0].casefold() in gereksiz_basi:
                kelimeler.pop(0)
            deger = " ".join(kelimeler).strip(" ,;:-")
            if not deger:
                continue
            bilgi = sablon.format(deger)
            bilgiler = profil["bilgiler"]
            if not any(str(k).casefold() == bilgi.casefold() for k in bilgiler):
                bilgiler.append(bilgi)
                del bilgiler[:-PROFIL_BILGI_LIMITI]

    hassas = (
        "şifre", "sifre", "parola", "tc kimlik", "kimlik numarası",
        "telefon numaram", "adresim", "maaşım", "maasim", "borcum",
        "kredi kartı", "kredi kartim", "hastalığım", "hastaligim",
        "ilaçlarım", "ilaclarim", "teşhis", "teshis", "depresyon",
        "intihar", "cinsel", "siyasi görüş", "siyasi gorus",
    )

    if not any(terim in metin.casefold() for terim in hassas):
        kaliplar = (
            r"(?:en sevdiğim|en sevdigim|favorim)\s+([^.!?\n]{2,60})",
            r"(?:hobim|ilgi alanım|ilgi alanlarım)\s+(?:ise\s+)?([^.!?\n]{2,60})",
            r"([\wçğıöşüÇĞİÖŞÜ'’-]+(?:\s+[\wçğıöşüÇĞİÖŞÜ'’-]+){0,5}?)"
            r"\s+(?:çok\s+)?(?:seviyorum|severim|tercih ederim|tercih ediyorum)\b",
        )
        for kalip in kaliplar:
            eslesme = re.search(kalip, metin, re.IGNORECASE)
            if not eslesme:
                continue
            bilgi = " ".join(eslesme.group(1).split()).strip(" \t,;:-")
            if not bilgi or bilgi.casefold() in {
                "seni", "onu", "bunu", "kendimi", "çok",
            }:
                continue
            bilgiler = profil["bilgiler"]
            if not any(str(k).casefold() == bilgi.casefold() for k in bilgiler):
                bilgiler.append(bilgi)
                del bilgiler[:-PROFIL_BILGI_LIMITI]
            break

    return profil


def kullanici_profili_prompt(durum: dict, telegram_adi: str = "") -> str:
    """Modele doğrulanmış kullanıcı bilgisini ve bilinmeyenleri bildirir."""
    profil = kullanici_profili_al(durum)
    ad = profil.get("ad") or "henüz öğrenilmedi"
    yas = profil.get("yas") or "henüz öğrenilmedi"
    bilgiler = profil.get("bilgiler", [])
    gorunen_ad = str(telegram_adi or "").strip() or "yok"
    bilinenler = "; ".join(str(x) for x in bilgiler[-PROFIL_BILGI_LIMITI:]) or "henüz öğrenilmedi"

    return (
        "[KULLANICI PROFİLİ — GERÇEK BİLGİLER]\n"
        f"Kullanıcının açıkça söylediği tercih ettiği ad: {ad}. Yaş: {yas}. "
        f"Açıkça belirttiği ilgi ve tercihler: {bilinenler}. "
        f"Telegram görünen adı: {gorunen_ad} (tercih edilen ad olduğu varsayılmaz).\n"
        "Henüz öğrenilmedi yazan alanlarda tahmin yürütme. Kullanıcının düzeltmesini "
        "esas al. Hatırlanan tercihleri yalnızca konuya uyduğunda doğal biçimde kullan; "
        "liste gibi sayma ve aynı bilgiyi tekrar tekrar sorma."
    )


def _karakter_anahtari(durum: dict, karakter: str | None = None) -> str:
    return str(karakter or durum.get("karakter") or "leyla")


def uzun_hafiza_al(durum: dict, karakter: str | None = None) -> list:
    """Karaktere özel uzun süreli anı listesini döndürür."""
    karakter = _karakter_anahtari(durum, karakter)
    alan = durum.setdefault("uzun_hafiza", {})
    if not isinstance(alan, dict):
        alan = {}
        durum["uzun_hafiza"] = alan
    kayitlar = alan.setdefault(karakter, [])
    if not isinstance(kayitlar, list):
        kayitlar = []
        alan[karakter] = kayitlar
    return kayitlar


def uzun_hafiza_ekle(
    durum: dict,
    icerik: str,
    karakter: str | None = None,
    tur: str = "olay",
    kaynak: str = "sohbet",
    limit: int = UZUN_HAFIZA_LIMITI,
) -> bool:
    """Tekrarlı kayıtları azaltarak karakterin uzun süreli hafızasına not ekler."""
    icerik = " ".join(str(icerik or "").split()).strip()
    if len(icerik) < 4:
        return False

    kayitlar = uzun_hafiza_al(durum, karakter)
    norm = icerik.casefold()
    if any(
        isinstance(k, dict)
        and str(k.get("icerik", "")).casefold() == norm
        for k in kayitlar[-30:]
    ):
        return False

    kayitlar.append({
        "zaman": datetime.now(timezone.utc).astimezone().isoformat(),
        "tur": str(tur or "olay")[:30],
        "kaynak": str(kaynak or "sohbet")[:30],
        "icerik": icerik[:500],
    })
    del kayitlar[:-max(1, int(limit))]
    return True


def uzun_hafiza_prompt(durum: dict, karakter: str | None = None, limit: int = 12) -> str:
    """Modele seçili karakterin en yeni uzun süreli anılarını verir."""
    kayitlar = uzun_hafiza_al(durum, karakter)
    secilen = [
        k for k in kayitlar[-max(1, limit):]
        if isinstance(k, dict) and k.get("icerik")
    ]
    if not secilen:
        return ""

    satirlar = ["[KARAKTERİN UZUN SÜRELİ HAFIZASI]"]
    for kayit in secilen:
        zaman = str(kayit.get("zaman", ""))[:16]
        tur = str(kayit.get("tur", "olay"))
        satirlar.append(f"- ({tur}, {zaman}) {kayit['icerik']}")
    satirlar.append(
        "Bu kayıtları geçmişte yaşanmış bilgiler olarak değerlendir. "
        "Kayıtlarda olmayan ayrıntıları uydurma; uygun olduğunda doğal biçimde hatırla."
    )
    return "\n".join(satirlar)


def gunluk_al(durum: dict, karakter: str | None = None) -> list:
    """Bir karakterin günlük kayıt listesini döndürür."""
    karakter = _karakter_anahtari(durum, karakter)
    gunluk = durum.setdefault("gunluk", {})
    if not isinstance(gunluk, dict):
        gunluk = {}
        durum["gunluk"] = gunluk
    kayitlar = gunluk.setdefault(karakter, [])
    if not isinstance(kayitlar, list):
        kayitlar = []
        gunluk[karakter] = kayitlar
    return kayitlar


def gunluk_ekle(
    durum: dict,
    icerik: str,
    karakter: str | None = None,
    limit: int = GUNLUK_LIMITI,
):
    """Karakter günlüğüne zaman damgalı not ekler; aynı notu aynı gün tekrarlamaz."""
    icerik = " ".join(str(icerik or "").split()).strip()
    if not icerik:
        return False

    kayitlar = gunluk_al(durum, karakter)
    bugun = datetime.now().astimezone().date().isoformat()
    if any(
        isinstance(k, dict)
        and str(k.get("zaman", "")).startswith(bugun)
        and str(k.get("icerik", "")).casefold() == icerik.casefold()
        for k in kayitlar[-20:]
    ):
        return False

    kayitlar.append({
        "zaman": datetime.now().astimezone().isoformat(),
        "icerik": icerik[:500],
    })
    del kayitlar[:-max(1, int(limit))]
    return True


def gunluk_prompt(durum: dict, karakter: str | None = None, limit: int = 8) -> str:
    """Son günlük kayıtlarını modele bağlam olarak verir."""
    kayitlar = gunluk_al(durum, karakter)
    secilen = [k for k in kayitlar[-max(1, limit):] if isinstance(k, dict) and k.get("icerik")]
    if not secilen:
        return ""
    return "[SON GÜNLÜK KAYITLARI]\n" + "\n".join(
        f"- {str(k.get('zaman', ''))[:16]}: {k['icerik']}"
        for k in secilen
    )




def sahne_olayi_ekle(
    durum: dict,
    karakter: str,
    kullanici_mesaji: str,
    karakter_yaniti: str,
    limit: int = 5,
) -> bool:
    """Seçili karakterin son sahne etkileşimlerini ayrı bir listede tutar."""
    karakter = _karakter_anahtari(durum, karakter)
    kullanici_mesaji = " ".join(str(kullanici_mesaji or "").split()).strip()
    karakter_yaniti = " ".join(str(karakter_yaniti or "").split()).strip()
    if not kullanici_mesaji and not karakter_yaniti:
        return False

    olaylar = durum.setdefault("sahne_olaylari", {})
    if not isinstance(olaylar, dict):
        olaylar = {}
        durum["sahne_olaylari"] = olaylar

    kayitlar = olaylar.get(karakter)
    if not isinstance(kayitlar, list):
        kayitlar = []
        olaylar[karakter] = kayitlar

    kayitlar.append({
        "zaman": datetime.now(timezone.utc).astimezone().isoformat(),
        "kullanici": kullanici_mesaji[:500],
        "karakter": karakter_yaniti[:700],
    })
    del kayitlar[:-max(1, int(limit))]
    return True


def sahne_olaylari_prompt(durum: dict, karakter: str, limit: int = 5) -> str:
    """Son sahne etkileşimlerini yalnızca ilgili karakter için prompt'a ekler."""
    olaylar = durum.get("sahne_olaylari", {})
    if not isinstance(olaylar, dict):
        return ""

    kayitlar = olaylar.get(_karakter_anahtari(durum, karakter), [])
    if not isinstance(kayitlar, list):
        return ""

    secilenler = [
        kayit for kayit in kayitlar[-max(1, int(limit)):]
        if isinstance(kayit, dict)
        and (kayit.get("kullanici") or kayit.get("karakter"))
    ]
    if not secilenler:
        return ""

    satirlar = []
    for kayit in secilenler:
        kullanici = str(kayit.get("kullanici", "")).strip()[:350]
        yanit = str(kayit.get("karakter", "")).strip()[:450]
        satirlar.append(f"Kullanıcı: {kullanici}\nKarakter: {yanit}")

    return (
        "[SON SAHNE ETKİLEŞİMLERİ — kronolojik bağlam]\n"
        + "\n".join(satirlar)
        + "\nBu kayıtları olmuş olaylar olarak kabul et; aynı olayları tekrar yaşatma "
          "ve daha yeni konuşma açıkça değiştirmedikçe sahne sürekliliğini koru."
    )

def karakter_hafizasini_temizle(durum: dict, karakter: str | None = None) -> None:
    """Yalnızca belirtilen karakterin hafızasını ve ilişki ilerlemesini sıfırlar."""
    karakter = _karakter_anahtari(durum, karakter)
    liste_alanlari = {
        "hafizalar", "uzun_hafiza", "gunluk", "sahne_olaylari", "son_olaylar",
    }
    metin_alanlari = {"sahneler", "sahne_hafizasi"}
    karakter_alanlari = (
        "hafizalar", "uzun_hafiza", "gunluk", "sahneler", "sahne_hafizasi",
        "sahne_olaylari", "son_olaylar", "tanismalar", "yakinlik", "iliski",
        "duygular", "karakter_sirlari", "dunya", "yan_karakterler",
        "seviye_foto_gonderildi", "yan_aktif", "ozet_sayaci", "konusma_ozeti",
    )
    for alan_adi in karakter_alanlari:
        alan = durum.setdefault(alan_adi, {})
        if not isinstance(alan, dict):
            alan = {}
            durum[alan_adi] = alan
        if alan_adi in liste_alanlari:
            alan[karakter] = []
        elif alan_adi in metin_alanlari:
            alan.pop(karakter, None)
        else:
            alan.pop(karakter, None)


def tum_hafizayi_temizle(durum: dict) -> None:
    """Tüm karakter hafızalarını, profili ve ilişki ilerlemesini sıfırlar.

    Seçili karakter, Telegram sohbeti ve kullanıcının görünüm/stil tercihi korunur.
    """
    sifir_liste_alanlari = (
        "hafizalar", "uzun_hafiza", "gunluk", "tanismalar", "yakinlik",
        "iliski", "duygular", "karakter_sirlari", "dunya", "yan_karakterler",
        "son_olaylar", "sahneler", "sahne_hafizasi", "sahne_olaylari",
        "seviye_foto_gonderildi", "yan_aktif", "ozet_sayaci", "konusma_ozeti",
    )
    for alan_adi in sifir_liste_alanlari:
        durum[alan_adi] = {}

    durum["kullanici_profili"] = {"ad": "", "yas": None, "bilgiler": []}
    durum["son_kullanici_ts"] = None
    durum["cevapsiz"] = 0
    durum["son_kullanici"] = time.time()
    durum["son_etkilesim"] = time.time()
    durum["son_proaktif_foto"] = 0
    durum["proaktif_foto_gun"] = ""
    durum["proaktif_foto_sayi"] = 0
    durum["proaktif_gun"] = ""
    durum["proaktif_sayi"] = 0

def hafiza_istatistigi(durum: dict) -> dict:
    """Hafızanın boyutunu ve karakter bazında kayıt sayılarını raporlar."""
    kisa = durum.get("hafizalar", {})
    uzun = durum.get("uzun_hafiza", {})
    gunluk = durum.get("gunluk", {})
    return {
        "kisa_hafiza": {
            str(k): len(v) for k, v in kisa.items()
            if isinstance(kisa, dict) and isinstance(v, list)
        } if isinstance(kisa, dict) else {},
        "uzun_hafiza": {
            str(k): len(v) for k, v in uzun.items()
            if isinstance(uzun, dict) and isinstance(v, list)
        } if isinstance(uzun, dict) else {},
        "gunluk": {
            str(k): len(v) for k, v in gunluk.items()
            if isinstance(gunluk, dict) and isinstance(v, list)
        } if isinstance(gunluk, dict) else {},
    }



# ---------------------------------------------------------------------------
# Otomatik uzun süreli hafıza: eski mesajlar kırpılmadan önce kısa notlara özetlenir.
# ---------------------------------------------------------------------------
OZET_TUR_ARALIGI = 5      # her 5 kullanıcı mesajında bir özet çıkar
OZET_PENCERE = 20         # özetlenecek son mesaj sayısı (user+assistant)


def ozet_gerekli_mi(durum: dict, karakter: str | None = None) -> bool:
    """Karakter için sayaç OZET_TUR_ARALIGI kullanıcı turuna ulaştıysa True döner (sayacı artırır)."""
    karakter = _karakter_anahtari(durum, karakter)
    sayaclar = durum.setdefault("ozet_sayaci", {})
    if not isinstance(sayaclar, dict):
        sayaclar = durum["ozet_sayaci"] = {}
    sayaclar[karakter] = int(sayaclar.get(karakter, 0)) + 1
    if sayaclar[karakter] >= OZET_TUR_ARALIGI:
        sayaclar[karakter] = 0
        return True
    return False


def ozet_mesajlari(hafiza: list, karakter_adi: str, onceki_ozet: str = "") -> list:
    """Özet için LLM'e gidecek mesaj listesini hazırlar (kalıcı bilgiler + kayan özet)."""
    satirlar = []
    for m in hafiza[-OZET_PENCERE:]:
        if not isinstance(m, dict):
            continue
        kim = "Kullanıcı" if m.get("role") == "user" else karakter_adi
        satirlar.append(f"{kim}: {str(m.get('content', ''))[:400]}")
    konusma = "\n".join(satirlar)
    kullanici = (f"ÖNCEKİ ÖZET: {onceki_ozet}\n\n" if onceki_ozet else "") + "SOHBET:\n" + konusma
    return [
        {"role": "system", "content": (
            "Sen bir not alma yardımcısısın. Aşağıdaki sohbetten iki şey çıkar.\n"
            "1) KALICI: ileride hatırlanması gereken kalıcı bilgiler (kullanıcının söylediği kişiler, planlar, tercihler, "
            "yaşanan önemli olaylar, verilen sözler, karakterle ilişkideki gelişmeler). En fazla 4 madde; her madde '- ' ile "
            "başlayan tek kısa Türkçe cümle olsun.\n"
            "2) OZET: sohbetin şimdiye kadarki akışını (varsa ÖNCEKİ ÖZET ile birleştirerek) en fazla 3 kısa cümlelik tek paragraf yap.\n"
            "Biçim:\nKALICI:\n- ...\nOZET: ...\n"
            "Sohbette olmayan bir şeyi uydurma. Kalıcı bilgi yoksa 'KALICI: YOK' yaz. Başka açıklama ekleme."
        )},
        {"role": "user", "content": kullanici},
    ]


def ozet_notlarini_isle(durum: dict, ham: str, karakter: str | None = None) -> int:
    """Özet çıktısını işler: kalıcı maddeleri uzun hafızaya, OZET kısmını kayan özete yazar.

    Eklenen/güncellenen kayıt sayısını döndürür (0 ise kaydetmeye gerek yok).
    """
    ham = str(ham or "").strip()
    if not ham:
        return 0

    ozet_eslesme = re.search(r"(?:^|\n)\s*(?:OZET|ÖZET)\s*:\s*(.+)$", ham, flags=re.S | re.I)
    ozet_metni = ""
    kalici_ham = ham
    if ozet_eslesme:
        ozet_metni = " ".join(ozet_eslesme.group(1).split())
        kalici_ham = ham[:ozet_eslesme.start()]
    kalici_ham = re.sub(r"^\s*KALICI\s*:\s*", "", kalici_ham.strip(), flags=re.I)

    sayi = 0
    if kalici_ham and not kalici_ham.upper().startswith("YOK"):
        for satir in kalici_ham.splitlines():
            satir = satir.strip().lstrip("-•*0123456789. ").strip()
            if 6 <= len(satir) <= 300 and not satir.upper().startswith("YOK"):
                if uzun_hafiza_ekle(durum, satir, karakter, tur="özet", kaynak="otomatik"):
                    sayi += 1
                if sayi >= 4:
                    break

    if 15 <= len(ozet_metni) <= 1200 and not ozet_metni.upper().startswith("YOK"):
        konusma_ozeti_yaz(durum, ozet_metni, karakter)
        sayi += 1
    return sayi


def hafiza_baglami(durum: dict, karakter: str | None = None) -> str:
    """Geriye dönük uyumluluk: uzun süreli anılar + günlük kayıtlarını tek blokta verir."""
    parcalar = [uzun_hafiza_prompt(durum, karakter, limit=8), gunluk_prompt(durum, karakter, limit=3)]
    return "\n\n".join(p for p in parcalar if p)


def hafiza_blogu(durum: dict, karakter: str | None = None, max_karakter: int = 1400) -> str:
    """KORUNAN hafıza bloğu: eski sohbetin kayan özeti + kalıcı anılar + son günlük.

    ai.llm_cevap bu bloğu prompt kısaltmasından sonra ekler; bağlam daralsa bile atılmaz.
    Bütçeye sığmak için önce en eski anılardan vazgeçilir.
    """
    ozet = konusma_ozeti_al(durum, karakter)
    kayitlar = [
        k for k in uzun_hafiza_al(durum, karakter)
        if isinstance(k, dict) and k.get("icerik")
    ]
    gunluk = [k for k in gunluk_al(durum, karakter) if isinstance(k, dict) and k.get("icerik")]
    if not (ozet or kayitlar or gunluk):
        return ""

    baslik = "[HAFIZA — bunlar gerçekten yaşandı; doğal kullan, liste gibi sayma, olmayan ayrıntıyı uydurma]"
    parcalar = [baslik]
    kalan = max_karakter - len(baslik) - 4

    if ozet:
        ozet_satiri = "Eski sohbetin özeti: " + ozet
        ozet_satiri = ozet_satiri[: max(0, min(len(ozet_satiri), int(max_karakter * 0.45)))]
        parcalar.append(ozet_satiri)
        kalan -= len(ozet_satiri) + 1

    secilen = []
    gorulen = set()
    for k in reversed(kayitlar):  # en yeni anılar önce
        metin = " ".join(str(k["icerik"]).split())
        norm = metin.casefold()
        if norm in gorulen:
            continue
        gorulen.add(norm)
        satir = "- " + metin[:220]
        if kalan - len(satir) - 1 < 120 and secilen:  # günlüğe de yer bırak
            break
        if kalan - len(satir) - 1 < 0:
            break
        secilen.append(satir)
        kalan -= len(satir) + 1
    if secilen:
        parcalar.append("Kalıcı anılar:\n" + "\n".join(reversed(secilen)))

    if gunluk and kalan > 90:
        son = " ".join(str(gunluk[-1]["icerik"]).split())[: max(0, kalan - 25)]
        if son:
            parcalar.append("Son günlük notu: " + son)

    return "\n".join(parcalar)
