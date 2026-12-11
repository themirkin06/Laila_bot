"""Laila yaşayan dünya modülü.

Karakterlerin gün içindeki rutinlerini ve kullanıcı durumunda saklanan
mekân, yan karakter, sır ve son olay bağlamını yönetir.
"""
import random
import re
import time
from datetime import datetime, date

from config import TZ

HAYAT = {
    "leyla": {
        "sabah": ["sabah kahveni içip bir şiir kitabı okuyorsun", "balkondaki çiçeklerle ilgileniyorsun"],
        "gunduz": ["kitapçıda gezip yeni kitaplara bakıyorsun", "evde öğle yemeği hazırlıyorsun"],
        "aksam": ["çay demleyip eski bir roman okuyorsun", "bir komşunun yanında çay sohbetindesin"],
        "gece": ["yatmadan önce günlüğüne bir şeyler yazıyorsun", "uykun gelmiyor, pencere kenarında oturuyorsun"],
    },
    "merve": {
        "sabah": ["derse geç kalmışsın, koşuşturuyorsun", "uyanamadın, hâlâ yataktasın"],
        "gunduz": ["kampüste arkadaşlarınla kantindesin", "ödev yetiştirmeye çalışıyorsun"],
        "aksam": ["arkadaşlarınla dışarıdasın", "bir şeyler atıştırıp dizi izliyorsun"],
        "gece": ["telefonda geziniyorsun, uykun yok", "sınav için ders çalışıyorsun ama çok sıkıldın"],
    },
    "asli": {
        "sabah": ["ofise gidiyorsun, trafikte sıkışmışsın", "önemli bir toplantıya hazırlanıyorsun"],
        "gunduz": ["yoğun bir toplantıdan yeni çıktın", "masanda hızlıca öğle yemeği yiyorsun"],
        "aksam": ["işten yeni çıktın, yorgunsun", "spor salonundasın"],
        "gece": ["eve gelip bir bardak çay eşliğinde mail bakıyorsun", "bitmeyen bir raporla uğraşıyorsun"],
    },
    "dilek": {
        "sabah": ["okula gitmeden kahvaltı hazırlıyorsun", "servisle okula gidiyorsun"],
        "gunduz": ["teneffüste öğretmenler odasında çay içiyorsun", "sınıfta ders anlatıyorsun, kısa bir aran var"],
        "aksam": ["öğrencilerin defterlerini kontrol ediyorsun", "akşam yemeği pişiriyorsun"],
        "gece": ["kitap okuyup dinleniyorsun", "yarınki dersin hazırlığını yapıyorsun"],
    },
    "ece": {
        "sabah": ["geç uyandın, kahve içiyorsun", "kütüphaneye gidiyorsun"],
        "gunduz": ["bir kafede kitap okuyorsun", "doğum haritana bakıp bir şeyler yorumluyorsun"],
        "aksam": ["yürüyüşe çıkmışsın, müzik dinliyorsun", "bir arkadaşınla felsefe tartışıyorsun"],
        "gece": ["gece yarısı kitabın tam ortasındasın", "pencereden yıldızlara bakıp düşünüyorsun"],
    },
    "ayse": {
        "sabah": ["pazara gidiyorsun", "bahçeni suluyorsun"],
        "gunduz": ["yemek pişiriyorsun, evi güzel kokular sarmış", "komşun Fatma'yla çay içiyorsun"],
        "aksam": ["dizini izliyorsun", "komşularla kapı önünde sohbet ediyorsun"],
        "gece": ["sabah için hamur yoğuruyorsun", "televizyonun karşısında uyuklamaya başlamışsın"],
    },
}

HAYAT["dondu"] = {
    "sabah": ["sürü evinin avlusunda odun yarıyorsun", "ormanın kıyısında izleri okuyorsun"],
    "gunduz": ["sürünün gençlerine av eğitimi veriyorsun", "dere kenarında şifalı otlar topluyorsun"],
    "aksam": ["ocağın başında sürünün yaşlılarıyla sohbet ediyorsun", "tepede ayın doğmasını bekliyorsun"],
    "gece": ["dolunayı karşılamak için tepeye çıkmışsın", "orman gecesinde nöbet tutuyorsun"],
}

GUNLUK_OLAYLAR = [
    "bugün keyfin yerinde",
    "bugün biraz yorgunsun",
    "bugün canın sıkkın, sebepsiz bir huzursuzluk var",
    "bugün başın hafif ağrıyor",
    "bugün enerjin yüksek",
    "bugün biraz dalgınsın",
    "bugün çok güzel bir haber aldın ama henüz kimseye söylemedin",
    "bugün erkenden kalktın, sabahtan beri bir şeylerle uğraşıyorsun",
]


def zaman_dilimi(saat: int) -> str:
    if 6 <= saat < 11:
        return "sabah"
    if 11 <= saat < 17:
        return "gunduz"
    if 17 <= saat < 22:
        return "aksam"
    return "gece"


