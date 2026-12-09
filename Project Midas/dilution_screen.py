"""
Pre-Trade Dilution Screen (Paper-Only) for Project Midas.

Checks two dilution risks before considering a Cash-Secured Put (CSP) or other
paper strategy setup on a ticker:
  1. Shares-outstanding trend (flags material share expansion, default >= 10%).
  2. Active At-The-Market (ATM) equity offering / equity distribution agreement.

Data sources (public only; no paid APIs, no broker login):
  - Primary live source: Public SEC EDGAR JSON APIs (`sec.gov` / `data.sec.gov`)
    using Python stdlib `urllib.request`:
      * Ticker -> CIK lookup: `https://www.sec.gov/files/company_tickers.json`
      * Share-count trend: `https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json`
      * Shelf / prospectus / periodic filings: `https://data.sec.gov/submissions/CIK{cik}.json`
  - Optional live fallback for share count: `yfinance` (already used in Project Midas)
    if installed and SEC EDGAR is unreachable.
  - Documented fixtures (`DILUTION_FIXTURES`) for deterministic unit tests and
    explicit offline fallback (`mode="fixture"` or `mode="auto"` when offline).

Reference cases:
  - SOUN: must FLAG (heavy shares-outstanding expansion + active $300M ATM program)
  - MSFT / AAPL: clean control tickers -> must PASS
"""

from __future__ import annotations

import html
import json
import re
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

DEFAULT_SHARES_GROWTH_FLAG_PCT = 10.0
DEFAULT_LOOKBACK_DAYS = 730  # ~2 years
SEC_USER_AGENT = "AergiaStudio ProjectMidas/1.0 (paper-research@aergiastudio.local)"

# In-memory cache for SEC ticker -> CIK mapping within a process
_SEC_TICKER_MAP_CACHE: Optional[Dict[str, str]] = None


@dataclass
class ShareCountPoint:
    date: str
    shares: int
    form: str = ""
    filed: str = ""


@dataclass
class DilutionScreenResult:
    ticker: str
    status: str  # "PASS" or "FLAG"
    reasons: List[str] = field(default_factory=list)
    shares_start: Optional[int] = None
    shares_end: Optional[int] = None
    shares_start_date: Optional[str] = None
    shares_end_date: Optional[str] = None
    shares_change_pct: Optional[float] = None
    shares_metric: str = ""
    shares_series: List[Dict[str, Any]] = field(default_factory=list)
    active_atm: bool = False
    atm_program_usd: Optional[float] = None
    atm_evidence: List[str] = field(default_factory=list)
    data_source: str = "unknown"
    checked_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    )

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


# Documented fixtures for offline / deterministic testing.
# SOUN reference case matches the task specification (~241M -> ~390M shares,
# active $300M ATM equity offering program).
# MSFT and AAPL are clean large-cap control tickers with flat/shrinking share counts
# and no active equity ATM offering.
DILUTION_FIXTURES: Dict[str, Dict[str, Any]] = {
    "SOUN": {
        "ticker": "SOUN",
        "cik": "0001840856",
        "shares_metric": "WeightedAverageNumberOfSharesOutstandingBasic",
        "shares_series": [
            {"date": "2023-12-31", "shares": 241_000_000, "form": "10-K", "filed": "2024-03-01"},
            {"date": "2024-06-30", "shares": 309_213_583, "form": "10-Q", "filed": "2024-08-08"},
            {"date": "2024-12-31", "shares": 338_462_574, "form": "10-K", "filed": "2025-03-03"},
            {"date": "2025-03-31", "shares": 390_000_000, "form": "10-Q", "filed": "2025-05-12"},
        ],
        "active_atm": True,
        "atm_program_usd": 300_000_000.0,
        "atm_evidence": [
            "S-3ASR / Equity Distribution Agreement: active $300,000,000 at-the-market Class A common stock offering program."
        ],
    },
    "MSFT": {
        "ticker": "MSFT",
        "cik": "0000789019",
        "shares_metric": "EntityCommonStockSharesOutstanding",
        "shares_series": [
            {"date": "2025-01-23", "shares": 7_433_982_235, "form": "10-Q", "filed": "2025-01-29"},
            {"date": "2025-07-24", "shares": 7_433_166_379, "form": "10-K", "filed": "2025-07-30"},
            {"date": "2026-01-22", "shares": 7_425_629_076, "form": "10-Q", "filed": "2026-01-28"},
            {"date": "2026-10-22", "shares": 7_426_194_552, "form": "10-Q", "filed": "2026-10-28"},
        ],
        "active_atm": False,
        "atm_program_usd": None,
        "atm_evidence": [],
    },
    "AAPL": {
        "ticker": "AAPL",
        "cik": "0000320193",
        "shares_metric": "EntityCommonStockSharesOutstanding",
        "shares_series": [
            {"date": "2025-01-17", "shares": 15_022_073_000, "form": "10-Q", "filed": "2025-01-31"},
            {"date": "2025-10-17", "shares": 14_776_353_000, "form": "10-K", "filed": "2025-10-31"},
            {"date": "2026-04-17", "shares": 14_687_356_000, "form": "10-Q", "filed": "2026-05-01"},
            {"date": "2026-10-23", "shares": 14_532_182_000, "form": "10-K", "filed": "2026-11-03"},
        ],
        "active_atm": False,
        "atm_program_usd": None,
        "atm_evidence": [],
    },
}


