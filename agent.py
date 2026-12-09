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

import unique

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
    force_generate = "--generate" in sys.argv
    show_status = "--status" in sys.argv

    topics = load_topics()

    if show_status:
        unique.status_report(topics)
        return

    today_str = datetime.date.today().isoformat()
    img_path = OUTPUT_DIR / f"content-{today_str}.jpg"
    queued_ref = None

    if send_only:
        if not img_path.exists():
            print(f"❌ عکسی برای امروز پیدا نشد: {img_path}")
            sys.exit(1)
        print(f"📂 استفاده از عکس موجود: {img_path}")
        topic = unique.pick_unique_topic(topics)
        caption = build_caption(topic)
    else:
        # ── لایه ۱+۲: اول از صف، فقط عکسی که موضوعش تکراری نباشد ──
        queued_img, queued_topic = (None, None) if force_generate else unique.peek_next_image()

        if queued_img and queued_topic:
            topic = queued_topic
            img_path = OUTPUT_DIR / f"content-{today_str}{queued_img.suffix}"
            img_path.write_bytes(queued_img.read_bytes())
            print(f"📦 عکس از صف: {queued_img.name}")
            print(f"   🏷️ موضوع: {topic['title']}")
            caption = build_caption(topic)
        else:
            # ── لایه ۱: موضوع تازه انتخاب می‌شود ──
            topic = unique.pick_unique_topic(topics)
            print(f"📌 موضوع امروز: {topic['title']}")
            caption = build_caption(topic)

            # ── لایه ۳: چک تکرار کپشن ──
            if unique.is_caption_duplicate(caption):
                print("⚠️ این کپشن قبلاً ارسال شده — تلاش برای موضوع دیگر...")
                for _ in range(5):
                    topic = unique.pick_unique_topic(topics)
                    caption = build_caption(topic)
                    if not unique.is_caption_duplicate(caption):
                        break
                else:
                    print("❌ نتوانست موضوع یکتا پیدا کند.")
                    sys.exit(1)
                print(f"📌 موضوع جایگزین: {topic['title']}")

            print("🖼️ صف خالی است — تولید خودکار عکس...")
            prompt = build_prompt(topic)
            try:
                if os.getenv("OPENAI_API_KEY"):
                    print("🤖 OpenAI DALL-E...")
                    img_bytes = generate_image_openai(prompt)
                else:
                    img_bytes = generate_image_pollinations(prompt)
            except Exception as e:
                print(f"\n❌ خطا در ساخت عکس: {e}")
                sys.exit(1)

            img_path.write_bytes(img_bytes)
            print(f"✅ عکس ساخته شد: {img_path}")

        queued_ref = queued_img

    if test_mode:
        print("\n🧪 حالت تست — ارسال نشد.\n" + "—" * 40)
        print(f"📌 موضوع: {topic['title']}")
        print(caption)
        print("—" * 40)
        return

    # ── ارسال ──
    if send_to_telegram(img_path, caption):
        # ثبت همه لایه‌ها بعد از موفقیت
        unique.record_topic(topic["title"])
        unique.record_caption(caption)
        if queued_ref:
            unique.consume_image(queued_ref)
            remaining = len(list(unique.QUEUE_DIR.glob("*.jpg")))
            print(f"🧹 عکس از صف خارج شد — {remaining} عکس باقی مانده")

        print("\n🎉 با موفقیت به کانال تلگرام ارسال شد!")
        print(f"   🔗 https://t.me/{CHANNEL_ID.lstrip('@')}")
    else:
        print("\n⚠️ ارسال ناموفق. عکس در output ذخیره شد — بعداً با "
              "`python agent.py --send-only` بفرست.")


if __name__ == "__main__":
    main()
