/** 画面が読むデータの型（pipeline/momentum/export.py が書き出すものと対応） */

export type Rank = "S" | "A" | "B" | "C" | "D";

/** 値動きの理由（pipeline/momentum/reasons.py）。目立って動いた日だけに付く */
export type Why = "news" | "supply" | "market" | "unknown";

/** データがいつの時点のものか。flash = 大引け速報、am = 前場の引け後、intraday = 取引時間中 */
export type Session = "close" | "flash" | "am" | "intraday";

export interface Series {
  dates: string[];
  values: (number | null)[];
}

export type CrossPeriod = 100 | 75 | 50 | 25 | 5;
export type CrossSide = "golden" | "dead";
export type CrossKind = "candidate" | "continued" | "new" | "resolved" | "unavailable";
export interface MaCross {
  kind?: CrossKind;
  morning?: [number, number] | null; // 同日の前場引けの [短期線, 200日線]
  period: CrossPeriod;
  date: string;
  age: number; // 発生日からの営業日数。当日は0
  provisional: boolean;
  short: number[]; // 発生日を末尾とする、比較できる直近最大12営業日
  long: number[];
}

export interface StockRow {
  code: string;
  name: string | null;
  segment: string | null;
  sector33: string | null;
  close: number | null;
  chg1: number | null;
  chg5: number | null;
  chg20: number | null;
  chg60: number | null;
  score: number | null;
  rank: Rank | null;
  score_d1: number | null;
  score_d5: number | null;
  score_d20: number | null;
  position: number | null;
  prev_rank?: Rank | null;       // 前営業日。古い配布データには以下の4列が無い
  prev_position?: number | null;
  rsi?: number | null;
  turnover_today?: number | null;  // 当日終値（途中経過ではその時点の価格）×出来高
  universe: number;
  turnover20: number | null;
  liquid: boolean;
  traded_today: boolean;
  last_date: string | null;
  signals_today: string[];
  crosses?: MaCross[]; // 下抜け。旧画面でも読めるよう上抜けは別列にする
  golden_crosses?: MaCross[]; // 上抜け。未集計の古いデータでは列がなく、該当なしは空配列
  base?: boolean;       // 終値100円以上（ランキングの母集団）
  t?: number | null;    // モメンタム度の元になる合成z値（同点のときの並び順に使う）
  missing?: boolean;
  why?: Why | null;         // 値動きの理由（シグナル一覧では、その日の理由に置き換える）
  why_text?: string | null; // 短い文言（開示の要約・手がかり）
  idio?: number | null;     // 業種の中央値との差（%）
  vr?: number | null;       // 出来高 ÷ 直前20日平均
  std_ratio?: number | null;  // 制度信用倍率（1倍未満＝売り長。倍率の無い銘柄は null）
  disc?: string | null;       // これからの材料（引け後の開示など）の分類。無ければ null
  disc_text?: string | null;  // その短い文言
  disc_new?: string | null;       // これからの材料のうち新着（開示だけの更新で見つかったもの）の分類。無ければ null
  disc_new_text?: string | null;  // その短い文言
  theme?: string | null;          // そろって上げているテーマに入っていれば、そのテーマ名（古いデータには無い）
  theme_flow?: boolean | null;    // そのテーマは売買代金も膨らんでいる（資金が集まっているかもしれない）
}

/**
 * テーマ（pipeline/momentum/themes.py）。テーマと銘柄の対応は手作りの表。
 * state は、そろって上げている期間（surge = 5日 / rise = 20日だけ / hold = 60日だけ）。
 * flow は、その期間に売買代金も市場全体より大きく膨らんでいるか（資金が集まっているかもしれない）
 */
export type ThemeState = "surge" | "rise" | "hold";

export interface ThemeWindow {
  rel: number | null;   // 銘柄の騰落率と市場の中央値との差の、テーマ内の中央値（%）
  up: number | null;    // 市場の中央値を上回った銘柄の割合（%）
  z: number | null;     // 騰落率がほかの銘柄より高い方に偏っている度合い
  tr: number | null;    // 売買代金が普段（前250営業日の中央値）の何倍か（テーマ内の中央値）
  trx: number | null;   // tr ÷ 市場全体の同じ倍率
  hot: boolean;         // そろって上げている
  flow: boolean;        // 売買代金も膨らんでいる
}