# ---------------------------------------------------------------------------
# Pure evaluation logic (shared by live & fixture data paths)
# ---------------------------------------------------------------------------

def evaluate_dilution_metrics(
    ticker: str,
    shares_series: List[Dict[str, Any]],
    active_atm: bool,
    atm_program_usd: Optional[float] = None,
    atm_evidence: Optional[List[str]] = None,
    shares_metric: str = "",
    data_source: str = "fixture",
    shares_growth_flag_pct: float = DEFAULT_SHARES_GROWTH_FLAG_PCT,
) -> DilutionScreenResult:
    """
    Pure, deterministic dilution evaluation given structured share-count history
    and ATM offering findings.

    Returns DilutionScreenResult with status "FLAG" or "PASS".
    """
    norm_ticker = ticker.strip().upper()
    cleaned_series = sorted(
        [
            {
                "date": str(p["date"]),
                "shares": int(p["shares"]),
                "form": str(p.get("form", "")),
                "filed": str(p.get("filed", "")),
            }
            for p in (shares_series or [])
            if p.get("date") and p.get("shares") and int(p["shares"]) > 0
        ],
        key=lambda x: x["date"],
    )

    shares_start: Optional[int] = None
    shares_end: Optional[int] = None
    shares_start_date: Optional[str] = None
    shares_end_date: Optional[str] = None
    shares_change_pct: Optional[float] = None

    if cleaned_series:
        shares_start = cleaned_series[0]["shares"]
        shares_start_date = cleaned_series[0]["date"]
        shares_end = cleaned_series[-1]["shares"]
        shares_end_date = cleaned_series[-1]["date"]
        if len(cleaned_series) >= 2 and shares_start > 0:
            shares_change_pct = round(((shares_end - shares_start) / shares_start) * 100.0, 2)

    reasons: List[str] = []
    flagged = False

    if shares_change_pct is not None and shares_change_pct >= shares_growth_flag_pct:
        flagged = True
        reasons.append(
            f"Shares outstanding expanded +{shares_change_pct:.2f}% "
            f"({shares_start:,} on {shares_start_date} -> {shares_end:,} on {shares_end_date}; "
            f"threshold {shares_growth_flag_pct:.1f}%)."
        )

    if active_atm:
        flagged = True
        if atm_program_usd:
            reasons.append(
                f"Active ATM equity offering program detected (up to ${atm_program_usd:,.0f})."
            )
        else:
            reasons.append("Active ATM equity offering / equity distribution agreement detected.")

    if not cleaned_series and not active_atm:
        flagged = True
        reasons.append("Insufficient shares-outstanding data to clear dilution screen (fail-safe FLAG).")

    if not flagged:
        trend_note = (
            f"shares change {shares_change_pct:+.2f}% ({shares_start:,} -> {shares_end:,})"
            if shares_change_pct is not None
            else f"latest shares {shares_end:,}"
        )
        reasons.append(f"No material dilution detected ({trend_note}; no active equity ATM).")

    return DilutionScreenResult(
        ticker=norm_ticker,
        status="FLAG" if flagged else "PASS",
        reasons=reasons,
        shares_start=shares_start,
        shares_end=shares_end,
        shares_start_date=shares_start_date,
        shares_end_date=shares_end_date,
        shares_change_pct=shares_change_pct,
        shares_metric=shares_metric,
        shares_series=cleaned_series,
        active_atm=bool(active_atm),
        atm_program_usd=atm_program_usd,
        atm_evidence=list(atm_evidence or []),
        data_source=data_source,
    )


