"""
K 線資料計算模組

將 539 開獎記錄轉換成每個號碼的 K 線圖資料。

K 線定義（以「間隔期數」為 Y 軸）：
  - gap (間隔) = 距離上次出現已過了幾期
  - open  = 本蠟燭週期第一筆的 gap 值
  - close = 本蠟燭週期最後一筆的 gap 值
  - high  = 週期內最大 gap（號碼最久沒出現）
  - low   = 週期內最小 gap（0 = 本期就出現）
  - volume = 號碼在週期內出現的次數
"""

from typing import TypedDict, List, Dict


class Candle(TypedDict):
    time: str    # ISO date 字串，代表該蠟燭最後一筆開獎日期
    open: float
    high: float
    low: float
    close: float
    volume: float


class NumberStats(TypedDict):
    number: int
    candles: list[Candle]
    last_gap: int          # 目前距上次出現已幾期
    total_appearances: int
    avg_gap: float


def compute_gaps(number: int, draws: List[dict]) -> List[dict]:
    """
    計算某個號碼在每一期的 gap 值。
    gap[i] = 距離上次出現已過了幾期（0 = 本期出現）
    """
    last_seen = -1
    result = []

    for i, draw in enumerate(draws):
        if number in draw["numbers"]:
            gap = 0
            last_seen = i
        else:
            gap = i - last_seen if last_seen >= 0 else i + 1

        result.append({
            "date": draw["date"],
            "gap": gap,
            "appeared": number in draw["numbers"],
        })

    return result


def build_candles(gap_series: List[dict], period: int = 10) -> List[Candle]:
    """
    將 gap 時間序列分組成 K 線蠟燭。
    period = 每根蠟燭代表幾期開獎。
    """
    candles: list[Candle] = []

    for i in range(0, len(gap_series), period):
        chunk = gap_series[i : i + period]
        if not chunk:
            continue

        gaps = [c["gap"] for c in chunk]
        appeared_count = sum(1 for c in chunk if c["appeared"])

        candle: Candle = {
            "time": chunk[-1]["date"],   # 蠟燭時間 = 最後一期日期
            "open": float(gaps[0]),
            "close": float(gaps[-1]),
            "high": float(max(gaps)),
            "low": float(min(gaps)),
            "volume": float(appeared_count),
        }
        candles.append(candle)

    return candles


def compute_all_numbers(
    draws: List[dict],
    period: int = 10,
) -> Dict[int, NumberStats]:
    """
    計算所有 1-39 號碼的 K 線資料。
    回傳 {number: NumberStats}
    """
    result: Dict[int, NumberStats] = {}

    for num in range(1, 40):
        gap_series = compute_gaps(num, draws)
        candles = build_candles(gap_series, period)

        total = sum(1 for g in gap_series if g["appeared"])
        all_gaps = [g["gap"] for g in gap_series if not g["appeared"]]
        avg_gap = sum(all_gaps) / len(all_gaps) if all_gaps else 0
        last_gap = gap_series[-1]["gap"] if gap_series else 0

        result[num] = NumberStats(
            number=num,
            candles=candles,
            last_gap=last_gap,
            total_appearances=total,
            avg_gap=round(avg_gap, 1),
        )

    return result


def get_summary(stats: Dict[int, NumberStats]) -> List[dict]:
    """
    產生號碼總覽清單（用於首頁）。
    包含熱門/冷門判斷。
    """
    items = []
    avg_appearances = sum(s["total_appearances"] for s in stats.values()) / 39

    for num, s in stats.items():
        candles = s["candles"]
        if len(candles) >= 2:
            last_close = candles[-1]["close"]
            prev_close = candles[-2]["close"]
            change_pct = (
                (last_close - prev_close) / prev_close * 100
                if prev_close > 0 else 0
            )
        else:
            change_pct = 0

        hot = s["total_appearances"] >= avg_appearances * 1.1
        cold = s["total_appearances"] <= avg_appearances * 0.9

        items.append({
            "number": num,
            "last_gap": s["last_gap"],
            "total_appearances": s["total_appearances"],
            "avg_gap": s["avg_gap"],
            "change_pct": round(change_pct, 2),
            "status": "hot" if hot else ("cold" if cold else "normal"),
        })

    return sorted(items, key=lambda x: x["last_gap"], reverse=True)


if __name__ == "__main__":
    from data_fetcher import get_draws

    draws = get_draws(100)
    stats = compute_all_numbers(draws, period=10)

    print("號碼 | 出現次數 | 目前間隔 | 平均間隔")
    print("-" * 40)
    for num in range(1, 10):
        s = stats[num]
        print(f"  {num:2d} | {s['total_appearances']:8d} | {s['last_gap']:8d} | {s['avg_gap']:8.1f}")