export interface Theme {
  name: string;
  desc: string;
  codes: string[];
  n: number;            // 流動性のある銘柄の数（集計に使った数）
  w: Record<string, ThemeWindow>;   // 期間（"1"・"5"・"20"・"60" 営業日）ごとの値
  state: ThemeState | null;
  flow: boolean;
  lead: string[];       // 5日の上げが大きい銘柄のコード
}

/** ホームに出す、そろって上げているテーマ */
export interface HomeTheme {
  name: string;
  state: ThemeState;
  flow: boolean;
  n: number;
  rel: Record<string, number | null>;
  up: number | null;    // 状態を決めた期間の値
  tr: number | null;
  lead: (string | null)[];   // 上げの大きい銘柄の名前
}

export type ThemeMember = StockRow & { tr5: number | null; tr20: number | null };   // 売買代金が普段の何倍か

export interface ThemesResponse {
  as_of: string;
  session: Session;
  ok: boolean;                              // テーマを作れたか
  market: Record<string, number | null>;    // 期間ごとの市場の中央値（%）
  big: Record<string, number | null>;       // 期間ごとの、上位1割の線（市場比 %）
  themes: (Theme & { items: ThemeMember[] })[];
  loose: StockRow[];                        // どのテーマの表にも無い、5日で大きく上げた銘柄
}

/** 開示への市場の反応（pipeline/momentum/reaction.py の item）。% は株価の変化率 */
export interface Rx {
  t: "pre" | "mid" | "post";  // 出た時間帯: 寄り付き前 / 取引時間中 / 引け後・休日
  r: number | null;         // その日の市場比（騰落率 − 市場の中央値）
  r5: number | null;        // 効いた日を含む n5 日の市場比
  n5: number;               // r5 の日数（5 に満たないうちは途中）
  gap: number | null;       // 寄り付きの窓（前日終値 → 始値）
  oc: number | null;        // 寄り付きから引けまで
  tr: number | null;        // その日の売買代金が普段（前250営業日の中央値）の何倍か
  liq: boolean;             // その日に流動性があったか
  with?: string[];          // 同じ日に効いた、ほかの分類の開示
  after?: number;           // 5日の間に、ほかの開示が効いた日の数
  theme?: string;           // その日にそろって動いたテーマ
  partial?: "am" | "intraday";   // 最新日が途中経過（前場・取引中）
}

export interface Disclosure {
  time: string;             // "2026-09-25 08:30"
  title: string;
  category: string;         // 決算・業績修正・増資・売出し…
  kind: "news" | "supply" | "routine";
  url: string | null;       // TDnet の PDF（31日で消える）
  day: string | null;       // その開示が効いた取引日（null = まだ来ていない）
  pending?: "next" | "pm" | null;   // day が null のとき: next = 次の取引日の材料 / pm = 後場の材料
  late?: boolean;           // 新着（株価を取得したあとで、開示だけ取り直して見つかったもの）
  ret?: number | null;      // その日の騰落率（%）
  idio?: number | null;     // その日の業種の中央値との差（%）
  rx?: Rx | null;           // 市場の反応（古いデータには無い）
}

export interface Reason {
  date: string;
  session?: Session;
  label: Why | null;
  text: string | null;
  notable: boolean;         // 目立って動いたか
  checked: boolean;         // 開示を確かめられたか（取れなかった日を含むと false）
  ret: number | null;
  idio: number | null;
  z: number | null;         // 業種との差 ÷ 普段のばらつき
  vr: number | null;
  sector: string | null;
  sector_ret: number | null;
  market_ret: number | null;
  disclosures: Disclosure[];                // 判定の窓（前の取引日の引け後〜当日の引け）の開示
  clues: { key: string; text: string }[];   // 需給の手がかり
  short: { now: number; prev: number; change: number; holders: number; date: string } | null;
  // 逆日歩。rate は約定日 date の分の合計（days 日分）、daily は1日あたり、max は最高料率（古いデータには days・daily が無い）
  premium: { rate: number; max: number | null; date: string | null; days?: number | null; daily?: number | null } | null;
  flags: string[];
  margin?: Margin | null;   // 全銘柄の信用残（JPX。2026-09-28 から毎日。古いデータには無い）
}