# ---------------------------------------------------------------------------
# Filing text parser for Equity ATM detection (pure helper, unit-testable)
# ---------------------------------------------------------------------------

_DEBT_ONLY_ATM_RE = re.compile(
    r"at[- ]the[- ]market\s+offering\s+of\s+debt\s+securities",
    re.IGNORECASE,
)

_EQUITY_ATM_PATTERNS = [
    re.compile(
        r"(?:implementing\s+a|up\s+to|aggregate\s+offering\s+price\s+of|under\s+our|under\s+the)?"
        r"[^.]{0,120}(?:at[- ]the[- ]market|\"at-the-market\")[^.]{0,120}"
        r"(?:offering\s+program|equity\s+offering|sales\s+agreement|common\s+stock|equity\s+distribution)",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:equity\s+distribution\s+agreement|sales\s+agreement\s+prospectus|"
        r"controlled\s+equity\s+offering|open\s+market\s+sale\s+agreement)",
        re.IGNORECASE,
    ),
]

_DOLLAR_AMOUNT_RE = re.compile(
    r"\$\s*([0-9][0-9,]*(?:\.[0-9]+)?)\s*(million|billion)?",
    re.IGNORECASE,
)


def parse_atm_from_filing_text(raw_text: str) -> Tuple[bool, Optional[float], List[str]]:
    """
    Scan cleaned SEC filing text for an active equity ATM offering program.

    Explicitly ignores boilerplate debt-only shelf language such as
    'at the market offering of debt securities' (common in AAPL/MSFT S-3ASR shelves).
    Returns (active_atm, program_usd_or_none, evidence_snippets).
    """
    if not raw_text:
        return False, None, []

    stripped = html.unescape(re.sub(r"<[^>]+>", " ", raw_text))
    clean = re.sub(r"\s+", " ", stripped)

    snippets: List[str] = []
    detected_amounts: List[float] = []

    for pattern in _EQUITY_ATM_PATTERNS:
        for match in pattern.finditer(clean):
            start = max(0, match.start() - 100)
            end = min(len(clean), match.end() + 140)
            window = clean[start:end].strip()

            # Exclude debt-only shelf boilerplate
            if _DEBT_ONLY_ATM_RE.search(window) and not re.search(
                r"common\s+stock|equity\s+distribution|class\s+a", window, re.IGNORECASE
            ):
                continue

            if len(snippets) < 3:
                snippets.append(window)

            # Extract dollar program sizes mentioned in the surrounding window
            for num_str, scale in _DOLLAR_AMOUNT_RE.findall(window):
                try:
                    val = float(num_str.replace(",", ""))
                except ValueError:
                    continue
                scale_l = (scale or "").lower()
                # Guard against filing typos such as "$250,000,000 million"
                if scale_l == "million" and val < 1_000_000.0:
                    val *= 1_000_000.0
                elif scale_l == "billion" and val < 1_000_000.0:
                    val *= 1_000_000_000.0
                # Filter out par-value noise like $0.0001 or tiny share counts
                if 1_000_000.0 <= val <= 100_000_000_000.0:
                    detected_amounts.append(val)

    if not snippets:
        return False, None, []

    program_usd = max(detected_amounts) if detected_amounts else None
    return True, program_usd, snippets


# ---------------------------------------------------------------------------
# Live SEC EDGAR fetch helpers (stdlib urllib only; no API keys needed)
# ---------------------------------------------------------------------------

def _http_get_text(url: str, timeout: int = 15, max_bytes: Optional[int] = None) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": SEC_USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = resp.read(max_bytes) if max_bytes else resp.read()
    return data.decode("utf-8", errors="ignore")


def _http_get_json(url: str, timeout: int = 15) -> Dict[str, Any]:
    return json.loads(_http_get_text(url, timeout=timeout))


def lookup_sec_cik(ticker: str, timeout: int = 15) -> Optional[str]:
    """Resolve ticker symbol to 10-digit zero-padded SEC CIK via sec.gov."""
    global _SEC_TICKER_MAP_CACHE
    norm = ticker.strip().upper()
    if _SEC_TICKER_MAP_CACHE is None:
        raw = _http_get_json("https://www.sec.gov/files/company_tickers.json", timeout=timeout)
        mapping: Dict[str, str] = {}
        for entry in raw.values():
            sym = str(entry.get("ticker", "")).strip().upper()
            cik_val = entry.get("cik_str")
            if sym and cik_val is not None:
                mapping[sym] = f"{int(cik_val):010d}"
        _SEC_TICKER_MAP_CACHE = mapping
    return _SEC_TICKER_MAP_CACHE.get(norm)


