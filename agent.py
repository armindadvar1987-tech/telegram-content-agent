#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ایجنت تولید محتوای تلگرام
هر روز یک عکس مینیمال آموزشی می‌سازد و به کانال تلگرام ارسال می‌کند.

استفاده:
    python agent.py              # ساخت و ارسال
    python agent.py --test       # ساخت بدون ارسال
    python agent.py --send-only  # ارسال آخرین عکس ساخته‌شده
"""

import os
import sys
import json
import time
import random
import datetime
import urllib.parse
import requests
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# ---------- تنظیمات ----------
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
CHANNEL_ID = os.getenv("TELEGRAM_CHANNEL_ID", "").strip()

BASE_DIR = Path(__file__).parent
TOPICS_FILE = BASE_DIR / "topics.json"
OUTPUT_DIR = BASE_DIR / "output"
QUEUE_DIR = BASE_DIR / "queue"          # عکس‌های آماده باکیفیت (اولویت اول)
DONE_DIR = BASE_DIR / "queue" / ".used"  # عکس‌های مصرف‌شده
HISTORY_FILE = BASE_DIR / "used_topics.json"  # تاریخچه موضوعات استفاده‌شده
OUTPUT_DIR.mkdir(exist_ok=True)
QUEUE_DIR.mkdir(exist_ok=True)
DONE_DIR.mkdir(exist_ok=True)

POLLINATIONS_DELAY = 46   # ثانیه بین درخواست‌ها (محدودیت رایگان Pollinations)
MAX_RETRIES = 4


# ---------- موضوع ----------
def load_topics():
    with open(TOPICS_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def _read_history():
    if HISTORY_FILE.exists():
        try:
            return json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        except Exception:
            return []
    return []


def _write_history(history):
    HISTORY_FILE.write_text(
        json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def record_topic(title: str):
    """ثبت موضوعی که واقعاً منتشر شد (برای جلوگیری از تکرار)"""
    history = _read_history()
    if title not in history:
        history.append(title)
        _write_history(history)


def get_today_topic(topics):
    """
    انتخاب موضوع بدون تکرار در یک دوره کامل:
    ۱) موضوعات استفاده‌شده در HISTORY_FILE ذخیره می‌شوند.
    ۲) هر بار از بین موضوعات «استفاده‌نشده» یکی تصادفی انتخاب می‌شود.
    ۳) وقتی همه استفاده شدند، دوره جدید شروع می‌شود.
    (ثبت در تاریخچه فقط بعد از ارسال موفق انجام می‌شود → record_topic)
    """
    history = _read_history()
    used_titles = set(history)
    available = [t for t in topics if t["title"] not in used_titles]

    # اگر همه موضوعات استفاده شدند → دوره جدید
    if not available:
        print("🔄 دوره جدید موضوعات شروع شد (همه موضوع‌ها استفاده شده بودند).")
        _write_history([])
        history = []
        available = list(topics)

    chosen = random.choice(available)
    remaining = len(topics) - len(history) - 1
    print(f"📚 تاریخچه: {len(history)}/{len(topics)} استفاده‌شده "
          f"({remaining} باقی‌مانده در این دوره)")
    return chosen


# ---------- صف عکس‌های آماده ----------
MANIFEST_FILE = QUEUE_DIR / "manifest.json"


def pop_from_queue():
    """اولین عکس صف را برمی‌دارد و تاپیک متناظر آن را هم برمی‌گرداند"""
    imgs = sorted(
        [p for p in QUEUE_DIR.glob("*.jpg") if p.is_file()]
        + [p for p in QUEUE_DIR.glob("*.png") if p.is_file()]
    )
    if not imgs:
        return None, None

    src = imgs[0]
    dst = DONE_DIR / src.name
    src.rename(dst)

    topic = None
    if MANIFEST_FILE.exists():
        try:
            manifest = json.loads(MANIFEST_FILE.read_text(encoding="utf-8"))
            topic = manifest.get(src.name)
        except Exception:
            pass

    print(f"📦 استفاده از عکس آماده در صف: {dst.name}")
    print(f"   (باقی‌مانده در صف: {len(imgs) - 1} عکس)")
    if topic:
        print(f"   🏷️ موضوع عکس: {topic['title']}")
    return dst, topic


# ---------- تولید عکس ----------
def generate_image_pollinations(prompt: str, seed: int = None) -> bytes:
    """تولید عکس رایگان با Pollinations (بدون کلید) + مدیریت محدودیت و خطاها"""
    if seed is None:
        seed = random.randint(1, 999999)

    encoded = urllib.parse.quote(prompt)
    url = (
        f"https://image.pollinations.ai/prompt/{encoded}"
        f"?width=1024&height=1024&model=flux&seed={seed}&nologo=true"
    )

    print(f"🎨 در حال ساخت عکس...\n   پرامپت: {prompt[:120]}...\n")

    last_error = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = requests.get(url, timeout=150)
            ct = resp.headers.get("content-type", "")

            if resp.status_code == 200 and "image" in ct:
                print(f"   ✅ عکس دریافت شد ({len(resp.content)//1024} KB)")
                return resp.content

            # محدودیت رایگان (402) یا سرویس در دسترس نیست (503)
            if resp.status_code in (402, 429, 503, 502, 504):
                wait = POLLINATIONS_DELAY if resp.status_code in (402, 429) else 10
                print(f"   ⏳ تلاش {attempt}/{MAX_RETRIES}: خطای {resp.status_code} — "
                      f"{wait} ثانیه صبر می‌کنم...")
                last_error = f"HTTP {resp.status_code}"
                time.sleep(wait)
                continue

            last_error = f"HTTP {resp.status_code} - {resp.text[:200]}"
            print(f"   ⚠️ تلاش {attempt}/{MAX_RETRIES} ناموفق: {last_error}")
            time.sleep(5)

        except requests.exceptions.Timeout:
            last_error = "timeout"
            print(f"   ⚠️ تلاش {attempt}/{MAX_RETRIES}: تایم‌اوت — دوباره تلاش می‌کنم...")
            time.sleep(5)
        except Exception as e:
            last_error = str(e)
            print(f"   ⚠️ تلاش {attempt}/{MAX_RETRIES}: {e}")
            time.sleep(5)

    raise RuntimeError(f"تولید عکس پس از {MAX_RETRIES} تلاش ناموفق بود: {last_error}")


def generate_image_openai(prompt: str) -> bytes:
    """اگر OPENAI_API_KEY تنظیم شده باشد، از DALL-E استفاده می‌کند"""
    import openai
    client = openai.OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    response = client.images.generate(
        model="dall-e-3", prompt=prompt,
        size="1024x1024", quality="standard", n=1,
    )
    resp = requests.get(response.data[0].url, timeout=90)
    resp.raise_for_status()
    return resp.content


def build_prompt(topic):
    return (
        "Minimal modern flat illustration about content creation education, "
        f"theme: {topic['en_theme']}, "
        "soft pastel colors, clean white background, lots of negative space, "
        "modern Instagram post style, vector illustration, no text, "
        "professional educational poster"
    )


# ---------- کپشن ----------
INSTAGRAM_URL = os.getenv("INSTAGRAM_URL", "https://www.instagram.com/studio.vidcraft").strip()


def build_caption(topic):
    today = datetime.date.today().strftime("%Y/%m/%d")
    return f"""🎬 <b>{topic['title']}</b>

