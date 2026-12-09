"""データの取得。どれも登録・APIキー不要。

- 銘柄一覧: JPX の「東証上場銘柄一覧」（Excel）。銘柄名・市場区分・33業種
- 日足: yfinance（Yahoo Finance の非公式API）。**毎回2年分を取り直す**
- 値動きの理由の手がかり（取れなくても本体は公開する。下の節を参照）

毎回取り直すのは、差分だけ足していくと株式分割の調整が取得の時期ごとにずれて
価格に段差が残るため（Stock Advisor で実際に起きた）。取得時間はリクエストの回数で
決まり、期間の長さではほとんど変わらない（200銘柄で 1か月分 8.7秒、1年分 6.6秒）。
2年分あると、検証（指標がその後のリターンを説明できたか）の期間を1年半取れる。

Yahoo はクラウドからの大量アクセスを一時的に断ることがある（HTTP 429）。
その場合は時間を置いてやり直し、それでも取れなかった銘柄は諦めて記録する。
"""
import html
import io
import json
import logging
import re
import time
import urllib.request
from datetime import date, timedelta

import pandas as pd

import market_days

logger = logging.getLogger(__name__)

# 銘柄一覧のファイルは置き場所や形式が変わることがある（2026-09 に .xls → .xlsx に変わり、
# 古いURLは 404 になった）。一覧ページからその時点のリンクを探し、見つからなければ既知のURLを使う
JPX_PAGE = "https://www.jpx.co.jp/markets/statistics-equities/misc/01.html"
JPX_URL = "https://www.jpx.co.jp/markets/statistics-equities/misc/tvdivq0000001vg2-att/data_j.xlsx"
# ETFやREITなど、個別株でないものは除外する
EXCLUDED_MARKETS = ("ETF", "ETN", "REIT", "出資証券", "インフラファンド", "PRO Market")

PERIOD = "2y"
BATCH_SIZE = 200
RETRY_WAITS = (15, 60, 180)    # 取れなかった分を取り直すまでの待ち時間（秒）
BATCH_PAUSE = 1.0              # バッチの間の小休止（連続アクセスを和らげる）


def fetch_master(timeout: int = 120) -> pd.DataFrame:
    """JPX の銘柄一覧（個別株のみ）。列: code, name, market, sector33, sector17, scale"""
    url = _jpx_file_url(timeout)
    content = _get(url, timeout)
    df = pd.read_excel(io.BytesIO(content), dtype=str)   # .xls / .xlsx は中身から判別される
    required = {"コード", "銘柄名", "市場・商品区分", "33業種区分", "17業種区分"}
    missing = required - set(df.columns)
    if missing:
        raise RuntimeError(f"JPXのファイル形式が変わっています（不足列: {missing}）")

    rows = []
    for d in df.to_dict("records"):
        code = str(d.get("コード") or "").strip()
        market = str(d.get("市場・商品区分") or "").strip()
        if not code or not market or market == "-" or any(x in market for x in EXCLUDED_MARKETS):
            continue
        rows.append({
            "code": code,
            "name": str(d.get("銘柄名") or "").strip(),
            "market": market,
            "sector33": _clean(d.get("33業種区分")),
            "sector17": _clean(d.get("17業種区分")),
            "scale": _clean(d.get("規模区分")),
        })
    logger.info("JPX master: %d stocks", len(rows))
    return pd.DataFrame(rows)


def _get(url: str, timeout: int) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _jpx_file_url(timeout: int) -> str:
    try:
        html = _get(JPX_PAGE, timeout).decode("utf-8", "replace")
        m = re.search(r'href="([^"]*data_j\.xlsx?)"', html)
        if m:
            href = m.group(1)
            return href if href.startswith("http") else "https://www.jpx.co.jp" + href
        logger.warning("JPX page has no data_j link; using the known URL")
    except Exception as e:
        logger.warning("JPX page failed (%s); using the known URL", e)
    return JPX_URL


def _clean(v) -> str | None:
    if v is None:
        return None
    s = str(v).strip()
    return None if s in ("", "-", "nan") else s