/** 信用残（株数）。date は申込日（最新日の前の取引日）。ratio は信用倍率＝買い残÷売り残 */
export interface Margin {
  date: string | null;
  buy: number;
  buy_chg: number | null;
  buy_ratio: number | null;   // 上場株式数に対する%
  sell: number;
  sell_chg: number | null;
  sell_ratio: number | null;
  ratio: number | null;
  buy_days: number | null;    // 買い残が直前20日平均の出来高の何日分か
  sell_days: number | null;
  // 上のうち制度信用の分（一般信用を除く。2026-10 より前のデータには無い）
  std_buy?: number;
  std_buy_chg?: number | null;
  std_sell?: number;
  std_sell_chg?: number | null;
  std_ratio?: number | null;        // 制度信用倍率＝制度信用の買い残÷売り残（売り残が無ければ null）
  std_ratio_prev?: number | null;   // 前日の倍率
  std_buy_days?: number | null;
  std_sell_days?: number | null;
  loan?: boolean | null;            // 貸借銘柄（制度信用で売れる）か
}

/** 制度信用の残高と倍率（一覧用。pipeline/momentum/export.py の MARGIN_COLUMNS） */
export interface StdMargin {
  loan: boolean | null;
  buy: number;
  buy_chg: number | null;
  sell: number;
  sell_chg: number | null;
  ratio: number | null;
  ratio_prev: number | null;
  buy_days: number | null;
  sell_days: number | null;
  premium?: number | null;      // 逆日歩（1株・1日あたりの円。付いていなければ null）
  premium_max?: number | null;  // その上限（最高料率）
  trend?: (number | null)[] | null;   // 直近の制度信用倍率の推移（MarginHist.trend_dates の順。売り残の無い日は null）
}

/** 信用残の履歴（pipeline/margin_history.py。2026-11 から大引け後の更新でためている） */
export interface MarginHist {
  days: number;                 // 履歴のある申込日の数（最大250）
  first: string;                // 最も古い申込日
  trend_dates: string[];        // 一覧の各行の trend の日付（直近20日分まで）
  total: { date: string; ratio: number | null; short: number; rated: number; stocks: number }[];   // 全銘柄の合計の推移
}

/** 1銘柄の信用残の推移（株数。載っていない日は null） */
export interface StockMarginHist {
  dates: string[];
  buy: (number | null)[];
  sell: (number | null)[];
  std_buy: (number | null)[];
  std_sell: (number | null)[];
}

/** 全銘柄を合計した制度信用倍率（残高の合計どうしの比。ETF・REIT は対象外）と、売り長の銘柄数 */
export interface MarginSummary {
  stocks: number;             // 信用残を読めた銘柄
  rated: number;              // うち制度信用の売り残があり、倍率を出せる銘柄
  short: number;              // うち1倍未満（売り長）
  buy: number;
  sell: number;
  ratio: number | null;
  ratio_prev: number | null;
}

export type MarginRow = StockRow & { m: StdMargin };

export interface MarginResponse {
  as_of: string;
  date: string | null;        // 信用残の申込日（公表は次の営業日の16時ごろ）
  summary: MarginSummary | null;   // null = 信用残を取れなかった
  hist: MarginHist | null;         // null = 履歴が無い（古いデータ）
  items: MarginRow[];
}

/** 開示の一覧の1件（pipeline/momentum/export.py の DISCLOSURE_COLUMNS） */
export interface FeedItem {
  time: string;                     // "2026-10-08 15:30"
  category: string;
  kind: "news" | "supply";
  title: string;
  url: string | null;
  pending: "next" | "pm" | null;    // まだ値動きに効いていない（next = 次の取引日 / pm = 後場）
  day: string | null;               // 効いた取引日（これからの材料は null）
  ret: number | null;               // その日の騰落率（%）
  idio: number | null;              // その日の業種の中央値との差（%）
  late?: boolean | null;            // 新着（株価を取得したあとで、開示だけ取り直して見つかったもの）
  rx?: Rx | null;                   // 市場の反応（効いた開示だけ。古いデータには無い）
}

/** 銘柄ごとにまとめた開示（先頭がいちばん効きそうなもの）。効いた開示は、銘柄と効いた日ごと */
export interface DisclosureGroup {
  stock: StockRow;
  items: FeedItem[];
  watched: boolean;
  day: string | null;
}

