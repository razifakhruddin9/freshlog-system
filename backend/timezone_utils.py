"""
Utilitas zona waktu WIB (Asia/Jakarta, UTC+7) yang portabel di Windows & Linux.
Menghindari selisih tanggal antara server UTC (Railway) dan operasional toko di Indonesia.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

try:
    from zoneinfo import ZoneInfo

    WIB_TZ = ZoneInfo("Asia/Jakarta")
except Exception:
    # Fallback aman: WIB permanen UTC+7 tanpa DST
    WIB_TZ = timezone(timedelta(hours=7), name="WIB")


def now_wib() -> datetime:
    """Mengembalikan objek datetime saat ini dalam zona waktu WIB (UTC+7)."""
    return datetime.now(tz=WIB_TZ)


def today_wib() -> date:
    """Mengembalikan tanggal hari ini dalam zona waktu WIB (UTC+7)."""
    return now_wib().date()


def today_wib_str() -> str:
    """Mengembalikan string YYYY-MM-DD hari ini dalam WIB."""
    return today_wib().isoformat()


def iso_now_wib() -> str:
    """Mengembalikan timestamp ISO-8601 lengkap dengan offset +07:00."""
    return now_wib().isoformat(timespec="seconds")
