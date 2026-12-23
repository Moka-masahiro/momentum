"""投資の森の日経平均PER表。確定した日経平均の終値と照合できたEPSを1件だけ残す。"""
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import logging
import math
from pathlib import Path
import re
import unicodedata
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.robotparser import RobotFileParser

from bs4 import BeautifulSoup

import market_days
import secure

log = logging.getLogger("nikkei_eps")
PAGE = "https://nikkeiyosoku.com/nikkeiper/"
ROBOTS = "https://nikkeiyosoku.com/robots.txt"
AGENT = "MomentumEPS/1.0"
CENT = Decimal("0.01")
HEADER = ["日付", "日経平均", "前日差", "PER", "PBR", "EPS", "BPS"]


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _get(url: str, mime: str, limit: int) -> bytes:
    req = Request(url, headers={"User-Agent": AGENT, "Accept": mime})
    with build_opener(_NoRedirect()).open(req, timeout=6) as res:
        if res.status != 200 or res.headers.get_content_type() != mime:
            raise ValueError("予期しない応答")
        raw = res.read(limit + 1)
        if not raw or len(raw) > limit:
            raise ValueError("応答サイズが範囲外")
        return raw


def public_page() -> bytes:
    """毎回 robots.txt を確認し、公開ページだけを読む。リダイレクト・外部データ・スクリプトは辿らない。"""
    rules = _get(ROBOTS, "text/plain", 512_000).decode("utf-8-sig")
    robot = RobotFileParser(ROBOTS)
    robot.parse(rules.splitlines())
    # 標準ライブラリで解釈できないワイルドカードなどは許可とみなさない。
    if (not re.search(r"(?im)^\s*user-agent\s*:", rules)
            or re.search(r"(?im)^\s*disallow\s*:[^\n#]*[*$]", rules)
            or not robot.can_fetch(AGENT, PAGE)):
        raise ValueError("公開ページの自動アクセス可否を確認できません")
    return _get(PAGE, "text/html", 2_000_000)


def _text(node) -> str:
    return "".join(unicodedata.normalize("NFKC", node.get_text()).upper().split())


def _number(cell) -> Decimal:
    text = _text(cell).removesuffix("円").removesuffix("倍")
    if not re.fullmatch(r"(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]{1,2})?", text):
        raise ValueError("数値形式が不正")
    return Decimal(text.replace(",", ""))


def _quote(cells, expected_close: float) -> dict:
    close, per, eps = (_number(cells[HEADER.index(k)]) for k in ("日経平均", "PER", "EPS"))
    if min(close, per, eps) <= 0 or abs(close - Decimal(str(expected_close))) > CENT:
        raise ValueError("日経平均の終値が不一致")
    if (close / per).quantize(CENT, rounding=ROUND_HALF_UP) != eps:
        raise ValueError("終値・PER・EPSが不一致")
    return {"value": float(eps), "close": float(close), "per": float(per)}


def parse_page(html: bytes | str, closes: dict[str, float]) -> dict | None:
    """見出しの年を基準に直近2か月の月日を復元し、日付と価格が確かめられた行だけ使う。"""
    try:
        text = html.decode("utf-8") if isinstance(html, bytes) else html
        # 公開表では行タグと属性の間の空白が抜けていることがある。
        soup = BeautifulSoup(re.sub(r'<tr(?=class=)', '<tr ', text), "html.parser")
        if not soup.find("link", rel="canonical", href=PAGE):
            return None
        stamps = [re.fullmatch(r"日経平均PER\((\d{4})年(\d{1,2})月(\d{1,2})日\)", _text(h))
                  for h in soup.find_all("h4")]
        [stamp] = [date(*map(int, m.groups())) for m in stamps if m]
        [table] = [t for t in soup.find_all("table") if [_text(c) for c in t.find_all("th")] == HEADER]
        heading = table.find_previous("h4")
        if not heading or not _text(heading).startswith("日経平均PER・PBR"):
            return None

        matches = {}
        last = None
        for row in table.select("tbody > tr"):
            cells = row.find_all("td", recursive=False)
            if len(cells) != len(HEADER):
                return None
            month, day = map(int, _text(cells[0]).split("/"))
            d = date(stamp.year - int(month > stamp.month), month, day)
            if (last is None and d != stamp) or (last and d >= last) or (stamp - d).days > 92:
                return None
            last = d
            if d.isoformat() in closes:
                matches[d] = _quote(cells, closes[d.isoformat()])
    except (ValueError, InvalidOperation, OverflowError):
        return None
    if not matches:
        return None
    day = max(matches)
    current = matches[day]
    prior = matches.get(market_days.previous_trading_day(day))
    change = round(current["value"] - prior["value"], 2) if prior else None
    return {"date": day.isoformat(), **current, "change": change}


