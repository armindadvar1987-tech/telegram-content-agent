# 🤖 ایجنت تولید محتوای تلگرام

هر روز یک عکس **مینیمال و مدرن** با موضوع **آموزش تولید محتوا** می‌سازد و به کانال تلگرام می‌فرستد.

- 🤖 بات: `@vidcraftvipbot`
- 📢 کانال: `@studiovidcraft`
- 🔗 لینک اینستاگرام زیر هر کپشن

---

## ⚡ راه‌اندازی خودکار روزانه (بدون نیاز به کامپیوتر)

با **GitHub Actions** رایگان، هر روز ساعت ۹ صبح تهران پست فرستاده می‌شود.

👉 **راهنمای قدم‌به‌قدم: [راهنمای-GitHub-Actions.md](راهنمای-GitHub-Actions.md)**

---

## 💻 اجرای دستی (روی کامپیوتر)

```bash
pip install -r requirements.txt
cp .env.example .env   # توکن و آیدی کانال را داخلش بگذار
python agent.py
```

### دستورها

| دستور | کار |
|---|---|
| `python check_bot.py` | تست اعتبار توکن + پیدا کردن کانال |
| `python agent.py --test` | پیش‌نمایش بدون ارسال |
| `python agent.py` | ساخت و ارسال به کانال |
| `python agent.py --send-only` | ارسال آخرین عکس |
| `python agent.py --generate` | نادیده گرفتن صف |

---

## 📦 سیستم صف عکس

عکس‌های باکیفیت در `queue/` هستند. ایجنت اول از صف برمی‌دارد؛ اگر خالی بود خودکار می‌سازد.

### افزودن عکس جدید

1. عکس را در `queue/` بگذار (مثل `11-topic.jpg`)
2. در `queue/manifest.json`:

```json
"11-topic.jpg": {
  "title": "عنوان پست",
  "tip": "متن توضیح",
  "action": "قدم عملی"
}
```

> 💡 در Arena بگو «۵ عکس برای صف بساز» تا با بالاترین کیفیت تولید شود.

---

## 📁 ساختار

```
├── agent.py                  # اسکریپت اصلی
├── check_bot.py              # تست توکن
├── topics.json               # موضوعات تولید خودکار
├── queue/                    # عکس‌های آماده + manifest.json
├── .github/workflows/daily.yml  # ارسال خودکار روزانه
├── .env                      # توکن‌ها (آپلود نکن!)
└── راهنمای-GitHub-Actions.md
```

---

## 🎨 شخصی‌سازی

| چه چیزی | کجا |
|---|---|
| ساعت ارسال | `.github/workflows/daily.yml` → `cron` |
| لینک اینستاگرام | `.env` → `INSTAGRAM_URL` |
| موضوعات | `topics.json` |
| سبک تصاویر | `agent.py` → `build_prompt` |

---

## 🔐 امنیت

- `.env` در `.gitignore` است
- در GitHub توکن‌ها در **Repository Secrets** ذخیره می‌شوند
- بعد از راه‌اندازی، توکن بات را یک بار Revoke کن