def _extract_deduped_share_points(rows: List[Dict[str, Any]], forms: Tuple[str, ...]) -> List[Dict[str, Any]]:
    """Deduplicate XBRL share-count facts by period end date, preferring latest filing."""
    by_end: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        form = str(row.get("form", ""))
        if forms and form not in forms:
            continue
        end = row.get("end")
        val = row.get("val")
        if not end or val is None or val <= 0:
            continue
        filed = str(row.get("filed", ""))
        prev = by_end.get(end)
        if prev is None or filed > prev["filed"]:
            by_end[end] = {
                "date": str(end),
                "shares": int(val),
                "form": form,
                "filed": filed,
            }
    return sorted(by_end.values(), key=lambda x: x["date"])


def _filter_lookback(points: List[Dict[str, Any]], lookback_days: int) -> List[Dict[str, Any]]:
    if len(points) <= 2:
        return points
    try:
        latest_dt = datetime.strptime(points[-1]["date"], "%Y-%m-%d")
    except ValueError:
        return points[-8:]
    filtered = []
    for p in points:
        try:
            dt = datetime.strptime(p["date"], "%Y-%m-%d")
        except ValueError:
            continue
        if (latest_dt - dt).days <= lookback_days:
            filtered.append(p)
    return filtered if len(filtered) >= 2 else points[-6:]


def fetch_sec_shares_series(
    cik: str,
    lookback_days: int = DEFAULT_LOOKBACK_DAYS,
    timeout: int = 15,
) -> Tuple[List[Dict[str, Any]], str]:
    """
    Fetch shares-outstanding time series from SEC EDGAR XBRL companyfacts.

    Checks `dei:EntityCommonStockSharesOutstanding` first. For dual-class issuers
    (such as SOUN post-SPAC) where `dei:EntityCommonStockSharesOutstanding` stops
    updating, automatically falls back to `us-gaap:CommonStockSharesOutstanding`
    and `us-gaap:WeightedAverageNumberOfSharesOutstandingBasic`.
    """
    facts = _http_get_json(
        f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json",
        timeout=timeout,
    )
    facts_root = facts.get("facts", {})
    dei = facts_root.get("dei", {})
    us_gaap = facts_root.get("us-gaap", {})

    candidates = [
        (
            "dei:EntityCommonStockSharesOutstanding",
            dei.get("EntityCommonStockSharesOutstanding", {}).get("units", {}).get("shares", []),
        ),
        (
            "us-gaap:CommonStockSharesOutstanding",
            us_gaap.get("CommonStockSharesOutstanding", {}).get("units", {}).get("shares", []),
        ),
        (
            "us-gaap:WeightedAverageNumberOfSharesOutstandingBasic",
            us_gaap.get("WeightedAverageNumberOfSharesOutstandingBasic", {})
            .get("units", {})
            .get("shares", []),
        ),
    ]

    extracted: List[Tuple[str, List[Dict[str, Any]]]] = []
    for label, rows in candidates:
        pts = _extract_deduped_share_points(rows, forms=("10-K", "10-Q", "10-K/A", "10-Q/A"))
        if pts:
            extracted.append((label, pts))

    if not extracted:
        return [], ""

    # Pick the freshest series; prefer EntityCommonStockSharesOutstanding if it is
    # within 400 days of the freshest alternative.
    freshest_date = max(pts[-1]["date"] for _, pts in extracted)
    freshest_dt = datetime.strptime(freshest_date, "%Y-%m-%d")

    for label, pts in extracted:
        pts_dt = datetime.strptime(pts[-1]["date"], "%Y-%m-%d")
        if (freshest_dt - pts_dt).days <= 400 and len(pts) >= 2:
            return _filter_lookback(pts, lookback_days), label

    label, pts = extracted[0]
    return _filter_lookback(pts, lookback_days), label