# Karakter başına rutin. Hafta içi/sonu saatleri ayrı tutulur.
# Aralıklar [başlangıç, bitiş) biçimindedir; gece yarısını aşan aralıklar desteklenir.
# "is" alanı okul, iş veya düzenli gündüz sorumluluğunu temsil eder.
RUTINLER = {
    "leyla": {"uyku": (23, 7), "is": (10, 18), "hafta_sonu_is": None, "hafta_sonu_uyku": (0, 8)},
    "merve": {"uyku": (1, 9), "is": (10, 17), "hafta_sonu_is": None, "hafta_sonu_uyku": (2, 10)},
    "asli": {"uyku": (23, 7), "is": (9, 18), "hafta_sonu_is": None, "hafta_sonu_uyku": (0, 8)},
    "dilek": {"uyku": (23, 6), "is": (8, 16), "hafta_sonu_is": None, "hafta_sonu_uyku": (0, 8)},
    "ece": {"uyku": (2, 10), "is": (11, 16), "hafta_sonu_is": None, "hafta_sonu_uyku": (3, 11)},
    "ayse": {"uyku": (22, 6), "is": (8, 13), "hafta_sonu_is": None, "hafta_sonu_uyku": (23, 7)},
    "dondu": {"uyku": (0, 6), "is": (8, 17), "hafta_sonu_is": (9, 12), "hafta_sonu_uyku": (1, 7)},
}

GUN_ADLARI = ("Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar")

# Sabit tarihli resmî günler. Değişken tarihli dinî bayramlar burada tahmin edilmez.
OZEL_GUNLER = {
    (1, 1): "Yılbaşı",
    (4, 23): "23 Nisan Ulusal Egemenlik ve Çocuk Bayramı",
    (5, 1): "Emek ve Dayanışma Günü",
    (5, 19): "19 Mayıs Atatürk'ü Anma, Gençlik ve Spor Bayramı",
    (7, 15): "15 Temmuz Demokrasi ve Millî Birlik Günü",
    (8, 30): "30 Ağustos Zafer Bayramı",
    (10, 29): "29 Ekim Cumhuriyet Bayramı",
}

MEVSIMLER = {
    12: "kış", 1: "kış", 2: "kış",
    3: "ilkbahar", 4: "ilkbahar", 5: "ilkbahar",
    6: "yaz", 7: "yaz", 8: "yaz",
    9: "sonbahar", 10: "sonbahar", 11: "sonbahar",
}

# Karakterlerin sosyal çevresi; yalnızca sohbet bağlamı olarak kullanılır.
SOSYAL_CEVRE = {
    "leyla": ["kitapçıya uğrayan eski bir müşteri", "komşusu Nermin", "kitapçıdan tanıdığı yayınevi temsilcisi"],
    "merve": ["kardeşi Efe", "üniversiteden yakın arkadaşı İdil", "kafeden iş arkadaşı"],
    "asli": ["iş arkadaşı Selin", "eski üniversite arkadaşı", "ekibinden bir yönetici"],
    "dilek": ["öğretmen arkadaşı Sevil", "annesi", "eski okulundan bir meslektaşı"],
    "ece": ["ev arkadaşı", "felsefe bölümünden arkadaşı Deniz", "plakçıda tanıştığı biri"],
    "ayse": ["kızı Elif", "komşusu Fatma", "eski iş arkadaşı"],
    "dondu": ["sürünün izcisi", "genç kurtlardan biri", "yaşlı şifacı"],
}

GUNLUK_DUNYA_OLAYLARI = {
    "leyla": ["kitapçıya beklenmedik bir müşteri uğradı", "eski bir tanıdıktan haber aldın", "kitapçıda küçük ama hoş bir aksilik yaşandı"],
    "merve": ["kampüste bir arkadaşınla uzun uzun konuştun", "Efe senden bir konuda yardım istedi", "kafede yoğun ama komik bir vardiya geçirdin"],
    "asli": ["iş yerinde beklenmedik bir gelişme oldu", "önemli bir işi tamamladın", "ekibinden biri senden fikir istedi"],
    "dilek": ["okulda küçük bir başarıya sevindin", "bir öğrencinin sözü gün boyu aklında kaldı", "annenle ilgili bir işle ilgilendin"],
    "ece": ["ilginç bir kitap veya müzik keşfettin", "arkadaşınla beklenmedik bir tartışmaya girdin", "aklında yeni bir fikir belirdi"],
    "ayse": ["Elif'ten haber aldın", "komşunla kapı önünde sohbete daldın", "mutfakta yeni bir tarif denedin"],
    "dondu": ["sınır bölgesinde yeni izler bulundu", "sürüden biri senden öğüt istedi", "orman beklenmedik derecede sessizdi"],
}


def _aralikta_mi(saat: int, aralik) -> bool:
    """Saatin [başlangıç, bitiş) aralığında olup olmadığını hesaplar."""
    if not aralik:
        return False
    bas, bit = aralik
    return (saat >= bas or saat < bit) if bas > bit else (bas <= saat < bit)


