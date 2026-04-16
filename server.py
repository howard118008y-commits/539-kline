"""
539 K 線圖 HTTP 伺服器
啟動：python3 server.py
預設 port: 8539
"""

import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, parse_qs

from data_fetcher import get_draws, CACHE_FILE
from kline_calculator import compute_all_numbers, get_summary

STATIC_DIR = os.path.dirname(os.path.abspath(__file__))

# ── 全域資料（可熱更新）─────────────────────────────────────
_state = {}


def _reload_data(force_refresh: bool = False):
    print("[資料] 載入開獎資料...")
    draws = get_draws(500, force_refresh=force_refresh)
    print("[資料] 計算 K 線資料...")
    stats = compute_all_numbers(draws, period=10)
    summary = get_summary(stats)

    # 判斷資料來源
    source = "sample"
    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, encoding="utf-8") as f:
                cache = json.load(f)
            # 如果快取第一筆日期不是今天產生的樣本，就算真實資料
            if cache.get("draws") and cache["draws"][0]["date"] < "2026-04-17":
                source = "real"
            elif cache.get("draws"):
                source = "real"
        except Exception:
            pass

    latest_date = draws[-1]["date"] if draws else "—"

    _state.update({
        "draws": draws,
        "stats": stats,
        "summary": summary,
        "source": source,
        "latest_date": latest_date,
        "total_draws": len(draws),
    })
    print(f"[資料] 完成！{len(draws)} 筆，最新：{latest_date}")


_reload_data()


# ── HTTP 工具 ──────────────────────────────────────────────

def json_response(handler, data, status=200):
    body = json.dumps(data, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Access-Control-Allow-Origin", "*")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def file_response(handler, path, content_type):
    try:
        with open(path, "rb") as f:
            body = f.read()
        handler.send_response(200)
        handler.send_header("Content-Type", content_type)
        handler.send_header("Content-Length", str(len(body)))
        handler.end_headers()
        handler.wfile.write(body)
    except FileNotFoundError:
        handler.send_response(404)
        handler.end_headers()


# ── 路由處理 ───────────────────────────────────────────────

class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print(f"  {self.address_string()} {fmt % args}")

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if path == "/api/summary":
            json_response(self, _state["summary"])

        elif path == "/api/candles":
            number = int(qs.get("number", ["1"])[0])
            if 1 <= number <= 39:
                stats = _state["stats"][number]
                json_response(self, {
                    "number": number,
                    "candles": stats["candles"],
                    "last_gap": stats["last_gap"],
                    "total_appearances": stats["total_appearances"],
                    "avg_gap": stats["avg_gap"],
                })
            else:
                json_response(self, {"error": "號碼需在 1-39 之間"}, 400)

        elif path == "/api/draws":
            limit = int(qs.get("limit", ["20"])[0])
            json_response(self, _state["draws"][-limit:])

        elif path == "/api/heatmap":
            recent = _state["draws"][-50:]
            heat = {i: 0 for i in range(1, 40)}
            for draw in recent:
                for n in draw["numbers"]:
                    heat[n] += 1
            json_response(self, heat)

        elif path == "/api/meta":
            json_response(self, {
                "source": _state["source"],
                "total_draws": _state["total_draws"],
                "latest_date": _state["latest_date"],
            })

        elif path in ("/", "/index.html"):
            file_response(self, os.path.join(STATIC_DIR, "index.html"), "text/html; charset=utf-8")

        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/refresh":
            print("[更新] 強制重新爬取資料...")
            _reload_data(force_refresh=True)
            json_response(self, {
                "ok": True,
                "total_draws": _state["total_draws"],
                "latest_date": _state["latest_date"],
            })
        else:
            self.send_response(404)
            self.end_headers()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8539))
    server = HTTPServer(("0.0.0.0", port), Handler)
    print(f"\n✅ 伺服器啟動成功！")
    print(f"   請在瀏覽器開啟：http://localhost:{port}")
    print(f"   按 Ctrl+C 停止\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[停止] 伺服器已關閉")