def _previous_close(as_of: str) -> float:
    """日足で前営業日が欠落した場合に限り、当日1日分のチャートの前日終値を確認する。"""
    import yfinance as yf

    ticker = yf.Ticker("^N225")
    day = ticker.history(period="1d", interval="1d", auto_adjust=False, timeout=6)
    if len(day) != 1 or day.index[0].tz_convert("Asia/Tokyo").date().isoformat() != as_of:
        raise ValueError("1日分のチャートの日付が不一致")
    meta = ticker.history_metadata
    if (meta.get("symbol") != "^N225" or meta.get("exchangeTimezoneName") != "Asia/Tokyo"
            or meta.get("dataGranularity") != "1d"):
        raise ValueError("日経平均の1日分のチャートを確認できません")
    close = float(meta["chartPreviousClose"])
    if not math.isfinite(close) or close <= 0:
        raise ValueError("前日終値が不正")
    return close


def update(path: Path, key: bytes, index, as_of: str, session: str, *, refresh: bool) -> dict | None:
    """前場・取引中の値は除外。更新できなければ暗号化して残した前回値を日付つきで返す。"""
    if index is None or index.empty:
        return None
    prior = market_days.previous_trading_day(date.fromisoformat(as_of)).isoformat()
    target = prior if session in ("am", "intraday") else as_of
    final = index[index.index.strftime("%Y-%m-%d") <= target].dropna()
    closes = {d.strftime("%Y-%m-%d"): float(v) for d, v in final.tail(32).items() if math.isfinite(v) and v > 0}
    cached = None
    if path.is_file():
        try:
            old = secure.open_sealed(path.read_bytes(), key)
            # 昨日すでに照合済みなら、今日の日足に抜けがあっても速報でその値を使える。
            if old["date"] == prior and prior not in closes:
                closes[prior] = old["close"]
            if old["date"] in closes and abs(old["close"] - closes[old["date"]]) <= .01:
                cached = old
        except Exception:
            log.warning("前回の日経平均EPSを読み込めません")
    if refresh and prior not in closes and (not cached or cached["date"] < target):
        try:
            closes[prior] = _previous_close(as_of)
        except Exception as exc:
            log.warning("日経平均の前日終値を補完できません（%s）", type(exc).__name__)
    if refresh and closes and (not cached or cached["date"] < max(closes)):
        try:
            recent = {day: closes[day] for day in sorted(closes)[-3:]}
            fresh = parse_page(public_page(), recent)
            if fresh and (not cached or fresh["date"] > cached["date"]):
                cached = fresh
                path.parent.mkdir(parents=True, exist_ok=True)
                tmp = path.with_name(path.name + ".tmp")
                tmp.write_bytes(secure.seal(fresh, key))
                tmp.replace(path)
                log.info("投資の森の日経平均EPSを終値と照合して保存（%s）", fresh["date"])
            elif not fresh:
                log.warning("投資の森の表と確定終値を照合できません")
        except Exception as exc:
            log.warning("日経平均EPSの更新を見送ります（%s）", type(exc).__name__)
    return {**cached, "previous": cached["date"] < target} if cached else None