def takvim_bilgisi(simdi: datetime | None = None) -> dict:
    """Türkiye saatine göre tarih, hafta sonu, mevsim ve bilinen sabit özel günü döndürür."""
    simdi = (simdi or datetime.now(TZ)).astimezone(TZ)
    gun_no = simdi.weekday()
    return {
        "datetime": simdi,
        "tarih": simdi.date().isoformat(),
        "saat": simdi.strftime("%H:%M"),
        "gun": GUN_ADLARI[gun_no],
        "hafta_sonu": gun_no >= 5,
        "mevsim": MEVSIMLER[simdi.month],
        "ozel_gun": OZEL_GUNLER.get((simdi.month, simdi.day)),
    }


def karakter_durumu(karakter_key: str, simdi: datetime | None = None) -> dict:
    """Türkiye yerel saatiyle karakterin takvim ve günlük rutin durumunu verir."""
    simdi = (simdi or datetime.now(TZ)).astimezone(TZ)
    takvim = takvim_bilgisi(simdi)
    rutin = RUTINLER.get(karakter_key, {"uyku": (23, 7), "is": (9, 17)})
    hafta_sonu = takvim["hafta_sonu"]
    uyku_araligi = rutin.get("hafta_sonu_uyku") if hafta_sonu else None
    uyku_araligi = uyku_araligi or rutin.get("uyku", (23, 7))
    is_araligi = rutin.get("hafta_sonu_is") if hafta_sonu else rutin.get("is")
    uykuda = _aralikta_mi(simdi.hour, uyku_araligi)
    calisiyor = (not uykuda) and _aralikta_mi(simdi.hour, is_araligi)
    durum = "uyuyor" if uykuda else "çalışıyor/okulda" if calisiyor else "boş zamanında"
    return {
        **takvim,
        "durum": durum,
        "uykuda": uykuda,
        "calisiyor": calisiyor,
        "rutinde": rutin,
    }


def _aktivite_sec(karakter_key: str, bilgi: dict) -> str:
    """Uyku/iş/hafta sonu durumuyla çelişmeyen karakter aktivitesi seçer."""
    if bilgi["uykuda"]:
        return "uyuyorsun; mesajına hemen dönemeyebilirsin"
    if bilgi["calisiyor"]:
        if karakter_key == "dilek":
            return "okulda derslerin ve öğrencilerinle ilgileniyorsun"
        if karakter_key == "merve":
            return "derslerin veya yarı zamanlı işinle meşgulsün"
        if karakter_key == "asli":
            return "işte toplantıların ve sorumluluklarınla ilgileniyorsun"
        if karakter_key == "leyla":
            return "kitapçıdasın; gelen müşterilerle ve kitaplarla ilgileniyorsun"
        if karakter_key == "ayse":
            return "günün işlerini ve evle ilgili sorumluluklarını hallediyorsun"
        if karakter_key == "ece":
            return "ders, kütüphane veya okul işlerinle ilgileniyorsun"
        if karakter_key == "dondu":
            return "sürünün gündüz görevleriyle ilgileniyorsun"
    dilim = zaman_dilimi(bilgi["datetime"].hour)
    secenekler = HAYAT.get(karakter_key, {}).get(dilim) or ["günlük işlerinle ilgileniyorsun"]
    # Aynı tarih ve zaman diliminde aynı karakter için tutarlı aktivite.
    return random.Random(f"{bilgi['tarih']}-{dilim}-{karakter_key}-aktivite").choice(secenekler)


def dunya_zamanini_guncelle(durum: dict, karakter_key: str, simdi: datetime | None = None) -> dict:
    """Her yeni takvim gününde bir kez dünya olayı üretir; aynı gün tekrar çağrılınca çoğaltmaz."""
    simdi = (simdi or datetime.now(TZ)).astimezone(TZ)
    bilgi = karakter_durumu(karakter_key, simdi)
    alan = durum.setdefault("dunya_gunlugu", {})
    kayit = alan.setdefault(karakter_key, {})
    if not isinstance(kayit, dict):
        kayit = alan[karakter_key] = {}
    bugun = bilgi["tarih"]
    onceki = kayit.get("tarih")
    if onceki != bugun:
        olaylar = GUNLUK_DUNYA_OLAYLARI.get(karakter_key, ["günlük hayatında küçük bir gelişme yaşandı"])
        olay = random.Random(f"{bugun}-{karakter_key}-dunya-olayi").choice(olaylar)
        kayit.update({
            "tarih": bugun,
            "olay": olay,
            "mevsim": bilgi["mevsim"],
            "gun": bilgi["gun"],
            "hafta_sonu": bilgi["hafta_sonu"],
            "guncellendi": simdi.isoformat(),
        })
        dunya_olayi_ekle(durum, karakter_key, olay)
    return kayit