/** 種類ごとの傾向の1行（pipeline/momentum/reaction.py の _summary） */
export interface RxSummary {
  n: number;                // 件数
  r: number | null;         // 市場比の中央値（%）
  up: number | null;        // 市場比がプラスだった割合（%）
  abs: number | null;       // 動きの大きさ（市場比の絶対値の中央値）
  n5: number;
  r5: number | null;        // 5日の市場比の中央値
  tr: number | null;        // 売買代金の倍率の中央値
  gap: number | null;       // 寄り付きの窓の中央値
}

export interface RxGroup extends RxSummary {
  category: string;
  subs: (RxSummary & { sub: string })[];
}

export interface RxScope {
  groups: RxGroup[];
  total: number;            // 数えた開示（同じ銘柄・同じ日・同じ分類は1件）
  used: number;             // 傾向に使った開示
  excluded: { mid: number; with: number; theme: number };
}

export interface ReactionsResponse {
  as_of: string;
  session?: Session;
  stats: { first: string | null; last: string | null; min_n: number; days: number;
           scopes: { all?: RxScope; liquid?: RxScope } } | null;
}

export interface DisclosuresResponse {
  as_of: string;
  session: Session;
  ok: boolean;                      // 開示を取得できたか
  latest: string | null;            // 取得できた最も新しい開示の時刻
  fetched: string | null;           // 開示を最後に取得した時刻（古いデータでは null）
  since: string | null;             // 新着の基準＝株価と一緒に開示を取得した時刻（開示だけの更新のときだけ）
  upcoming: DisclosureGroup[];      // これからの材料（引け後の開示＝次の取引日、昼の更新では後場）
  today: DisclosureGroup[];         // 最新日に効いた開示（その日の値動き付き）
}

export interface SourceStatus {
  ok: boolean;
  date: string | null;
  error: string | null;
}

export interface ReasonStatus {
  date: string;
  disclosures: {
    ok: boolean; count: number; latest: string | null; days_failed: number; error: string | null;
    fetched?: string | null;   // 開示を最後に取得した時刻（古いデータには無い）
    since?: string | null;     // 新着の基準（開示だけの更新のときだけ）
  };
  short: SourceStatus;
  flags: SourceStatus;
  premium: SourceStatus;
  margin?: SourceStatus;
  counts: Record<Why, number>;
  unchecked: number;
}

export interface MoversResponse {
  as_of: string;
  session: Session;
  status: ReasonStatus | null;
  items: StockRow[];        // 理由の付いた銘柄（業種との差の大きい順）
}

export interface IndexSummary {
  score: number | null;
  rank: Rank | null;
  delta5: number | null;
  close: number | null;
  change_pct: number | null;
  date: string;
}

export interface SegmentSummary {
  name: string;
  median: number | null;
  rank: Rank | null;
  delta5: number | null;
  count: number;
}

export interface Breadth {
  b_plus: number | null;
  s_share: number | null;
  count: number;
  b_plus_percentile: number | null;
}

export interface SignalTypeCount {
  key: string;
  label: string;
  tone: "up" | "warn";
  count: number;
  excess20: number | null;
  win20: number | null;
}

export interface Home {
  as_of: string;
  session?: Session;         // 古いデータには無い（= close）
  computed_at: string;
  prices_at?: string;        // 株価を取得した時刻。開示だけ取り直した更新では computed_at より前（古いデータには無い）
  universe: number;
  market: {
    nikkei: IndexSummary | null;
    segments: SegmentSummary[];
    breadth: Breadth;
    breadth_spark: Series;
  };
  ranking: StockRow[];
  verify_summary: {
    from: string | null;
    to: string | null;
    days: number | null;
    metrics: number;
    metrics_significant: number;
    signals: number;
    signals_significant: number;
  };
  signals: { total: number; liquid: number; by_type: SignalTypeCount[] };
  reasons?: ReasonStatus | null;    // 値動きの理由の材料の取得状況（古いデータには無い）
  margin?: (MarginSummary & { date: string | null }) | null;   // 全銘柄を合計した制度信用倍率（古いデータには無い）
  themes?: HomeTheme[] | null;      // そろって上げているテーマ（null = 作れなかった。古いデータには無い）
  nikkei_eps?: import("./eps").AutoEps | null; // 日経平均の予想EPS（投資の森の表と確定終値を照合済み）
  short_selling?: ShortSelling | null;   // 東証全体の空売り比率（null = 履歴が無い。古いデータには無い）
  vix?: VixStates | null;               // VIX の3つの状態（null = 取得できなかった。古いデータには無い）
  temperature?: Temperature | null;     // 相場の温度（null = 作れなかった。古いデータには無い）
  short_positions?: ShortPosSummary | null;   // 機関の空売り残高の一覧の入口（null = 記録が無い。古いデータには無い）
  flags?: FlagSummary | null;           // 規制・注意の対象の一覧の入口（null = 取得できなかった。古いデータには無い）
  stocks: StockRow[];  // 取得済みの latest と共有
  watchlist: StockRow[];
  movers: StockRow[];               // 流動性のある銘柄のうち、理由の付いたもの（画面側で作る）
  upcoming?: StockRow[];            // これからの材料のある銘柄（画面側で作る。古いデータでは undefined）
  next_update?: string | null;      // 次にデータが公開される予定（"2026-10-13 12:05"。古いデータでは null）
}