def fetch_bars(codes: list[str], period: str = PERIOD) -> tuple[pd.DataFrame, list[str]]:
    """全銘柄の日足。戻り値は (縦持ちの日足, 取れなかった銘柄)。"""
    parts: list[pd.DataFrame] = []
    pending = list(codes)
    for attempt, wait in enumerate((0,) + RETRY_WAITS):
        if not pending:
            break
        if wait:
            logger.warning("retrying %d stocks after %ds (attempt %d)", len(pending), wait, attempt + 1)
            time.sleep(wait)
        still = []
        for i in range(0, len(pending), BATCH_SIZE):
            batch = pending[i:i + BATCH_SIZE]
            got = _download(batch, period)
            if not got.empty:
                parts.append(got)
            done = set(got["code"].unique()) if not got.empty else set()
            still += [c for c in batch if c not in done]
            time.sleep(BATCH_PAUSE)
        logger.info("fetched %d / %d stocks", len(pending) - len(still), len(pending))
        pending = still
    bars = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(
        columns=["date", "code", "open", "high", "low", "close", "volume"])
    return bars, pending


def _download(codes: list[str], period: str) -> pd.DataFrame:
    import yfinance as yf

    symbols = {f"{c}.T": c for c in codes}
    try:
        df = yf.download(list(symbols), period=period, interval="1d", auto_adjust=False,
                         progress=False, group_by="ticker", threads=True)
    except Exception as e:   # レート制限などはまとめて取り直しに回す
        logger.warning("download failed for %d stocks: %s", len(codes), e)
        return pd.DataFrame()
    if df is None or df.empty:
        return pd.DataFrame()
    out = []
    for sym, code in symbols.items():
        try:
            sub = df[sym] if isinstance(df.columns, pd.MultiIndex) else df
        except KeyError:
            continue
        sub = sub.dropna(subset=["Close"])
        if sub.empty:
            continue
        out.append(pd.DataFrame({
            "date": sub.index.strftime("%Y-%m-%d"),
            "code": code,
            "open": sub["Open"].to_numpy(dtype=float),
            "high": sub["High"].to_numpy(dtype=float),
            "low": sub["Low"].to_numpy(dtype=float),
            "close": sub["Close"].to_numpy(dtype=float),
            "volume": sub["Volume"].fillna(0).to_numpy(dtype=float),
        }))
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame()


def fetch_index(symbol: str = "^N225", period: str = PERIOD) -> pd.Series:
    """指数の終値（日付の昇順）。"""
    import yfinance as yf

    for wait in (0,) + RETRY_WAITS:
        if wait:
            time.sleep(wait)
        try:
            h = yf.Ticker(symbol).history(period=period, interval="1d", auto_adjust=False)
        except Exception as e:
            logger.warning("index %s failed: %s", symbol, e)
            continue
        if h is not None and not h.empty:
            s = h["Close"].dropna()
            s.index = pd.to_datetime(s.index.strftime("%Y-%m-%d"))
            return s.sort_index()
    logger.warning("index %s: no data", symbol)
    return pd.Series(dtype=float)


# --- 値動きの理由の手がかり ------------------------------------------------------
# どれも取れなかったら無しで続ける（株価と指標は公開する）。画面には「取得できず」と出す。
#
# 適時開示: 東証の TDnet は robots.txt で自動取得をすべて禁止しているので、直接は取りに行かない。
# 「やのしん TDnet WEB-API」（個人運営の無料API。情報収集・分析目的の利用を想定している）から取る。
# 期間をまとめて頼むと、件数が多いとき（決算期の1か月など）に空の結果が返るので、1日ずつ取る。
# 1日の件数は多い日でも3,000件弱（2026-02-13 で 2,694件）。
TDNET_API = "https://webapi.yanoshin.jp/webapi/tdnet/list/{day}.json?limit=5000"
TDNET_PAUSE = 0.3
TDNET_PDF = "https://www.release.tdnet.info/inbs/"

# JPX の公表ファイル（ページからその時点のリンクを探す）
SHORT_PAGE = "https://www.jpx.co.jp/markets/public/short-selling/index.html"       # 空売り残高（毎日）
SHORT_FILES = 5    # 空売り残高は「その日に届いた報告」だけが載るので、数日分を合わせて見る
# 信用取引残高等のページ群。2026-09-28 の公表形式の変更でページ番号が振り直された
# （品貸料が 01 → 02 に移り、その日の逆日歩が取れなかった）。番号に頼らず、ファイル名で探す
MARGIN_PAGES = tuple(f"https://www.jpx.co.jp/markets/statistics-equities/margin/{p}.html"
                     for p in ("index", "01", "02", "03", "04", "05"))