def hayat_ozeti(karakter_key: str, durum: dict | None = None) -> str:
    """Karakterin Türkiye saatine göre rutinini ve varsa o günün dünya olayını döndürür."""
    bilgi = karakter_durumu(karakter_key)
    simdi = bilgi["datetime"]
    aktivite = _aktivite_sec(karakter_key, bilgi)
    olay = ""
    if durum is not None:
        kayit = dunya_zamanini_guncelle(durum, karakter_key, simdi)
        olay = kayit.get("olay", "")
    etiketler = [
        f"{bilgi['tarih']} {bilgi['gun']} {bilgi['saat']} Türkiye saati",
        bilgi["durum"],
        f"mevsim: {bilgi['mevsim']}",
        "hafta sonu" if bilgi["hafta_sonu"] else "hafta içi",
    ]
    if bilgi["ozel_gun"]:
        etiketler.append(f"özel gün: {bilgi['ozel_gun']}")
    etiketler.append(aktivite)
    if olay:
        etiketler.append(f"bugünün gelişmesi: {olay}")
    return "[Günlük durum: " + "; ".join(etiketler) + ".]"


def dunya_olayi_ekle(durum: dict, karakter_key: str, olay: str, limit: int = 8) -> None:
    """Karakterin dünyasında gerçekleşen olayı en yeni kayıt olarak saklar."""
    alan = durum.setdefault("son_olaylar", {})
    liste = alan.setdefault(karakter_key, [])
    if not isinstance(liste, list):
        liste = alan[karakter_key] = []
    liste.append({"olay": str(olay), "zaman": datetime.now(TZ).isoformat()})
    del liste[:-max(1, int(limit))]


def yan_karakter_kaydet(durum: dict, karakter_key: str, ad: str, detay: str) -> None:
    """Bir karakterin dünyasına yan karakter bilgisi ekler veya günceller."""
    alan = durum.setdefault("yan_karakterler", {})
    karakterler = alan.setdefault(karakter_key, {})
    karakterler[str(ad)] = str(detay)


def karakter_sirri_kaydet(durum: dict, karakter_key: str, sir: str) -> None:
    """Karaktere ait henüz açığa çıkmamış bir sırrı kayıt altında tutar."""
    alan = durum.setdefault("karakter_sirlari", {})
    liste = alan.setdefault(karakter_key, [])
    if not isinstance(liste, list):
        liste = alan[karakter_key] = []
    if sir and sir not in liste:
        liste.append(str(sir))


def dunya_ozeti(durum: dict, karakter_key: str) -> str:
    """Kayıtlı dünya ayrıntılarını kısa bir süreklilik notu olarak verir."""
    bolumler = []

    def ekle(etiket: str, deger) -> None:
        metin = " ".join(str(deger).split())
        if metin:
            bolumler.append(f"{etiket}: {metin[:180]}")

    gunlukler = durum.get("dunya_gunlugu", {})
    if isinstance(gunlukler, dict):
        gunluk = gunlukler.get(karakter_key, {})
        if isinstance(gunluk, dict):
            if gunluk.get("olay"):
                ekle("Bugünün gelişmesi", gunluk.get("olay"))
            if gunluk.get("tarih"):
                ekle("Dünya günlüğü tarihi", gunluk.get("tarih"))

    sosyal = SOSYAL_CEVRE.get(karakter_key, [])
    if sosyal:
        ekle("Sosyal çevre", ", ".join(sosyal))

    dunya = durum.get("dunya", {})
    if isinstance(dunya, dict):
        veri = dunya.get(karakter_key, {})
        if isinstance(veri, dict):
            for alan, deger in veri.items():
                if deger not in (None, "", [], {}):
                    ekle(str(alan)[:50], deger)
        elif veri:
            ekle("Dünya", veri)

    yan_kayitlari = durum.get("yan_karakterler", {})
    yanlar = yan_kayitlari.get(karakter_key, {}) if isinstance(yan_kayitlari, dict) else {}
    if isinstance(yanlar, dict):
        for ad, detay in list(yanlar.items())[-8:]:
            ekle(f"Yan karakter {str(ad)[:50]}", detay)
    elif isinstance(yanlar, list):
        for detay in yanlar[-8:]:
            ekle("Yan karakter", detay)

    sir_kayitlari = durum.get("karakter_sirlari", {})
    sirlar = sir_kayitlari.get(karakter_key, []) if isinstance(sir_kayitlari, dict) else []
    if isinstance(sirlar, list):
        for sir in sirlar[-5:]:
            ekle("Kayıtlı sır", sir)
    elif sirlar:
        ekle("Kayıtlı sır", sirlar)

    olay_kayitlari = durum.get("son_olaylar", {})
    olaylar = olay_kayitlari.get(karakter_key, []) if isinstance(olay_kayitlari, dict) else []
    if isinstance(olaylar, list):
        for kayit in olaylar[-8:]:
            olay = kayit.get("olay") if isinstance(kayit, dict) else kayit
            if olay:
                ekle("Son olay", olay)

    if not bolumler:
        return ""
    # Eski veya büyük kayıtların sistem mesajını gereksiz büyütmesini engelle.
    return "[Dünya notları]\n" + "\n".join(bolumler[-16:])[:1800]


