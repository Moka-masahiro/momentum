"""回帰テスト（実データで踏んだ罠を合成データで再現する）。

    cd pipeline
    .venv\\Scripts\\python.exe tests\\test_momentum.py      # pytest が無くても動く
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import build  # noqa: E402
import disclosure_history  # noqa: E402
import fetch  # noqa: E402
import margin_history  # noqa: E402
import market_days  # noqa: E402
import nikkei_eps  # noqa: E402
import secure  # noqa: E402
import short_history  # noqa: E402
import short_positions  # noqa: E402
import flag_history  # noqa: E402
import should_build  # noqa: E402
from momentum import compute, crosses, data, export, indicators as ind, reaction, reasons as rsn, signals as sig, temperature, themes, vix  # noqa: E402


def _frames(closes: list[float], flat_days: set[int] = frozenset()):
    """1銘柄の日足。flat_days の日は一本値（始値=高値=安値=終値）にする。"""
    idx = pd.bdate_range("2026-01-05", periods=len(closes))
    c = pd.DataFrame({"X": closes}, index=idx, dtype=float)
    h = c * 1.01
    l = c * 0.99
    for i in flat_days:
        h.iloc[i] = c.iloc[i]
        l.iloc[i] = c.iloc[i]
    o = c.copy()
    v = pd.DataFrame({"X": [1000.0] * len(closes)}, index=idx)
    return o, h, l, c, v


def test_latest_previous_ranks_use_the_previous_universe_and_unrounded_score():
    dates = pd.bdate_range("2026-01-05", periods=22)
    codes = ["1000", "1001", "1002", "1003"]
    c = pd.DataFrame(200.0, index=dates, columns=codes)
    c.iloc[-2, 2] = np.nan
    c.iloc[-1, 3] = np.nan
    master = pd.DataFrame(dict(name=codes, segment="プライム", sector33="電気機器"), index=codes)
    p = data.Panel(c, c, c, c, c * 5000, master)
    f = {k: c.copy() for k in ("score", "t", "power", "sr", "rsi", "acc", "stab", "turnover20", "relvol")}
    f["score"].iloc[-2] = [84.99, 90, 96, 98]
    f["score"].iloc[-1] = [85, 70, 70, np.nan]
    f["t"].iloc[-2] = [1.1, 1.2, 1.3, 1.4]
    f["t"].iloc[-1] = [1.1, 1, 1, np.nan]
    f["rsi"].iloc[-1] = [49.96, 62, 81, np.nan]
    f["turnover20"][:] = 1e8
    f["turnover20"].iloc[-2, 1] = 1e6
    base = c.notna()
    liquid = base & (f["turnover20"] >= compute.MIN_TURNOVER)
    events = pd.DataFrame(columns=["date", "code", "key"])
    table = compute.latest_table(p, f, base, liquid, events)
    first, thin, new, paused = [export.row(code, table.loc[code]) for code in codes]
    assert first["prev_rank"] == "A" and first["rank"] == "S"
    assert first["prev_position"] == 2 and first["position"] == 1
    assert first["rsi"] == 50 and first["turnover_today"] == 200_000_000
    assert thin["prev_position"] is None and thin["prev_rank"] == "S"
    assert new["prev_position"] is None and new["prev_rank"] is None
    assert (thin["position"], new["position"]) == (2, 3)
    assert paused["prev_position"] == 1 and paused["position"] is None
    assert paused["turnover_today"] is None and paused["rsi"] is None
    assert set(export.LATEST_COLUMNS) <= first.keys()
    assert {"prev_rank", "prev_position", "rsi", "turnover_today"} <= set(export.LATEST_COLUMNS)


def test_price_limit_table():
    lim = data.price_limit(np.array([99, 100, 499, 500, 999, 1000, 2808, 3000, 4999, 11040]))
    assert list(lim) == [30, 50, 80, 100, 150, 300, 500, 700, 700, 3000]


def test_split_is_adjusted_and_keeps_the_days_move():
    # 3380 → 1695: 1株→2株の分割（当日の値動きは +0.3%）
    o, h, l, c, v = _frames([3300, 3350, 3380, 1695, 1700])
    o2, h2, l2, c2, v2, adj = data._adjust_discontinuities(o, h, l, c, v)
    assert len(adj) == 1 and adj[0]["kind"] == "split"
    assert abs(c2["X"].iloc[2] - 1690) < 1e-9            # 過去側が 1/2 に
    assert abs(c2["X"].iloc[3] / c2["X"].iloc[2] - 1695 / 1690) < 1e-12
    assert abs(v2["X"].iloc[2] - 2000) < 1e-9            # 出来高は2倍に


def test_expanded_limit_after_limit_up_is_real():
    # 地盤ネット: 248 → 328（ストップ高・一本値）→ 648（4倍に拡大された値幅）→ 1048
    o, h, l, c, v = _frames([198, 248, 328, 648, 1048, 1340], flat_days={1, 2, 3, 4})
    *_, adj = data._adjust_discontinuities(o, h, l, c, v)
    assert adj == []


def test_tick_rounded_limit_up_is_real():
    # さくらインターネット: 2808 + 500 = 3308 が5円刻みに丸まって 3310
    o, h, l, c, v = _frames([2750, 2808, 3310, 3300])
    *_, adj = data._adjust_discontinuities(o, h, l, c, v)
    assert adj == []


def test_spinoff_gap_is_neutralized():
    # Hamee: 1347 → 571（前日は普通の日。分割比率にも当てはまらない）
    o, h, l, c, v = _frames([1340, 1347, 571, 519])
    o2, h2, l2, c2, v2, adj = data._adjust_discontinuities(o, h, l, c, v)
    assert len(adj) == 1 and adj[0]["kind"] == "jump"
    assert abs(c2["X"].iloc[2] / c2["X"].iloc[1] - 1) < 1e-12   # 段差の日のリターンは0


def test_make_panel_drops_zero_volume_garbage():
    bars = pd.DataFrame({
        "date": ["2025-12-16", "2025-12-17", "2025-12-18"],
        "code": ["8303"] * 3,
        "open": [1.0, 5.5e10, 1632.0], "high": [1.0, 5.5e10, 1800.0],
        "low": [1.0, 5.5e10, 1630.0], "close": [0.0, 5.5e10, 1800.0],
        "volume": [0, 0, 79182300],
    })
    master = pd.DataFrame([{"code": "8303", "name": "SBI新生銀行", "market": "プライム（内国株式）",
                            "sector33": "銀行業", "scale": None}])
    p = data.make_panel(bars, master)
    assert p.close["8303"].dropna().tolist() == [1800.0]
    assert p.master.loc["8303", "segment"] == "プライム"


def test_numpy_rolling_matches_pandas():
    rng = np.random.default_rng(0)
    x = pd.DataFrame(rng.normal(size=(120, 6)))
    x.iloc[10:25, 2] = np.nan
    x.iloc[:30, 4] = np.nan
    for stat in ("mean", "std", "sum"):
        ours = ind.rolling(x, 20, 15, stat)
        ref = getattr(x.rolling(20, min_periods=15), stat)()
        pd.testing.assert_frame_equal(ours, ref, atol=1e-9, check_dtype=False)


def test_momentum_score_direction():
    idx = pd.bdate_range("2025-01-01", periods=200)
    rng = np.random.default_rng(1)
    noise = rng.normal(0, 0.01, size=200)
    up = 1000 * np.exp(np.cumsum(noise + 0.004))
    down = 1000 * np.exp(np.cumsum(noise - 0.004))
    flat = 1000 * np.exp(np.cumsum(noise - noise.mean()))
    score = ind.momentum(pd.DataFrame({"up": up, "down": down, "flat": flat}, index=idx))["score"].iloc[-1]
    assert score["up"] >= 85 and score["down"] <= 15 and 15 < score["flat"] < 85


def test_cooldown_counts_one_event_per_episode():
    s = pd.DataFrame({"X": [True, True, True] + [False] * 10 + [True, True]})
    out = [bool(x) for x in sig._cooldown(s, n=10)["X"]]
    # 続いている間は最初の1回だけ。10日空けば再び数える
    assert out == [True, False, False] + [False] * 10 + [True, False]


def test_seal_roundtrip_and_wrong_key():
    cfg = {"salt": "AAAAAAAAAAAAAAAAAAAAAA==", "iterations": 1000}
    key = secure.derive_key("正しい合言葉です", cfg)
    blob = secure.seal({"a": [1, 2.5, None], "名前": "トヨタ"}, key)
    assert secure.open_sealed(blob, key) == {"a": [1, 2.5, None], "名前": "トヨタ"}
    other = secure.derive_key("違う合言葉です", cfg)
    try:
        secure.open_sealed(blob, other)
    except Exception:
        pass
    else:
        raise AssertionError("違う合言葉で復号できてしまった")


# --- 値動きの理由 -------------------------------------------------------------------

def test_parse_disclosures_handles_both_shapes():
    # 2026-08-06 は各行が {"Tdnet": …} で包まれていなかった。ETF の5桁コード（末尾4）は落とす
    doc = {"total_count": 3, "items": [
        {"Tdnet": {"pubdate": "2026-09-25 08:30:00", "company_code": "49670", "title": "当社に関する一部報道について",
                   "document_url": "https://webapi.yanoshin.jp/rd.php?https://www.release.tdnet.info/inbs/1.pdf"}},
        {"pubdate": "2026-09-24 15:40:00", "company_code": "464A0", "title": "S&amp;P との提携",
         "document_url": "https://www.release.tdnet.info/inbs/2.pdf"},
        {"Tdnet": {"pubdate": "2026-09-25 09:00:00", "company_code": "13264", "title": "日々の開示事項",
                   "document_url": None}},
    ]}
    rows = fetch.parse_disclosures(doc)
    assert [r["code"] for r in rows] == ["4967", "464A"]
    assert rows[0]["url"] == "https://www.release.tdnet.info/inbs/1.pdf"   # 転送用URLを外す
    assert rows[1]["title"] == "S&P との提携"


def test_parse_disclosures_rejects_truncated_answer():
    # 件数が多すぎると total_count=1・items 空が返る。「開示なし」と取り違えない
    try:
        fetch.parse_disclosures({"total_count": 1, "items": []})
    except ValueError:
        pass
    else:
        raise AssertionError("件数の合わない応答を受け入れてしまった")
    assert fetch.parse_disclosures({"total_count": 0, "items": []}) == []   # 休日は本当に0件


def test_classify_disclosure_titles():
    cases = {
        "当社に関する一部報道について": ("報道への回答", "news", "一部報道について"),
        "2031年満期ユーロ円建取得条項付転換社債型新株予約権付社債の発行に関するお知らせ":
            ("増資・売出し", "supply", "転換社債の発行"),
        "自己株式の取得枠拡大及び自己株式の取得状況に関するお知らせ": ("自社株買い", "supply", "自社株買い"),
        "自己株式の取得状況に関するお知らせ": ("定例", "routine", "自己株式の取得状況"),
        "（開示事項の経過）大口受注（予定）に関するお知らせ": ("受注・提携等", "news", "大口受注（予定）"),
        "連結業績予想及び配当予想の修正（無配）に関するお知らせ": ("業績修正", "news", "業績予想の修正"),
        "株式会社Ａによる当社株式に対する公開買付けに関する意見表明のお知らせ":
            ("TOB・M&A", "news", "TOB(公開買付け)"),
        "コーポレート・ガバナンスに関する報告書": ("定例", "routine", "コーポレート・ガバナンスに関する報告書"),
        "役員に対する業績連動型株式報酬制度の導入に関するお知らせ": ("定例", "routine", "役員に対する業績連動型株式報酬制度の導入"),
        # 報酬としての株の交付は定例（最初は「自己株式の処分」「株式取得」の言葉で増資・M&A になっていた）
        "譲渡制限付株式報酬としての自己株式の処分に関するお知らせ": ("定例", "routine", "譲渡制限付株式報酬としての自己株式の処分"),
        "株式報酬制度における株式取得に係る事項の決定に関するお知らせ":
            ("定例", "routine", "株式報酬制度における株式取得に係る事項の決定"),
        "従業員持株会設立に関するお知らせ": ("定例", "routine", "従業員持株会設立"),
        # 「持株会社」は再編のニュース。報酬の「持株会」と取り違えない
        "株式会社Ａと株式会社Ｂの共同持株会社設立（共同株式移転）に関する株式移転計画書作成について":
            ("TOB・M&A", "news", "株式会社Ａと株式会社Ｂの共同持株会社設立（共同株式移転）に関する株式移転計画書作成"),
        "第三者割当による自己株式の処分に関するお知らせ": ("増資・売出し", "supply", "自己株式の処分"),
        # 開示の一覧にして分かったもの: 貸借銘柄の選定は需給の話、説明会の質疑や役員人事は定例
        "当社株式の貸借銘柄選定に関するお知らせ": ("貸借銘柄", "supply", "貸借銘柄の選定・解除"),
        "2026年12月期 第2四半期（中間期）決算 質疑応答集": ("定例", "routine", "第2四半期（中間期）決算 質疑応答集"),
        "監査役の辞任及び補欠監査役の監査役就任に関するお知らせ": ("定例", "routine", "監査役の辞任及び補欠監査役の監査役就任"),
        "代表取締役の異動に関するお知らせ": ("代表の交代", "news", "社長・代表の交代"),
        # 表記の揺れ（「子会社等の異動」「株式譲渡」）で「その他」になっていた（2026-10-09 の HOYA）
        "子会社等の異動（株式譲渡）に関するお知らせ": ("TOB・M&A", "news", "子会社等の異動（株式譲渡）"),
        # 発行済みの新株予約権の行使の報告は定例（新しい増資の決定と分ける。発行の決定は増資・売出しのまま）
        "第10回新株予約権(行使価額修正条項付)の月間行使状況に関するお知らせ":
            ("定例", "routine", "第10回新株予約権(行使価額修正条項付)の月間行使状況"),
        "行使価額修正条項付新株予約権の大量行使に関するお知らせ": ("定例", "routine", "行使価額修正条項付新株予約権の大量行使"),
        "第三者割当による第13回新株予約権（行使価額修正条項付）の発行に関するお知らせ":
            ("増資・売出し", "supply", "新株予約権(希薄化)"),
    }
    for title, want in cases.items():
        assert rsn.classify(title) == want, (title, rsn.classify(title))


def test_disclosure_after_close_moves_to_next_trading_day():
    dates = pd.DatetimeIndex(["2026-09-17", "2026-09-18", "2026-09-24", "2026-09-25"])   # 9/21〜23 は休場
    times = pd.Series(pd.to_datetime([
        "2026-09-18 15:29", "2026-09-18 15:30", "2026-09-19 10:00", "2026-09-25 16:00", "2026-09-17 08:30",
    ]))
    got = rsn.effective_day(times, dates)
    want = ["2026-09-18", "2026-09-24", "2026-09-24", None, "2026-09-17"]
    assert [None if pd.isna(x) else x.strftime("%Y-%m-%d") for x in got] == want


def test_ex_rights_day_is_second_to_last_trading_day():
    dates = pd.bdate_range("2026-09-01", "2026-09-30")
    assert rsn.is_ex_rights(pd.Timestamp("2026-09-29"), dates)
    assert not rsn.is_ex_rights(pd.Timestamp("2026-09-28"), dates)
    # 月末までのデータがまだ無いときも数えられる（9/25 時点で 9/29 が権利落ち日）
    upto = dates[dates <= "2026-09-25"]
    assert not rsn.is_ex_rights(pd.Timestamp("2026-09-25"), upto)
    assert not rsn.is_ex_rights(pd.Timestamp("2026-08-28"), pd.bdate_range("2026-08-01", "2026-08-31"))
    # 権利付き最終日は権利落ち日の前の取引日（2026-09-28）。9/28 時点では 9/29・9/30 はまだデータに無い
    assert rsn.is_last_with_rights(pd.Timestamp("2026-09-28"), dates[dates <= "2026-09-28"])
    assert not rsn.is_last_with_rights(pd.Timestamp("2026-09-25"), upto)


def test_parse_short_positions_by_header_names():
    nan = np.nan
    raw = pd.DataFrame([
        [nan, "空売り残高に関する情報", nan, nan, nan, nan, nan, nan, nan, nan, nan, nan, nan, nan, nan, nan],
        [nan, "計算年月日", "銘柄コード", "銘柄名\n（日本語／英語）", nan, "商号・名称・氏名", "住所・所在地",
         "委託者・投資一任契約の相手方の商号・名称・氏名", "委託者・投資一任契約の相手方の住所・所在地",
         "信託財産・運用財産の名称", "空売り残高割合", "空売り残高数量", "空売り残高売買単位数",
         "直近計算年月日", "直近空売り残高割合", "備考"],
        [nan, "Date of Calculation", "Code of Stock", nan, nan, "Name of Short Seller"] + [nan] * 10,
        [nan, "2026-09-24 00:00:00", "604A", "ビーエイブル　普通株式", "beABLE", "モルガン・スタンレーMUFG証券",
         "東京都", nan, nan, nan, "0.0157", "168300", "1683", "2026-09-18 00:00:00", "0.0118", nan],
    ], dtype=object)
    s = fetch.parse_short_positions(raw)
    assert len(s) == 1 and s.iloc[0]["code"] == "604A"
    assert s.iloc[0]["holder"] == "モルガン・スタンレーMUFG証券"
    assert abs(s.iloc[0]["ratio"] - 0.0157) < 1e-12 and abs(s.iloc[0]["prev_ratio"] - 0.0118) < 1e-12
    assert s.iloc[0]["shares"] == 168300                     # 空売り残高数量（株数）
    no_sh = raw.drop(columns=[11])                           # 株数の列が無い形式でも、割合だけで読める
    assert fetch.parse_short_positions(no_sh)["shares"].isna().all()


def test_parse_margin_flags_ignores_marks_in_names():
    nan = np.nan
    raw = pd.DataFrame([
        ["B", "規", "株", "ヴィッツ　普通株式", "スタンダード", "貸", "44400", "JP3159930001", "33500"],
        ["B", "日", nan, "日本製鉄　普通株式", "プライム", "貸", "54010", "JP3381000003", "100"],   # 名前に「日」「株」
        ["B", "規株", nan, "株式会社Ｘ　普通株式", "グロース", "制", "336A0", "JP3491920009", "0"],
    ], dtype=object)
    f = fetch.parse_margin_flags(raw).set_index("code")["flags"].to_dict()
    assert f == {"4440": "規株", "5401": "日", "336A": "規株"}


def _reason_panel():
    """業種A 10銘柄・業種B 6銘柄・130営業日の合成データ。最終日にだけ目立つ動きを入れる。
    （業種の銘柄が少ないと、動いた銘柄自身が業種の中央値を引っ張るので、業種Aは多めにする）"""
    rng = np.random.default_rng(3)
    idx = pd.bdate_range("2026-03-02", periods=130)
    codes = [f"{1000 + i}" for i in range(16)]
    rets = rng.normal(0, 0.01, size=(130, 16))
    rets[-1, :] = 0.0
    rets[-1, 0] = 0.15      # 1000: 開示ありで +15%
    rets[-1, 1] = 0.15      # 1001: 開示なしで +15%
    rets[-1, 2] = 0.12      # 1002: 第三者割当（需給の開示）で +12%
    rets[-1, 10:16] = 0.04  # 業種Bは全体で +4%（1010〜1015 は地合い）
    close = pd.DataFrame(1000 * np.exp(np.cumsum(rets, axis=0)), index=idx, columns=codes)
    vol = pd.DataFrame(10000.0, index=idx, columns=codes)
    vol.iloc[-1, 3] = 50000.0   # 1003: 出来高5倍・値動きなし
    master = pd.DataFrame({"name": codes, "market": "プライム（内国株式）",
                           "sector33": ["業種A"] * 10 + ["業種B"] * 6, "segment": "プライム"}, index=codes)
    p = data.Panel(close, close, close, close, vol, master)
    base = close.notna()
    last = idx[-1]
    disc = pd.DataFrame([
        {"time": last - pd.Timedelta(days=1) + pd.Timedelta(hours=16), "code": "1000",
         "title": "業績予想の上方修正に関するお知らせ", "url": None},
        {"time": last + pd.Timedelta(hours=11), "code": "1002",
         "title": "第三者割当による新株式発行に関するお知らせ", "url": None},
        {"time": last + pd.Timedelta(hours=16), "code": "1001",          # 引け後 → 次の取引日の材料
         "title": "決算短信", "url": None},
    ])
    days = set(pd.date_range(idx[0], last + pd.Timedelta(days=1)).date)
    return p, base, disc, days, last


def test_reason_labels_on_synthetic_panel():
    p, base, disc, days, last = _reason_panel()
    ex = rsn.Extras(disclosures=disc, disclosure_days=days)
    rs = rsn.compute(p, base, ex, last + pd.Timedelta(hours=17))
    got = rs.latest["why"].to_dict()
    assert got["1000"] == "news" and rs.latest.at["1000", "why_text"] == "業績予想の上方修正"
    assert got["1001"] == "unknown"                  # 引け後の決算短信は当日の理由にしない
    assert got["1002"] == "supply"
    assert got["1003"] == "supply" and rs.latest.at["1003", "why_text"] == "出来高急増・値動き小"
    assert all(got[f"{c}"] == "market" for c in range(1010, 1016))
    assert all(pd.isna(got[f"{c}"]) for c in range(1004, 1010))   # 動かなかった銘柄には付けない
    pending = [x for x in rs.disclosures["1001"] if x["day"] is None]
    assert len(pending) == 1                         # 「次の取引日」として一覧には出る


def test_reason_is_not_given_when_disclosures_are_missing():
    # 開示が取れなかった日を含む判定は「材料不明」にしない（開示があったかもしれないため）
    p, base, disc, days, last = _reason_panel()
    ex = rsn.Extras(disclosures=disc, disclosure_days={d for d in days if d != last.date()})
    rs = rsn.compute(p, base, ex, last + pd.Timedelta(hours=17))
    assert pd.isna(rs.latest.at["1001", "why"]) and rs.status["unchecked"] > 0
    assert rs.latest.at["1010", "why"] == "market"   # 地合いは開示が無くても判定できる


def test_group_move_in_part_of_a_sector_is_market_not_unknown():
    # 2026-09-18: 銀行業の中央値は +0.2% なのに、地銀の一群がそろって上げた。1行ずつ見ると
    # 「開示なし」だが、同業がそろって動いたこと自体がデータから分かるので地合い（連れ高）にする
    rng = np.random.default_rng(7)
    idx = pd.bdate_range("2026-03-02", periods=130)
    codes = [f"{2000 + i}" for i in range(20)]
    rets = rng.normal(0, 0.01, size=(130, 20))
    rets[-1, :] = 0.0
    rets[-1, :5] = 0.08                      # 20銘柄のうち5銘柄だけがそろって +8%
    rets[-1, 19] = 0.09                      # 別の業種で1銘柄だけ +9%（こちらは材料不明のまま）
    close = pd.DataFrame(1000 * np.exp(np.cumsum(rets, axis=0)), index=idx, columns=codes)
    vol = pd.DataFrame(10000.0, index=idx, columns=codes)
    sectors = ["銀行業"] * 12 + ["業種X"] * 8
    master = pd.DataFrame({"name": codes, "market": "プライム（内国株式）", "sector33": sectors,
                           "segment": "プライム"}, index=codes)
    p = data.Panel(close, close, close, close, vol, master)
    last = idx[-1]
    days = set(pd.date_range(idx[0], last).date)
    ex = rsn.Extras(disclosures=pd.DataFrame(columns=["time", "code", "title", "url"]), disclosure_days=days)
    rs = rsn.compute(p, close.notna(), ex, last + pd.Timedelta(hours=17))
    assert rs.latest.at["2000", "why"] == "market" and rs.latest.at["2000", "why_text"] == "同業の4銘柄も上昇"
    assert rs.detail["2000"]["clues"][0]["key"] == "group"
    assert rs.latest.at["2019", "why"] == "unknown"


def test_window_disclosures_put_the_main_reason_first():
    # 清水建設 2026-09-25: 時刻順だと本命の転換社債が4番目だった
    titles = [
        ("2026-09-24 16:50", "ユーロ円建転換社債(CB)発行及び自己株式取得に関する補足説明資料"),
        ("2026-09-24 16:50", "自己株式の取得枠拡大及び自己株式の取得状況に関するお知らせ"),
        ("2026-09-24 16:50", "2031年満期ユーロ円建取得条項付転換社債型新株予約権付社債の発行に関するお知らせ"),
        ("2026-09-25 11:00", "自己株式立会外買付取引（ToSTNeT-3）による自己株式の取得結果に関するお知らせ"),
    ]
    rows = []
    for t, title in titles:
        cat, kind, text = rsn.classify(title)
        rows.append({"time": pd.Timestamp(t), "title": title, "category": cat, "kind": kind, "text": text})
    items = pd.DataFrame(rows)
    ordered = sorted(items.itertuples(), key=rsn._importance)
    assert ordered[0].category == "増資・売出し" and ordered[-1].kind == "routine"
    assert rsn._headline(items) == "転換社債の発行"


def test_parse_margin_lines_rejoins_split_numbers():
    # JPX「銘柄別信用取引残高」の PDF から取り出した行（2026-09-25 申込み分の実例）。数字の途中に空白が入る
    lines = [
        # "▲ 2,1 00" は ▲2,100（一般信用の買い残の前日比）
        "B 極洋　普通株式 プライム 貸 13010 JP3257200000 株数 Shs. 9,300 300 0.1% 154,300 ▲ 3,900 1.3% "
        "0 0 9,300 300 35,400 ▲ 2,1 00 118,900 ▲ 1,800",
        # "2 4,900" は 24,900（2 と 4,900 に分けると足し算が合わない）
        "B サカタのタネ　普通株式 プライム 貸 13770 JP3315000004 株数 Shs. 18,600 600 0.0% 43,200 300 0.1% "
        "12,100 0 6,500 600 18,300 400 2 4,900 ▲ 100",
        # 上場直後で前日比が「-」
        "B Ｘ社　普通株式 グロース 制 634A0 JP3000000000 株数 Shs. 0 - 0.0% 272,900 - 9.6% 0 - 0 - 272,900 - 0 -",
        # 小計の行は読まない
        "グロース 小計 597 銘柄 株数 Shs. 37,230,800 ▲ 1,464,700 - 705,563,300 196,200 -",
        # 足し算が合わない行は読まない（買い残 1,000 ≠ 一般 300 + 制度 800）
        "B Ｙ社　普通株式 プライム 貸 99990 JP3999999999 株数 Shs. 0 0 0.0% 1,000 0 0.1% 0 0 0 0 300 0 800 0",
        # 外国企業の株（ISIN が JP 以外）も読む。最初は JP だけにしていて取りこぼした
        "B メディシノバ・インク　普通株式 スタンダード 制 48750 US58468P2065 株数 Shs. 0 ▲ 100 0.0% 129,100 ▲ 5,400 0.3% "
        "0 ▲ 100 0 0 70,000 ▲ 5,000 59,100 ▲ 400",
        # 社債型種類株式（コードの末尾が0以外）は読まない
        "B ソフトバンク株式会社第１回社債型種類株式 プライム 制 94345 JP3732000108 株数 Shs. 0 0 0.0% 0 0 0.0% 0 0 0 0 0 0 0 0",
    ]
    df = fetch.parse_margin_lines(lines).set_index("code")
    assert sorted(df.index) == ["1301", "1377", "4875", "634A"]
    assert (df.at["1301", "buy"], df.at["1301", "buy_chg"], df.at["1301", "buy_ratio"]) == (154300, -3900, 1.3)
    assert (df.at["1377", "buy"], df.at["1377", "buy_chg"]) == (43200, 300)
    assert df.at["634A", "buy"] == 272900 and pd.isna(df.at["634A", "buy_chg"])
    # 制度信用の分（内訳の並びは 一般信用 → 制度信用）と、貸借銘柄の印（貸＝制度信用で売れる）
    assert (df.at["1301", "std_sell"], df.at["1301", "std_sell_chg"]) == (9300, 300)
    assert (df.at["1301", "std_buy"], df.at["1301", "std_buy_chg"]) == (118900, -1800)
    assert (df.at["1377", "std_sell"], df.at["1377", "std_buy"]) == (6500, 24900)
    assert df.at["634A", "std_buy"] == 0 and pd.isna(df.at["634A", "std_buy_chg"])
    assert df["loan"].to_dict() == {"1301": True, "1377": True, "634A": False, "4875": False}


def test_heavy_short_interest_is_a_supply_clue_on_an_up_move():
    p, base, disc, days, last = _reason_panel()
    margin = pd.DataFrame([
        # 1001（開示なしで +15%）: 売り残が出来高（1万株/日）の2日分 → 踏み上げの手がかり
        {"code": "1001", "sell": 20000, "sell_chg": 0, "sell_ratio": 0.1, "buy": 30000, "buy_chg": 0, "buy_ratio": 0.2},
        # 1000（開示ありで +15%）: 信用残が重くても、開示があればニュースのまま
        {"code": "1000", "sell": 50000, "sell_chg": 0, "sell_ratio": 0.3, "buy": 90000, "buy_chg": 0, "buy_ratio": 0.5},
    ])
    ex = rsn.Extras(disclosures=disc, disclosure_days=days, margin=margin, margin_date="2026-08-27")
    rs = rsn.compute(p, base, ex, last + pd.Timedelta(hours=17))
    assert rs.latest.at["1001", "why"] == "supply" and rs.latest.at["1001", "why_text"] == "売り残が多い（踏み上げ）"
    assert rs.latest.at["1000", "why"] == "news"
    assert rs.detail["1001"]["margin"]["sell_days"] == 2.0 and rs.detail["1001"]["margin"]["ratio"] == 1.5
    # 買い残がずっと多い（買い長）なら、売り残が多くても踏み上げとは言わない（アツギ 2026-09-28: 信用倍率5.37倍）
    ex.margin = margin.assign(buy=[110000, 90000])      # 1001 の信用倍率 5.5倍
    rs = rsn.compute(p, base, ex, last + pd.Timedelta(hours=17))
    assert rs.latest.at["1001", "why"] == "unknown"
    assert "std_buy" not in rs.detail["1001"]["margin"]  # 内訳を持たない古い取得結果でも動く


def test_standardized_margin_ratio_excludes_negotiable():
    # 制度信用倍率＝制度信用の買い残÷売り残。一般信用の分は入れない
    p, base, disc, days, last = _reason_panel()
    margin = pd.DataFrame([
        # 極洋 2026-09-25 申込み分: 売り残 9,300 はすべて制度信用、買い残 154,300 のうち制度信用は 118,900
        {"code": "1000", "sell": 9300, "sell_chg": 300, "sell_ratio": 0.1, "buy": 154300, "buy_chg": -3900, "buy_ratio": 1.3,
         "std_sell": 9300, "std_sell_chg": 300, "std_buy": 118900, "std_buy_chg": -1800, "loan": True},
        # ユキグニファクトリー 2026-10-07: 貸借銘柄でなく、売り残 17,900 はすべて一般信用。合計の信用倍率は
        # 3.55倍と出るが、制度信用では売れないので制度信用倍率は無い
        {"code": "1001", "sell": 17900, "sell_chg": 0, "sell_ratio": 0.0, "buy": 63600, "buy_chg": 300, "buy_ratio": 0.2,
         "std_sell": 0, "std_sell_chg": 0, "std_buy": 4300, "std_buy_chg": 100, "loan": False},
        # 上場直後で前日比が無い
        {"code": "1002", "sell": 500, "sell_chg": None, "sell_ratio": 0.0, "buy": 1000, "buy_chg": None, "buy_ratio": 0.0,
         "std_sell": 400, "std_sell_chg": None, "std_buy": 100, "std_buy_chg": None, "loan": True},
    ])
    ex = rsn.Extras(disclosures=disc, disclosure_days=days, margin=margin, margin_date="2026-09-25")
    m = {c: d["margin"] for c, d in rsn.compute(p, base, ex, last + pd.Timedelta(hours=17)).detail.items() if d["margin"]}
    assert (m["1000"]["ratio"], m["1000"]["std_ratio"]) == (16.59, 12.785)      # 合計 154,300÷9,300 と 118,900÷9,300
    assert m["1000"]["std_ratio_prev"] == 13.411                                 # 前日は 120,700÷9,000
    assert (m["1000"]["std_buy_days"], m["1000"]["std_sell_days"], m["1000"]["loan"]) == (11.9, 0.9, True)
    assert (m["1001"]["ratio"], m["1001"]["std_ratio"], m["1001"]["std_ratio_prev"], m["1001"]["loan"]) == (3.55, None, None, False)
    assert (m["1002"]["std_ratio"], m["1002"]["std_ratio_prev"], m["1002"]["std_sell_chg"]) == (0.25, None, None)
    # 一覧の行に付ける「売り長」の印のため、最新値の表にも倍率を持つ（倍率の無い銘柄は欠損）
    latest = rsn.compute(p, base, ex, last + pd.Timedelta(hours=17)).latest
    assert latest.at["1002", "std_ratio"] == 0.25 and pd.isna(latest.at["1001", "std_ratio"]) and pd.isna(latest.at["1005", "std_ratio"])
    # 市場全体は残高の合計どうしの比。前日は、前日比のある銘柄の「残高−前日比」の合計で出す
    rows = [[c, x["loan"], x["std_buy"], x["std_buy_chg"], x["std_sell"], x["std_sell_chg"], x["std_ratio"],
             x["std_ratio_prev"], x["std_buy_days"], x["std_sell_days"], None, None] for c, x in m.items()]
    s = export.margin_summary(rows)
    assert (s["stocks"], s["rated"], s["short"]) == (3, 2, 1)
    assert (s["buy"], s["sell"], s["ratio"]) == (123300, 9700, 12.71)
    assert s["ratio_prev"] == 13.88                                              # (120,700 + 4,200) ÷ (9,000 + 0)
    assert export.margin_summary([]) is None


def test_session_from_time_of_run():
    from datetime import date, datetime
    tue = date(2026, 9, 29)
    at = lambda h, m: datetime(2026, 9, 29, h, m)   # noqa: E731
    assert build.session_of(at(11, 53), tue) == "am"          # 昼の定時実行
    assert build.session_of(at(12, 29), tue) == "am"
    assert build.session_of(at(10, 0), tue) == "intraday"     # 取引時間中の手動実行
    assert build.session_of(at(13, 0), tue) == "intraday"
    assert build.session_of(at(17, 17), tue) == "close"       # 夕方の定時実行
    assert build.session_of(at(8, 0), tue) == "close"
    # 祝日など当日の日足が無い日は、昼でも前の取引日の終値なので close
    assert build.session_of(at(11, 53), date(2026, 9, 28)) == "close"


def test_should_build_by_arrival_time():
    # GitHub の定時実行が6時間あまり遅れて届いた 2026-09-29〜30 の実際の順番で確かめる
    from datetime import datetime
    at = lambda s: datetime.strptime(s, "%Y-%m-%d %H:%M").replace(tzinfo=should_build.JST)  # noqa: E731
    auto = lambda now, built: should_build.decide(at(now), built, manual=False)[0]  # noqa: E731
    assert not auto("2026-09-29 18:05", "2026-09-29 17:12")   # 11:53 の分: 大引け後の分が公開済み
    assert not auto("2026-09-29 23:50", "2026-09-29 17:12")   # 17:17 の分
    assert not auto("2026-09-30 01:07", "2026-09-29 17:12")   # 18:47 の分: 夜中に前日分を作り直していた
    assert auto("2026-09-30 11:53", "2026-09-29 17:12")       # 前場の引け後
    assert not auto("2026-09-30 12:05", "2026-09-30 11:46")
    assert auto("2026-09-30 17:17", "2026-09-30 11:46")       # 大引け後
    assert auto("2026-09-30 18:05", "2026-09-30 11:46")       # 夕方の回が抜けた日は、遅れて届いた昼の分が代わる
    assert not auto("2026-09-30 18:47", "2026-09-30 17:48")   # 予備
    assert auto("2026-09-30 17:17", "")                        # 記録が読めなければ作る側に倒す
    for now in ("2026-09-30 09:40", "2026-09-30 14:00", "2026-09-30 16:30", "2026-10-03 17:30"):
        assert not auto(now, "2026-09-29 17:12"), now          # 朝・取引時間中・大引け直後・土曜
    assert should_build.decide(at("2026-09-30 01:07"), "2026-09-30 00:50", manual=True)[0]   # 手動はいつでも


def test_market_days_match_the_official_holidays():
    # 内閣府「国民の祝日」の一覧（2026-10-09 に取得した CSV）。振替休日（2025-02-24・2026-05-06・2027-03-22）と
    # 国民の休日（2026-09-22。敬老の日と秋分の日に挟まれた日）を含む
    from datetime import date
    official = {
        2025: "1/1 1/13 2/11 2/23 2/24 3/20 4/29 5/3 5/4 5/5 5/6 7/21 8/11 9/15 9/23 10/13 11/3 11/23 11/24",
        2026: "1/1 1/12 2/11 2/23 3/20 4/29 5/3 5/4 5/5 5/6 7/20 8/11 9/21 9/22 9/23 10/12 11/3 11/23",
        2027: "1/1 1/11 2/11 2/23 3/21 3/22 4/29 5/3 5/4 5/5 7/19 8/11 9/20 9/23 10/11 11/3 11/23",
    }
    for year, days in official.items():
        want = {date(year, *map(int, d.split("/"))) for d in days.split()}
        assert market_days.national_holidays(year) == want, (year, sorted(market_days.national_holidays(year) ^ want))
    td = market_days.is_trading_day
    assert not td(date(2026, 10, 12)) and td(date(2026, 10, 13))            # スポーツの日（月）
    assert not td(date(2026, 12, 31)) and not td(date(2027, 1, 1)) and td(date(2026, 12, 30)) and td(date(2027, 1, 4))
    assert not td(date(2026, 10, 10))                                        # 土曜
    assert market_days.previous_trading_day(date(2026, 10, 13)) == date(2026, 10, 9)   # 祝日と土日をまたぐ
    assert market_days.previous_trading_day(date(2027, 1, 4)) == date(2026, 12, 30)    # 年末年始をまたぐ


def test_should_build_skips_market_holidays():
    # 2026-10-12（月・スポーツの日）: タイマーは祝日を知らずに 11:53・17:17・18:47 に頼んでくる。
    # 以前は、金曜の大引けと同じ中身を2回作っていた
    from datetime import datetime
    at = lambda s: datetime.strptime(s, "%Y-%m-%d %H:%M").replace(tzinfo=should_build.JST)  # noqa: E731
    auto = lambda now, built: should_build.decide(at(now), built, manual=False)[0]  # noqa: E731
    for now in ("2026-10-12 11:53", "2026-10-12 17:17", "2026-10-12 18:47"):
        assert not auto(now, "2026-10-09 17:25"), now
    assert auto("2026-10-13 11:53", "2026-10-09 17:25")       # 休み明けはふだんどおり
    assert not auto("2026-12-31 17:17", "2026-12-30 17:25")   # 年末年始も休場
    # 金曜の大引けのデータが出来ていなければ、休場日でも作る（作ったあとは作らない）
    assert auto("2026-10-12 11:53", "2026-10-09 12:01")
    assert not auto("2026-10-12 17:17", "2026-10-12 12:01")
    assert not auto("2026-10-12 14:00", "2026-10-09 12:01")   # 時間帯の外では作らない
    assert should_build.decide(at("2026-10-12 14:00"), "2026-10-09 17:25", manual=True)[0]   # 手動はいつでも


def _eps_page():
    return f"""<link rel="canonical" href="{nikkei_eps.PAGE}">
    <h4>日経平均PER<span>(2026年12月21日)</span></h4>
    <h4>日経平均　PER・PBR　（直近2ヶ月分）</h4>
    <table><thead><tr><th>日付</th><th>日経平均</th><th>前日差</th>
    <th>PER</th><th>PBR</th><th>EPS</th><th>BPS</th></tr></thead><tbody>
    <trclass="hide"><td>12/21</td><td>60,000.00</td><td><span>100.00</span></td>
    <td>15.00</td><td>1.80</td><td>4,000.00</td><td>33,333.33</td></tr>
    <tr><td>12/18</td><td>59,900.00</td><td>-50.00</td>
    <td>14.90</td><td>1.79</td><td>4,020.13</td><td>33,463.69</td></tr>
    </tbody></table>"""


def test_nikkei_eps_matches_dates_headings_and_prices():
    page = _eps_page()
    closes = {"2026-12-18": 59900., "2026-12-21": 60000.}
    q = nikkei_eps.parse_page(page.encode(), closes)
    assert q == {"value": 4000., "date": "2026-12-21", "change": -20.13, "per": 15., "close": 60000.}
    assert nikkei_eps.parse_page(page, {"2026-12-21": 60000.})["change"] is None
    for altered in [page.replace("日経平均PER", "TOPIX PER"), page.replace("21日", "22日"),
                    page.replace("60,000.00", "60,300.00"), page.replace("4,000.00", "4,050.00"),
                    page.replace("15.00", "0.00"), page.replace(">EPS<", ">BPS<"), page + page,
                    page.replace("12/18", "12/21"), page.replace("12/21", "12/32"),
                    page.replace("日経平均　PER・PBR", "別の表"), page.replace("2026年", "2025年")]:
        assert nikkei_eps.parse_page(altered, closes) is None


def test_nikkei_eps_year_boundary_and_pending_close():
    page = _eps_page().replace("2026年12月21日", "2027年1月4日").replace("12/21", "01/04").replace("12/18", "12/30")
    q = nikkei_eps.parse_page(page, {"2026-12-30": 59900., "2027-01-04": 60000.001})
    assert q["date"] == "2027-01-04" and q["change"] == -20.13
    assert nikkei_eps.parse_page(page, {"2026-12-30": 59900.})["date"] == "2026-12-30"


def test_nikkei_eps_does_not_follow_disallowed_page_or_script_data():
    from unittest.mock import patch
    with patch.object(nikkei_eps, "_get", return_value=b"User-agent: *\nDisallow: /nikkeiper/") as get:
        try:
            nikkei_eps.public_page()
            assert False
        except ValueError:
            assert get.call_count == 1
    with patch.object(nikkei_eps, "_get", side_effect=[b"User-agent: *\nDisallow: /_data/",
                                                       b'<script src="/_data/eps.js"></script>']) as get:
        assert nikkei_eps.parse_page(nikkei_eps.public_page(), {"2026-12-21": 60000.}) is None
        assert [call.args[0] for call in get.call_args_list] == [nikkei_eps.ROBOTS, nikkei_eps.PAGE]


def test_nikkei_eps_holds_verified_value_and_never_uses_a_morning_price():
    from tempfile import TemporaryDirectory
    from unittest.mock import patch
    key = bytes(range(32))
    idx = pd.Series([59900., 60000., 61000.], index=pd.to_datetime(["2026-12-18", "2026-12-21", "2026-12-22"]))
    with TemporaryDirectory() as directory:
        cache = Path(directory) / "eps.bin"
        with patch.object(nikkei_eps, "public_page", return_value=_eps_page()) as fetch_page:
            q = nikkei_eps.update(cache, key, idx.iloc[:2], "2026-12-21", "close", refresh=True)
            assert q["value"] == 4000 and not q["previous"]
            assert b"2026-12-21" not in cache.read_bytes()
            same = nikkei_eps.update(cache, key, idx, "2026-12-22", "am", refresh=False)
            assert same == q
            assert nikkei_eps.update(cache, key, idx.iloc[:2], "2026-12-21", "close", refresh=True) == q
            assert fetch_page.call_count == 1
            # 夜の更新を逃しても、翌日の前場に取り込めるのは前日分まで。
            assert nikkei_eps.update(cache.with_name("am.bin"), key, idx, "2026-12-22", "am", refresh=True) == q
            assert fetch_page.call_count == 2
            assert nikkei_eps.update(cache, key, idx, "2026-12-22", "intraday", refresh=True) == q
            assert nikkei_eps.update(cache, key, idx, "2026-12-22", "flash", refresh=False)["previous"]
            assert fetch_page.call_count == 2
            assert nikkei_eps.update(cache, key, idx, "2026-12-22", "close", refresh=True)["previous"]
            assert nikkei_eps.update(cache, key, pd.Series(dtype=float), "2026-12-22", "am", refresh=True) is None
        with patch.object(nikkei_eps, "public_page", side_effect=TimeoutError):
            old = nikkei_eps.update(cache, key, idx, "2026-12-22", "close", refresh=True)
            assert old == {**q, "previous": True}
            assert nikkei_eps.update(cache, b"x"*32, idx, "2026-12-22", "close", refresh=True) is None


def test_nikkei_eps_fills_only_the_missing_previous_close_and_labels_gaps():
    from tempfile import TemporaryDirectory
    from unittest.mock import patch
    key = bytes(range(32))
    # 12/22の取引中。12/21だけが日足から欠けている。
    idx = pd.Series([59900., 61234.], index=pd.to_datetime(["2026-12-18", "2026-12-22"]))
    with TemporaryDirectory() as directory, patch.object(nikkei_eps, "public_page", return_value=_eps_page()):
        path = Path(directory) / "cache.bin"
        with patch.object(nikkei_eps, "_previous_close", side_effect=TimeoutError):
            old = nikkei_eps.update(path, key, idx, "2026-12-22", "am", refresh=True)
            assert old["date"] == "2026-12-18" and old["previous"]
        with patch.object(nikkei_eps, "_previous_close", return_value=60000.) as fallback:
            q = nikkei_eps.update(path, key, idx, "2026-12-22", "intraday", refresh=True)
            assert q["date"] == "2026-12-21" and q["change"] == -20.13 and not q["previous"]
            assert nikkei_eps.update(path, key, idx, "2026-12-22", "am", refresh=True) == q
            assert nikkei_eps.update(path, key, idx, "2026-12-22", "flash", refresh=False) == {**q, "previous": True}
            fallback.assert_called_once_with("2026-12-22")
        with patch.object(nikkei_eps, "_previous_close", return_value=61234.):
            assert nikkei_eps.update(path.with_name("bad.bin"), key, idx, "2026-12-22", "am", refresh=True) is None


def test_nikkei_eps_prior_close_requires_a_matching_single_day_chart():
    from unittest.mock import patch
    with patch("yfinance.Ticker") as ticker:
        t = ticker.return_value
        day = pd.DataFrame({"Close": [61234.]}, index=pd.DatetimeIndex(["2026-12-22"], tz="Asia/Tokyo"))
        t.history.return_value = day
        good = {"symbol": "^N225", "exchangeTimezoneName": "Asia/Tokyo",
                "dataGranularity": "1d", "chartPreviousClose": 60000.}
        t.history_metadata = good
        assert nikkei_eps._previous_close("2026-12-22") == 60000.
        assert t.history.call_args.kwargs["period"] == "1d"
        for stamp, change in [("2026-12-21", {}), ("2026-12-22", {"symbol": "^TOPX"}),
                              ("2026-12-22", {"chartPreviousClose": float("nan")}),
                              ("2026-12-22", {"dataGranularity": "1mo"})]:
            t.history_metadata = {**good, **change}
            try:
                nikkei_eps._previous_close(stamp)
                assert False
            except ValueError:
                pass


def test_sma200_dead_cross_only_on_the_day_and_ordered():
    # 200日線が初めて計算できた日には前日比較できない。翌日、全短期線が下抜ける。
    idx = pd.bdate_range("2025-01-06", periods=201)
    frame = pd.DataFrame({"A": [100.] * 100 + [100.1] * 100 + [80.],
                          "B": [100.] * 200 + [130.], "C": [100.] * 201}, index=idx)
    assert not crosses.detect(crosses.averages(frame.iloc[:200]), "close")
    lines = crosses.averages(frame)
    hits = crosses.detect(lines, "flash")
    assert set(hits) == {"A"}
    assert [h["period"] for h in hits["A"]] == [100, 75, 50, 25, 5]
    for hit in hits["A"]:
        assert hit["age"] == 0 and not hit["provisional"]
        assert hit["short"][-2] >= hit["long"][-2] and hit["short"][-1] < hit["long"][-1]
    assert hits == crosses.detect(lines, "close")
    for session in ("am", "intraday"):
        assert all(h["provisional"] for h in crosses.detect(lines, session)["A"])


def test_sma200_dead_cross_needs_valid_prices_and_respects_window():
    idx = pd.bdate_range("2025-01-06", periods=206)
    frame = pd.DataFrame({"A": [100.] * 200 + [90.] * 6}, index=idx)
    frame["missing"] = frame["A"]
    frame.iloc[50, 1] = np.nan  # 途中で1日欠損
    frame["paused"] = frame["A"]
    frame.iloc[200, 2] = np.nan
    # 前日同値→下は1回。下回ったままの営業日は追加しない。
    hits = crosses.detect(crosses.averages(frame.iloc[:205]), "am")
    assert set(hits) == {"A"} and len(hits["A"]) == 5
    assert all(h["date"] == str(idx[200].date()) and h["age"] == 4 and not h["provisional"] for h in hits["A"])
    assert not crosses.detect(crosses.averages(frame), "close")


def test_sma200_dead_cross_is_period_specific_and_does_not_round_before_comparing():
    idx = pd.bdate_range("2025-01-06", periods=205)
    frame = pd.DataFrame({"A": [100.] * 100 + [110.] * 100 + [102.] * 5,
                          "B": [100.] * 204 + [99.99]}, index=idx)
    hits = crosses.detect(crosses.averages(frame), "close")
    assert [h["period"] for h in hits["A"]] == [5]
    assert {h["period"] for h in hits["B"]} == set(crosses.PERIODS)
    flat = pd.DataFrame({"A": [100.1] * 240}, index=pd.bdate_range("2025-01-06", periods=240))
    assert not crosses.detect(crosses.averages(flat), "close")


def test_sma200_morning_match_is_per_period_and_never_guesses_a_missing_observation():
    idx = pd.bdate_range("2025-01-06", periods=215)
    codes = ["keep", "new", "recover", "unknown", "suspended", "quiet", "mixed"]
    am = pd.DataFrame(100., index=idx, columns=codes)
    am.iloc[-1] = [90., 105., 95., np.nan, 98., 103., 99.]
    pm = am.copy()
    pm.iloc[-1] = [96., 95., 100., 98., np.nan, 104., 94.]
    # mixed の5日線だけは前場で既に下回り、他の4本は後場に下抜け。
    am.iloc[-11, -1] = pm.iloc[-11, -1] = 102.
    am.iloc[-150, -1] = pm.iloc[-150, -1] = 98.
    first = crosses.averages(am)
    last = crosses.averages(pm)
    assert not crosses.morning_history(first, "intraday")
    saved = crosses.morning_history(first, "am")
    assert crosses.morning_history(last, "close", saved) == saved
    candidates = crosses.detect(first, "am", saved)
    assert all(h["kind"] == "candidate" for row in candidates.values() for h in row if h["age"] == 0)
    events = crosses.detect(last, "close", saved)
    assert events == crosses.detect(last, "flash", saved)
    today = {code: {h["period"]: h["kind"] for h in row if h["age"] == 0} for code, row in events.items()}
    for code, kind in [("keep", "continued"), ("new", "new"), ("recover", "resolved"), ("unknown", "unavailable")]:
        assert today[code] == dict.fromkeys(crosses.PERIODS, kind)
    assert "suspended" not in today and "quiet" not in today
    assert events["unknown"][0]["morning"] is None
    assert events["recover"][0]["morning"] == [99.95, 99.975]
    assert events["recover"][0]["short"][-1] == events["recover"][0]["long"][-1] == 100
    assert today["mixed"] == {100: "new", 75: "new", 50: "new", 25: "new", 5: "continued"}
    assert all(h["kind"] == "unavailable" for h in crosses.detect(last, "close")["keep"])


def test_sma200_morning_cache_survives_disclosure_refresh_and_expires_by_trading_day():
    from tempfile import TemporaryDirectory

    idx = pd.bdate_range("2025-01-06", periods=220)
    frame = pd.DataFrame({"X": [100.] * 214 + [90.] * 6}, index=idx)
    saved = crosses.morning_history(crosses.averages(frame.iloc[:215]), "am")
    day = str(idx[214].date())
    key = bytes(range(32))
    with TemporaryDirectory() as folder:
        path = Path(folder) / "am.bin"
        assert build.load_mornings(path, key) == {}
        build.save_mornings(path, key, saved)
        assert day.encode() not in path.read_bytes()
        assert build.load_mornings(path, key) == saved
        path.write_bytes(b"broken")
        assert build.load_mornings(path, key) == {}
    kept = build.pack_kept({"session": "close"}, b"fetched", b"extras", key, mornings=saved)
    assert build.open_kept(kept, key)["mornings"] == saved
    later = crosses.averages(frame.iloc[:219])
    hits = crosses.detect(later, "am", saved)["X"]
    assert all(h["date"] == day and h["age"] == 4 and h["kind"] == "continued" for h in hits)
    assert not crosses.morning_history(crosses.averages(frame), "close", saved)
    # 同じ銘柄でも別の日の候補を使わない。
    different = {str(idx[213].date()): saved[day]}
    assert crosses.detect(later, "close", different)["X"][0]["kind"] == "unavailable"


def test_sma200_golden_cross_same_day_matches_all_periods_and_preserves_the_dead_side():
    idx = pd.bdate_range("2025-01-06", periods=201)
    codes = ["keep", "new", "recover", "unknown", "suspended", "quiet", "missing", "dead"]
    am = pd.DataFrame(100., index=idx, columns=codes)
    am.iloc[100:200] = 99.95  # 全期間で短期線が200日線より低い。従来の前場の保存対象外。
    am.iloc[50, 6] = np.nan
    am.iloc[100:200, 7] = 100.05
    pm = am.copy()
    am.iloc[-1] = [115., 99.95, 115., np.nan, 115., 99.95, 115., 87.]
    pm.iloc[-1] = [118., 118., 99.95, 118., np.nan, 99.95, 118., 84.]
    assert not crosses.detect(crosses.averages(am.iloc[:-1]), "am", direction="golden")
    first, last = crosses.averages(am), crosses.averages(pm)
    saved = crosses.morning_history(first, "am")
    candidates = crosses.detect(first, "am", saved, direction="golden")
    assert set(candidates) == {"keep", "recover", "suspended"}
    assert all(h["kind"] == "candidate" and h["provisional"] for row in candidates.values() for h in row)
    result = crosses.detect(last, "close", saved, direction="golden")
    assert result == crosses.detect(last, "flash", saved, direction="golden")
    expected = {"keep": "continued", "new": "new", "recover": "resolved", "unknown": "unavailable"}
    assert result.keys() == expected.keys()
    for code, kind in expected.items():
        assert [h["period"] for h in result[code]] == list(crosses.PERIODS)
        for h in result[code]:
            assert h["kind"] == kind and not h["provisional"]
            assert h["short"][-2] < h["long"][-2]
            assert (h["short"][-1] > h["long"][-1]) == (kind != "resolved")
            assert (h["morning"] is None) == (kind == "unavailable")
    dead = crosses.detect(last, "close", saved)
    assert set(dead) == {"dead"} and all(h["kind"] == "continued" for h in dead["dead"])
    # 旧形式の前場保存分に上抜けの銘柄が含まれない場合は後場の新規と推測しない。
    old = {day: {period: {"dead": pairs["dead"]} for period, pairs in data.items()}
           for day, data in saved.items()}
    legacy = crosses.detect(last, "close", old, direction="golden")
    assert set(legacy) == {"keep", "new", "unknown"}
    assert all(h["kind"] == "unavailable" for row in legacy.values() for h in row)


def test_sma200_golden_cross_handles_equality_reversal_and_lookback():
    idx = pd.bdate_range("2025-01-06", periods=206)
    am = pd.DataFrame(100., index=idx[:201], columns=["equal", "reverse", "stay", "flat"])
    am.iloc[-1] = [110., 110., 110., 100.]
    close = am.reindex(idx)
    close.iloc[200:] = [100., 95., 110., 100.]
    saved = crosses.morning_history(crosses.averages(am), "am")
    last = crosses.averages(close.iloc[:-1])
    golden = crosses.detect(last, "close", saved, direction="golden")
    assert set(golden) == {"equal", "reverse", "stay"}
    for code, hits in golden.items():
        assert len(hits) == 5
        assert all(h["age"] == 4 and h["kind"] == ("continued" if code == "stay" else "resolved")
                   for h in hits)
    # 前日同値から前場上抜け→大引け下抜け。同一銘柄・同一期間でも方向別に判定。
    dead = crosses.detect(last, "close", saved)
    assert set(dead) == {"reverse"} and all(h["kind"] == "new" for h in dead["reverse"])
    assert not crosses.detect(crosses.averages(close), "close", saved, direction="golden")


def test_sma200_export_keeps_list_and_detail_in_sync():
    # 表示日数（250日）より前の履歴も計算に使う。低位株も対象にする。
    close, turnover, _, _ = _theme_panel()
    close.iloc[:, 0] = 80.
    close.iloc[-1, 0] = 79.
    close.iloc[-1, 1] = np.nan
    close.iloc[:, 2] = 80.
    close.iloc[-1, 2] = 81.
    master = pd.DataFrame({"name": close.columns, "market": "プライム", "segment": "プライム",
                           "sector33": "業種A"}, index=close.columns)
    panel = data.Panel(close, close, close, close, turnover / close, master)
    st = compute.compute(panel, close.mean(axis=1))
    st.session = "am"
    docs = dict(export.documents(st))
    latest = docs["latest"]
    rows = [dict(zip(latest["columns"], values)) for values in latest["rows"]]
    hits = next(r["crosses"] for r in rows if r["code"] == "2000")
    detail = docs["stocks/2000"]
    assert detail["crosses"] == hits and len(hits) == 5
    assert all(h["provisional"] and h["date"] == st.as_of for h in hits)
    for h in hits:
        assert len(h["short"]) == len(h["long"]) == crosses.SPARK_DAYS
        assert h["short"] == detail["cross_chart"][str(h["period"])]
        assert h["long"] == detail["cross_chart"]["200"]
    assert docs["stocks/2001"]["cross_chart"]["200"] == []
    up = next(r for r in rows if r["code"] == "2002")
    assert up["crosses"] == detail["golden_crosses"] == []
    assert up["golden_crosses"] == docs["stocks/2002"]["golden_crosses"]
    assert [h["period"] for h in up["golden_crosses"]] == list(crosses.PERIODS)
    assert len(detail["chart"]["ma25"]) == len(detail["chart"]["ma75"]) == export.CHART_DAYS


def test_closing_flash_is_once_per_trading_day_and_never_replaces_evening():
    from datetime import datetime
    am = {"built": "2026-10-09 12:01", "as_of": "2026-10-09", "session": "am"}
    flash = {**am, "built": "2026-10-09 16:01", "session": "flash"}

    def mode(t, last=am, day="2026-10-09", manual=False):
        now = datetime.fromisoformat(f"{day} {t}").replace(tzinfo=should_build.JST)
        return should_build.plan(now, last, manual=manual)[0]

    assert mode("15:52") == "skip"
    assert mode("15:53") == "flash"
    assert mode("15:57", {}) == "flash"                     # 前場の更新が抜けても速報は作る
    assert mode("16:29") == "flash"
    assert mode("16:30") == "skip"
    assert mode("16:02", flash) == "skip"                  # タイマーと cron の重複
    assert mode("16:02", {**am, "session": "close", "built": "2026-10-09 15:51"}) == "skip"
    assert mode("15:53", day="2026-10-10") == "skip"        # 土曜
    assert mode("15:53", day="2026-10-12") == "skip"        # 祝日
    assert mode("15:53", flash, day="2026-10-13") == "flash"
    assert mode("15:53", manual=True) == "full"            # 手動の全体更新は従来どおり
    assert mode("17:17", flash) == "full"
    assert mode("17:17", {**flash, "built": "2026-10-09 17:02"}) == "full"
    assert mode("18:47", flash) == "full"                  # 夕方の実行が抜けた場合
    assert mode("08:37", flash, day="2026-10-13") == "skip"  # 速報は開示だけの更新に使わない


def test_closing_flash_requires_todays_prices_and_volume():
    from datetime import date, datetime
    now = datetime(2026, 10, 9, 15, 58, tzinfo=build.JST)
    assert build.stale_reason(now, date(2026, 10, 8), 1.0, flash=True)
    assert build.stale_reason(now, now.date(), 0.89, flash=True)
    assert build.stale_reason(now, now.date(), 0.90, flash=True) is None
    assert build.stale_reason(now, now.date(), 0.89) is None  # 通常の判定は従来どおり
    bars = pd.DataFrame({"date": ["2026-10-07"] * 2 + ["2026-10-08"] * 2 + ["2026-10-09"] * 2,
                         "code": ["X", "Y"] * 3, "volume": [1, 1, 1, 1, 0, 0], "close": [10.0] * 6})
    assert build._today_share(bars) == 0.0
    bars.loc[4:, "volume"] = 1
    bars.loc[5, "close"] = np.nan
    assert build._today_share(bars) == 0.5


def test_light_update_picks_up_disclosures_after_the_evening_build():
    # 開示だけの更新: 夕方の更新（金曜 17:25）のあとに出た開示を、夜と翌朝に拾う。
    # 2026-10-09（金）〜 10-13（火）。10/12（月）は祝日
    from datetime import datetime
    at = lambda s: datetime.strptime(s, "%Y-%m-%d %H:%M").replace(tzinfo=should_build.JST)  # noqa: E731
    fri = {"built": "2026-10-09 17:25", "as_of": "2026-10-09", "session": "close", "kept": "kept-2026-10-09-17-25"}
    mode = lambda now, last=fri: should_build.plan(at(now), last, manual=False)[0]  # noqa: E731
    after = lambda t: {**fri, "refreshed": {"at": t}}  # noqa: E731
    noon = {"built": "2026-10-09 12:01", "as_of": "2026-10-09", "session": "am"}
    assert mode("2026-10-09 17:18", noon) == "full"                          # 夕方の全体の更新はこれまでどおり
    assert mode("2026-10-09 17:30") == "skip"                                # 公開したばかり
    assert mode("2026-10-09 18:48") == "light"                               # 予備の回: 大引けのデータがあれば開示だけ
    assert mode("2026-10-09 18:52", after("2026-10-09 18:50")) == "skip"     # 重ねて届いた分
    assert mode("2026-10-09 20:18", after("2026-10-09 18:50")) == "light"
    assert mode("2026-10-10 01:57", after("2026-10-09 20:20")) == "light"    # 土曜の未明に遅れて届いた分: 金曜の夜の残り
    assert mode("2026-10-10 03:10", after("2026-10-10 02:00")) == "skip"     # 金曜の分は取り直し済み（土日は開示が出ない）
    assert mode("2026-10-12 08:38", after("2026-10-10 02:00")) == "skip"     # 祝日の朝
    assert mode("2026-10-12 08:38", after("2026-10-09 20:20")) == "light"    # 金曜の夜の残りをまだ拾っていなければ拾う
    assert mode("2026-10-13 01:30", after("2026-10-10 02:00")) == "skip"     # 休み明けの未明（8時より前は開示が出ない）
    assert mode("2026-10-13 08:38", after("2026-10-10 02:00")) == "light"    # 休み明けの朝: 寄り付き前の開示
    assert mode("2026-10-13 08:50", after("2026-10-13 08:41")) == "skip"
    for now in ("2026-10-13 09:00", "2026-10-13 10:30", "2026-10-13 14:00", "2026-10-13 16:59"):
        assert mode(now, after("2026-10-13 08:41")) == "skip", now           # 取引時間中は昼と夕方の更新に任せる
    assert mode("2026-10-13 11:53", after("2026-10-13 08:41")) == "full"     # 昼の全体の更新はこれまでどおり
    # 公開中のデータが直近の大引けのものでなければ、開示だけ取り直すことはしない（古いデータを新しく見せない）
    am = {"built": "2026-10-13 12:01", "as_of": "2026-10-13", "session": "am"}
    assert mode("2026-10-13 20:18", am) == "full"                            # 夕方の回が抜けていれば、全体の更新を試みる
    assert mode("2026-10-14 08:38", am) == "skip"                            # 翌朝も前場のデータのままなら触らない
    assert mode("2026-10-14 08:38", fri) == "skip"                           # 2取引日前のデータ
    assert mode("2026-10-13 08:38", {"built": "2026-10-09 17:25"}) == "skip"  # いつのデータか分からない（古い形の記録）
    assert mode("2026-10-13 08:38", {**fri, "refreshed": {"at": "壊れた値"}}) == "skip"   # 判定できなければ行わない
    # 取得した結果を残していないデータ（この仕組みを入れる前の更新・材料を取得できなかった日）には行わない
    unkept = {k: v for k, v in fri.items() if k != "kept"}
    assert mode("2026-10-09 18:48", unkept) == "skip" and mode("2026-10-13 08:38", unkept) == "skip"
    assert should_build.plan(at("2026-10-13 10:30"), fri, manual=True)[0] == "full"       # 手動はいつでも
    assert should_build.plan(at("2026-10-13 10:30"), fri, manual=True, want_light=True)[0] == "light"
    assert should_build.plan(at("2026-10-13 10:30"), unkept, manual=True, want_light=True)[0] == "error"
    assert should_build.kept_key("2026-10-09 17:25") == "kept-2026-10-09-17-25"


def test_kept_data_opens_only_with_the_same_key_and_format():
    cfg = {"salt": "AAAAAAAAAAAAAAAAAAAAAA==", "iterations": 1000}
    key = secure.derive_key("正しい合言葉です", cfg)
    blob = build.pack_kept({"built": "2026-10-09 17:25", "session": "close"}, b"fetched", b"extras", key)
    kept = build.open_kept(blob, key)
    assert (kept["status"]["built"], kept["fetched"], kept["extras"]) == ("2026-10-09 17:25", b"fetched", b"extras")

    def refused(blob, key) -> str:
        try:
            build.open_kept(blob, key)
        except build.KeptError as e:
            return str(e)
        raise AssertionError("開けてしまった")

    assert "合言葉" in refused(blob, secure.derive_key("違う合言葉です", cfg))
    assert "合言葉" in refused(blob[:-1] + bytes([blob[-1] ^ 1]), key)      # 1ビットでも変わっていれば開かない
    version, build.KEPT_VERSION = build.KEPT_VERSION, build.KEPT_VERSION + 1
    try:
        assert "形式" in refused(blob, key)                                  # 形式を変えたあとの古い保存結果
    finally:
        build.KEPT_VERSION = version


def test_refresh_disclosures_refetches_since_the_last_fetch_and_marks_new_items():
    # 金曜 17:22 に株価と一緒に取得した開示を、月曜の朝に取り直す（合成データの最終日 2026-08-28 は金曜）
    p, base, disc, days, last = _reason_panel()
    fri_1722 = last + pd.Timedelta(hours=17, minutes=22)
    mon_0840 = last + pd.Timedelta(days=3, hours=8, minutes=40)
    row = lambda t, code, title: {"time": t, "code": code, "title": title, "url": None}  # noqa: E731
    friday = disc[disc["time"] >= last].to_dict("records")
    late = [row(last + pd.Timedelta(hours=19), "1004", "通期業績予想の下方修正に関するお知らせ"),
            row(last + pd.Timedelta(days=3, hours=8), "1005", "当社株式に対する公開買付けの開始に関するお知らせ")]
    calls = []

    def fake(answer, ok_days):
        def fetch_disclosures(start, end):
            calls.append((start, end))
            return pd.DataFrame(answer, columns=["time", "code", "title", "url"]), set(ok_days)
        return fetch_disclosures

    since_fri = [d.date() for d in pd.date_range(last, last + pd.Timedelta(days=3))]
    kept = lambda: rsn.Extras(disclosures=disc.copy(), disclosure_days=set(days), disclosures_at=fri_1722)  # noqa: E731
    original = build.fetch.fetch_disclosures
    try:
        build.fetch.fetch_disclosures = fake(friday + late, since_fri)
        ex = kept()
        build.refresh_disclosures(ex, p.dates, mon_0840)
        assert calls == [(last.date(), mon_0840.date())]                  # 前に取得した日から今日まで
        assert len(ex.disclosures) == 5 and ex.disclosures_at == mon_0840 and ex.seen_at == fri_1722
        assert set(since_fri) <= ex.disclosure_days
        rs = rsn.compute(p, base, ex, mon_0840)
        upcoming = {x["code"]: x for x in rs.feed if x["day"] is None}
        assert set(upcoming) == {"1001", "1004", "1005"}
        assert "late" not in upcoming["1001"] and upcoming["1004"]["late"] and upcoming["1005"]["late"]
        # 一覧の行には、新着の分類と文言を別に持つ（1001 の引け後の決算短信は、前からあったので新着ではない）
        assert (rs.latest.at["1004", "disc_new"], rs.latest.at["1004", "disc_new_text"]) == ("業績修正", "業績予想の下方修正")
        assert rs.latest.at["1005", "disc_new"] == "TOB・M&A" and pd.isna(rs.latest.at["1001", "disc_new"])
        assert rs.latest.at["1001", "disc"] == "決算"
        st = rs.status["disclosures"]
        assert (st["since"], st["fetched"]) == ("2026-08-28 17:22", "2026-08-31 08:40")
        # その日の値動きの理由は、開示を取り直しても変わらない（引け後の開示は次の取引日の材料）
        before = rsn.compute(p, base, kept(), fri_1722)
        assert rs.latest["why"].to_dict() == before.latest["why"].to_dict()
        assert before.status["disclosures"]["since"] is None and before.latest["disc_new"].isna().all()   # 全体の更新に新着は無い

        def refused(answer, ok_days, ex) -> str:
            build.fetch.fetch_disclosures = fake(answer, ok_days)
            try:
                build.refresh_disclosures(ex, p.dates, mon_0840)
            except RuntimeError as e:
                return str(e)
            raise AssertionError("取り直せてしまった")

        # 日付が変わった直後（土曜 00:10）に取得していたら、前の日（金曜）から取り直す
        calls.clear()
        build.fetch.fetch_disclosures = fake(friday + late, since_fri)
        build.refresh_disclosures(rsn.Extras(disclosures=disc.copy(), disclosure_days=set(days),
                                             disclosures_at=last + pd.Timedelta(days=1, minutes=10)), p.dates, mon_0840)
        assert calls == [(last.date(), mon_0840.date())]

        assert "取得できない日" in refused(friday + late, since_fri[:-1], kept())       # 月曜の分が取れない
        many = [row(last + pd.Timedelta(hours=16, minutes=m), "1006", f"お知らせ{m}") for m in range(8)]
        big = rsn.Extras(disclosures=pd.concat([disc, pd.DataFrame(many)], ignore_index=True),
                         disclosure_days=set(days), disclosures_at=fri_1722)
        assert "少なすぎます" in refused(late, since_fri, big)                           # 前にあった金曜の10件が消えている
    finally:
        build.fetch.fetch_disclosures = original


def test_stale_close_data_is_not_published():
    # 取引日の大引け後なのに Yahoo が当日分を返さないと、前日のデータを「大引け後」として出してしまう
    from datetime import date, datetime
    fri, thu = date(2026, 10, 9), date(2026, 10, 8)
    at = lambda h, m, d=fri: datetime(d.year, d.month, d.day, h, m, tzinfo=build.JST)  # noqa: E731
    assert build.stale_reason(at(17, 20), fri, 0.99) is None
    assert "当日の日足がまだありません" in build.stale_reason(at(17, 20), thu, 0.99)
    assert "少なすぎます" in build.stale_reason(at(17, 20), fri, 0.30)      # 当日分が一部の銘柄にしか無い
    assert build.stale_reason(at(8, 0), thu, 0.99) is None                  # 朝に前の取引日の分を作るのは正常
    assert build.stale_reason(at(11, 55), thu, 0.99) is None                # 昼は対象外（前場の検査は別にある）
    assert build.stale_reason(at(17, 20, date(2026, 10, 12)), fri, 0.99) is None   # 休場日は当日の日足が無くて正常
    assert build.stale_reason(at(17, 20, date(2026, 10, 10)), fri, 0.99) is None   # 土曜


def test_premium_days_follow_the_settlement_calendar():
    # 逆日歩は、受渡し（2取引日後）から次の受渡しまでの暦日数分かかる
    from datetime import date
    assert market_days.premium_days(date(2026, 10, 8)) == 1     # 木曜: 受渡し 10/13 → 次は 10/14
    assert market_days.premium_days(date(2026, 10, 7)) == 4     # 水曜: 受渡し 10/9（金）→ 次は祝日明けの 10/13（火）
    assert market_days.premium_days(date(2026, 9, 30)) == 3     # ふだんの水曜: 週末をまたいで3日
    assert market_days.premium_days(date(2026, 10, 1)) == 1
    # 値動きの理由の表に出す逆日歩は、合計の額と1日あたりの両方を持つ
    p, base, disc, days, last = _reason_panel()
    premium = pd.DataFrame([{"code": "1001", "date": pd.Timestamp("2026-10-07"), "rate": 0.2, "max_rate": 2.0, "days": 4}])
    ex = rsn.Extras(disclosures=disc, disclosure_days=days, premium=premium)
    pr = rsn.compute(p, base, ex, last + pd.Timedelta(hours=17)).detail["1001"]["premium"]
    assert (pr["rate"], pr["days"], pr["daily"], pr["max"]) == (0.2, 4, 0.05, 2.0)


def test_next_update_skips_closed_days():
    from datetime import datetime
    at = lambda s: datetime.strptime(s, "%Y-%m-%d %H:%M").replace(tzinfo=build.JST)  # noqa: E731
    nxt = lambda s: market_days.next_update(at(s)).strftime("%Y-%m-%d %H:%M")        # noqa: E731
    assert nxt("2026-10-08 12:01") == "2026-10-08 16:05"      # 前場の次は大引け速報
    assert nxt("2026-10-08 16:01") == "2026-10-08 17:30"      # 速報の次は全体の更新
    assert nxt("2026-10-08 17:25") == "2026-10-09 12:05"      # 夕方の実行のあとは翌日の昼
    assert nxt("2026-10-09 17:25") == "2026-10-13 12:05"      # 金曜の夕方 → 土日と祝日（10/12）を飛ばして火曜
    assert nxt("2026-10-09 11:00") == "2026-10-09 12:05"      # 午前に手で作った場合
    assert nxt("2026-12-30 17:25") == "2027-01-04 12:05"      # 年末年始


def test_morning_session_uses_morning_volume_and_cutoff():
    # 昼の実行（前場の引け後）: 出来高は前場の分なので、1日平均の1.5倍以上で急増とみる。
    # 11:30 以降の開示は前場の値動きの理由にせず、後場の材料として一覧に出す
    p, base, disc, days, last = _reason_panel()
    vol = p.volume.copy()
    vol.iloc[-1, 4] = 20000.0            # 1004: 1日平均の2倍・値動きなし（夕方の基準3倍には届かない）
    p = data.Panel(p.open, p.high, p.low, p.close, vol, p.master)
    disc = pd.concat([disc, pd.DataFrame([{"time": last + pd.Timedelta(hours=11, minutes=40), "code": "1001",
                                           "title": "業績予想の上方修正に関するお知らせ", "url": None}])])
    ex = rsn.Extras(disclosures=disc, disclosure_days=days)
    now = last + pd.Timedelta(hours=11, minutes=55)
    close = rsn.compute(p, base, ex, now, session="close")
    am = rsn.compute(p, base, ex, now, session="am")
    assert pd.isna(close.latest.at["1004", "why"])
    assert am.latest.at["1004", "why"] == "supply" and am.latest.at["1004", "why_text"] == "出来高急増・値動き小"
    assert am.detail["1004"]["clues"][0]["text"].startswith("前場だけで出来高が1日平均の2.0倍")
    assert close.latest.at["1001", "why"] == "news"          # 大引け後なら 11:40 の開示も当日の理由
    assert am.latest.at["1001", "why"] == "unknown"          # 前場の理由にはしない
    # 11:40 の開示は「後場の材料」、引け後（16:00）の開示は「次の取引日の材料」
    assert {x["pending"] for x in am.disclosures["1001"] if x["day"] is None} == {"pm", "next"}
    # 開示の一覧でも、昼の実行では 11:40 の開示は「これからの材料」（大引け後なら当日に効いた開示）
    assert ("1001", "業績修正", "pm") in [(x["code"], x["category"], x["pending"]) for x in am.feed if x["day"] is None]
    assert [x["category"] for x in close.feed if x["code"] == "1001" and x["day"] is not None] == ["業績修正"]
    assert am.latest.at["1001", "disc"] == "業績修正" and close.latest.at["1001", "disc"] == "決算"


def test_disclosure_feed_lists_upcoming_and_todays_items():
    # 開示の一覧: 引け後の開示（次の取引日の材料）と、最新日に効いた開示（その日の値動き付き）。定例は出さない
    p, base, disc, days, last = _reason_panel()
    extra = pd.DataFrame([
        {"time": last + pd.Timedelta(hours=16, minutes=5), "code": "1001",
         "title": "通期業績予想の上方修正に関するお知らせ", "url": None},
        {"time": last + pd.Timedelta(hours=16, minutes=10), "code": "1003",
         "title": "定款の一部変更に関するお知らせ", "url": None},
    ])
    ex = rsn.Extras(disclosures=pd.concat([disc, extra], ignore_index=True), disclosure_days=days)
    rs = rsn.compute(p, base, ex, last + pd.Timedelta(hours=17))
    upcoming = [(x["code"], x["category"], x["pending"]) for x in rs.feed if x["day"] is None]
    assert upcoming == [("1001", "業績修正", "next"), ("1001", "決算", "next")]     # 銘柄の中は、効きそうな順
    today = {x["code"]: x for x in rs.feed if x["day"] is not None}
    assert set(today) == {"1000", "1002"}                    # 前日の引け後（1000）と当日の場中（1002）の開示
    assert today["1000"]["ret"] > 15 and today["1000"]["idio"] > 10 and today["1002"]["kind"] == "supply"
    assert all("ret" not in x for x in rs.feed if x["day"] is None)                # まだ値動きに効いていない
    # 一覧の行に付ける印は、これからの材料の先頭だけ（当日に効いた開示は「値動きの理由」の側に出ている）
    assert (rs.latest.at["1001", "disc"], rs.latest.at["1001", "disc_text"]) == ("業績修正", "業績予想の上方修正")
    assert pd.isna(rs.latest.at["1000", "disc"]) and pd.isna(rs.latest.at["1003", "disc"])


def test_short_clue_uses_only_recent_reports():
    short = pd.DataFrame({
        "code": ["4935", "4935"], "holder": ["A", "A"],
        "calc_date": pd.to_datetime(["2026-09-11", "2026-09-18"]),
        "ratio": [0.06, 0.05], "prev_ratio": [0.07, 0.06],
    })
    all_ = rsn._short_summary(short)["4935"]
    assert (all_["prev"], all_["now"], all_["change"]) == (7.0, 5.0, -2.0)
    assert rsn._short_summary(short, since=pd.Timestamp("2026-09-21")) == {}


def test_export_finite_drops_nan():
    assert export._finite({"a": [1.0, float("nan")], "b": {"c": float("inf")}, "d": "x"}) == \
        {"a": [1.0, None], "b": {"c": None}, "d": "x"}


# --- テーマ -------------------------------------------------------------------------

def test_theme_table_format():
    table = themes.parse("""