export interface RankingResponse {
  as_of: string;
  count: number;
  items: StockRow[];
}

export interface HorizonStat {
  n: number;
  ret_mean: number | null;
  excess_mean: number | null;
  excess_median: number | null;
  win_rate: number;
  t: number | null;
  significant: boolean;
  first_half: number | null;
  second_half: number | null;
}

export interface SignalStats {
  events: number;
  horizons: Record<string, HorizonStat | null>;
}

export interface SignalGroup {
  key: string;
  label: string;
  tone: "up" | "warn";
  rule: string;
  count: number;
  items: StockRow[];
  stats: SignalStats | null;
}

export interface SignalsResponse {
  as_of: string;
  session: Session;
  date: string;
  dates: string[];
  total: number;
  groups: SignalGroup[];
}

export interface StockSignal {
  date: string;
  key: string;
  label: string;
  tone: "up" | "warn";
  liquid: boolean;
  entry_date: string | null;
  entry: number | null;
  now_pct: number | null;
  horizons: Record<string, { ret: number | null; excess: number | null } | null>;
}

export interface Trend {
  label: "上昇" | "下降" | "レンジ";
  ma: number;
  slope_pct: number;
  above: boolean;
}

export interface Level {
  key: string;
  label: string;
  price: number;
  note: string;
}

export interface Report {
  available: boolean;
  reason?: string;
  timeframes: { daily: Trend | null; weekly: Trend | null; monthly: Trend | null };
  alignment: string;
  phase: { label: string; text: string };
  background: {
    position: number | null;
    position_window: number;
    high: number;
    low: number;
    vol_ratio: number | null;
    vol_state: string | null;
    dev25: number | null;
    dev75: number | null;
    atr: number;
    atr_pct: number;
  };
  levels: Level[];
  range: {
    resistance: number | null;
    support: number | null;
    upside_pct: number | null;
    downside_pct: number | null;
    ratio: number | null;
  };
  alerts: { level: "warn" | "info"; text: string }[];
  conclusion: string;
}

export interface RankBucket {
  rank: Rank;
  share: number;
  horizons: Record<string, { n: number; excess_mean: number | null; win_rate: number; t: number | null;
    first_half: number | null; second_half: number | null } | null>;
}

export interface Metrics {
  score: number | null;
  rank: Rank | null;
  t: number | null;
  score_d1: number | null;
  score_d5: number | null;
  score_d20: number | null;
  sr: number | null;
  power: number | null;
  rsi: number | null;
  acc: number | null;
  stab: number | null;
  relvol: number | null;
  turnover20: number | null;
  adjusted: boolean;
}

export interface StockDetail extends StockRow {
  as_of: string;
  session?: Session;
  watched: boolean;
  reason?: Reason | null;          // 古いデータには無い
  themes?: { name: string; state: ThemeState | null; flow: boolean }[];   // この銘柄が入っているテーマ
  margin_hist?: StockMarginHist | null;   // 信用残の推移（古いデータには無い）
  short_positions?: StockShortPos | null; // 機関の空売り残高の内訳と推移（null = 報告が無い。古いデータには無い）
  disclosures?: Disclosure[];      // 直近30日の開示（新しい順）
  metrics: Metrics;
  radar: { key: string; label: string; value: number | null }[];
  rank_history: RankBucket | null;
  signals: StockSignal[];
  cross_chart?: Record<CrossPeriod | 200, number[]>; // 最新日までの連続した最大12営業日
  report: Report;
  chart: {
    dates: string[];
    open: (number | null)[];
    high: (number | null)[];
    low: (number | null)[];
    close: (number | null)[];
    volume: (number | null)[];
    score: (number | null)[];
    ma25: (number | null)[];
    ma75: (number | null)[];
  };
}