# ---------------------------------------------------------------------------
# Gerçek zaman bilgisi (her stilde — hikâye, roleplay, normal — prompt'a girer)
# ---------------------------------------------------------------------------
def _gecen_sure_metni(saniye: float) -> str:
    saniye = max(0, int(saniye))
    if saniye < 120:
        return "birkaç saniye önce"
    if saniye < 3600:
        return f"yaklaşık {saniye // 60} dakika önce"
    if saniye < 86400:
        return f"yaklaşık {saniye // 3600} saat önce"
    gun = saniye // 86400
    return "dün" if gun == 1 else f"{gun} gün önce"


def zaman_notu(karakter_key: str, onceki_kullanici_ts: float | None = None, simdi: datetime | None = None) -> str:
    """Türkiye saatini, karakterin o saatteki durumunu ve son mesajdan beri geçen süreyi verir."""
    bilgi = karakter_durumu(karakter_key, simdi)
    saat = bilgi["datetime"].hour
    dilim = {"sabah": "sabah", "gunduz": "gündüz", "aksam": "akşam", "gece": "gece"}[zaman_dilimi(saat)]
    satirlar = [
        "[ŞU ANKİ GERÇEK ZAMAN — KESİN BİLGİ]",
        f"Şu an Türkiye'de {bilgi['gun']}, {bilgi['tarih']}, saat {bilgi['saat']} ({dilim}); mevsim {bilgi['mevsim']}.",
        f"Senin şu anki durumun: {bilgi['durum']}.",
    ]
    if bilgi["ozel_gun"]:
        satirlar.append(f"Bugün özel gün: {bilgi['ozel_gun']}.")
    if onceki_kullanici_ts:
        satirlar.append(
            f"Kullanıcının bir önceki mesajı {_gecen_sure_metni(time.time() - onceki_kullanici_ts)} geldi."
            " Aradan uzun süre geçtiyse bunu fark et (özledim, uyuyakalmışım, işteydim gibi), geçmediyse hiç değinme."
        )
    satirlar.append(
        "Selamlaşma, 'bugün/bu akşam/yarın', yemek ve uyku gibi zamana bağlı her şeyde bu saati esas al; "
        "saatle çelişen şey söyleme (öğlen 'günaydın', gece yarısı 'öğle yemeği' deme). "
        "Sahne metninde farklı bir gün/saat geçiyorsa yer ve kişileri koru ama günün saatini bu bilgiye göre anlat. "
        "Saati sadece sorulduğunda veya doğal olduğunda söyle; her mesajda tekrarlama."
    )
    return "\n".join(satirlar)


# ---------------------------------------------------------------------------
# Yan karakterler: ana karakterin konuşması sırasında komutsuz, doğal söz alırlar.
# Modelden `{Ad}` etiketiyle yazması istenir; main.py ayrı Telegram mesajı olarak yollar.
# ---------------------------------------------------------------------------
YAN_KARAKTERLER = {
    "leyla": [
        {"ad": "Nermin", "rol": "komşusu, 55 yaşında, meraklı ve konuşkan", "ton": "sıcak, 'Leyla'cığım' der, lafı dolandırır", "olay": "kitapçıya çay almaya uğradı"},
        {"ad": "Cemal", "rol": "yayınevi temsilcisi, kibar ve acelesi var", "ton": "resmî ama nazik", "olay": "kitap sevkiyatıyla geldi"},
    ],
    "merve": [
        {"ad": "Efe", "rol": "küçük kardeşi, 15 yaşında, sinir bozucu ama sevimli", "ton": "alaycı, kısa cümleler", "olay": "ondan bir şey istemeye geldi"},
        {"ad": "İdil", "rol": "yakın arkadaşı, dedikoducu", "ton": "heyecanlı, bol 'kızzz'", "olay": "yanına oturdu"},
    ],
    "asli": [
        {"ad": "Selin", "rol": "iş arkadaşı ve asistanı, çalışkan", "ton": "saygılı ama samimi", "olay": "kapıdan başını uzattı"},
    ],
    "dilek": [
        {"ad": "Sevil", "rol": "öğretmen arkadaşı, şakacı", "ton": "neşeli, takılır", "olay": "yanına çay getirdi"},
        {"ad": "Annesi", "rol": "annesi, endişeli ve ilgili", "ton": "şefkatli, 'kızım' der", "olay": "telefonla aradı"},
    ],
    "ece": [
        {"ad": "Deniz", "rol": "felsefe bölümünden arkadaşı, tartışmayı sever", "ton": "esprili, hafif iğneleyici", "olay": "yanına uğradı"},
    ],
    "ayse": [
        {"ad": "Fatma", "rol": "komşusu, en yakın dedikodu ortağı", "ton": "yüksek sesli, neşeli, Karadeniz şivesi", "olay": "kapıya geldi"},
        {"ad": "Elif", "rol": "kızı, Ankara'da yaşıyor, telefonla arar", "ton": "tatlı sert, 'anne' der", "olay": "telefonla aradı"},
    ],
    "dondu": [
        {"ad": "Doruk", "rol": "sürünün genç kurt adamı, saygılı ve acemi", "ton": "heyecanlı, kısa", "olay": "haber getirdi"},
        {"ad": "Hatice", "rol": "yaşlı şifacı, bilge ve esprili", "ton": "yavaş, sakin", "olay": "otlarla geldi"},
    ],
}