# 先頭のメモ
1234 最初のテーマより前の行は読まない
[テーマA]
説明: 説明の文
1000 あ社   # メモ
1001
[テーマB]
130A い社
""")
    assert [(t.name, t.desc, list(t.members)) for t in table] == [("テーマA", "説明の文", ["1000", "1001"]), ("テーマB", "", ["130A"])]
    assert table[0].members["1000"] == "あ社"
    for bad in ("[A]\n12 コードが短い", "[A]\n1000 x\n[A]\n1001 y"):     # 読めない行・同じテーマが2回
        try:
            themes.parse(bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f"読めてしまった: {bad!r}")


def test_theme_table_in_the_repo_is_readable():
    table = themes.load()
    assert len(table) >= 20 and all(len(t.members) >= 4 for t in table)
    assert {"サイバーセキュリティ", "自動運転"} <= {t.name for t in table}


def _theme_panel():
    """80銘柄・330営業日の合成データ。テーマAの8銘柄は、最後の5日だけ毎日+4%多く上げて売買代金が10倍。
    テーマBの8銘柄はふつう。3銘柄だけのテーマは判定しない。"""
    rng = np.random.default_rng(5)
    idx = pd.bdate_range("2025-06-02", periods=330)
    codes = [f"{2000 + i}" for i in range(80)]
    rets = rng.normal(0, 0.01, size=(330, 80))
    rets[-5:, :8] += 0.04
    close = pd.DataFrame(1000 * np.exp(np.cumsum(rets, axis=0)), index=idx, columns=codes)
    turnover = pd.DataFrame(1e8 * rng.uniform(0.8, 1.2, size=(330, 80)), index=idx, columns=codes)
    turnover.iloc[-5:, :8] *= 10
    liquid = pd.DataFrame(True, index=idx, columns=codes)
    table = [themes.Theme("A", "", dict.fromkeys(codes[:8], "")), themes.Theme("B", "", dict.fromkeys(codes[8:16], "")),
             themes.Theme("小さい", "", dict.fromkeys(codes[16:19], ""))]
    return close, turnover, liquid, table


def test_theme_rising_together_with_turnover_is_flagged():
    close, turnover, liquid, table = _theme_panel()
    a, b, small = themes.stats_at(close, turnover, liquid.iloc[-1], table)["themes"]
    w = a["w"]["5"]
    assert a["state"] == "surge" and a["flow"] and w["rel"] > 15 and w["up"] == 100 and 8 < w["tr"] < 12 and w["z"] > 4
    assert b["state"] is None and not b["flow"]
    assert small["state"] is None and small["w"]["5"]["z"] is None      # 銘柄が少ないテーマは判定しない
    # 値上がりだけで売買代金が増えていなければ「そろって上昇」まで（資金が集まっているとは出さない）
    flat = pd.DataFrame(1e8, index=turnover.index, columns=turnover.columns)
    quiet = themes.stats_at(close, flat, liquid.iloc[-1], table)["themes"][0]
    assert quiet["state"] == "surge" and not quiet["flow"] and quiet["w"]["5"]["tr"] == 1.0
    # 5日前の時点では、まだ何も起きていない
    before = themes.stats_at(close, turnover, liquid.iloc[-6], table, i=len(close) - 6)["themes"][0]
    assert before["state"] is None
    # 昼の実行は、最新日の売買代金が前場の分（1日の約半分）なので割り戻す
    half = turnover.copy()
    half.iloc[-1] *= themes.AM_SHARE
    am = themes.stats_at(close, half, liquid.iloc[-1], table, session="am")["themes"][0]["w"]["1"]["tr"]
    assert abs(am - a["w"]["1"]["tr"]) < 0.01
    # 画面用の一覧は、そろって上げているテーマを先に並べ、上げの大きい銘柄を付ける
    panel = data.Panel(close, close, close, close, turnover / close, pd.DataFrame(index=close.columns))
    result = themes.compute(panel, liquid, table=table)
    assert [t["name"] for t in result["themes"]][0] == "A" and len(result["themes"][0]["lead"]) == 3
    assert themes.hot_tag(result) == dict.fromkeys(close.columns[:8], ("A", True))
    assert result["turnover"]["2000"][0] > 8 and result["missing"] == []


def test_theme_moving_together_explains_a_move_without_disclosure():
    # テーマの銘柄がその日にそろって動いたら、開示の無い目立った動きに「地合い（テーマ）」と付ける
    close, turnover, liquid, table = _theme_panel()
    moves = themes.day_labels(close, liquid, table, days=3)
    last = close.index[-1].strftime("%Y-%m-%d")
    assert moves[(last, "2000")] == (1, "テーマ「A」がそろって上昇") and (last, "2010") not in moves
    p, base, disc, days, last = _reason_panel()
    day = last.strftime("%Y-%m-%d")
    ex = lambda: rsn.Extras(disclosures=disc, disclosure_days=days)  # noqa: E731
    up = {(day, "1001"): (1, "テーマ「T」がそろって上昇"), (day, "1000"): (1, "テーマ「T」がそろって上昇")}
    rs = rsn.compute(p, base, ex(), last + pd.Timedelta(hours=17), theme_moves=up)
    assert (rs.latest.at["1001", "why"], rs.latest.at["1001", "why_text"]) == ("market", "テーマ「T」がそろって上昇")
    assert rs.detail["1001"]["clues"][0]["key"] == "theme"
    assert rs.latest.at["1000", "why"] == "news"                      # 会社の開示があれば、そちらを理由にする
    down = {(day, "1001"): (-1, "テーマ「T」がそろって下落")}          # テーマは下げたのに、この銘柄は上げた
    assert rsn.compute(p, base, ex(), last + pd.Timedelta(hours=17), theme_moves=down).latest.at["1001", "why"] == "unknown"


def _margin_day(n: int = 3000, sell: int = 100, buy: int = 300, extra: dict | None = None) -> pd.DataFrame:
    """信用残の1日分（fetch.parse_margin_lines と同じ列）。n 行（3,000 行に満たない日は残さない）。"""
    rows = [{"code": f"{1000 + i}", "sell": sell, "sell_chg": 0, "sell_ratio": 0.01, "buy": buy, "buy_chg": None,
             "buy_ratio": 0.03, "std_sell": sell, "std_sell_chg": 0, "std_buy": buy, "std_buy_chg": 0, "loan": True}
            for i in range(n)]
    df = pd.DataFrame(rows)
    for code, vals in (extra or {}).items():
        for k, v in vals.items():
            df.loc[df["code"] == code, k] = v
    return df


def test_margin_history_is_written_once_per_day_and_read_back():
    import tempfile
    key = secure.derive_key("test-passphrase", {"salt": "AAAAAAAAAAAAAAAAAAAAAA==", "iterations": 1000})
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        day = _margin_day(extra={"1000": {"loan": False, "std_sell": 0}})
        assert margin_history.save(folder, "2026-11-02", day, key, "u")
        before = (folder / "2026-11-02.bin").read_bytes()
        # 同じ申込日は二度書かない（あとから違う中身が来ても、最初の記録を残す）
        assert not margin_history.save(folder, "2026-11-02", _margin_day(buy=999), key)
        assert (folder / "2026-11-02.bin").read_bytes() == before
        # 行が少なすぎる日（形式が変わった・読み損ねた）は残さない
        try:
            margin_history.save(folder, "2026-10-30", _margin_day(n=10), key)
            raise AssertionError("少ない行の日を残した")
        except ValueError:
            pass
        assert margin_history.days(folder) == ["2026-11-02"]
        h = margin_history.load(folder, key)
        got = h["2026-11-02"]
        assert len(got) == 3000 and got.at["1001", "std_buy"] == 300 and got.at["1000", "loan"] == False  # noqa: E712
        assert pd.isna(got.at["1001", "buy_chg"]) and got.at["1001", "sell_ratio"] == 0.01
        # 別の鍵（合言葉を変えた）で書いたファイルは読めないので飛ばす。公開は止めない
        other = secure.derive_key("another-passphrase", {"salt": "AAAAAAAAAAAAAAAAAAAAAA==", "iterations": 1000})
        margin_history.save(folder, "2026-10-29", _margin_day(), other)
        assert list(margin_history.load(folder, key)) == ["2026-11-02"]
        # 合言葉を変えるときは暗号化し直す。古い鍵で開けないファイルが混ざっていたら、どれも書き換えない
        try:
            margin_history.reseal(folder, key, other)
            raise AssertionError("開けないファイルがあるのに書き換えた")
        except Exception as e:
            assert not isinstance(e, AssertionError)
        assert list(margin_history.load(folder, key)) == ["2026-11-02"]
        (folder / "2026-10-29.bin").unlink()
        assert margin_history.reseal(folder, key, other) == 1
        assert list(margin_history.load(folder, key)) == [] and list(margin_history.load(folder, other)) == ["2026-11-02"]


def test_margin_history_fills_the_days_jpx_still_has():
    # JPX には直近5営業日分の PDF がある。まだ無い日だけ取って埋め、取れなかった日は書かない
    import tempfile
    key = secure.derive_key("test-passphrase", {"salt": "AAAAAAAAAAAAAAAAAAAAAA==", "iterations": 1000})
    base = "https://www.jpx.co.jp/x/"
    links = [base + f"{d}_mtall.pdf" for d in ("20261102", "20261030", "20261029", "20261028", "20261027")]
    calls = []

    def fake_pdf(url, timeout=120):
        calls.append(url)
        day = fetch._file_date(url)
        if day == "2026-10-28":
            raise RuntimeError("404")
        if day == "2026-10-27":
            return _margin_day(), "2026-10-26"          # 中身の日付が合わない
        return _margin_day(), day

    orig = (margin_history.fetch.margin_links, margin_history.fetch.fetch_margin_pdf)
    try:
        margin_history.fetch.margin_links = lambda timeout=60: links
        margin_history.fetch.fetch_margin_pdf = fake_pdf
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            margin_history.save(folder, "2026-10-29", _margin_day(), key)        # 前に残した日
            rec = margin_history.record(folder, key, _margin_day(), "2026-11-02")   # その回に取得した日
            assert rec["saved"] == ["2026-10-30", "2026-11-02"]
            assert set(rec["failed"]) == {"2026-10-28", "2026-10-27"}
            assert (rec["days"], rec["first"], rec["last"]) == (3, "2026-10-29", "2026-11-02")
            # その回の分と、前に残した日は取り直さない
            assert [fetch._file_date(u) for u in calls] == ["2026-10-30", "2026-10-28", "2026-10-27"]
            calls.clear()
            again = margin_history.record(folder, key, _margin_day(), "2026-11-02")
            assert again["saved"] == [] and [fetch._file_date(u) for u in calls] == ["2026-10-28", "2026-10-27"]
            assert margin_history.days(folder) == ["2026-10-29", "2026-10-30", "2026-11-02"]
            # JPX のページが読めなくても、その回の分は残る
            margin_history.fetch.margin_links = lambda timeout=60: (_ for _ in ()).throw(RuntimeError("down"))
            rec = margin_history.record(folder, key, _margin_day(), "2026-11-04")
            assert rec["saved"] == ["2026-11-04"] and "list" in rec["failed"]
    finally:
        margin_history.fetch.margin_links, margin_history.fetch.fetch_margin_pdf = orig


def test_margin_history_is_not_written_unless_recording():
    # 開示だけの更新・昼の更新（record=False）は読むだけ。最新日はその回の取得分から足す
    import tempfile
    from types import SimpleNamespace
    key = secure.derive_key("test-passphrase", {"salt": "AAAAAAAAAAAAAAAAAAAAAA==", "iterations": 1000})
    with tempfile.TemporaryDirectory() as tmp:
        margin_history.save(Path(tmp), "2026-10-30", _margin_day(buy=200), key)
        args = SimpleNamespace(history=tmp)
        ex = SimpleNamespace(margin=_margin_day(), margin_date="2026-11-02")
        out = build._margin_history(args, key, ex, record=False)
        assert margin_history.days(Path(tmp)) == ["2026-10-30"] and out["record"] is None
        assert list(out["series"]) == ["2026-10-30", "2026-11-02"]
        assert out["series"]["2026-11-02"].at["1000", "buy"] == 300            # その回の分（index は code）
        # 材料を取れなかった回でも、残っている履歴は出す
        assert list(build._margin_history(args, key, None, record=False)["series"]) == ["2026-10-30"]


def test_margin_history_for_the_screens():
    # 一覧の推移線と銘柄詳細の推移。点が1つでも壊れず、載っていない日・売り残が無い日は None
    day1 = _margin_day(n=3, extra={"1001": {"std_sell": 0}}).set_index("code")
    day2 = _margin_day(n=4, sell=200, extra={"1001": {"std_sell": 50}}).set_index("code")   # 1003 は2日目から
    one = export.margin_wide({"2026-10-30": day1}, ["1000", "1001", "1003", "9999"])
    assert one["dates"] == ["2026-10-30"]
    assert export.stock_margin_hist(one, "1000") == {"dates": ["2026-10-30"], "buy": [300], "sell": [100],
                                                     "std_buy": [300], "std_sell": [100]}
    assert export.stock_margin_hist(one, "9999") is None and export.stock_margin_hist(None, "1000") is None
    h = export.margin_wide({"2026-11-02": day2, "2026-10-30": day1}, ["1000", "1001", "1003"])
    assert h["dates"] == ["2026-10-30", "2026-11-02"]
    assert export.stock_margin_hist(h, "1003") == {"dates": ["2026-11-02"], "buy": [300], "sell": [200],
                                                   "std_buy": [300], "std_sell": [200]}  # 上場前の日は出さない
    summ = export._margin_hist_summary(h, h["dates"])
    assert summ["days"] == 2 and summ["first"] == "2026-10-30"
    # 1日目: 1000 は 300÷100、1001 は売り残なし（1002 は対象外の銘柄）→ 合計 600÷100
    assert summ["total"][0] == {"date": "2026-10-30", "ratio": 6.0, "short": 0, "rated": 1, "stocks": 2}
    assert summ["total"][1]["rated"] == 3 and summ["total"][1]["short"] == 0
    from types import SimpleNamespace
    m = {"std_buy": 300, "std_buy_chg": 0, "std_sell": 50, "std_sell_chg": 0, "std_ratio": 6.0, "std_ratio_prev": None,
         "std_buy_days": None, "std_sell_days": None, "loan": True}
    st = SimpleNamespace(as_of="2026-11-04", reasons=SimpleNamespace(
        detail={"1001": {"margin": m}, "1003": {"margin": {**m, "std_ratio": 1.5}}},
        status={"margin": {"date": "2026-11-02"}}))
    doc = export._margin(st, h)
    trend = {r[0]: r[doc["columns"].index("trend")] for r in doc["rows"]}
    assert trend == {"1001": [None, 6.0], "1003": [None, 1.5]}
    assert export._margin(st, None)["hist"] is None and export._margin(st, None)["rows"][0][-1] is None


def _reaction_panel():
    """10銘柄・300営業日。始値は前日終値と同じ（窓なし）にして、指定した日だけ動かす。"""
    idx = pd.bdate_range("2025-06-02", periods=300)
    codes = [f"{2000 + i}" for i in range(10)]
    close = pd.DataFrame(1000.0, index=idx, columns=codes)
    vol = pd.DataFrame(10000.0, index=idx, columns=codes)
    k = 280                                  # 反応を見る日
    close.iloc[k:, 0] = 1100.0               # 2000: k 日に +10%（市場は ±0）、その後は横ばい
    close.iloc[k + 2:, 1] = 950.0            # 2001: k+2 日に −5%
    close.iloc[k:, 2] = 1030.0               # 2002: k 日に +3%
    opn = close.shift(1).fillna(close)
    opn.iloc[k, 0] = 1080.0                  # 2000: 寄り付きで +8% の窓、引けまで +1.85%
    vol.iloc[k, 0] = 40000.0                 # 2000: 売買代金は普段の 4×1.1 倍
    master = pd.DataFrame({"name": codes, "market": "プライム（内国株式）", "sector33": "業種A", "segment": "プライム"},
                          index=codes)
    p = data.Panel(opn, np.maximum(opn, close), np.minimum(opn, close), close, vol, master)
    base = close.notna()
    return p, base, base.copy(), idx, k


def test_usual_turnover_matches_the_ratio_of_one_day():
    # 開示の反応で使う「普段の売買代金」（まとめて計算）は、テーマの turnover_ratio（1日ずつ）と同じ値になる
    rng = np.random.default_rng(5)
    t = pd.DataFrame(rng.lognormal(10, 1, size=(400, 6)), index=pd.bdate_range("2025-01-06", periods=400))
    t.iloc[rng.integers(0, 400, 60), rng.integers(0, 6, 60)] = 0.0       # 売買の無い日
    t.iloc[:300, 5] = 0.0                                                 # 上場直後（普段を測れない）
    usual = themes.usual_turnover(t)
    for i in (25, 150, 260, 320, 399):
        a = themes.turnover_ratio(t, i, 1)
        b = (t.iloc[i] / usual.iloc[i]).to_numpy()
        assert np.allclose(np.nan_to_num(a, nan=-1), np.nan_to_num(b, nan=-1)), i


def test_disclosure_timing_and_effective_day():
    # 寄り付き前 → 当日、場中 → 当日、引け後（15:30 ちょうども）・休日 → 次の取引日
    idx = pd.bdate_range("2026-11-02", periods=4)       # 月〜木
    t = pd.Series(pd.to_datetime(["2026-11-02 08:30", "2026-11-02 11:45", "2026-11-02 15:30",
                                  "2026-11-01 10:00", "2026-11-06 10:00", "2026-11-07 10:00"]))
    assert list(rsn.timing(t, idx)) == ["pre", "mid", "post", "post", "mid", "post"]   # 11/6（金）はデータの先、11/7 は土曜
    day = rsn.effective_day(t, idx)
    assert [None if pd.isna(x) else x.strftime("%m-%d") for x in day] == ["11-02", "11-02", "11-03", "11-02", None, None]


def test_reaction_metrics_on_synthetic_panel():
    p, base, liquid, idx, k = _reaction_panel()
    d = idx[k]
    after_close = d - pd.Timedelta(days=1) + pd.Timedelta(hours=15, minutes=30)
    disc = pd.DataFrame([
        {"time": after_close, "code": "2000", "title": "業績予想の上方修正に関するお知らせ"},       # 前日の引け後 → k 日
        {"time": after_close, "code": "2000", "title": "配当予想の修正（増配）に関するお知らせ"},   # 同じ日に配当も（重なり）
        {"time": d + pd.Timedelta(hours=10), "code": "2001", "title": "業務提携に関するお知らせ"},   # 場中
        {"time": d + pd.Timedelta(hours=8), "code": "2002", "title": "自己株式取得に係る事項の決定に関するお知らせ"},
        {"time": d + pd.Timedelta(hours=8), "code": "2003", "title": "定款の一部変更に関するお知らせ"},   # 定例は数えない
    ])
    moves = {(d.strftime("%Y-%m-%d"), "2002"): (1, "テーマ「X」がそろって上昇")}
    ev = reaction.table(p, base, liquid, disc, moves).set_index(["code", "category"])
    a = ev.loc[("2000", "業績修正")]
    assert a["timing"] == "post" and a["day"] == d and a["k"] == k
    assert abs(a["r"] - 0.10) < 1e-9 and abs(a["gap"] - 0.08) < 1e-9 and abs(a["oc"] - (1100 / 1080 - 1)) < 1e-9
    assert abs(a["tr"] - 4.4) < 1e-9 and a["n5"] == 5 and abs(a["r5"] - 0.10) < 1e-9
    assert a["with"] == ["配当"] and a["after"] == 0 and pd.isna(a["theme"])
    b = ev.loc[("2001", "受注・提携等")]
    assert b["timing"] == "mid" and abs(b["r"]) < 1e-9 and abs(b["r5"] + 0.05) < 1e-9    # 5日の間に −5%
    c = ev.loc[("2002", "自社株買い")]
    assert c["timing"] == "pre" and c["theme"] == "テーマ「X」がそろって上昇"
    assert "2003" not in ev.index.get_level_values(0)
    # 画面の行に付ける形（表題と分単位の時刻で引く）
    rx = reaction.compute(p, base, liquid, disc, moves)
    key = ("2000", after_close.strftime("%Y-%m-%d %H:%M"), "業績予想の上方修正に関するお知らせ")
    assert rx.by_key[key] == {"t": "post", "r": 10.0, "r5": 10.0, "n5": 5, "gap": 8.0, "oc": 1.85, "tr": 4.4,
                              "liq": True, "with": ["配当"]}


def test_reaction_flash_uses_complete_day():
    p, base, liquid, idx, _ = _reaction_panel()
    disc = pd.DataFrame([{"time": idx[-1] + pd.Timedelta(hours=8), "code": "2004", "title": "月次売上速報"}])
    assert reaction.table(p, base, liquid, disc, session="am").iloc[0]["partial"] == "am"
    flash = reaction.table(p, base, liquid, disc, session="flash")
    assert pd.isna(flash.iloc[0]["partial"])
    pd.testing.assert_frame_equal(flash, reaction.table(p, base, liquid, disc, session="close"))


def test_reaction_five_days_are_partial_near_the_end_and_flag_later_disclosures():
    p, base, liquid, idx, k = _reaction_panel()
    last = len(idx) - 1
    disc = pd.DataFrame([
        {"time": idx[last - 1] + pd.Timedelta(hours=8), "code": "2004", "title": "月次売上速報"},
        {"time": idx[k] + pd.Timedelta(hours=8), "code": "2001", "title": "業務提携に関するお知らせ"},
        {"time": idx[k + 1] + pd.Timedelta(hours=8), "code": "2001", "title": "株主優待制度の新設に関するお知らせ"},
    ])
    ev = reaction.table(p, base, liquid, disc).set_index("category")
    assert ev.loc["月次", "n5"] == 2                        # 最新日までの2日分だけ
    assert ev.loc["受注・提携等", "after"] == 1 and ev.loc["株主優待", "after"] == 0
    st = reaction.stats(ev.reset_index(), idx)
    assert {g["category"]: g["n5"] for g in st["scopes"]["all"]["groups"]}["月次"] == 0   # 5日に満たないものは5日の傾向に入れない


def test_reaction_stats_use_only_clean_disclosures():
    # 傾向に数えるのは、寄り付き前・引け後に出て、同じ日にほかの分類の開示が無く、テーマもそろって動いていないもの。
    # 同じ銘柄・同じ日・同じ分類（決算短信と説明資料）は1件
    rows = []
    for i, (cat, sub, timing, w, theme, r) in enumerate([
        ("決算", "決算発表", "post", [], None, 0.05), ("決算", "決算発表", "post", [], None, 0.05),   # 同じ日の2つ目
        ("決算", "決算発表", "pre", [], None, -0.02), ("決算", "決算発表", "mid", [], None, 0.30),
        ("決算", "決算発表", "post", ["配当"], None, 0.20), ("決算", "決算発表", "post", [], "テーマ", 0.20),
        ("業績修正", "業績予想の上方修正", "post", [], None, 0.08), ("業績修正", "業績予想の下方修正", "post", [], None, -0.06),
    ]):
        rows.append({"time": pd.Timestamp("2026-10-01 15:30") + pd.Timedelta(minutes=i), "code": "1000" if i <= 1 else f"{1000 + i}",
                     "category": cat, "sub": sub, "day": pd.Timestamp("2026-10-02"), "timing": timing, "liquid": i != 2,
                     "r": r, "r5": r, "n5": 5, "tr": 2.0, "gap": r, "with": w, "theme": theme})
    st = reaction.stats(pd.DataFrame(rows), pd.bdate_range("2026-09-01", "2026-10-10"))
    a = st["scopes"]["all"]
    g = {x["category"]: x for x in a["groups"]}
    assert g["決算"]["n"] == 2 and g["決算"]["r"] == 1.5 and g["決算"]["up"] == 50 and g["決算"]["abs"] == 3.5
    assert len(g["業績修正"]["subs"]) == 2 and g["業績修正"]["n"] == 2   # 上方・下方を分けても出す
    assert a["total"] == 7 and a["used"] == 4 and a["excluded"] == {"mid": 1, "with": 1, "theme": 1}
    assert st["scopes"]["liquid"]["used"] == 3 and st["min_n"] == reaction.MIN_N


def test_disclosure_history_records_past_days_and_backfills_within_budget():
    import tempfile
    from datetime import date
    cfg = {"salt": "c2FsdHNhbHRzYWx0c2FsdA==", "iterations": 1000}
    key = secure.derive_key("test-passphrase", cfg)
    with tempfile.TemporaryDirectory() as d:
        folder = Path(d)
        today = date(2026, 11, 6)
        cur = pd.DataFrame([
            {"time": pd.Timestamp("2026-11-05 15:30"), "code": "7203", "title": "決算短信", "url": "https://x/1.pdf"},
            {"time": pd.Timestamp("2026-11-06 08:00"), "code": "6758", "title": "決算短信", "url": None},   # 今日は書かない
        ])
        asked = []

        def fake(day):
            asked.append(day)
            if day == date(2026, 11, 2):
                raise RuntimeError("down")
            rows = [] if day.weekday() >= 5 else [{"time": pd.Timestamp(f"{day} 16:00"), "code": "1301", "title": "月次", "url": None}]
            return pd.DataFrame(rows, columns=["time", "code", "title", "url"]), {day}

        rec = disclosure_history.record(folder, key, cur, {date(2026, 11, 5), today}, today, date(2026, 11, 1), fetch_day=fake)
        assert rec["saved"] == 1 and rec["backfilled"] == 3 and rec["failed"] == ["2026-11-02"] and rec["missing"] == 1
        assert date(2026, 11, 5) not in asked and today not in asked                    # 取得済みの日・今日は取りに行かない
        assert disclosure_history.days(folder) == ["2026-11-01", "2026-11-03", "2026-11-04", "2026-11-05"]   # 0件の日曜も書く
        again = disclosure_history.record(folder, key, cur, {date(2026, 11, 5)}, today, date(2026, 11, 1), fetch_day=fake)
        assert again["saved"] == 0 and again["backfilled"] == 0 and again["failed"] == ["2026-11-02"]   # 二度は書かない
        none = disclosure_history.record(folder, key, None, set(), today, date(2026, 10, 1), budget=-1, fetch_day=fake)
        assert none["backfilled"] == 0 and none["missing"] == 36 - 4            # 時間の上限を超えたら遡らない
        df, got = disclosure_history.load(folder, key)
        assert len(df) == 3 and date(2026, 11, 5) in got and df["url"].isna().all()   # リンクは残さない
        merged, _ = disclosure_history.merge(df, got, cur, {date(2026, 11, 5), today})
        assert len(merged) == 4 and merged.loc[merged["code"] == "7203", "url"].iloc[0] == "https://x/1.pdf"
        # 取得した日の分は書かない（そのあとも開示が増える。手元のキャッシュのように、前の日に取得した結果を使うとき）
        later = disclosure_history.record(folder, key, cur, {date(2026, 11, 6)}, date(2026, 11, 9), date(2026, 11, 6),
                                          budget=-1, fetch_day=fake, fetched=date(2026, 11, 6))
        assert later["saved"] == 0 and "2026-11-06" not in disclosure_history.days(folder)
        wrong = secure.derive_key("other-passphrase", cfg)
        assert len(disclosure_history.load(folder, wrong)[0]) == 0               # 鍵が違えば読めない（飛ばす）


def test_disclosure_feed_keeps_recent_days_with_their_own_moves():
    # 「効いた開示」は直近5取引日分。騰落率は、その開示が効いた日のもの（最新日のものではない）
    p, base, disc, days, last = _reason_panel()
    d3 = p.dates[-3]
    extra = pd.DataFrame([{"time": d3 + pd.Timedelta(hours=8), "code": "1005", "title": "業務提携に関するお知らせ", "url": None},
                          {"time": p.dates[-7] + pd.Timedelta(hours=8), "code": "1006", "title": "業務提携に関するお知らせ", "url": None}])
    ex = rsn.Extras(disclosures=pd.concat([disc, extra], ignore_index=True), disclosure_days=days)
    rs = rsn.compute(p, base, ex, last + pd.Timedelta(hours=17))
    got = {x["code"]: x for x in rs.feed if x["day"] is not None}
    assert "1005" in got and "1006" not in got
    c = p.close["1005"]
    assert abs(got["1005"]["ret"] - round((c.iloc[-3] / c.iloc[-4] - 1) * 100, 2)) < 1e-9



# --- 東証全体の空売り比率 ------------------------------------------------------------------

# pypdf で読んだ日次の PDF（2026-12-08 分）の文字の形。日本語は文字化けするので記号に置き換えてある
_SHORT_PDF_TEXT = """ ?????W?v?i?????j
2026/12/8
?i???j?????،??????
(a)
??
(a)/(d)
2026?N12??8?? 4,707,338 56.3% 2,869,279 34.3% 788,719 9.4% 8,365,336
?i???P?j???l?͊O??????
"""


def _short_key():
    return secure.derive_key("test-passphrase", {"salt": "AAAAAAAAAAAAAAAAAAAAAA==", "iterations": 1000})


def test_short_selling_pdf_row_is_read_and_checked():
    row = fetch.parse_short_selling(_SHORT_PDF_TEXT)
    assert (row["a"], row["b"], row["c"], row["d"], row["printed"]) == (4707338, 2869279, 788719, 8365336, "2026-12-08")
    assert round(fetch.short_selling_ratio(row), 1) == 43.7          # JPX の画面での答え合わせ: 12/8 は 43.7%
    jan = {"a": 87652225, "b": 42926015, "c": 11327688, "d": 141905928}   # 2026年1月の月次
    assert round(fetch.short_selling_ratio(jan), 1) == 38.2
    # 合計が合わない（列の並びが変わった・読み違えた）・数字の行が無いときは読まない
    for bad in (_SHORT_PDF_TEXT.replace("8,365,336", "9,365,336"), "2026/12/8\nno numbers"):
        try:
            fetch.parse_short_selling(bad)
            raise AssertionError("読めないはずの PDF を読んだ")
        except ValueError:
            pass


def test_short_history_fills_what_jpx_has_and_skips_unpublished_days():
    import tempfile
    key = _short_key()
    base = "https://www.jpx.co.jp/x/"
    daily = {"2026-12-08": base + "261208-m.pdf", "2026-12-07": base + "261207-m.pdf", "2026-12-04": base + "261204-m.pdf"}
    monthly = {"2026-11": base + "2611.pdf", "2026-10": base + "2610.pdf"}
    rows = {"261208-m.pdf": (4707338, 2869279, 788719, 8365336, "2026-12-08"),
            "261207-m.pdf": (5000000, 3200000, 800000, 9000000, "2026-12-07"),
            "261204-m.pdf": (5000000, 3200000, 800000, 9000000, "2026-12-03"),     # 中身の日付が合わない
            "2611.pdf": (110280502, 57660953, 14488966, 182430421, "2026-12-07"),
            "2610.pdf": (1, 1, 1, 3, None)}
    calls = []

    def fake_pdf(url, timeout=60):
        calls.append(url.rsplit("/", 1)[-1])
        a, b, c, d, printed = rows[url.rsplit("/", 1)[-1]]
        return {"a": a, "b": b, "c": c, "d": d, "printed": printed}

    orig = (fetch.short_selling_links, fetch.fetch_short_selling_pdf)
    try:
        listing = {"daily": dict(daily), "monthly": monthly}
        fetch.short_selling_links = lambda kind="daily", timeout=60: listing[kind]
        fetch.fetch_short_selling_pdf = fake_pdf
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            # 17:18 の回で、その日の分がまだ載っていない（12/8 が一覧に無い）: 書ける日だけ書き、失敗にはしない
            del listing["daily"]["2026-12-08"]
            rec = short_history.record(folder, key)
            assert rec["saved"] == ["2026-10", "2026-11", "2026-12-07"] and list(rec["failed"]) == ["2026-12-04"]
            assert (rec["days"], rec["months"], rec["last"]) == (1, 2, "2026-12-07")
            # 次の回: 載った日だけ取る（残した日・月は取り直さない）
            listing["daily"]["2026-12-08"] = daily["2026-12-08"]
            calls.clear()
            rec = short_history.record(folder, key)
            assert rec["saved"] == ["2026-12-08"] and sorted(calls) == ["261204-m.pdf", "261208-m.pdf"]
            assert short_history.names(folder) == (["2026-12-07", "2026-12-08"], ["2026-10", "2026-11"])
            # 一覧のページが読めなくても止まらない
            fetch.short_selling_links = lambda kind="daily", timeout=60: (_ for _ in ()).throw(RuntimeError("down"))
            rec = short_history.record(folder, key)
            assert rec["saved"] == [] and set(rec["failed"]) == {"daily_list", "monthly_list"}
            # 画面用: 最新日・比べる日・推移・その年の月ごとの範囲
            scr = short_history.for_screen(short_history.load(folder, key))
            assert (scr["date"], scr["ratio"], scr["prev_date"], scr["prev_ratio"]) == ("2026-12-08", 43.7, "2026-12-07", 44.4)
            assert scr["change"] == -0.7 and scr["days"] == 2 and scr["series"]["dates"] == ["2026-12-07", "2026-12-08"]
            assert scr["year"] == 2026 and [m["month"] for m in scr["months"]] == ["2026-10", "2026-11"]
            assert (scr["month_min"], scr["month_max"]) == (39.5, 66.7)
            # 別の合言葉で書いたファイルは読めないので飛ばす
            other = secure.derive_key("another-passphrase", {"salt": "AAAAAAAAAAAAAAAAAAAAAA==", "iterations": 1000})
            short_history.save(folder, "2026-12-09", {"a": 1, "b": 1, "c": 1, "d": 3}, other)
            assert list(short_history.load(folder, key)["daily"]) == ["2026-12-07", "2026-12-08"]
    finally:
        fetch.short_selling_links, fetch.fetch_short_selling_pdf = orig


def test_short_history_screen_rounds_once_and_falls_back_to_last_year_in_january():
    # 36.349% は 36.3（2桁で丸めてから1桁にすると 36.4 になってしまう）
    hist = {"daily": {"2027-01-05": {"a": 63651, "b": 36349, "c": 0, "d": 100000}},
            "monthly": {"2026-11": {"a": 1, "b": 1, "c": 0, "d": 2}, "2026-12": {"a": 3, "b": 1, "c": 0, "d": 4}}}
    scr = short_history.for_screen(hist)
    assert scr["ratio"] == 36.3 and scr["prev_date"] is None and scr["change"] is None
    # 1月はその年の月次がまだ無いので、前の年の月ごとの比率と並べる
    assert scr["year"] == 2026 and [m["month"] for m in scr["months"]] == ["2026-11", "2026-12"]
    assert short_history.for_screen({"daily": {}, "monthly": {}}) is None
    assert short_history.for_screen({"daily": hist["daily"], "monthly": {}})["year"] is None


def test_short_history_is_not_written_unless_recording():
    import tempfile
    from types import SimpleNamespace
    key = _short_key()
    with tempfile.TemporaryDirectory() as tmp:
        short_history.save(Path(tmp), "2026-12-07", {"a": 5, "b": 3, "c": 1, "d": 9}, key)
        orig = fetch.short_selling_links
        try:
            fetch.short_selling_links = lambda kind="daily", timeout=60: (_ for _ in ()).throw(AssertionError("JPX に行った"))
            scr, rec = build._short_selling(SimpleNamespace(short_history=tmp), key, record=False)
        finally:
            fetch.short_selling_links = orig
        assert rec is None and scr["date"] == "2026-12-07" and scr["ratio"] == 44.4
        assert short_history.names(Path(tmp))[0] == ["2026-12-07"]
        # 履歴が無いフォルダーでも止まらない
        assert build._short_selling(SimpleNamespace(short_history=str(Path(tmp) / "none")), key, record=False) == (None, None)


# --- VIX ----------------------------------------------------------------------------------

def _vix_bars(closes, start="2026-01-05", tz="America/Chicago"):
    """yfinance の ^VIX と同じ形（index は America/Chicago の0時）。高値・安値は終値の上下に振る。"""
    idx = pd.bdate_range(start, periods=len(closes)).tz_localize(tz)
    c = pd.Series(closes, index=idx, dtype=float)
    return pd.DataFrame({"Open": c, "High": c * 1.03, "Low": c * 0.97, "Close": c})


def test_vix_uses_only_bars_closed_in_new_york():
    from datetime import datetime, timezone, timedelta
    jst = timezone(timedelta(hours=9))
    bars = _vix_bars([20.0] * 5, start="2026-12-02")          # 12/2〜12/8
    last = lambda now: vix.confirmed(bars, now).index[-1].strftime("%Y-%m-%d")  # noqa: E731
    # 17:18 JST の更新: 米国東部は同じ日の 03:18。その日の足は途中なので捨てる
    assert last(datetime(2026, 12, 8, 17, 18, tzinfo=jst)) == "2026-12-07"
    # 冬（EST）: 16:15 ET = 06:15 JST。06:20 なら確定、06:10 ならまだ
    assert last(datetime(2026, 12, 9, 6, 20, tzinfo=jst)) == "2026-12-08"
    assert last(datetime(2026, 12, 9, 6, 10, tzinfo=jst)) == "2026-12-07"
    # 夏（EDT）: 16:15 ET = 05:15 JST
    summer = _vix_bars([20.0] * 3, start="2026-07-06")        # 7/6〜7/8
    assert vix.confirmed(summer, datetime(2026, 7, 9, 5, 20, tzinfo=jst)).index[-1].strftime("%Y-%m-%d") == "2026-07-08"
    assert vix.confirmed(summer, datetime(2026, 7, 9, 5, 10, tzinfo=jst)).index[-1].strftime("%Y-%m-%d") == "2026-07-07"
    # 日付だけになり、タイムゾーンは外れる
    assert vix.confirmed(bars, datetime(2026, 12, 20, tzinfo=jst)).index.tz is None


def test_vix_states_report_the_current_cross_and_when_it_started():
    from datetime import datetime, timezone, timedelta
    # 120日かけて 15 → 35 に上げ、そのあと 20日かけて 25 まで下げる
    closes = list(np.linspace(15, 35, 120)) + list(np.linspace(34.5, 25, 20))
    bars = _vix_bars(closes)
    now = datetime(2027, 1, 1, tzinfo=timezone(timedelta(hours=9)))
    st = vix.states(bars, now)
    b = vix.confirmed(bars, now)
    m, sig = vix.macd(b["Close"])
    vp, vm = vix.vortex(b["High"], b["Low"], b["Close"])
    assert st["date"] == b.index[-1].strftime("%Y-%m-%d") and st["bars"] == 140
    # MACD: 下げに入ってシグナルを下回る。切り替わりは「MACD < シグナル」が続く最初の足
    assert st["macd"]["state"] == "dead" and st["macd"]["a"] < st["macd"]["b"]
    first = next(d for d in reversed(m.index) if not (m[d] < sig[d]))
    pos = list(m.index).index(first) + 1
    assert st["macd"]["since"] == m.index[pos].strftime("%Y-%m-%d") and st["macd"]["ago"] == 139 - pos
    assert abs(st["macd"]["diff"] - (m.iloc[-1] - sig.iloc[-1])) < 1e-3
    # Vortex（期間12）も下げで VI- が上
    assert st["vortex"]["state"] == "dead" and abs(st["vortex"]["a"] - vp.iloc[-1]) < 1e-3
    assert vp.iloc[:12].isna().all() and vp.iloc[12:].notna().all()          # 前日の値を使うので、13本目から
    # パラボリックは下げに転じて終値の上に来る。画面に出すのは20日線との上下（この例では、まだ20日線の下）
    sar, ma = vix.psar(b["High"], b["Low"]), b["Close"].rolling(20).mean()
    assert st["sar"]["sar"] > b["Close"].iloc[-1] and st["sar"]["state"] == "below" and st["sar"]["sar"] < st["sar"]["ma"]
    above = (sar > ma)[ma.notna()]
    at = above.index.get_loc(pd.Timestamp(st["sar"]["since"]))
    assert not above.iloc[at:].any() and above.iloc[at - 1] and st["sar"]["ago"] == len(above) - 1 - at
    # 急騰のあと: 20日線が追いつかないので、パラボリックが20日線より上
    spike = [15.0] * 100 + list(np.linspace(16, 45, 8)) + list(np.linspace(43, 30, 4))
    st2 = vix.states(_vix_bars(spike), now)
    assert st2["sar"]["state"] == "above" and st2["sar"]["sar"] > st2["sar"]["ma"]
    # 足りないとき
    assert vix.states(_vix_bars([20.0] * 30), now) is None


def test_psar_flips_with_the_trend():
    idx = pd.bdate_range("2026-01-05", periods=60)
    up = pd.Series(np.linspace(10, 30, 30).tolist() + np.linspace(29, 12, 30).tolist(), index=idx)
    sar = vix.psar(up * 1.01, up * 0.99)
    assert (sar.iloc[5:30] < up.iloc[5:30]).all()          # 上げの間は下に
    assert (sar.iloc[-10:] > up.iloc[-10:]).all()          # 下げに転じたら上に
    # 加速の上限: 長い上げでも SAR は安値を超えない
    assert (sar.iloc[1:30] <= (up * 0.99).iloc[1:30] + 1e-9).all()

# --- 相場の温度 ---------------------------------------------------------------------------

def test_temperature_counts_ups_and_downs_of_prime_stocks_only():
    idx = pd.bdate_range("2026-01-05", periods=40)
    n = len(idx)
    up = [100.0 + i for i in range(n)]                                   # 毎日上げる
    zig = [100.0 + (i % 2) for i in range(n)]                            # 上げ・下げを交互に
    flat = [100.0] * n                                                   # 変わらない（数えない）
    gap = [100.0 + i if i != 30 else np.nan for i in range(n)]           # 30日目は売買なし（その日と翌日は数えない）
    close = pd.DataFrame({"A": up, "B": zig, "C": flat, "D": gap, "S": up}, index=idx)
    master = pd.DataFrame({"market": ["プライム（内国株式）"] * 4 + ["スタンダード（内国株式）"]}, index=list("ABCDS"))
    ratio, ups, downs, stocks = temperature.advance_decline(close, master)
    assert stocks == 4                                                   # スタンダードの S は入らない
    # 最後の25日（15〜39日目）を数え直す
    d = close[list("ABCD")].diff().iloc[-25:]
    assert ups.iloc[-1] == (d > 0).sum().sum() and downs.iloc[-1] == (d < 0).sum().sum()
    assert abs(ratio.iloc[-1] - ups.iloc[-1] / downs.iloc[-1] * 100) < 1e-9
    assert ratio.index[0] == idx[25]                                    # 最初の日（前日が無い）は数えない
    # 乖離率: 24日 100 のあと 110 → 25日平均 100.4
    ix = pd.Series([100.0] * 24 + [110.0], index=pd.bdate_range("2026-01-05", periods=25))
    dev, ma = temperature.deviation(ix)
    assert len(dev) == 1 and abs(ma.iloc[-1] - 100.4) < 1e-9 and abs(dev.iloc[-1] - (110 / 100.4 - 1) * 100) < 1e-9
    out = temperature.compute(close, master, pd.concat([ix, pd.Series([100.4], index=[ix.index[-1] + pd.Timedelta(days=3)])]))
    a = out["adr"]
    assert a["date"] == "2026-02-27" and a["stocks"] == 4 and a["change"] == round(a["value"] - a["prev"], 1)
    assert len(a["series"]["dates"]) == 15 and a["days"] == 15 and a["from"] == "2026-02-09"
    assert out["dev"]["value"] is not None and out["dev"]["date"] == "2026-02-09"



def test_temperature_position_bands_and_conventional_levels():
    idx = pd.bdate_range("2024-01-01", periods=101)
    base = list(range(100))                                              # 0〜99 を1日ずつ
    pos = temperature.position(pd.Series(base + [50.0], index=idx), (10.0, 90.0), 1)
    assert pos["band"] == "mid" and pos["days"] == 101 and pos["from"] == "2024-01-01"
    assert pos["q05"] < pos["q20"] < pos["q80"] < pos["q95"]
    assert pos["rank"] == round(50 / 101, 3)                              # 今の 50 より低いのは 0〜49 の50日
    assert pos["conv_hi_share"] == round(10 / 101, 3)                     # 90 以上: 90〜99 の10日
    assert pos["conv_lo_share"] == round(11 / 101, 3)                     # 10 以下: 0〜10 の11日
    assert temperature.position(pd.Series(base + [99.0], index=idx), (10.0, 90.0), 1)["band"] == "top5"
    assert temperature.position(pd.Series(base + [85.0], index=idx), (10.0, 90.0), 1)["band"] == "high"
    assert temperature.position(pd.Series(base + [0.0], index=idx), (10.0, 90.0), 1)["band"] == "bottom5"
    assert temperature.position(pd.Series(base + [12.0], index=idx), (10.0, 90.0), 1)["band"] == "low"
    assert temperature.position(pd.Series([1.0] * 10, index=idx[:10]), (0, 2), 1) is None   # 少なすぎる日は出さない


def test_temperature_extreme_episodes_join_short_gaps_and_list_the_newest_first():
    idx = pd.bdate_range("2024-01-01", periods=200)
    v = 40 + np.arange(200) % 20 * 1.0       # 40〜59 を繰り返す（境目をはっきりさせるため、同じ値が並ばないようにする）
    v[10:13] = 100                    # 1回目（3日）
    v[30] = 101; v[35] = 105          # 2回目: 切れ目が5営業日以内なのでつなげる（2日・最も高いのは 35日目）
    v[60] = 99                        # 3回目
    v[120] = 98; v[199] = 97          # 4回目・5回目（最後の日まで続いている）
    v[150:153] = 0                    # めったにない低さ
    s = pd.Series(v, index=idx)
    ep = temperature.episodes(s, s >= 90, True, 1)
    assert [e["days"] for e in ep] == [3, 2, 1, 1, 1]
    assert ep[1]["start"] == idx[30].strftime("%Y-%m-%d") and ep[1]["end"] == idx[35].strftime("%Y-%m-%d")
    assert ep[1]["peak"] == 105 and ep[1]["peak_date"] == idx[35].strftime("%Y-%m-%d")
    assert ep[-1]["ongoing"] and not ep[0]["ongoing"]
    pos = temperature.extremes(s, 10.0, 90.0, 1)                       # 境目を決めて渡す（position は分位で決める）
    assert pos["top5_count"] == 5 and pos["bottom5_count"] == 1
    assert "top5_recent" in temperature.position(s, (0, 100), 1)        # position の結果にも入る
    assert [e["days"] for e in pos["top5_recent"]] == [1, 1, 1]          # 新しい順に3回
    assert pos["top5_recent"][0]["end"] == idx[199].strftime("%Y-%m-%d") and pos["top5_recent"][0]["ongoing"]
    assert pos["bottom5_recent"][0]["peak"] == 0 and pos["bottom5_recent"][0]["days"] == 3
    assert temperature.episodes(s, s >= 1000, True, 1) == []


def test_temperature_deviation_position_uses_the_long_history_when_it_matches():
    long_ix = pd.Series(100 + np.sin(np.arange(400) / 7) * 5, index=pd.bdate_range("2020-01-01", periods=400))
    short_ix = long_ix.iloc[-60:]
    close = pd.DataFrame({"A": range(60)}, index=short_ix.index, dtype=float)
    master = pd.DataFrame({"market": ["プライム（内国株式）"]}, index=["A"])
    with_long = temperature.compute(close, master, short_ix, long_ix)["dev"]
    assert with_long["pos"]["from"] == long_ix.index[24].strftime("%Y-%m-%d")      # 全期間で数える
    assert with_long["from"] == short_ix.index[24].strftime("%Y-%m-%d")            # 範囲はこれまでどおり直近だけ
    without = temperature.compute(close, master, short_ix)["dev"]
    assert without["pos"]["from"] == with_long["from"]                               # 全期間が無ければ直近で数える
    shifted = long_ix.copy(); shifted.iloc[-1] += 1                                  # 最後の値が食い違う取り方なら使わない
    assert temperature.compute(close, master, short_ix, shifted)["dev"]["pos"]["from"] == with_long["from"]


# --- 機関の空売り残高の履歴 -----------------------------------------------------------------

def _pos(rows):
    rows = [list(r) + [None] * (len(short_positions.COLUMNS) - len(r)) for r in rows]   # 株数を省いた行は株数なし
    df = pd.DataFrame(rows, columns=short_positions.COLUMNS)
    df["calc_date"] = pd.to_datetime(df["calc_date"])
    df["prev_ratio"] = pd.to_numeric(df["prev_ratio"])
    df["shares"] = pd.to_numeric(df["shares"])
    return df


def test_short_positions_keep_the_latest_report_per_holder_and_drop_end_reports():
    hist = {
        "2026-12-01": _pos([["1111", "Alpha Ltd", "2026-11-27", 0.0100, 0.0080],
                            ["1111", "ベータ証券", "2026-11-27", 0.0060, None],
                            ["2222", "Alpha Ltd", "2026-11-28", 0.0070, 0.0060],
                            ["9999", "Alpha Ltd", "2026-11-27", 0.0300, 0.0290]]),     # ETF など（対象外）
        "2026-12-02": _pos([["1111", "Alpha  Ltd", "2026-11-30", 0.0040, 0.0100],     # 0.5%未満 = 終了（空白の揺れ）
                            ["1111", "ベータ証券", "2026-11-30", 0.0090, 0.0060],
                            ["2222", "Alpha Ltd", "2026-11-20", 0.0200, 0.0150],      # 遅れて届いた古い計算日の報告
                            ["3333", "Ｇａｍｍａ", "2026-11-30", 0.0055, None]]),     # 初めての報告（全角）
    }
    state, totals = short_positions.replay(hist)
    assert round(totals["2026-12-01"]["1111"], 4) == 0.016 and round(totals["2026-12-02"]["1111"], 4) == 0.009
    assert round(totals["2026-12-02"]["2222"], 4) == 0.007                  # 古い計算日の報告では上書きしない
    assert state[("1111", "alpha ltd")]["ratio"] == 0.004                    # 表記の揺れは同じ機関
    doc, det = short_positions.for_screen(hist, {"1111", "2222", "3333"})
    rows = {r[0]: r for r in doc["rows"]}
    assert rows["1111"][1:4] == [0.9, 1, -0.3] and rows["1111"][5] == 2     # A −0.6（終了）・B +0.3
    assert rows["2222"][1:4] == [0.7, 1, None]                               # 古い報告は増減にも数えない
    assert rows["3333"][1:4] == [0.55, 1, 0.55]
    assert "9999" not in rows and doc["excluded"] == 1
    assert (doc["first"], doc["last"], doc["days"], doc["calc_last"]) == ("2026-12-01", "2026-12-02", 2, "2026-11-30")
    assert doc["latest"] == {"date": "2026-12-02", "reports": 4, "calc_from": "2026-11-20", "calc_to": "2026-11-30"}
    end = [x for x in det["1111"]["latest"] if x["end"]]
    assert len(end) == 1 and (end[0]["prev"], end[0]["ratio"], end[0]["change"]) == (1.0, 0.4, -0.6)
    assert det["3333"]["latest"][0]["first"] and det["3333"]["latest"][0]["prev"] is None
    assert [h["holder"] for h in det["1111"]["holders"]] == ["ベータ証券"]
    # 記録の最初の5日分は推移に出さない（報告がたまるにつれて増えて見えるだけなので）
    assert det["1111"]["series"]["dates"] == [] and doc["series_from"] is None
    more = dict(hist)
    for i, day in enumerate(["2026-12-03", "2026-12-04", "2026-12-07", "2026-12-08"]):
        more[day] = _pos([["1111", "ベータ証券", day, 0.0090 + 0.001 * i, 0.0090]])
    _, det2 = short_positions.for_screen(more, {"1111", "2222", "3333"})
    assert det2["1111"]["series"] == {"dates": ["2026-12-08"], "values": [1.2]}
    assert short_positions.for_screen({}, {"1111"}) == (None, {})


def test_short_positions_shares_exact_from_reports_and_approx_when_missing():
    # 1111 は発行済 1,000万株。Alpha は記録に株数つきの前の報告があるので増減は実数。
    # ベータ証券の前の報告は株数の無い記録（v1）なので、残高の株数は 割合 × 推定の発行済株式数 で概算
    hist = {
        "2026-12-01": _pos([["1111", "Alpha", "2026-11-27", 0.0100, None, 100000],
                            ["1111", "ベータ証券", "2026-11-27", 0.0060, None]]),
        "2026-12-02": _pos([["1111", "Alpha", "2026-11-30", 0.0120, 0.0100, 120000],
                            ["2222", "Gamma", "2026-11-30", 0.0080, 0.0050, 40000]]),   # 前の報告は記録に無い
    }
    doc, det = short_positions.for_screen(hist, {"1111", "2222"})
    rows = {r[0]: r for r in doc["rows"]}
    assert doc["columns"][6:] == ["shares", "shares_approx", "shares_change", "shares_change_approx"]
    assert rows["1111"][6:] == [180000, True, 20000, False]       # 120,000 + 概算 60,000 / 増減 +20,000（実数）
    assert rows["2222"][6:] == [40000, False, 15000, True]        # 前は 0.5% × 500万株 = 25,000 の概算
    h = {x["holder"]: x for x in det["1111"]["holders"]}
    assert (h["Alpha"]["shares"], h["Alpha"]["shares_approx"]) == (120000, False)
    assert (h["ベータ証券"]["shares"], h["ベータ証券"]["shares_approx"]) == (60000, True)
    assert (det["1111"]["shares"], det["1111"]["shares_approx"]) == (180000, True)
    first = short_positions.latest_changes(_pos([["3333", "New", "2026-11-30", 0.0055, None, 5500]]))
    assert first["3333"][0]["shares_change"] == 5500 and not first["3333"][0]["shares_approx"]   # 初めての報告は前が 0
    # 株数がどこにも無い銘柄は出さない
    _, det2 = short_positions.for_screen({"2026-12-01": _pos([["4444", "X", "2026-11-27", 0.006, None]])}, {"4444"})
    assert det2["4444"]["shares"] is None and det2["4444"]["holders"][0]["shares"] is None


def test_short_positions_record_upgrades_days_saved_without_shares():
    import json
    import tempfile
    key = _short_key()
    orig = (fetch.short_position_links, fetch.fetch_short_position_file)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            # 株数の無い形式（v1）で書いた日を作る
            doc = {"v": 1, "date": "2026-12-07", "rows": [["1111", "Alpha", "2026-12-04", 0.006, None]],
                   "source": "u7", "saved": "2026-12-07 17:30"}
            folder.joinpath("2026-12-07.bin").write_bytes(secure.seal(doc, key))
            assert short_positions.load(folder, key)["2026-12-07"]["shares"].isna().all()
            fetch.short_position_links = lambda timeout=60: {"2026-12-07": "u7", "2026-12-08": "u8"}
            fetch.fetch_short_position_file = lambda url, timeout=60: _pos([["1111", "Alpha", "2026-12-04", 0.006, None, 60000]])
            rec = short_positions.record(folder, key)
            assert rec["saved"] == ["2026-12-08"] and rec["upgraded"] == ["2026-12-07"]
            assert short_positions.load(folder, key)["2026-12-07"]["shares"].iloc[0] == 60000
            assert "upgraded" not in short_positions.record(folder, key)      # 書き直すのは1回だけ
            assert json.loads(json.dumps(rec)) == rec
    finally:
        fetch.short_position_links, fetch.fetch_short_position_file = orig


def test_short_positions_record_takes_only_missing_days_and_skips_unreadable_files():
    import tempfile
    key = _short_key()
    files = {"2026-12-07": "u7", "2026-12-08": "u8", "2026-12-04": "bad"}
    calls = []

    def fake_file(url, timeout=60):
        calls.append(url)
        if url == "bad":
            raise RuntimeError("見出しが見つかりません")
        return _pos([["1111", "Alpha", "2026-12-03", 0.006, 0.005]])

    orig = (fetch.short_position_links, fetch.fetch_short_position_file)
    try:
        fetch.short_position_links = lambda timeout=60: dict(files)
        fetch.fetch_short_position_file = fake_file
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            rec = short_positions.record(folder, key)
            assert rec["saved"] == ["2026-12-07", "2026-12-08"] and list(rec["failed"]) == ["2026-12-04"]
            calls.clear()
            rec = short_positions.record(folder, key)
            assert rec["saved"] == [] and calls == ["bad"] and rec["days"] == 2
            hist = short_positions.load(folder, key)
            assert list(hist) == ["2026-12-07", "2026-12-08"] and hist["2026-12-08"]["prev_ratio"].iloc[0] == 0.005
            # 別の合言葉で書いたファイルは読めないので飛ばす
            other = secure.derive_key("another-passphrase", {"salt": "AAAAAAAAAAAAAAAAAAAAAA==", "iterations": 1000})
            short_positions.save(folder, "2026-12-09", _pos([["1111", "Alpha", "2026-12-08", 0.006, None]]), other)
            assert list(short_positions.load(folder, key)) == ["2026-12-07", "2026-12-08"]
            # 一覧のページが読めなくても止まらない
            fetch.short_position_links = lambda timeout=60: (_ for _ in ()).throw(RuntimeError("down"))
            assert short_positions.record(folder, key)["failed"] == {"list": "down"}
    finally:
        fetch.short_position_links, fetch.fetch_short_position_file = orig


# --- 規制・注意の対象の履歴 -----------------------------------------------------------------

def test_flag_history_marks_new_flags_against_the_last_recorded_day():
    import tempfile
    key = _short_key()
    codes = {"1111", "2222", "3333"}
    cur = pd.DataFrame({"code": ["1111", "2222", "3333", "1309"], "flags": ["株喚", "日", "規日", "株"]})
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        # 前の記録が無いうちは「新規」を出さない
        doc = flag_history.for_screen({}, cur, "2026-12-07", codes)
        assert doc["prev_date"] is None and all(x[2] == "" for x in doc["items"])
        assert doc["counts"] == {"規": 1, "日": 2, "監": 0, "株": 1, "喚": 1, "○": 0} and doc["excluded"] == 1
        # 12/3 の記録と比べる（12/4 は大引け後の更新が失敗して抜けた）
        flag_history.save(folder, "2026-12-03", {"1111": "株", "2222": "日", "4444": "規"}, key)
        rec = flag_history.record(folder, key, cur, "2026-12-07")
        assert rec["saved"] == ["2026-12-07"] and rec["days"] == 2
        assert flag_history.record(folder, key, cur, "2026-12-07")["saved"] == []     # 同じ日は二度書かない
        hist = flag_history.load(folder, key)
        doc = flag_history.for_screen(hist, cur, "2026-12-07", codes | {"4444"})
        assert doc["prev_date"] == "2026-12-03" and doc["date"] == "2026-12-07"
        assert {x[0]: x[2] for x in doc["items"]} == {"1111": "喚", "2222": "", "3333": "規日"}
        assert doc["new_counts"]["規"] == 1 and doc["new_counts"]["株"] == 0 and doc["gone"] == 1
        # その回に取得できなかったときは、履歴の最新日を出す
        doc = flag_history.for_screen(hist, None, None, codes)
        assert doc["date"] == "2026-12-07" and doc["prev_date"] == "2026-12-03"
        assert flag_history.for_screen({}, None, None, codes) is None


def test_new_histories_are_not_written_unless_recording():
    import tempfile
    from types import SimpleNamespace
    key = _short_key()
    with tempfile.TemporaryDirectory() as tmp:
        pos, flags = Path(tmp) / "pos", Path(tmp) / "flags"
        short_positions.save(pos, "2026-12-08", _pos([["1111", "Alpha", "2026-12-05", 0.006, None]]), key)
        args = SimpleNamespace(short_pos_history=str(pos), flag_history=str(flags))
        st = SimpleNamespace(panel=SimpleNamespace(codes=pd.Index(["1111"])))
        ex = SimpleNamespace(flags=pd.DataFrame({"code": ["1111"], "flags": ["日"]}), flags_date="2026-12-08")
        orig = fetch.short_position_links
        try:
            fetch.short_position_links = lambda timeout=60: (_ for _ in ()).throw(AssertionError("JPX に行った"))
            got, rec = build._short_positions(args, key, st, record=False)
            f, frec = build._flags(args, key, st, ex, record=False)
        finally:
            fetch.short_position_links = orig
        assert rec is None and frec is None and got[0]["rows"][0][:3] == ["1111", 0.6, 1]
        assert f["date"] == "2026-12-08" and not flags.exists()
        # 履歴が無いフォルダー・材料が取れなかった回でも止まらない
        empty = SimpleNamespace(short_pos_history=str(Path(tmp) / "none"), flag_history=str(Path(tmp) / "none"))
        assert build._short_positions(empty, key, st, record=False) == (None, None)
        assert build._flags(empty, key, st, None, record=False) == (None, None)


if __name__ == "__main__":
    failed = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"ok   {name}")
            except Exception as e:  # テスト名と理由を並べて出す
                failed += 1
                print(f"FAIL {name}: {type(e).__name__}: {e}")
    sys.exit(1 if failed else 0)
