#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
تست سریع توکن بات تلگرام
استفاده: python check_bot.py
یا:      python check_bot.py "8982860663:AAG..."
"""
import sys
import os
import requests
from dotenv import load_dotenv

load_dotenv()

token = sys.argv[1] if len(sys.argv) > 1 else os.getenv("TELEGRAM_BOT_TOKEN", "").strip()

if not token or "ABC-DEF" in token or "..." in token:
    print("❌ توکن پیدا نشد. یا در .env بگذار یا به‌صورت آرگومان بده.")
    sys.exit(1)

print(f"🔑 توکن: {token[:12]}...{token[-4:]}  (طول: {len(token)})")
print(f"📏 قالب درست: عدد ۱۰ رقمی + ':' + ۳۵ کاراکتر  →  این توکن: {len(token)} کاراکتر\n")

try:
    r = requests.get(f"https://api.telegram.org/bot{token}/getMe", timeout=20)
    data = r.json()
except Exception as e:
    print(f"❌ خطای شبکه: {e}")
    sys.exit(1)

if not data.get("ok"):
    print(f"❌ Telegram: {data.get('error_code')} - {data.get('description')}")
    print("\n👉 توکن معتبر نیست. در @BotFather:")
    print("   1) /mybots  →  بات خودت را انتخاب کن  →  API Token")
    print("   2) توکن کامل را کپی کن (تمام ۴۶ کاراکتر)")
    print("   3) اگر شک داری باطل شده: API Token  →  Revoke current token")
    sys.exit(1)

bot = data["result"]
print("✅ توکن معتبر است!")
print(f"   🤖 نام بات: @{bot['username']}")
print(f"   📛 نام نمایشی: {bot['first_name']}")
print(f"   🆔 آیدی بات: {bot['id']}")
print()

# تلاش برای فهمیدن کانال
updates = requests.get(f"https://api.telegram.org/bot{token}/getUpdates", timeout=20).json()
chats = []
for u in updates.get("result", []):
    for key in ("message", "channel_post", "my_chat_member", "edited_message"):
        if key in u and "chat" in u[key]:
            c = u[key]["chat"]
            if c not in chats:
                chats.append(c)

if chats:
    print("📋 کانال/چت‌هایی که بات می‌بیند:")
    for c in chats:
        print(f"   • {c.get('title', c.get('username', '?'))}  →  chat_id: {c['id']}  ({c['type']})")
else:
    print("ℹ️  هنوز پیامی به بات نرسیده.")
    print("   برای پیدا کردن chat_id: بات را ادمین کانال کن، یک پیام در کانال بذار،")
    print("   بعد این اسکریپت را دوباره اجرا کن — یا از @username کانال استفاده کن.")
