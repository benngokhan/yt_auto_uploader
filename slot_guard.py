#!/usr/bin/env python3
"""Günde tek yayın slotunu korur: 19:00 TR, her gün Shorts."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import os
import re
import sys

UTC = timezone.utc
# 12 Kasım 2026 itibarıyla uzun video üretimi/yayını sonlandırıldı; her gün Shorts yayınlanır.
SHORTS_ONLY_CUTOVER = datetime(2026, 11, 12, 0, 0, tzinfo=UTC)
EARLY_SCHEDULES = {"0 13 * * *", "0 14 * * *", "0 15 * * *"}
ACTIVE_SCHEDULES = EARLY_SCHEDULES | {"42 15 * * *", "0 16 * * *", "2 16 * * *"}
SCHEDULES = {
    "0 13 * * *": (16, 0, None, "auto_evening"),
    "0 14 * * *": (16, 0, None, "auto_evening"),
    "0 15 * * *": (16, 0, None, "auto_evening"),
    # Eski kayıt/test uyumluluğu; iş akışında artık bu cronlar yoktur.
    "12 9 * * *": (9, 30, None, "auto_legacy_noon"),
    "30 9 * * *": (9, 30, None, "auto_legacy_noon"),
    "42 15 * * *": (16, 0, None, "auto_evening"),
    "0 16 * * *": (16, 0, None, "auto_evening"),
    "2 16 * * *": (16, 0, None, "auto_evening"),
    "12 16 * * *": (16, 30, None, "auto_evening"),
    "30 16 * * *": (16, 30, None, "auto_evening"),
}
WATCHDOGS = {
    # Eski cronlar yalnız tarihsel kayıt/test uyumluluğu içindir; workflow bunları çağırmaz.
    "50 9 * * *": ("30 9 * * *", "erken"),
    "0 10 * * *": ("30 9 * * *", "tescil"),
    "7 16 * * *": ("0 16 * * *", "tescil"),
    "20 16 * * *": ("0 16 * * *", "tescil"),
    "50 16 * * *": ("30 16 * * *", "erken"),
    "0 17 * * *": ("30 16 * * *", "tescil"),
}
KEY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}Z$")


def _utc(now):
    if now is None:
        return datetime.now(UTC)
    if now.tzinfo is None:
        raise ValueError("An aware UTC datetime is required")
    return now.astimezone(UTC)


def _slot_kind_for_stamp(stamp: datetime) -> str:
    if (stamp.hour, stamp.minute) in ((9, 30), (16, 30), (16, 0)):
        if stamp < SHORTS_ONLY_CUTOVER and stamp.weekday() == 4:
            return "long"
        return "short"
    raise ValueError("Not a configured publication slot")


def scheduled_slot(schedule, now=None):
    """Most recent (or upcoming within 25 min) intended occurrence, even when a cron arrives after UTC midnight."""
    if schedule not in SCHEDULES:
        raise ValueError("Unknown scheduled slot")
    current = _utc(now)
    hour, minute, weekday, raw_kind = SCHEDULES[schedule]
    candidate = current.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if weekday is not None:
        candidate -= timedelta(days=(candidate.weekday() - weekday) % 7)
    early_limit = timedelta(hours=4) if schedule in EARLY_SCHEDULES else timedelta(minutes=25)
    if candidate > current + early_limit:
        candidate -= timedelta(days=7 if weekday is not None else 1)
    kind = _slot_kind_for_stamp(candidate) if raw_kind in ("auto_evening", "auto_legacy_noon") else raw_kind
    return candidate.strftime("%Y-%m-%dT%H:%MZ"), kind


def parse_slot(key, now=None, recovery=False):
    if not KEY_RE.fullmatch(key or ""):
        raise ValueError("Invalid slot identifier")
    try:
        stamp = datetime.strptime(key, "%Y-%m-%dT%H:%MZ").replace(tzinfo=UTC)
    except ValueError:
        raise ValueError("Invalid slot date") from None
    kind = _slot_kind_for_stamp(stamp)
    if recovery:
        age = _utc(now) - stamp
        # GitHub Actions cron'lari yogun saatlerde 8-10 saat gecikebiliyor; 14 saat
        # pencere ayni slotun gun icinde bir kez yayinlanmasini saglar (mukerrer
        # yayin reserve_slot + uploaded.txt ile yine engellenir).
        if age < -timedelta(minutes=25) or age > timedelta(hours=14):
            raise ValueError("Rescue slot is in the future or too old")
    return stamp, kind


# Direct uploads may start only from the planned time until ten minutes later.
# A late notification is allowed to verify a prior publication; only new uploads are blocked.
def require_publication_window(key, now=None, allow_early=False):
    stamp, _ = parse_slot(key)
    age = _utc(now) - stamp
    earliest = -timedelta(minutes=25) if allow_early else timedelta(seconds=0)
    if age < earliest or age > timedelta(minutes=10):
        raise RuntimeError('Yayın saati dışında: geç yayın yapılmadı')
    return True

def watchdog_slot(schedule, now=None):
    if schedule not in WATCHDOGS:
        return None
    source_cron, stage = WATCHDOGS[schedule]
    key, kind = scheduled_slot(source_cron, now)
    return key, kind, stage


def slot_completed(log_path, key, now=None):
    """Match exact new SLOT tags; use type/time window only for legacy records."""
    slot, kind = parse_slot(key)
    path = Path(log_path)
    if not path.exists():
        return False
    upper = min(_utc(now), slot + timedelta(hours=2))
    lower = slot - timedelta(minutes=35)
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [part.strip() for part in line.split("|")]
        if len(parts) < 4 or parts[0].upper().startswith(("LOCKED_", "MANUAL_SKIP")):
            continue
        is_long = parts[1].lower().startswith("uzun_")
        tags = [part for part in parts[5:] if part.startswith("SLOT=")]
        if tags:
            if f"SLOT={key}" in tags and ((kind == "long") == is_long):
                return True
            continue
        try:
            uploaded = datetime.strptime(parts[3], "%Y-%m-%d %H:%M").replace(tzinfo=UTC)
        except ValueError:
            continue
        if (kind == "long") == is_long and lower <= uploaded <= upper:
            return True
    return False


def slot_claimed(claims_path, key):
    parse_slot(key)
    path = Path(claims_path)
    return path.exists() and key in {
        line.strip() for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    }


def reserve_slot(claims_path, log_path, key):
    """Claim before any YouTube request. A claim is never automatically released."""
    parse_slot(key)
    if slot_completed(log_path, key) or slot_claimed(claims_path, key):
        return False
    # During the 19:30 -> 19:00 migration, never publish a second video
    # if either evening slot was already claimed or recorded on the same day.
    stamp, _ = parse_slot(key)
    if stamp.hour == 16 and stamp.minute in (0, 30):
        other = stamp.replace(minute=30 if stamp.minute == 0 else 0).strftime("%Y-%m-%dT%H:%MZ")
        if slot_claimed(claims_path, other) or slot_completed(log_path, other):
            return False
    path = Path(claims_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as claims:
        claims.write(key + "\n")
    return True


def reserve_main():
    key = os.environ.get("SLOT_KEY", "").strip()
    if key:
        parse_slot(key, recovery=True)
        if not slot_completed("uploaded.txt",key) and not slot_claimed("slot_claims.txt",key):
            require_publication_window(key,allow_early=True)
        allow = reserve_slot("slot_claims.txt", "uploaded.txt", key)
    else:
        allow = True  # ordinary explicit manual uploads are not assigned a schedule slot
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        output.write(f"allow={'true' if allow else 'false'}\n")
    print(f"SLOT KORUMASI: {key or 'manuel'} -> {'izin' if allow else 'önceden ayrılmış veya yayınlanmış'}")


def main():
    event = os.environ.get("EVENT_NAME", "")
    schedule = os.environ.get("EVENT_SCHEDULE", "").strip()
    rescue = os.environ.get("RECOVERY_SLOT", "").strip()
    key = kind = ""
    if event == "schedule":
        if schedule not in ACTIVE_SCHEDULES:
            raise ValueError("Eski veya tanımsız yayın tetikleyicisi reddedildi")
        key, kind = scheduled_slot(schedule)
        if schedule in EARLY_SCHEDULES:
            stamp, _ = parse_slot(key)
            age = _utc(None) - stamp
            if age < -timedelta(hours=4) or age > timedelta(hours=14):
                raise ValueError("Erken yayın tetikleyicisi güvenli zaman aralığı dışında")
        else:
            parse_slot(key, recovery=True)
    elif event == "workflow_dispatch" and rescue:
        _, kind = parse_slot(rescue, recovery=True)
        key = rescue
    elif rescue:
        raise ValueError("Rescue identifier allowed only on workflow_dispatch")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        output.write(f"key={key}\nkind={kind}\n")
    print(f"SLOT: {key or 'manuel/validasyon'} ({kind or '-'})")


if __name__ == "__main__":
    if sys.argv[1:] == ["reserve"]:
        reserve_main()
    elif not sys.argv[1:]:
        main()
    else:
        raise SystemExit("Unknown command")