FLAGS_FILE = r"(?:\d{8}_mtdaily|mtdailyk\d+)\.xlsx?"   # 日々公表銘柄等信用取引残高（毎日・Excel）
PREMIUM_FILE = r"Premium_Charges\.xlsx?"               # 品貸料＝逆日歩（毎日・Excel）
MARGIN_FILE = r"\d{8}_mtall\.pdf"                      # 銘柄別信用取引残高（全銘柄・毎日・PDF のみ）
MIN_MARGIN_ROWS = 3000     # これより少なく読めたら形式が変わったとみなして使わない（2026-09-25 分は 4,254 行）


def code4(v) -> str | None:
    """証券コードを4文字にそろえる（TDnet・JPX の5桁 "72030"・"464A0" → "7203"・"464A"）。"""
    if v is None:
        return None
    s = str(v).strip().upper()
    if s.endswith(".0"):
        s = s[:-2]
    if len(s) == 5 and s.endswith("0"):
        s = s[:4]
    return s if re.fullmatch(r"\d{3}[0-9A-Z]", s) else None


def fetch_disclosures(start: date, end: date, timeout: int = 60) -> tuple[pd.DataFrame, set[date]]:
    """start〜end（暦日）の適時開示。戻り値は (開示の一覧, 取得できた日の集合)。

    一覧の列: time（日本時間）, code, title, url（TDnet の PDF。無ければ None）
    """
    rows: list[dict] = []
    ok: set[date] = set()
    day = start
    while day <= end:
        url = TDNET_API.format(day=day.strftime("%Y%m%d"))
        for attempt in range(2):
            try:
                rows += parse_disclosures(json.loads(_get(url, timeout)))
                ok.add(day)
                break
            except Exception as e:  # その日だけ諦める（その日を含む判定は「未判定」になる）
                if attempt:
                    logger.warning("disclosures %s failed: %s", day, e)
                else:
                    time.sleep(5)
        time.sleep(TDNET_PAUSE)
        day += timedelta(days=1)
    logger.info("disclosures: %d items, %d/%d days", len(rows), len(ok), (end - start).days + 1)
    return pd.DataFrame(rows, columns=["time", "code", "title", "url"]), ok


def parse_disclosures(doc: dict) -> list[dict]:
    """やのしん API の応答を行のリストにする。

    - 各行が {"Tdnet": {...}} で包まれている日と、包まれていない日がある（2026-08-06 は後者）
    - 件数が多すぎると total_count=1 で items が空になる。件数が合わなければ失敗にする
    """
    items = doc.get("items") or []
    total = doc.get("total_count")
    if total is not None and int(total) != len(items):
        raise ValueError(f"件数が合いません（total_count={total}, items={len(items)}）")
    out = []
    for x in items:
        t = x.get("Tdnet", x) if isinstance(x, dict) else None
        if not isinstance(t, dict):
            continue
        code = code4(t.get("company_code"))     # ETF・ETN（末尾が0以外の5桁）はここで落ちる
        title = html.unescape(str(t.get("title") or "")).strip()   # "S&amp;P500" のような表記を戻す
        when = pd.to_datetime(t.get("pubdate"), errors="coerce")
        if code and title and not pd.isna(when):
            out.append({"time": when, "code": code, "title": title, "url": _tdnet_url(t.get("document_url"))})
    return out


def _tdnet_url(u) -> str | None:
    """PDF のリンク。API の転送用URL（rd.php?…）は外して TDnet を直接指す。TDnet 以外は使わない。"""
    if not isinstance(u, str):
        return None
    u = u.split("rd.php?", 1)[-1]
    return u if u.startswith(TDNET_PDF) else None


def _jpx_links(page: str, pattern: str, timeout: int) -> list[str]:
    text = _get(page, timeout).decode("utf-8", "replace")
    links = dict.fromkeys(re.findall(rf'href="([^"]*{pattern})"', text))
    return [h if h.startswith("http") else "https://www.jpx.co.jp" + h for h in links]


