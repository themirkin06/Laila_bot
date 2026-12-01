"""Laila botunun ortam değişkenleri ve çalışma ayarları."""
import os
import random
import re
from datetime import datetime
from zoneinfo import ZoneInfo

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")

# Sadece senin kullanman için kilit. Render'da OWNER_ID ortam değişkenine
# kendi Telegram ID'ni yaz (@userinfobot'tan öğrenebilirsin). Boş bırakırsan herkese açık olur.
OWNER_ID = int(os.getenv("OWNER_ID", "0") or 0)

HAFIZA_LIMITI = 100  # Karakter başına ham olarak saklanan son sohbet mesajı (50 tur). Daha eskiler silinmez; kayan özete taşınır.
TZ = ZoneInfo("Europe/Istanbul")  # Türkiye'nin kurallarıyla gerçek yerel saat

# Kendiliğinden mesaj atma ayarları
PROAKTIF_ACIK = os.getenv("PROAKTIF_ACIK", "1") != "0"
PROAKTIF_SAAT_ARALIGI = ((9, 0), (18, 30))   # sadece 09:00 - 18:30 arasında yazar (Türkiye saati)
PROAKTIF_GUNLUK_LIMIT = 3         # günde en fazla kaç kendiliğinden mesaj
# Kendiliğinden mesajlarda fotoğraf atma ihtimali (yakınlık seviyesine göre: tanışma, ısınma, samimi, yakın, mahrem).
# Tanışma aşamasında hiç atmaz. Ayrıca en az 24 saatte bir.
PROAKTIF_FOTO_ORANLARI = [0.0, 0.06, 0.12, 0.2, 0.25]
PROAKTIF_FOTO_ARALIK = 24 * 3600

# Kalıcı hafıza (Upstash Redis, REST). İkisi de doluysa açılır, yoksa hafıza sadece RAM'de tutulur.
UPSTASH_URL = os.getenv("UPSTASH_REDIS_REST_URL", "").strip().rstrip("/")
UPSTASH_TOKEN = os.getenv("UPSTASH_REDIS_REST_TOKEN", "").strip()
DB_AKTIF = bool(UPSTASH_URL and UPSTASH_TOKEN)
DB_ANAHTAR_ONEK = "bot:durum:"

# Fotoğraf üretiminde önce Cloudflare Workers AI denenir; hata olursa AI Horde yedek olur.
CF_ACCOUNT_ID = os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip()
CF_API_TOKEN = os.getenv("CLOUDFLARE_API_TOKEN", "").strip()
CF_AKTIF = bool(CF_ACCOUNT_ID and CF_API_TOKEN)
CF_IMAGE_MODEL = os.getenv(
    "CLOUDFLARE_IMAGE_MODEL", "@cf/black-forest-labs/flux-2-klein-4b"
).strip() or "@cf/black-forest-labs/flux-2-klein-4b"

# Sohbet modeli ve sıcaklığı (Render'dan değiştirilebilir). Sıcaklık düşükse cümleler daha tutarlı olur.
LLM_MODEL = os.getenv("LLM_MODEL", "openai").strip() or "openai"
try:
    LLM_SICAKLIK = float(os.getenv("LLM_SICAKLIK", "0.75"))
except ValueError:
    LLM_SICAKLIK = None

# --- NSFW DURUMU ---
# NSFW_STATUS ortam değişkeni:
#   SEVIYE (varsayılan) -> NSFW, karakterle yakınlık EN ÜST seviyeye (mahrem) ulaşınca otomatik açılır.
#   ACIK / AÇIK         -> Test için tüm karakterlerde, seviyeden bağımsız her zaman açık.
#   KAPALI              -> Hiçbir karakterde açılmaz.
_nsfw_ham = os.getenv("NSFW_STATUS", "SEVIYE").strip().upper().replace("Ç", "C").replace("İ", "I")
if _nsfw_ham in ("KAPALI", "OFF", "FALSE", "0"):
    NSFW_MODU = "kapali"
elif _nsfw_ham in ("ACIK", "ON", "TRUE", "1"):
    NSFW_MODU = "acik"
else:
    NSFW_MODU = "seviye"
# Geriye dönük uyumluluk: "NSFW bir yerde açılabilir mi?" (kapalı değilse True).
NSFW_ACIK = NSFW_MODU != "kapali"


# AI Horde image generation (kept separate from the working text-generation settings).
AI_HORDE_IMAGE_API_KEY = (
    os.getenv("AI_HORDE_IMAGE_API_KEY", "").strip()
    or os.getenv("AI_HORDE_API_KEY", "").strip()
    or "0000000000"
)
AI_HORDE_IMAGE_MODEL = os.getenv("AI_HORDE_IMAGE_MODEL", "Juggernaut XL").strip() or "Juggernaut XL"
try:
    AI_HORDE_IMAGE_MAX_WAIT = max(30, min(900, int(os.getenv("AI_HORDE_IMAGE_MAX_WAIT", "300"))))
except ValueError:
    AI_HORDE_IMAGE_MAX_WAIT = 300