def fetch_sec_atm_status(
    cik: str,
    timeout: int = 15,
    max_filings_to_scan: int = 4,
) -> Tuple[bool, Optional[float], List[str]]:
    """
    Inspect recent SEC EDGAR shelf/prospectus/periodic filings for an active
    equity ATM offering program.
    """
    subs = _http_get_json(f"https://data.sec.gov/submissions/CIK{cik}.json", timeout=timeout)
    recent = subs.get("filings", {}).get("recent", {})
    forms = recent.get("form", [])
    dates = recent.get("filingDate", [])
    accs = recent.get("accessionNumber", [])
    docs = recent.get("primaryDocument", [])

    if not dates:
        return False, None, []

    try:
        latest_filing_dt = datetime.strptime(dates[0], "%Y-%m-%d")
    except ValueError:
        latest_filing_dt = datetime.now(timezone.utc).replace(tzinfo=None)

    # Prioritize recent 424B5 / S-3ASR / S-3 shelf filings, plus latest 10-Q/10-K
    shelf_candidates = []
    periodic_candidates = []
    for form, fdate, acc, doc in zip(forms, dates, accs, docs):
        if not doc:
            continue
        try:
            dt = datetime.strptime(fdate, "%Y-%m-%d")
        except ValueError:
            continue
        if (latest_filing_dt - dt).days > 730:
            continue
        if form in ("424B5", "S-3ASR", "S-3", "S-3/A"):
            shelf_candidates.append((form, fdate, acc, doc))
        elif form in ("10-Q", "10-K") and len(periodic_candidates) < 1:
            periodic_candidates.append((form, fdate, acc, doc))

    to_scan = shelf_candidates[: max(1, max_filings_to_scan - 1)] + periodic_candidates
    cik_num = str(int(cik))

    best_amount: Optional[float] = None
    all_evidence: List[str] = []
    found_atm = False

    for form, fdate, acc, doc in to_scan:
        acc_clean = acc.replace("-", "")
        url = f"https://www.sec.gov/Archives/edgar/data/{cik_num}/{acc_clean}/{doc}"
        try:
            time.sleep(0.12)  # Polite SEC EDGAR pacing (<10 req/sec)
            raw_text = _http_get_text(url, timeout=timeout, max_bytes=900_000)
        except Exception:
            continue

        is_atm, amount_usd, snippets = parse_atm_from_filing_text(raw_text)
        if is_atm:
            found_atm = True
            if amount_usd is not None and best_amount is None:
                best_amount = amount_usd
            for snip in snippets[:1]:
                all_evidence.append(f"[{fdate} {form}] {snip[:240]}")

    return found_atm, best_amount, all_evidence


def _fetch_yfinance_shares_fallback(ticker: str) -> Tuple[List[Dict[str, Any]], str]:
    """Optional fallback using yfinance (already in Project Midas requirements) if installed."""
    try:
        import yfinance as yf  # type: ignore
    except ImportError:
        return [], ""

    try:
        t = yf.Ticker(ticker)
        qbs = getattr(t, "quarterly_balance_sheet", None)
        points: List[Dict[str, Any]] = []
        if qbs is not None and not qbs.empty:
            for row_name in ("Ordinary Shares Number", "Share Issued"):
                if row_name in qbs.index:
                    series = qbs.loc[row_name].dropna()
                    for dt_idx, val in series.items():
                        points.append(
                            {
                                "date": str(dt_idx)[:10],
                                "shares": int(val),
                                "form": "yfinance_qbs",
                                "filed": "",
                            }
                        )
                    if points:
                        return sorted(points, key=lambda x: x["date"]), f"yfinance:{row_name}"
        info = getattr(t, "info", {}) or {}
        so = info.get("sharesOutstanding")
        if so:
            today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            return [{"date": today, "shares": int(so), "form": "yfinance_info", "filed": ""}], "yfinance:sharesOutstanding"
    except Exception:
        pass
    return [], ""


# ---------------------------------------------------------------------------
# Public entrypoint
# ---------------------------------------------------------------------------