def _jpx_find(pattern: str, timeout: int) -> list[str]:
    """信用取引残高等のページを順に見て、ファイル名が pattern に合うリンクを返す（新しい日付を先に）。"""
    for page in MARGIN_PAGES:
        try:
            links = _jpx_links(page, pattern, timeout)
        except Exception as e:
            logger.warning("JPX page %s failed: %s", page, e)
            continue
        if links:
            return sorted(links, key=lambda u: re.findall(r"\d{8}", u.rsplit("/", 1)[-1]) or [""], reverse=True)
    return []


def _file_date(url: str) -> str | None:
    """ファイル名の先頭の日付（20260925_mtall.pdf → 2026-09-25）。JPX の新形式では申込日。"""
    m = re.match(r"(\d{4})(\d{2})(\d{2})_", url.rsplit("/", 1)[-1])
    return f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else None


def _excel(url: str, timeout: int) -> pd.DataFrame:
    return pd.read_excel(io.BytesIO(_get(url, timeout)), header=None, dtype=str)


def _header_row(raw: pd.DataFrame, *names: str) -> tuple[int, dict[str, int]]:
    """見出しの行を探し、{見出し（空白を除いたもの）: 列番号} を返す。形式が変わったら例外。"""
    for i in range(min(len(raw), 30)):
        cells = {re.sub(r"\s+", "", str(v)): j for j, v in enumerate(raw.iloc[i]) if isinstance(v, str)}
        if all(any(n in k for k in cells) for n in names):
            return i, cells
    raise RuntimeError(f"見出しが見つかりません（形式が変わった可能性）: {names}")


def _col(cells: dict[str, int], name: str, exact: bool = False) -> int:
    for k, j in cells.items():
        if (k == name) if exact else (name in k):
            return j
    raise RuntimeError(f"列が見つかりません: {name}")


def short_position_links(timeout: int = 60) -> dict[str, str]:
    """JPX に載っている空売り残高のファイル {公表日 "2026-12-08": URL}（新しい日を先に）。

    ファイル名の日付は公表日（2026-12-08 に確認: 20261208_Short_Positions.xls の計算日は 12/03〜12/07）。
    ページには直近6営業日分ほどが載る。
    """
    links = _jpx_links(SHORT_PAGE, r"\d{8}_Short_Positions\.xlsx?", timeout)
    out = {}
    for u in links:
        d = re.search(r"(\d{4})(\d{2})(\d{2})_Short", u)
        out[f"{d.group(1)}-{d.group(2)}-{d.group(3)}"] = u
    return dict(sorted(out.items(), reverse=True))


def fetch_short_position_file(url: str, timeout: int = 60) -> pd.DataFrame:
    """空売り残高のファイル1つ（その日に届いた報告）。列は parse_short_positions と同じ。"""
    return parse_short_positions(_excel(url, timeout))


def fetch_short_positions(timeout: int = 60) -> pd.DataFrame:
    """直近数日分の空売り残高の報告（発行済株式の0.5%以上の空売りをしている機関ごと）。"""
    links = list(short_position_links(timeout).values())[:SHORT_FILES]
    if not links:
        raise RuntimeError("空売り残高のファイルが見つかりません")
    parts = [parse_short_positions(_excel(u, timeout)) for u in links]
    df = pd.concat(parts, ignore_index=True).drop_duplicates(["code", "holder", "calc_date"])
    logger.info("short positions: %d reports from %d files", len(df), len(links))
    return df


def parse_short_positions(raw: pd.DataFrame) -> pd.DataFrame:
    """列: code, holder, calc_date, ratio, prev_ratio, shares（割合は小数。0.0498 = 4.98%。shares は空売り残高の株数）

    株数（「空売り残高数量」）の列が無いときは shares を空にする（割合だけでも読めるように）。
    直近の報告の株数はファイルに載っていない（直近は割合だけ）。
    """
    i, cells = _header_row(raw, "銘柄コード", "空売り残高割合", "直近空売り残高割合")
    cols = {
        "calc_date": _col(cells, "計算年月日", exact=True),
        "code": _col(cells, "銘柄コード"),
        "holder": _col(cells, "商号・名称・氏名", exact=True),
        "ratio": _col(cells, "空売り残高割合", exact=True),
        "prev_ratio": _col(cells, "直近空売り残高割合", exact=True),
    }
    try:
        cols["shares"] = _col(cells, "空売り残高数量", exact=True)
    except RuntimeError:
        pass
    body = raw.iloc[i + 1:, list(cols.values())]
    body.columns = list(cols)
    body = body.assign(code=body["code"].map(code4)).dropna(subset=["code", "holder"])
    shares = (pd.to_numeric(body["shares"].astype(str).str.replace(",", ""), errors="coerce")
              if "shares" in body else pd.Series(float("nan"), index=body.index))
    return pd.DataFrame({
        "code": body["code"],
        "holder": body["holder"].str.strip(),
        "calc_date": pd.to_datetime(body["calc_date"], errors="coerce"),
        "ratio": pd.to_numeric(body["ratio"], errors="coerce"),
        "prev_ratio": pd.to_numeric(body["prev_ratio"], errors="coerce"),
        "shares": shares,
    }).dropna(subset=["calc_date", "ratio"]).reset_index(drop=True)