export interface MarketResponse {
  as_of: string;
  nikkei: (IndexSummary & { series: Series; close_series: Series }) | null;
  segments: (SegmentSummary & { series: Series })[];
  breadth: Breadth & { b_plus_series: Series; s_share_series: Series };
}

export interface IcRow {
  key: string;
  horizons: Record<string, { days: number; ic: number; t: number | null; positive_share: number;
    first_half: number | null; second_half: number | null } | null>;
}

export interface VerifyResponse {
  as_of: string;
  computed_at: string;
  first_date: string;
  last_date: string;
  half_date: string;
  ic_first_date: string | null;
  ic_last_date: string | null;
  ic_days: number | null;
  ic: IcRow[];
  ranks: RankBucket[];
  deciles: { decile: number; excess_mean: number | null; first_half: number | null; second_half: number | null }[];
  rolling_ic: { dates: string[]; series: Record<string, (number | null)[]> };
  signal_stats: Record<string, SignalStats>;
  signal_defs: { key: string; label: string; tone: string; rule: string }[];
  adjustments: { date: string; code: string; prev_close: number; close: number; ratio: number; kind: string }[];
}

export interface EngineStatus {
  status: string;
  started_at: string | null;
  finished_at: string | null;
  error: string | null;
  as_of: string | null;
  computed_at: string | null;
  elapsed_sec: number | null;
}

/** 東証全体の空売り比率（JPX 空売り集計。比率 = 空売り（価格規制あり＋なし）÷ 売りの合計、%） */
export interface ShortSelling {
  date: string;                 // 最新の売買日
  ratio: number;
  prev_date: string | null;     // 比べる日（残っている1つ前の日。取り逃した日があれば前日ではない）
  prev_ratio: number | null;
  change: number | null;        // ratio − prev_ratio（ポイント）
  days: number;                 // 残っている日数
  first: string;
  series: Series;
  year: number | null;          // 月ごとの比率の年（その年の月次がまだ無い1月は前の年）
  months: { month: string; ratio: number }[];
  month_min: number | null;
  month_max: number | null;
}

/** 2本の線のクロスの状態（MACD とシグナル、VI+ と VI-） */
export interface VixCross {
  a: number | null;             // MACD / VI+
  b: number | null;             // シグナル / VI-
  diff: number | null;          // a − b
  state: "golden" | "dead";
  since: string | null;         // いまの状態になった最初の足の日付（記録のある範囲ずっと同じなら null）
  ago: number | null;           // その足が、最新の足の何本前か（VIX の取引日で数える）
}

export interface VixStates {
  date: string;                 // 計算に使った最後の確定した足の日付（米国の日付）
  close: number | null;
  bars: number;
  macd: VixCross;
  vortex: VixCross;
  sar: { sar: number | null; ma: number | null; state: "above" | "below"; since: string | null; ago: number | null };
}

/* ---------- 相場の温度（pipeline/momentum/temperature.py） ---------- */

interface TempRange {
  min: number | null;
  max: number | null;
  min_date: string;
  max_date: string;
  from: string;                 // 範囲を数えた最初の日
  days: number;                 // 範囲を数えた日数
}

/** 過去の中での位置（temperature.position）。良い悪いや先行きは言わない */
export interface TempPosition {
  from: string;                 // 数えた最初の日
  days: number;                 // 数えた日数
  q05: number;                  // 下位5%の境目
  q20: number;                  // 下位2割の境目
  q80: number;                  // 上位2割の境目
  q95: number;                  // 上位5%の境目
  rank: number;                 // 今より低い日の割合（0〜1）
  band: "top5" | "high" | "mid" | "low" | "bottom5";
  conv_lo: number;              // 一般に言われる目安（騰落レシオ 70・乖離率 −5）
  conv_hi: number;              // 同（騰落レシオ 120・乖離率 +5）
  conv_lo_share: number;        // 目安以下だった日の割合（0〜1）
  conv_hi_share: number;        // 目安以上だった日の割合（0〜1）
  top5_recent?: TempEpisode[];  // めったにない高さだった回の直近3回（新しい順。古いデータには無い）
  top5_count?: number;          // その回数（数えた期間の全部）
  bottom5_recent?: TempEpisode[];
  bottom5_count?: number;
}

