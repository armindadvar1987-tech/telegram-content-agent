"""
ماژول مدیریت محتوای بدون تکرار (Anti-Duplicate System)
سه لایه محافظت:
  ۱) تاریخچه موضوعات (used_topics.json) - هر موضوع یک بار در هر دوره
  ۲) صف عکس (queue/manifest.json) - هر عکس فقط یک بار ارسال
  ۳) hash محتوایی - اگر متن کپشن تکراری بود، بلاک می‌شود
"""

import json
import hashlib
import datetime
from pathlib import Path

BASE_DIR = Path(__file__).parent
HISTORY_FILE = BASE_DIR / "used_topics.json"
QUEUE_DIR = BASE_DIR / "queue"
MANIFEST_FILE = QUEUE_DIR / "manifest.json"


# ---------- لایه ۱: موضوعات (LRU — کم‌استفاده‌ترین قبلاً) ----------
TOPIC_LOG_FILE = BASE_DIR / "topic_log.json"   # {عنوان: "YYYY-MM-DD آخرین استفاده"}


def load_topic_log() -> dict:
    """نقشه عنوان → تاریخ آخرین انتشار"""
    if TOPIC_LOG_FILE.exists():
        try:
            data = json.loads(TOPIC_LOG_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
            # مهاجرت از فرمت قدیمی لیست
            if isinstance(data, list):
                today = datetime.date.today().isoformat()
                return {t: today for t in data if isinstance(t, str)}
        except Exception:
            pass
    # مهاجرت از used_topics.json قدیمی
    if HISTORY_FILE.exists():
        try:
            old = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
            today = datetime.date.today().isoformat()
            return {t: today for t in old if isinstance(t, str)}
        except Exception:
            pass
    return {}


def save_topic_log(log: dict):
    TOPIC_LOG_FILE.write_text(
        json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def load_history():
    """سازگاری با کد قدیمی — لیست عنوان‌های استفاده‌شده"""
    return list(load_topic_log().keys())


def save_history(history):
    """سازگاری — ذخیره لیست به‌صورت نقشه با تاریخ امروز"""
    today = datetime.date.today().isoformat()
    save_topic_log({t: today for t in history})


def _norm(title: str) -> str:
    return (
        title.strip()
        .replace("ي", "ی").replace("ك", "ک")
        .replace("\u200c", "").replace(" ", "")
        .lower()
    )


def record_topic(title: str):
    """ثبت موضوع با تاریخ امروز (بعد از ارسال موفق)"""
    log = load_topic_log()
    log[title.strip()] = datetime.date.today().isoformat()
    save_topic_log(log)


def pick_unique_topic(topics):
    """
    انتخاب موضوع با الگوریتم LRU:
    موضوعاتی که هیچ‌وقت استفاده نشده‌اند اولویت اول را دارند.
    سپس موضوعاتی که قدیمی‌ترین تاریخ استفاده را دارند.
    از میان «گروه قدیمی‌ترین‌ها» تصادفی انتخاب می‌شود تا تنوع باشد.
    → هیچ موضوعی دوبار پشت سر هم یا با فاصله کم نمی‌آید.
    """
    import random

    log = load_topic_log()
    norm_log = {_norm(k): (k, v) for k, v in log.items()}

    # امتیاز: (تاریخ آخرین استفاده یا "0000-00-00" اگر هرگز) → قدیمی‌تر = کوچک‌تر
    scored = []
    for t in topics:
        key = _norm(t["title"])
        if key in norm_log:
            last = norm_log[key][1]
        else:
            last = "0000-00-00"  # هرگز استفاده نشده → بالاترین اولویت
        scored.append((last, t))

    scored.sort(key=lambda x: x[0])

    # قدیمی‌ترین گروه (همه با کمترین تاریخ) → انتخاب تصادفی از میان آن‌ها
    oldest_date = scored[0][0]
    pool = [t for last, t in scored if last == oldest_date]

    unused_count = sum(1 for last, _ in scored if last == "0000-00-00")
    total = len(topics)
    used_count = total - unused_count
    print(f"📚 {used_count}/{total} موضوع استفاده‌شده "
          f"({unused_count} تازه) → انتخاب از {len(pool)} گزینه قدیمی‌ترین")

    return random.choice(pool)


# ---------- لایه ۲: صف عکس ----------
def load_manifest():
    if MANIFEST_FILE.exists():
        try:
            return json.loads(MANIFEST_FILE.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def load_queue_used():
    """فهرست نام عکس‌هایی که قبلاً ارسال شده‌اند"""
    f = QUEUE_DIR / "used_images.json"
    if f.exists():
        try:
            return json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            return []
    return []


def _save_queue_used(names):
    (QUEUE_DIR / "used_images.json").write_text(
        json.dumps(names, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def peek_next_image():
    """
    اولین عکس صف را بدون حذف برمی‌گرداند.
    فقط عکس‌هایی که:
      - در manifest هستند
      - نامشان قبلاً مصرف نشده (used_images.json + پوشه .used)
      - موضوعشان در تاریخچه موضوعات نیست
    """
    manifest = load_manifest()
    history_titles = {_norm(h) for h in load_history()}

    # عکس‌های مصرف‌شده: هم از فایل، هم از پوشه .used
    used_names = set(load_queue_used())
    used_dir = QUEUE_DIR / ".used"
    if used_dir.exists():
        used_names |= {p.name for p in used_dir.glob("*") if p.is_file()}

    candidates = []
    for p in sorted(QUEUE_DIR.glob("*.jpg")):
        # چک ۱: قبلاً مصرف شده؟
        if p.name in used_names:
            print(f"   ⏭️ قبلاً ارسال شده: {p.name}")
            continue
        # چک ۲: در manifest هست؟
        meta = manifest.get(p.name)
        if not meta:
            continue
        # چک ۳: موضوعش تکراری است؟
        if _norm(meta.get("title", "")) in history_titles:
            print(f"   ⏭️ موضوع تکراری، رد شد: {p.name} ({meta.get('title')})")
            continue
        candidates.append((p, meta))

    if not candidates:
        return None, None
    return candidates[0]


def consume_image(img_path: Path):
    """عکس را به پوشه .used منتقل و نامش را ثبت می‌کند (بعد از ارسال موفق)"""
    used_dir = QUEUE_DIR / ".used"
    used_dir.mkdir(exist_ok=True)
    dst = used_dir / img_path.name
    if dst.exists():
        dst.unlink()
    img_path.rename(dst)

    names = load_queue_used()
    if img_path.name not in names:
        names.append(img_path.name)
        _save_queue_used(names)
    return dst


# ---------- لایه ۳: هش محتوا ----------
CAPTION_HASH_FILE = BASE_DIR / "used_captions.json"


def caption_hash(caption: str) -> str:
    clean = " ".join(caption.split())
    return hashlib.sha256(clean.encode("utf-8")).hexdigest()[:16]


def is_caption_duplicate(caption: str) -> bool:
    if not CAPTION_HASH_FILE.exists():
        return False
    try:
        hashes = json.loads(CAPTION_HASH_FILE.read_text(encoding="utf-8"))
        return caption_hash(caption) in hashes
    except Exception:
        return False


def record_caption(caption: str):
    hashes = []
    if CAPTION_HASH_FILE.exists():
        try:
            hashes = json.loads(CAPTION_HASH_FILE.read_text(encoding="utf-8"))
        except Exception:
            hashes = []
    h = caption_hash(caption)
    if h not in hashes:
        hashes.append(h)
        CAPTION_HASH_FILE.write_text(
            json.dumps(hashes, ensure_ascii=False, indent=2), encoding="utf-8"
        )


def status_report(topics):
    """گزارش کامل وضعیت تکرار"""
    history = load_history()
    manifest = load_manifest()
    used_imgs = list((QUEUE_DIR / ".used").glob("*.jpg")) if (QUEUE_DIR / ".used").exists() else []
    queue_imgs = list(QUEUE_DIR.glob("*.jpg"))

    print("=" * 50)
    print("📊 گزارش وضعیت ضدتکرار")
    print("=" * 50)
    print(f"📚 موضوعات: {len(history)}/{len(topics)} استفاده‌شده")
    print(f"🖼️  صف عکس: {len(queue_imgs)} باقی‌مانده | {len(used_imgs)} ارسال‌شده")

    used_titles = {_norm(h) for h in history}
    remaining = [t["title"] for t in topics if _norm(t["title"]) not in used_titles]
    if remaining:
        print(f"\n✅ {len(remaining)} موضوع تازه باقی مانده:")
        for t in remaining[:10]:
            print(f"   • {t}")
        if len(remaining) > 10:
            print(f"   ... و {len(remaining) - 10} موضوع دیگر")
    else:
        print("\n🔄 همه موضوعات استفاده شده — دوره جدید شروع می‌شود")

    # موضوعات صف که با تاریخچه تداخل دارند
    conflicts = []
    for p in queue_imgs:
        meta = manifest.get(p.name, {})
        if _norm(meta.get("title", "")) in used_titles:
            conflicts.append((p.name, meta.get("title", "?")))
    if conflicts:
        print(f"\n⚠️  {len(conflicts)} عکس در صف موضوعش تکراری است (رد خواهد شد):")
        for name, title in conflicts:
            print(f"   • {name}: {title}")
    print("=" * 50)