def fetch_margin_flags(timeout: int = 60) -> tuple[pd.DataFrame, str | None]:
    """信用取引の規制・日々公表などの対象銘柄（JPX「日々公表銘柄等信用取引残高」）。

    戻り値は (列 code, flags の表, 申込日)。2026-09-28 に表題と形式（.xls → .xlsx）が変わったが、
    データ部分は同じ（新形式の初回 9/25 申込み分も同じ読み方で読めた）。列の位置に頼らず、ISIN の手前の列から読む。
    """
    links = _jpx_find(FLAGS_FILE, timeout)
    if not links:
        raise RuntimeError("日々公表銘柄等のファイルが見つかりません")
    raw = _excel(links[0], timeout)
    return parse_margin_flags(raw), _file_date(links[0]) or _as_of(raw)


FLAG_CHARS = set("規日監株喚○")


def parse_margin_flags(raw: pd.DataFrame) -> pd.DataFrame:
    """列: code, flags（"規日" のような文字列）

    各行は [単位, 印, 印, 銘柄名, 市場, 銘柄種別, コード(5桁), ISIN, 残高…]。
    印は「規」規制・「日」日々公表・「監」売買監理・「株」日証金の貸株申込制限・
    「喚」日証金の貸株注意喚起・「○」取引所の注意喚起。銘柄名にも「日」「株」が入るので、
    コードより前の**印と単位の英字だけでできたセル**から拾う。
    """
    rows = []
    for vals in raw.itertuples(index=False):
        cells = ["" if v is None or (isinstance(v, float) and pd.isna(v)) else str(v).strip() for v in vals]
        k = next((j for j, s in enumerate(cells) if re.fullmatch(r"JP[0-9A-Z]{10}", s)), None)
        if k is None or k == 0:
            continue
        code = code4(cells[k - 1])
        if not code:
            continue
        marks = "".join(ch for s in cells[:k - 1]
                        if s and len(s) <= 6 and all(ch in FLAG_CHARS or ch.isascii() for ch in s)
                        for ch in s if ch in FLAG_CHARS)
        rows.append({"code": code, "flags": "".join(dict.fromkeys(marks))})
    if not rows:
        raise RuntimeError("日々公表銘柄等のファイルに銘柄の行がありません（形式が変わった可能性）")
    return pd.DataFrame(rows).drop_duplicates("code")


def fetch_premium(timeout: int = 60) -> pd.DataFrame:
    """品貸料（逆日歩）。列: code, date（約定日）, rate（1株あたりの円。days 日分の合計）, max_rate, days"""
    links = _jpx_find(PREMIUM_FILE, timeout)
    if not links:
        raise RuntimeError("品貸料のファイルが見つかりません")
    return parse_premium(_excel(links[0], timeout))


def fetch_margin_all(timeout: int = 120) -> tuple[pd.DataFrame, str | None]:
    """全銘柄の信用取引残高（JPX「銘柄別信用取引残高」。2026-09-28 から毎日・PDF のみ）。

    戻り値は (表, 申込日)。表の列: code, sell, sell_chg, sell_ratio, buy, buy_chg, buy_ratio と、
    そのうち制度信用の分 std_sell, std_sell_chg, std_buy, std_buy_chg、貸借銘柄かどうかの loan
    （株数。ratio は上場株式数に対する%。前日比が無い日は None）。PDF の読み取りに約40秒かかる。
    """
    links = margin_links(timeout)
    if not links:
        raise RuntimeError("銘柄別信用取引残高のファイルが見つかりません")
    return fetch_margin_pdf(links[0], timeout)