{topic['tip']}

💡 <b>نکته امروز:</b>
{topic['action']}

#تولید_محتوا #آموزش_تولید_محتوا #کانتنت_کریتور

🔗 <b>پیج اینستاگرام ما:</b>
<a href="{INSTAGRAM_URL}">instagram.com/studio.vidcraft</a>

📅 {today}"""


# ---------- ارسال ----------
def send_to_telegram(image_path: Path, caption: str) -> bool:
    if not BOT_TOKEN or not CHANNEL_ID:
        print("❌ TELEGRAM_BOT_TOKEN یا TELEGRAM_CHANNEL_ID تنظیم نشده!")
        return False

    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendPhoto"
    print(f"📤 در حال ارسال به {CHANNEL_ID} ...")

    for attempt in range(1, 3):
        try:
            with open(image_path, "rb") as f:
                resp = requests.post(
                    url,
                    files={"photo": f},
                    data={"chat_id": CHANNEL_ID, "caption": caption,
                          "parse_mode": "HTML"},
                    timeout=90,
                )
            data = resp.json()
            if data.get("ok"):
                msg = data["result"]
                print(f"   ✅ ارسال شد! message_id={msg['message_id']}")
                return True

            print(f"   ⚠️ تلاش {attempt}: {data.get('error_code')} - "
                  f"{data.get('description')}")
            if data.get("error_code") == 403:
                print("   👉 بات را ادمین کانال کن.")
                return False
            time.sleep(5)
        except Exception as e:
            print(f"   ⚠️ تلاش {attempt}: {e}")
            time.sleep(5)

    return False


# ---------- main ----------
def main():
    test_mode = "--test" in sys.argv
    send_only = "--send-only" in sys.argv
    force_generate = "--generate" in sys.argv   # صف را نادیده بگیر

    topics = load_topics()
    topic = get_today_topic(topics)

    today_str = datetime.date.today().isoformat()
    img_path = OUTPUT_DIR / f"content-{today_str}.jpg"

    if send_only:
        if not img_path.exists():
            print(f"❌ عکسی برای امروز پیدا نشد: {img_path}")
            sys.exit(1)
        print(f"📂 استفاده از عکس موجود: {img_path}")
    else:
        # ۱) اول صف عکس‌های آماده
        queued, queued_topic = (None, None) if force_generate else pop_from_queue()

        if queued:
            # موضوع از manifest گرفته می‌شود تا عکس و کپشن هم‌خوان باشند
            if queued_topic:
                topic = queued_topic
            img_path = OUTPUT_DIR / f"content-{today_str}{queued.suffix}"
            img_path.write_bytes(queued.read_bytes())
            print(f"✅ عکس آماده کپی شد: {img_path}\n")
        else:
            print(f"📌 موضوع امروز: {topic['title']}\n")
            # ۲) در غیر این صورت تولید خودکار
            print("🖼️ صف خالی است — تولید خودکار عکس...\n")
            prompt = build_prompt(topic)
            try:
                if os.getenv("OPENAI_API_KEY"):
                    print("🤖 استفاده از OpenAI DALL-E...")
                    img_bytes = generate_image_openai(prompt)
                else:
                    img_bytes = generate_image_pollinations(prompt)
            except Exception as e:
                print(f"\n❌ خطا در ساخت عکس: {e}")
                sys.exit(1)

            img_path.write_bytes(img_bytes)
            print(f"✅ عکس ذخیره شد: {img_path}\n")

    # کپشن بعد از نهایی‌شدن موضوع ساخته می‌شود (هم‌خوان با عکس)
    caption = build_caption(topic)

    if test_mode:
        print("🧪 حالت تست — ارسال نشد.\n" + "—" * 40)
        print(caption)
        print("—" * 40)
        return

    if send_to_telegram(img_path, caption):
        record_topic(topic["title"])   # فقط وقتی ارسال موفق بود ثبت می‌شود
        print("\n🎉 با موفقیت به کانال تلگرام ارسال شد!")
        print(f"   🔗 https://t.me/{CHANNEL_ID.lstrip('@')}")
    else:
        print("\n⚠️ ارسال ناموفق. عکس در پوشه output ذخیره شده و می‌توانی بعداً "
              "با `python agent.py --send-only` بفرستی.")


if __name__ == "__main__":
    main()