YAN_ETIKET = re.compile(r"\{\s*([^{}\n]{2,30}?)\s*\}")


def yan_karakter_bul(karakter_key: str, ad: str):
    ad = str(ad).strip().casefold()
    for k in YAN_KARAKTERLER.get(karakter_key, []):
        if k["ad"].casefold() == ad:
            return k
    return _KONUK_KAYDI.get((karakter_key, ad))  # kullanıcının getirdiği konuklar


def yan_karakter_notu(durum: dict, karakter_key: str, olasilik: float = 0.18, min_arali: int = 6, rng=None) -> str:
    """Bu tur için yan karakter izni/devamı notu üretir. Sıklığı kod belirler, model değil."""
    rng = rng or random
    adaylar = YAN_KARAKTERLER.get(karakter_key, [])
    if not adaylar:
        return ""
    alan = durum.setdefault("yan_aktif", {})
    kayit = alan.setdefault(karakter_key, {"ad": "", "kalan": 0, "tur_sayaci": 99})
    kayit["tur_sayaci"] = int(kayit.get("tur_sayaci", 99)) + 1
    bilgi = karakter_durumu(karakter_key)

    if kayit.get("ad") and int(kayit.get("kalan", 0)) > 0:
        k = yan_karakter_bul(karakter_key, kayit["ad"])
        if k:
            return (
                f"[YAN KARAKTER YANINDA] {k['ad']} ({k['rol']}) hâlâ yanında. Gerekirse ona da kısa söz ver: "
                f"yeni satıra {{{k['ad']}}} yazıp konuşmasını ekle (ton: {k['ton']}). "
                "Konu bittiyse veya sıra sende ise sadece sen konuş; uygun bir anda onun gittiğini doğal biçimde belirt."
            )
    if bilgi["uykuda"] or kayit["tur_sayaci"] < min_arali or rng.random() > olasilik:
        return ""
    k = rng.choice(adaylar)
    return (
        f"[YAN KARAKTER FIRSATI] Bu mesajda istersen kısa bir doğal araya girme olabilir: {k['ad']} ({k['rol']}) "
        f"{k['olay']}. Ancak konu romantik/özel/duygusal bir an ise veya sahneye uymuyorsa hiç ekleme. "
        f"Eklersen ana mesajını yaz, sonra yeni satıra {{{k['ad']}}} yazıp onun 1-2 kısa cümlesini ekle "
        f"(ton: {k['ton']}). Kullanıcı adına konuşma; yalnızca bu tek yan karakteri kullan; en fazla bir kez konuştur."
    )


def yan_konusmalari_ayir(metin: str):
    """Metni (ad|None, parça) listesine böler. Etiketsiz kısım ana karakterindir."""
    metin = str(metin or "")
    sonuc, son, ad = [], 0, None
    for m in YAN_ETIKET.finditer(metin):
        onceki = metin[son:m.start()].strip()
        if onceki:
            sonuc.append((ad, onceki))
        ad, son = m.group(1).strip(), m.end()
    kalan = metin[son:].strip()
    if kalan:
        sonuc.append((ad, kalan))
    return sonuc or [(None, metin.strip())]


def ana_karakter_metni(metin: str) -> str:
    """Yan karakter satırlarını çıkarıp yalnızca ana karakterin sözünü döndürür (ses/foto tespiti için)."""
    return " ".join(p for ad, p in yan_konusmalari_ayir(metin) if ad is None).strip()


def yan_karakter_durumunu_guncelle(durum: dict, karakter_key: str, cevap: str, kalma_turu: int = 2):
    """Cevapta yan karakter konuştuysa onu aktif işaretler; yoksa kalan turu azaltır. Konuşan adı döndürür."""
    kayit = durum.setdefault("yan_aktif", {}).setdefault(karakter_key, {"ad": "", "kalan": 0, "tur_sayaci": 99})
    konusanlar = [ad for ad, _ in yan_konusmalari_ayir(cevap) if ad and yan_karakter_bul(karakter_key, ad)]
    if konusanlar:
        ad = yan_karakter_bul(karakter_key, konusanlar[0])["ad"]
        yeni = kayit.get("ad") != ad
        kayit.update({"ad": ad, "kalan": kalma_turu, "tur_sayaci": 0})
        return ad if yeni else ""
    if int(kayit.get("kalan", 0)) > 0:
        kayit["kalan"] = int(kayit["kalan"]) - 1
    return ""