def margin_links(timeout: int = 60) -> list[str]:
    """JPX に置かれている銘柄別信用取引残高の PDF（新しい申込日を先に）。

    置かれているのは直近5営業日分だけで、それより古いファイルは同じ置き場所でも 404 になる
    （2026-11-04 に確認: 10/27〜11/02 申込み分の5つ。10/26 以前は 404）。信用残の履歴は、このアプリで残すしかない。
    """
    return _jpx_find(MARGIN_FILE, timeout)


def fetch_margin_pdf(url: str, timeout: int = 120) -> tuple[pd.DataFrame, str | None]:
    """銘柄別信用取引残高の PDF を1つ読む。戻り値は (表, 申込日)。読めた行が少なすぎれば例外。"""
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(_get(url, timeout)))
    lines = [line for page in reader.pages for line in (page.extract_text() or "").splitlines()]
    df = parse_margin_lines(lines)
    if len(df) < MIN_MARGIN_ROWS:
        raise RuntimeError(f"銘柄別信用取引残高を {len(df)} 行しか読めませんでした（形式が変わった可能性）")
    logger.info("margin balances: %d issues (%s)", len(df), _file_date(url))
    return df, _file_date(url)


# 株数の行の14項目: 売残, 前日比, 上場比, 買残, 前日比, 上場比, 一般信用の売残, 前日比, 制度信用の売残, 前日比,
# 一般信用の買残, 前日比, 制度信用の買残, 前日比（N=残高, C=前日比, R=上場比）
_MARGIN_KINDS = "NCRNCRNCNCNCNC"
# コード（5桁の末尾0。優先株・社債型種類株式は末尾が0以外なので読まない）と ISIN（外国企業の株は
# US・KY などの ISIN。最初は JP だけにしていて、メディシノバなど3銘柄を取りこぼした）。
# コードの前の印は、貸＝貸借銘柄（制度信用で売れる）、制＝貸借銘柄でない制度信用銘柄（買いだけ）、他＝それ以外
_MARGIN_LINE = re.compile(
    r"(?:(貸|制|他)\s*)?(\d{3}[0-9A-Z])\s?0\s+[A-Z]{2}[0-9A-Z]{9,10}\s?[0-9A-Z]?\s*株数\s*Shs\.\s*(.*)$")
_MARGIN_COLUMNS = ["code", "sell", "sell_chg", "sell_ratio", "buy", "buy_chg", "buy_ratio",
                   "std_sell", "std_sell_chg", "std_buy", "std_buy_chg", "loan"]
_NUM = re.compile(r"^\d{1,3}(,\d{3})*$")
_RATIO = re.compile(r"^(\d+\.\d+%|\*)$")


def parse_margin_lines(lines: list[str]) -> pd.DataFrame:
    """PDF から取り出した行のうち、各銘柄の「株数」の行を読む。

    PDF の文字の取り出しでは、数字の途中に空白が入ることがある（"2,100" → "2,1 00"、"24,900" → "2 4,900"）。
    そこで、割れた数字のつなぎ方をすべて試し、「売残＝一般信用＋制度信用」「買残＝一般信用＋制度信用」と
    前日比の同じ関係が**すべて合う**つなぎ方を採る。合うものが1通りに決まらない行は読まない。
    小計・合計の行と、優先株・社債型種類株式（コードの末尾が0以外）の行も読まない。

    内訳の並びは PDF の見出しのとおり、売残・買残とも「一般信用 → 制度信用」。足し算の検算は並びが
    逆でも通るので、見出しと総合計の行で確かめた（2026-10-07 申込み分: 読めた 4,243 行の合計と総合計の
    差は、読まない優先株など7行の分だけ）。
    """
    rows = {}
    for line in lines:
        if "Shs." not in line or "小計" in line or "合計" in line:
            continue
        m = _MARGIN_LINE.search(line)
        if not m:
            continue
        found = {tuple(f) for f in _margin_fields(m.group(3).split()) if _margin_consistent(f)}
        if len(found) != 1:
            continue
        (sell, sell_chg, sell_ratio, buy, buy_chg, buy_ratio,
         _, _, std_sell, std_sell_chg, _, _, std_buy, std_buy_chg) = next(iter(found))
        rows[m.group(2)] = {"sell": sell, "sell_chg": sell_chg, "sell_ratio": _pct_or_none(sell_ratio),
                            "buy": buy, "buy_chg": buy_chg, "buy_ratio": _pct_or_none(buy_ratio),
                            "std_sell": std_sell, "std_sell_chg": std_sell_chg,
                            "std_buy": std_buy, "std_buy_chg": std_buy_chg,
                            "loan": m.group(1) == "貸" if m.group(1) else None}
    df = pd.DataFrame.from_dict(rows, orient="index").rename_axis("code").reset_index()
    return df if len(df) else pd.DataFrame(columns=_MARGIN_COLUMNS)


