"""
539 歷史資料模組
- 從 lotto-8.com 爬取真實開獎記錄
- 本地 JSON 快取，避免重複抓取
- 快取超過 6 小時或不存在時才重新抓取
- 無法連線時使用內建樣本資料
"""

import json
import os
import random
import re
import ssl
import time
import urllib.request
from datetime import datetime, timedelta
from typing import List, Optional

# 雲端環境用 /tmp（不持久），本機用專案目錄
_project_dir = os.path.dirname(os.path.abspath(__file__))
CACHE_FILE = os.path.join(
    "/tmp" if os.environ.get("RENDER") or os.environ.get("RAILWAY_ENVIRONMENT") else _project_dir,
    "draws_cache.json",
)
CACHE_TTL_HOURS = 6

# SSL context（跳過自簽憑證驗證）
_ssl_ctx = ssl.create_default_context()
_ssl_ctx.check_hostname = False
_ssl_ctx.verify_mode = ssl.CERT_NONE


# ── 爬蟲 ───────────────────────────────────────────────────

def _fetch_page(page: int) -> str:
    if page == 1:
        url = "https://www.lotto-8.com/listLto539.asp"
    else:
        url = f"https://www.lotto-8.com/listLto539.asp?indexpage={page}&orderby=new"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=10, context=_ssl_ctx) as r:
        return r.read().decode("utf-8", errors="replace")


def _parse_page(raw: str) -> List[dict]:
    """解析單頁 HTML，回傳 [{date, numbers}, ...]。"""
    blocks = re.split(r"(\d{4}/\d{2}/\d{2})</span>", raw)
    results = []
    for i in range(1, len(blocks), 2):
        date_str = blocks[i].replace("/", "-")
        block = blocks[i + 1] if i + 1 < len(blocks) else ""
        raw_nums = re.findall(r'ltono\d+">\s*(\d+)\s*<', block)[:5]
        if len(raw_nums) == 5:
            results.append({
                "date": date_str,
                "numbers": sorted(int(n) for n in raw_nums),
            })
    return results


def scrape_draws(target: int = 500, delay: float = 0.3) -> Optional[List[dict]]:
    """
    爬取真實 539 開獎資料。
    target: 目標筆數（每頁 30 筆）
    delay:  每頁請求間隔（秒），避免對伺服器造成負擔
    """
    all_draws: List[dict] = []
    pages_needed = (target + 29) // 30

    print(f"[爬蟲] 開始抓取，目標 {target} 筆（約 {pages_needed} 頁）...")
    try:
        for page in range(1, pages_needed + 1):
            raw = _fetch_page(page)
            draws = _parse_page(raw)
            if not draws:
                print(f"[爬蟲] 第 {page} 頁無資料，停止")
                break
            all_draws.extend(draws)
            print(f"[爬蟲] 第 {page}/{pages_needed} 頁 ✓  累積 {len(all_draws)} 筆", end="\r")
            if len(all_draws) >= target:
                break
            if page < pages_needed:
                time.sleep(delay)

        print()  # 換行
        # 移除重複日期、按日期排序
        seen = set()
        unique = []
        for d in all_draws:
            if d["date"] not in seen:
                seen.add(d["date"])
                unique.append(d)
        unique.sort(key=lambda x: x["date"])
        print(f"[爬蟲] 完成，共 {len(unique)} 筆真實資料")
        return unique

    except Exception as e:
        print(f"\n[爬蟲] 失敗：{e}")
        return None


# ── 快取 ───────────────────────────────────────────────────

def _load_cache() -> Optional[dict]:
    try:
        with open(CACHE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def _save_cache(draws: List[dict]) -> None:
    data = {
        "fetched_at": datetime.now().isoformat(),
        "draws": draws,
    }
    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"[快取] 已儲存 {len(draws)} 筆至 {os.path.basename(CACHE_FILE)}")


def _cache_is_fresh(cache: dict) -> bool:
    try:
        fetched = datetime.fromisoformat(cache["fetched_at"])
        age_hours = (datetime.now() - fetched).total_seconds() / 3600
        return age_hours < CACHE_TTL_HOURS
    except Exception:
        return False


# ── 樣本資料（無網路時備援）─────────────────────────────────

def generate_sample_data(num_draws: int = 500) -> List[dict]:
    """
    產生模擬 539 資料（固定種子可重現）。
    格式與真實資料相同。
    """
    random.seed(42)
    draws = []
    current_date = datetime(2026, 4, 17)
    skip_weekdays = {6}  # 週日不開獎

    for _ in range(num_draws):
        while current_date.weekday() in skip_weekdays:
            current_date -= timedelta(days=1)
        numbers = sorted(random.sample(range(1, 40), 5))
        draws.append({
            "date": current_date.strftime("%Y-%m-%d"),
            "numbers": numbers,
        })
        current_date -= timedelta(days=1)

    draws.reverse()
    return draws


# ── 主要入口 ───────────────────────────────────────────────

def get_draws(limit: int = 500, force_refresh: bool = False) -> List[dict]:
    """
    取得開獎資料（優先序：快取 > 爬蟲 > 樣本資料）。
    force_refresh=True 可強制重新爬取。
    """
    # 1. 嘗試讀快取
    if not force_refresh:
        cache = _load_cache()
        if cache and _cache_is_fresh(cache):
            draws = cache["draws"]
            print(f"[資料] 使用快取（{cache['fetched_at'][:16]}，共 {len(draws)} 筆）")
            return draws[-limit:]

    # 2. 爬蟲
    draws = scrape_draws(target=max(limit, 500))
    if draws:
        _save_cache(draws)
        return draws[-limit:]

    # 3. 舊快取（過期但仍可用）
    cache = _load_cache()
    if cache and cache.get("draws"):
        draws = cache["draws"]
        print(f"[資料] 網路失敗，使用過期快取（{len(draws)} 筆）")
        return draws[-limit:]

    # 4. 樣本資料
    print(f"[資料] 無網路，使用樣本資料（{limit} 筆）")
    return generate_sample_data(limit)


if __name__ == "__main__":
    draws = get_draws(limit=500, force_refresh=True)
    print(f"\n最新 5 筆開獎：")
    for d in draws[-5:]:
        print(f"  {d['date']}  {d['numbers']}")
