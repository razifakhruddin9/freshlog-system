from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List

NAMA_BULAN = [
    "Jan", "Feb", "Mar", "Apr", "Mei", "Jun",
    "Jul", "Agu", "Sep", "Okt", "Nov", "Des",
]


def _extract_month(waktu_str: Any, target_year: int) -> int | None:
    if not waktu_str:
        return None
    raw = str(waktu_str).strip()
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if dt.year == target_year:
            return dt.month
    except ValueError:
        if len(raw) >= 7 and raw[:4].isdigit() and raw[5:7].isdigit():
            if int(raw[:4]) == target_year:
                return int(raw[5:7])
    return None


def _sum_items_qty(record: Dict[str, Any]) -> int:
    items = record.get("items") or []
    if not isinstance(items, list):
        return 0
    total = 0
    for it in items:
        if isinstance(it, dict):
            try:
                total += int(float(it.get("qty") or it.get("jumlah") or 0))
            except (ValueError, TypeError):
                pass
    return total


def hitung_riwayat_riil(
    tahun: int,
    sales: List[Dict[str, Any]],
    purchases: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Mengagregasi total pembelian & penjualan per bulan langsung dari transaksi riil database.
    """
    beli_per_bulan = [0] * 12
    jual_per_bulan = [0] * 12

    for po in purchases:
        bulan = _extract_month(po.get("waktu"), tahun)
        if bulan is not None and 1 <= bulan <= 12:
            beli_per_bulan[bulan - 1] += _sum_items_qty(po)

    for inv in sales:
        bulan = _extract_month(inv.get("waktu"), tahun)
        if bulan is not None and 1 <= bulan <= 12:
            jual_per_bulan[bulan - 1] += _sum_items_qty(inv)

    data = [
        {
            "bulan": NAMA_BULAN[i],
            "pembelian": beli_per_bulan[i],
            "penjualan": jual_per_bulan[i],
        }
        for i in range(12)
    ]

    return {
        "tahun": tahun,
        "source": "supabase_real",
        "data": data,
        "catatan": "DATA TRANSAKSI RIIL",
    }


def hitung_riwayat(tahun: int) -> Dict[str, Any]:
    """
    Fallback simulasi deterministik jika belum ada transaksi tersimpan di database untuk tahun terkait.
    """
    import random

    rng = random.Random(tahun)
    data = []
    for bulan in NAMA_BULAN:
        pembelian = rng.randint(300, 500)
        penjualan = int(pembelian * rng.uniform(0.80, 0.95))
        data.append({
            "bulan": bulan,
            "pembelian": pembelian,
            "penjualan": penjualan,
        })

    return {
        "tahun": tahun,
        "source": "simulasi_fallback",
        "data": data,
        "catatan": "DATA SIMULASI (belum ada transaksi database untuk tahun ini)",
    }