def _margin_fields(tokens: list[str]) -> list[list]:
    """割れた数字をつなぎ直して14項目にする候補をすべて返す（検算は _margin_consistent）。"""
    out: list[list] = []

    def rec(i: int, k: int, acc: list):
        if len(out) > 50:           # 念のため。実データでは候補はほぼ1つ
            return
        if k == len(_MARGIN_KINDS):
            if i == len(tokens):
                out.append(acc)
            return
        if i >= len(tokens):
            return
        kind = _MARGIN_KINDS[k]
        if kind == "R":
            if _RATIO.match(tokens[i]):
                rec(i + 1, k + 1, acc + [tokens[i]])
            return
        if kind == "C" and tokens[i] == "-":          # 上場直後などで前日比が無い
            rec(i + 1, k + 1, acc + [None])
            return
        sign, j = (-1, i + 1) if kind == "C" and tokens[i] == "▲" else (1, i)
        s = ""
        for e in range(j, min(j + 4, len(tokens))):
            s += tokens[e]
            if _NUM.match(s):
                rec(e + 1, k + 1, acc + [sign * int(s.replace(",", ""))])

    rec(0, 0, [])
    return out


def _margin_consistent(f: list) -> bool:
    sell, sc, _, buy, bc, _, ns, nsc, ss, ssc, nb, nbc, sb, sbc = f
    if sell != ns + ss or buy != nb + sb:
        return False
    for total, a, b in ((sc, nsc, ssc), (bc, nbc, sbc)):
        if None not in (total, a, b) and total != a + b:
            return False
    return True


def _pct_or_none(s: str) -> float | None:
    return float(s.rstrip("%")) if s.endswith("%") else None


def parse_premium(raw: pd.DataFrame) -> pd.DataFrame:
    i, cells = _header_row(raw, "コード", "品貸料率", "最高料率")
    cols = {
        "date": _col(cells, "約定日"),
        "code": _col(cells, "コード"),
        "max_rate": _col(cells, "最高料率"),
        "rate": next(j for k, j in cells.items() if "品貸料率" in k and "最高" not in k),
    }
    body = raw.iloc[i + 1:, list(cols.values())]
    body.columns = list(cols)
    out = pd.DataFrame({
        "code": body["code"].map(code4),
        "date": pd.to_datetime(body["date"], format="%Y%m%d", errors="coerce"),
        "rate": pd.to_numeric(body["rate"], errors="coerce"),        # "*****" は貸株超過なし
        "max_rate": pd.to_numeric(body["max_rate"], errors="coerce"),
    })
    # ファイルは「1日1株あたり」と注記しているが、載っている額は受渡しの間隔の日数分（market_days.premium_days）
    out["days"] = [None if pd.isna(d) else market_days.premium_days(d.date()) for d in out["date"]]
    return out.dropna(subset=["code"]).reset_index(drop=True)


def _as_of(raw: pd.DataFrame) -> str | None:
    """表の上にある申込日（"as of 2026/9/24 application based" / "2026/10/2 申込み現在"）。"""
    for v in raw.iloc[:6].to_numpy().ravel():
        if not isinstance(v, str):
            continue
        m = re.search(r"as of\s*(\d{4})/(\d{1,2})/(\d{1,2})", v) or re.search(r"(\d{4})/(\d{1,2})/(\d{1,2})\s*申込", v)
        if m:
            return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    return None