def screen_dilution(
    ticker: str,
    mode: str = "auto",
    shares_growth_flag_pct: float = DEFAULT_SHARES_GROWTH_FLAG_PCT,
    lookback_days: int = DEFAULT_LOOKBACK_DAYS,
    fixtures: Optional[Dict[str, Dict[str, Any]]] = None,
    timeout: int = 15,
) -> DilutionScreenResult:
    """
    Run the pre-trade dilution screen on a ticker.

    Args:
        ticker: Stock symbol (e.g., "SOUN", "MSFT", "AAPL").
        mode:
            - "auto" (default): attempt live SEC EDGAR lookup first; if live data is
              unavailable and ticker exists in documented fixtures, fall back to fixture.
            - "live": query live public sources (SEC EDGAR, optional yfinance) only.
            - "fixture": evaluate strictly against documented fixtures (zero network).
        shares_growth_flag_pct: Percentage share-count growth threshold to trigger FLAG.
        lookback_days: Lookback window in days for share-count trend comparison.
        fixtures: Optional custom fixture dictionary (defaults to DILUTION_FIXTURES).
        timeout: HTTP timeout in seconds for live fetches.

    Returns:
        DilutionScreenResult with `.status` in ("PASS", "FLAG") and figures found.
    """
    norm = ticker.strip().upper()
    fixture_bank = fixtures if fixtures is not None else DILUTION_FIXTURES

    if mode == "fixture":
        if norm not in fixture_bank:
            return DilutionScreenResult(
                ticker=norm,
                status="FLAG",
                reasons=[f"Ticker '{norm}' not found in dilution fixtures (fail-safe FLAG)."],
                data_source="fixture_missing",
            )
        fx = fixture_bank[norm]
        return evaluate_dilution_metrics(
            ticker=norm,
            shares_series=fx.get("shares_series", []),
            active_atm=bool(fx.get("active_atm", False)),
            atm_program_usd=fx.get("atm_program_usd"),
            atm_evidence=fx.get("atm_evidence", []),
            shares_metric=fx.get("shares_metric", "fixture"),
            data_source="fixture",
            shares_growth_flag_pct=shares_growth_flag_pct,
        )

    # Attempt live public SEC EDGAR screen
    live_error: Optional[str] = None
    try:
        cik = lookup_sec_cik(norm, timeout=timeout)
        if cik:
            shares_series, shares_metric = fetch_sec_shares_series(
                cik, lookback_days=lookback_days, timeout=timeout
            )
            active_atm, atm_usd, atm_evidence = fetch_sec_atm_status(cik, timeout=timeout)
            if shares_series or active_atm:
                return evaluate_dilution_metrics(
                    ticker=norm,
                    shares_series=shares_series,
                    active_atm=active_atm,
                    atm_program_usd=atm_usd,
                    atm_evidence=atm_evidence,
                    shares_metric=shares_metric,
                    data_source="sec_edgar_live",
                    shares_growth_flag_pct=shares_growth_flag_pct,
                )
            live_error = f"SEC EDGAR returned no share-count or ATM records for {norm} (CIK {cik})."
        else:
            live_error = f"Ticker '{norm}' not found in SEC EDGAR company_tickers.json."
    except Exception as exc:
        live_error = f"SEC EDGAR fetch failed: {exc}"

    # Optional yfinance share-count fallback (live mode or auto mode)
    yf_series, yf_metric = _fetch_yfinance_shares_fallback(norm)
    if yf_series:
        res = evaluate_dilution_metrics(
            ticker=norm,
            shares_series=yf_series,
            active_atm=False,
            shares_metric=yf_metric,
            data_source="yfinance_live",
            shares_growth_flag_pct=shares_growth_flag_pct,
        )
        if live_error:
            res.reasons.append(f"Note: SEC ATM check unavailable ({live_error}).")
        return res

    # Fixture fallback when mode == "auto"
    if mode == "auto" and norm in fixture_bank:
        fx = fixture_bank[norm]
        res = evaluate_dilution_metrics(
            ticker=norm,
            shares_series=fx.get("shares_series", []),
            active_atm=bool(fx.get("active_atm", False)),
            atm_program_usd=fx.get("atm_program_usd"),
            atm_evidence=fx.get("atm_evidence", []),
            shares_metric=fx.get("shares_metric", "fixture"),
            data_source="fixture_fallback",
            shares_growth_flag_pct=shares_growth_flag_pct,
        )
        if live_error:
            res.reasons.append(f"Used documented fixture fallback ({live_error}).")
        return res

    return DilutionScreenResult(
        ticker=norm,
        status="FLAG",
        reasons=[
            f"Live dilution data unavailable for {norm} ({live_error or 'unknown error'}) — fail-safe FLAG."
        ],
        data_source="unavailable",
    )


if __name__ == "__main__":
    import sys

    symbols = sys.argv[1:] or ["SOUN", "MSFT"]
    for sym in symbols:
        result = screen_dilution(sym, mode="auto")
        print(json.dumps(result.to_dict(), indent=2))