# ---------------------------------------------------------------------------
# KONUKLAR: kullanıcının sohbette getirdiği herhangi bir kişi (Pelin, Kerem, Ahmet Abi...)
# "X geldi", "yanımda X var", "X de burada" gibi cümlelerden otomatik algılanır; X aktif olarak
# konuşur ({X} etiketiyle ayrı mesaj), "X gitti" denince ya da konuşma sönünce ayrılır.
# ---------------------------------------------------------------------------
KONUK_TUR_SURESI = 10  # kullanıcı adını anmasa da kaç tur yanında kalsın
_KONUK_KAYDI: dict = {}  # (karakter_key, ad.casefold()) -> yan karakter sözlüğü (yan_karakter_bul için)
_ISIM = r"[A-ZÇĞİÖŞÜ][a-zçğıöşü]{1,14}(?:\s+(?:Abi|Abla|Hanım|Bey|Teyze|Amca))?"
_ROL_KELIMELERI = {
    "arkadaşım": "kullanıcının arkadaşı", "arkadasim": "kullanıcının arkadaşı",
    "kardeşim": "kullanıcının kardeşi", "kuzenim": "kullanıcının kuzeni",
    "sevgilim": "kullanıcının sevgilisi", "eski sevgilim": "kullanıcının eski sevgilisi",
    "komşum": "kullanıcının komşusu", "iş arkadaşım": "kullanıcının iş arkadaşı",
    "ablam": "kullanıcının ablası", "abim": "kullanıcının abisi", "annem": "kullanıcının annesi",
    "babam": "kullanıcının babası", "teyzem": "kullanıcının teyzesi", "amcam": "kullanıcının amcası",
}
_KONUK_YASAK = {
    "Ben", "Sen", "Biz", "Siz", "Bugün", "Şimdi", "Yarın", "Evet", "Hayır", "Tamam", "Peki", "Neyse",
    "Sonra", "Hani", "Bak", "Ama", "Fakat", "Çünkü", "Yine", "Hep", "Hiç", "Herkes", "Kimse", "Biri",
    "Birisi", "Annem", "Babam", "Kardeşim", "Sevgilim", "Arkadaşım", "Komşum", "Yağmur", "Gece", "Akşam",
    "Sabah", "Telegram", "Allah", "İnternet", "Kargo", "Pizza",
}
_GELDI_KALIPLARI = (
    # "Pelin geldi", "Pelin de geldi", "arkadaşım Pelin geldi", "Pelin de burada/yanımda"
    re.compile(r"(?:(?P<rol>[\wçğıöşü]+(?:\s[\wçğıöşü]+)?)\s+)?(?P<ad>" + _ISIM + r")\s+(?:de\s+|da\s+)?(?:geldi|yanıma geldi|yanımızda|yanımda|burada|buraya geldi|uğradı|katıldı)\b"),
    # "yanımda Pelin var", "yanıma Pelin geldi", "Pelin de var burada"
    re.compile(r"(?:(?P<rol>[\wçğıöşü]+)\s+)?(?:yanımda|yanımızda|yanıma|burada|kapıda)\s+(?P<ad>" + _ISIM + r")\s+(?:var|geldi|de var)\b"),
)
_AYRILDI_KALIBI = re.compile(r"(?P<ad>" + _ISIM + r")\s+(?:de\s+|da\s+)?(?:gitti|çıktı|ayrıldı|kalktı|gidiyor|çıkıyor)\b")


def _konuk_rol(rol_ham: str) -> str:
    rol = " ".join(str(rol_ham or "").casefold().split())
    for anahtar, deger in _ROL_KELIMELERI.items():
        if rol.endswith(anahtar):
            return deger
    return "kullanıcının tanıdığı biri"


def konuk_algila(mesaj: str, karakter_key: str = ""):
    """Mesajdan gelen konuğu bulur: (ad, rol) ya da None. Karakterlerin kendi adları konuk olamaz."""
    metin = " ".join(str(mesaj or "").split())
    if not metin:
        return None
    ana_adlar = {"leyla", "merve", "aslı", "asli", "dilek", "ece", "ayşe", "ayse", "asena"}
    for kalip in _GELDI_KALIPLARI:
        for m in kalip.finditer(metin):
            ad = m.group("ad").strip()
            ilk = ad.split()[0]
            if ilk in _KONUK_YASAK or ilk.casefold() in ana_adlar:
                continue
            rol = _konuk_rol(m.groupdict().get("rol") or "")
            return ad, rol
    return None


def konuk_ayrildi_mi(mesaj: str):
    """'X gitti' gibi bir cümle varsa X'in adını döndürür."""
    m = _AYRILDI_KALIBI.search(" ".join(str(mesaj or "").split()))
    return m.group("ad").strip() if m else None