# --- 空売り集計（東証全体。値動きの理由とは別に、ホームの「空売り比率」に使う） -------------------
# JPX「空売り集計」。日次（YYMMDD-m.pdf が市場全体）は直近6日分ほどだけが index.html に、月次（YYMM.pdf）は 01.html に載る。
# どの PDF も表は1行で、実注文(a)・空売り 価格規制あり(b)・価格規制なし(c)・合計(d)（百万円）と、それぞれの比率。
# pypdf では日本語が文字化けするが、数字はきれいに取れる。JPX の robots.txt はすべて許可（2026-12-08 に確認）
SHORT_SELLING_BASE = "https://www.jpx.co.jp/markets/statistics-equities/short-selling/"
SHORT_SELLING_DAILY = r"\d{6}-m\.pdf"
SHORT_SELLING_MONTHLY = r"\d{4}\.pdf"
_SHORT_SELLING_ROW = re.compile(
    r"([\d,]+)\s+([\d.]+)%\s+([\d,]+)\s+([\d.]+)%\s+([\d,]+)\s+([\d.]+)%\s+([\d,]+)")


def parse_short_selling(text: str) -> dict:
    """空売り集計の PDF の文字から a・b・c・d（百万円）を読む。a+b+c が d に合わなければ例外（形式が変わった）。"""
    m = _SHORT_SELLING_ROW.search(text)
    if not m:
        raise ValueError("空売り集計の数字の行が見つかりません（形式が変わった可能性）")
    a, b, c, d = (int(m.group(i).replace(",", "")) for i in (1, 3, 5, 7))
    if d <= 0 or abs(a + b + c - d) > max(3, d * 1e-6):     # 百万円未満の丸めの分だけ許す
        raise ValueError(f"空売り集計の合計が合いません（{a}+{b}+{c} と {d}）")
    printed = re.search(r"(\d{4})/(\d{1,2})/(\d{1,2})", text)     # 表の上の日付（日次は売買日、月次は作成日）
    return {"a": a, "b": b, "c": c, "d": d,
            "printed": f"{printed.group(1)}-{int(printed.group(2)):02d}-{int(printed.group(3)):02d}" if printed else None}


def short_selling_ratio(row: dict) -> float:
    """空売り比率（%）= (b + c) / d。価格規制あり・なしの空売りの合計が、売りの合計に占める割合。"""
    return (row["b"] + row["c"]) / row["d"] * 100


def short_selling_links(kind: str = "daily", timeout: int = 60) -> dict[str, str]:
    """JPX に載っている空売り集計の PDF {日付: URL}。daily は {YYYY-MM-DD: …}（直近6日分ほど）、
    monthly は {YYYY-MM: …}（01.html に載っている月）。ファイル名から日付を取る。"""
    page, pattern = (("index.html", SHORT_SELLING_DAILY) if kind == "daily" else ("01.html", SHORT_SELLING_MONTHLY))
    text = _get(SHORT_SELLING_BASE + page, timeout).decode("utf-8", "replace")
    out = {}
    for href in dict.fromkeys(re.findall(rf'href="([^"]*/{pattern})"', text)):
        name = href.rsplit("/", 1)[-1]
        url = href if href.startswith("http") else "https://www.jpx.co.jp" + href
        if kind == "daily":
            out[f"20{name[0:2]}-{name[2:4]}-{name[4:6]}"] = url
        else:
            out[f"20{name[0:2]}-{name[2:4]}"] = url
    return dict(sorted(out.items(), reverse=True))


def fetch_short_selling_pdf(url: str, timeout: int = 60) -> dict:
    """空売り集計の PDF を1つ読む（a・b・c・d）。"""
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(_get(url, timeout)))
    return parse_short_selling("\n".join(page.extract_text() or "" for page in reader.pages))


def fetch_ohlc(symbol: str, period: str = PERIOD) -> pd.DataFrame:
    """日足の始値・高値・安値・終値（index は yfinance が返すまま。タイムゾーン付き）。取れなければ例外。

    VIX（^VIX）用。確定した足だけを使う判断は momentum/vix.py が時刻を見て行う。
    """
    import yfinance as yf

    last = None
    for wait in (0,) + RETRY_WAITS[:1]:
        if wait:
            time.sleep(wait)
        try:
            h = yf.Ticker(symbol).history(period=period, interval="1d", auto_adjust=False)
        except Exception as e:
            last = e
            logger.warning("ohlc %s failed: %s", symbol, e)
            continue
        if h is not None and not h.empty:
            return h[["Open", "High", "Low", "Close"]].dropna()
    raise RuntimeError(f"{symbol} の日足を取得できませんでした（{last}）")