/** めったにない高さ・低さだった1回（5営業日以内の切れ目はつなげる） */
export interface TempEpisode {
  start: string;
  end: string;
  days: number;                 // その間に境目を超えていた日数
  peak_date: string;            // 最も高い（低い）日
  peak: number;
  ongoing: boolean;             // 最新の日まで続いている
}

export interface Temperature {
  adr?: TempRange & {
    date: string;
    value: number | null;       // 騰落レシオ（%）
    prev_date: string;
    prev: number | null;
    change: number | null;      // 小数1桁どうしの差（ポイント）
    up: number;                 // 25日間の値上がり銘柄数の合計
    down: number;
    stocks: number;             // 対象（プライム）の銘柄数
    series: Series;             // 直近60日
    pos?: TempPosition | null;  // 過去の中での位置（約2年。古いデータには無い）
  };
  dev?: TempRange & {
    date: string;
    value: number | null;       // 乖離率（%）
    close: number | null;
    ma25: number | null;
    series: Series;
    pos?: TempPosition | null;  // 過去の中での位置（日経平均の全期間。古いデータには無い）
  };
}

/* ---------- 機関の空売り残高（pipeline/short_positions.py） ---------- */

export interface ShortPosSummary {
  first: string;                // 記録の始まり（公表日）
  last: string;                 // 最も新しい公表日
  days: number;
  calc_last: string;            // 最も新しい計算日
  stocks: number;               // 残高のある銘柄数
  changed: number;              // 最も新しい公表日に報告のあった銘柄数
}

/**
 * [code, 合計（%）, 機関数, 直近の公表日の増減（ポイント。報告が無ければ null）, 増減した機関名（3つまで）, 増減した機関数,
 *  合計の株数（出せなければ null）, 株数に概算を含むか, 直近の公表日の株数の増減, 増減に概算を含むか]
 * 株数の4つは 2026-12-09 から（それより前のデータには無い）
 */
export type ShortPosRow = [string, number, number, number | null, string[], number,
  (number | null)?, boolean?, (number | null)?, boolean?];

export interface ShortPosDoc {
  first: string;
  last: string;
  days: number;
  calc_last: string;
  latest: { date: string; reports: number; calc_from: string; calc_to: string };
  excluded: number;             // ETF など、このアプリの対象でないので除いた銘柄数
  series_from: string | null;   // 推移を出し始める公表日（記録の最初の5日分は出さない）
  rows: ShortPosRow[];
}

export interface ShortPosReport {
  holder: string;
  ratio: number;                // 報告の割合（%）
  prev: number | null;          // 直近の割合（null = 0.5% に届いて初めての報告）
  change: number;
  calc_date: string;
  first: boolean;
  end: boolean;                 // 0.5% 未満になった（終了の報告）
  shares?: number | null;       // 報告の株数（無ければ概算。出せなければ null）
  shares_change?: number | null;
  shares_approx?: boolean;      // 株数か増減に概算を含む
}

export interface StockShortPos {
  total: number;
  shares?: number | null;       // 合計の株数（出せなければ null）
  shares_approx?: boolean;
  holders: { holder: string; ratio: number; calc_date: string; prev: number | null; day: string;
             shares?: number | null; shares_approx?: boolean }[];
  latest: ShortPosReport[];     // 最も新しい公表日に載った、この銘柄の報告
  series: Series;               // 公表日ごとの合計（%）
  first: string;
  last: string;
  days: number;
  calc_last: string;
}

export interface ShortsResponse { as_of: string; data: ShortPosDoc | null }

/* ---------- 規制・注意の対象（pipeline/flag_history.py） ---------- */

export interface FlagSummary {
  date: string;                 // 申込日
  prev_date: string | null;     // 比べた前の申込日（null = 前の記録が無い）
  counts: Record<string, number>;
  new_counts: Record<string, number>;
  stocks: number;
}

export interface FlagDoc extends FlagSummary {
  days: number;
  first: string;
  excluded: number;             // ETF など、このアプリの対象でないので除いた件数
  gone: number;                 // 前の申込日にあって、この日に無くなった銘柄数
  items: [string, string, string][];   // [code, 印, 新しく付いた印]
}

export interface FlagsResponse { as_of: string; data: FlagDoc | null }