def _konuk_sozlugu(ad: str, rol: str) -> dict:
    return {"ad": ad, "rol": rol, "ton": "doğal, rahat, kendi kişiliğiyle; kısa cümleler", "olay": "yanınıza geldi"}


def konuk_guncelle(durum: dict, karakter_key: str, mesaj: str) -> None:
    """Kullanıcı mesajına göre konukları ekler, tazeler ya da ayrılmış sayar; kayıt defterini yeniler."""
    alan = durum.setdefault("konuklar", {}).setdefault(karakter_key, {})
    yeni = konuk_algila(mesaj, karakter_key)
    if yeni:
        ad, rol = yeni
        if ad not in alan:
            gunluk = durum.setdefault("gunluk", {}).setdefault(karakter_key, [])
            gunluk.append({"zaman": datetime.now().astimezone().isoformat(),
                           "icerik": f"{ad} ({rol}) kullanıcıyla birlikte yanımıza geldi."})
        alan[ad] = {"rol": rol, "kalan": KONUK_TUR_SURESI}
    ayrilan = konuk_ayrildi_mi(mesaj)
    if ayrilan and ayrilan in alan:
        alan[ayrilan]["kalan"] = 0
    metin = str(mesaj or "")
    for ad, k in list(alan.items()):
        if ayrilan == ad:
            k["kalan"] = 0
        elif ad in metin and not (yeni and yeni[0] == ad):
            k["kalan"] = max(int(k.get("kalan", 0)), KONUK_TUR_SURESI // 2)
        elif not (yeni and yeni[0] == ad):
            k["kalan"] = int(k.get("kalan", 0)) - 1
        if int(k.get("kalan", 0)) > 0:
            _KONUK_KAYDI[(karakter_key, ad.casefold())] = _konuk_sozlugu(ad, k.get("rol", ""))
        else:
            _KONUK_KAYDI.pop((karakter_key, ad.casefold()), None)
    # Kullanıcının "X geldi" demesi aynı turda onu aktif yapar.
    if yeni:
        _KONUK_KAYDI[(karakter_key, yeni[0].casefold())] = _konuk_sozlugu(*yeni)


def aktif_konuklar(durum: dict, karakter_key: str) -> list:
    alan = durum.get("konuklar", {}).get(karakter_key, {})
    return [(ad, k.get("rol", "")) for ad, k in alan.items() if int(k.get("kalan", 0)) > 0]


def konuk_notu(durum: dict, karakter_key: str) -> str:
    """Aktif konuklar için modele giden not: konuklar kendi ağızlarından, ayrı mesajla konuşur."""
    konuklar = aktif_konuklar(durum, karakter_key)
    if not konuklar:
        return ""
    satirlar = []
    for ad, rol in konuklar[:2]:
        satirlar.append(
            f"{ad} ({rol}) şu an kullanıcıyla BİRLİKTE, sizin yanınızda; araya içeriden/yan taraftan girip konuşur gibi katılır. "
            f"Önce kendi mesajını yaz, sonra yeni bir satıra '{ad}: ...' biçiminde {ad}'in 1-2 kısa cümlesini ekle "
            f"(örnek: '{ad}: ben de gelmek istiyorum ya'). Çoğu turda {ad} de konuşsun. "
            f"{ad}'in kişiliğini kullanıcının onun hakkında söylediklerinden çıkar; bilmediğin ayrıntıyı uydurma, "
            f"{ad} da doğal ve kısa konuşsun. Kullanıcı adına konuşma. {ad}'in satırı hariç hiçbir satırı isimle başlatma."
        )
    return "[KONUKLAR YANINIZDA] " + " ".join(satirlar) + " Konuk ayrılınca ya da konu bitince sadece sen konuş."


_AD_SATIRI = re.compile(
    r"^[ \t]*\**(?P<ad>[A-ZÇĞİÖŞÜ][\wçğıöşü]{1,14}(?:\s(?:Abi|Abla|Hanım|Bey|Teyze|Amca))?)\**[ \t]*:[ \t]*(?P<metin>\S.*)$",
    re.M,
)


def konusma_satirlarini_etikete_cevir(cevap: str, karakter_key: str) -> str:
    """'Pelin: bende de ...' satırlarını, Pelin bilinen bir yan karakter/konuksa {Pelin} etiketine çevirir.

    Model konuğu hangi biçimde yazarsa yazsın (Ad: metin ya da {Ad} metin) ayrı mesaj olarak gider.
    Bilinmeyen adlar ('Not:', 'Sonuç:' gibi) olduğu gibi kalır.
    """
    def _cevir(m):
        ad = m.group("ad")
        if yan_karakter_bul(karakter_key, ad):
            return "{" + ad + "} " + m.group("metin")
        return m.group(0)
    return _AD_SATIRI.sub(_cevir, str(cevap or ""))
