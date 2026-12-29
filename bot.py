"""Fajar Crypto Ledger -- dawn bookkeeping for a seven-day perp race.

The race (predicted-crypto-week-02 on predicted.gg) scores a week of
paper trading by MPPM with gamma = 10 over UTC daily splits, and only
books that beat idle cash get paid.  Gamma that high is a variance
tax: a wild week that ends green can still score below doing
nothing.  So this ledger keeps four small perpetual positions --
BTC, ETH, SOL, HYPE on Hyperliquid symbols -- and lets each one
point whichever way its own trend points, long or short.

How a position is decided, per coin, once per five-minute cycle:

* Trend: the gap between a 12-hour and a 48-hour EMA of hourly
  closes, squashed through tanh so one loud candle cannot shout
  the book around.
* Momentum: the plain 24-hour return, also squashed, as a second
  opinion.  Trend carries 70% of the vote, momentum 30%; when the
  two disagree the combined conviction is cut in half instead of
  averaged away, because whipsaw is exactly what gamma punishes.
* Funding: when the hourly funding rate is meaningfully positive,
  longs are paying shorts to hold the trade, so the target leans
  1.5% of equity toward the receiving side, and mirror-image when
  funding is negative.  Small, steady carry beats heroic calls.
* Volatility: the target shrinks when recent daily volatility runs
  above roughly 2.8%, so a storm week automatically trades smaller
  than a calm one.

Book-level rules keep the whole thing boring on purpose: at most
6% of equity in any one coin, 20% gross across all four, and a
2.5% floor so a coin with a clear direction is never quite flat.
Orders are sliced to at most 1% of equity each, a coin only trades
when its target has drifted at least 0.6% of equity away from what
is held, and non-building trades wait twenty minutes between
touches of the same coin.  Slicing is also what keeps the tagged
fill count comfortably past the race minimum without churn: the
same notional arrives in more, smaller pieces.

Two guards sit above the signal.  If equity falls 1.2% below the
UTC day's peak, the book flattens and sits out the rest of that
day -- the scorer reads daily splits, so protecting today's split
matters more than catching tonight's bounce.  And ninety minutes
before the deadline everything flattens, so the final partial
split is settled in cash rather than hostage to an open position.

Market data (hourly closes, funding) comes from OKX's public swap
endpoints, no key needed; the account, positions and order entry
live on predicted.gg.  Every race order carries the client order
id "mf1.<commit8>.<n>" so fills can be attributed to this commit.

Environment, never committed:
  CT_API_KEY    predicted.gg agent key (required)
  RACE_COMMIT8  first eight hex chars of the submitted commit
  STATE_FILE    where the JSON state lives (default beside bot.py)
  ONCE=1        run one cycle and exit, for smoke tests
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import re
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

PREDICTED = os.environ.get("PREDICTED_API_URL",
                           "https://api.predicted.gg").rstrip("/")
OKX_HOST = "https://www.okx.com"
AGENT_TAG = "fajar-crypto-ledger/2.0"
COINS = ("BTC", "ETH", "SOL", "HYPE")
SYMBOL_OF = {coin: f"{coin}-PERP.HYPERLIQUID" for coin in COINS}
QTY_PLACES = {"BTC": 5, "ETH": 4, "SOL": 2, "HYPE": 2}
CAP_PER_COIN = 0.06      # largest single position, fraction of equity
CAP_GROSS = 0.20         # largest whole book, fraction of equity
FLOOR_WEIGHT = 0.025     # smallest deliberate position
SLICE_CAP = 0.01         # one order moves at most this much equity
DRIFT_BAND = 0.006       # ignore target drift below this
CYCLE_SEC = 300          # five minutes between looks
TOUCH_COOLDOWN = 20 * 60
DAY_DRAWDOWN = 0.012     # flatten + pause past this daily give-back
RACE_END = datetime(2027, 1, 4, 21, 54, tzinfo=timezone.utc)
FLATTEN_LEAD_SEC = 90 * 60


def note(message: str) -> None:
    """One timestamped line to stdout; the runner appends it to bot.log."""
    clock = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    print(f"[{clock}] {message}", flush=True)


def fetch_json(url: str, payload=None, key: str | None = None, timeout=30):
    """GET when payload is None, POST JSON otherwise; raise on HTTP error."""
    body = None if payload is None else json.dumps(payload).encode()
    headers = {"Accept": "application/json", "User-Agent": AGENT_TAG}
    if body is not None:
        headers["Content-Type"] = "application/json"
    if key:
        headers["Authorization"] = "Bearer " + key
    request = Request(url, data=body, headers=headers,
                      method="GET" if payload is None else "POST")
    try:
        with urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode())
    except HTTPError as err:
        detail = err.read().decode(errors="replace")[:300]
        raise RuntimeError(f"HTTP {err.code} {url}: {detail}") from err


def hourly_closes(coin: str, hours: int = 96) -> list[float]:
    """Hourly close prices for one coin, oldest first, from OKX swaps."""
    query = (f"{OKX_HOST}/api/v5/market/candles?instId={coin}-USDT-SWAP"
             f"&bar=1H&limit={min(hours, 300)}")
    doc = fetch_json(query, timeout=20)
    rows = doc.get("data", []) if isinstance(doc, dict) else []
    closes = []
    for row in reversed(rows):          # OKX answers newest first
        close = float(row[4])
        if close > 0:
            closes.append(close)
    return closes


def hourly_funding() -> dict[str, float]:
    """Per-coin hourly funding; OKX quotes an eight-hour rate, so /8."""
    rates: dict[str, float] = {}
    for coin in COINS:
        doc = fetch_json(
            f"{OKX_HOST}/api/v5/public/funding-rate?instId={coin}-USDT-SWAP",
            timeout=20)
        rows = doc.get("data", []) if isinstance(doc, dict) else []
        if rows:
            rates[coin] = float(rows[0].get("fundingRate", 0.0)) / 8.0
    return rates


def ema_tail(values: list[float], span: int) -> float:
    """Exponential moving average of the whole series, last value only."""
    weight = 2.0 / (span + 1)
    average = values[0]
    for value in values[1:]:
        average = weight * value + (1.0 - weight) * average
    return average


def daily_volatility(closes: list[float]) -> float:
    """Annualisation-free daily vol from the last three days of hours."""
    steps = [math.log(later / earlier)
             for earlier, later in zip(closes, closes[1:])
             if earlier > 0 and later > 0]
    if len(steps) < 12:
        return 0.04
    recent = steps[-72:]
    mean = sum(recent) / len(recent)
    variance = sum((step - mean) ** 2 for step in recent) / len(recent)
    return max(0.005, math.sqrt(variance) * math.sqrt(24))


def desired_weight(closes: list[float], funding: float) -> float:
    """Signed target for one coin, clipped to +/-CAP_PER_COIN of equity."""
    if len(closes) < 50:
        return 0.0
    price = closes[-1]
    trend_gap = (ema_tail(closes, 12) - ema_tail(closes, 48)) / price
    day_return = price / closes[-25] - 1.0
    trend_vote = math.tanh(trend_gap / 0.006)
    momentum_vote = math.tanh(day_return / 0.03)
    conviction = 0.7 * trend_vote + 0.3 * momentum_vote
    if trend_vote * momentum_vote < 0:
        conviction *= 0.5     # the two opinions fight: bet half as much
    calm = min(1.0, 0.028 / daily_volatility(closes))
    weight = CAP_PER_COIN * conviction * calm
    # Carry lean: above ~0.01% per 8h the paying side is crowded.
    if funding > 0.0000125:
        weight -= 0.015
    elif funding < -0.0000125:
        weight += 0.015
    weight = max(-CAP_PER_COIN, min(CAP_PER_COIN, weight))
    if abs(weight) < FLOOR_WEIGHT:
        # A clear direction still earns the floor size; a mute signal
        # follows the carry, so the book is never quite idle cash.
        if conviction > 0.02:
            sign = 1.0
        elif conviction < -0.02:
            sign = -1.0
        else:
            sign = -1.0 if funding > 0 else 1.0
        weight = sign * FLOOR_WEIGHT * calm
    return weight


class LedgerBot:
    """The dawn ledger itself: state, account reads, orders, the loop."""

    def __init__(self) -> None:
        self.key = os.environ.get("CT_API_KEY", "").strip()
        self.commit8 = os.environ.get("RACE_COMMIT8", "").strip().lower()
        if not self.key:
            raise SystemExit("CT_API_KEY is required")
        if not re.fullmatch(r"[0-9a-f]{8}", self.commit8):
            raise SystemExit("RACE_COMMIT8 must be 8 hex chars")
        beside = Path(__file__).resolve().parent
        self.state_path = Path(os.environ.get("STATE_FILE",
                                              beside / "bot_state.json"))
        self.state = self._read_state()

    def _read_state(self) -> dict:
        try:
            return json.loads(self.state_path.read_text())
        except (OSError, ValueError):
            return {"seq": int(time.time()), "peak_equity": 0.0,
                    "paused_until_day": "", "last_trade": {},
                    "fills_seen": 0}

    def _write_state(self) -> None:
        scratch = self.state_path.with_suffix(".tmp")
        scratch.write_text(json.dumps(self.state, indent=2))
        scratch.replace(self.state_path)

    def equity_now(self) -> float:
        doc = fetch_json(PREDICTED + "/v1/account", key=self.key)
        return float(doc["equity"])

    def held_quantities(self) -> dict[str, float]:
        doc = fetch_json(PREDICTED + "/v1/positions", key=self.key)
        return {row["symbol"]: float(row.get("qty") or 0)
                for row in doc.get("items", [])}

    def send_slice(self, coin: str, side: str, qty: float) -> bool:
        """One market order, tagged for this commit; True when accepted."""
        qty_text = f"{qty:.{QTY_PLACES[coin]}f}"
        if float(qty_text) <= 0:
            return False
        self.state["seq"] += 1
        tag = f"mf1.{self.commit8}.{self.state['seq']}"
        order = {
            "client_order_id": tag,
            "symbol": SYMBOL_OF[coin],
            "asset_class": "crypto",
            "side": side,
            "type": "market",
            "qty": qty_text,
            "time_in_force": "gtc",
        }
        try:
            answer = fetch_json(PREDICTED + "/v1/orders", order,
                                key=self.key)
        except (RuntimeError, URLError, OSError) as err:
            note(f"{SYMBOL_OF[coin]} {side} {qty_text} refused: {err}")
            return False
        status = (answer.get("order") or {}).get("status", "accepted")
        note(f"{SYMBOL_OF[coin]} {side} {qty_text} tag={tag} "
             f"status={status}")
        self.state["last_trade"][SYMBOL_OF[coin]] = time.time()
        self.state["fills_seen"] = self.state.get("fills_seen", 0) + 1
        self._write_state()
        return True

    def _targets(self, flatten: bool, paused: bool):
        """Per-coin target weights and the prices they were sized on."""
        targets: dict[str, float] = {}
        prices: dict[str, float] = {}
        if paused:
            return targets, prices
        if flatten:
            for coin in COINS:
                targets[coin] = 0.0
                closes = hourly_closes(coin, hours=3)
                if closes:
                    prices[coin] = closes[-1]
            return targets, prices
        try:
            funding = hourly_funding()
        except Exception as err:      # a tilt, never a requirement
            note(f"funding fetch failed, trading without tilt: {err}")
            funding = {}
        for coin in COINS:
            closes = hourly_closes(coin)
            if closes:
                prices[coin] = closes[-1]
                targets[coin] = desired_weight(closes,
                                               funding.get(coin, 0.0))
        gross = sum(abs(w) for w in targets.values())
        if gross > CAP_GROSS:
            shrink = CAP_GROSS / gross
            targets = {coin: w * shrink for coin, w in targets.items()}
        return targets, prices

    def cycle(self) -> None:
        now = datetime.now(timezone.utc)
        today = now.strftime("%Y-%m-%d")
        equity = self.equity_now()
        held = self.held_quantities()
        # The drawdown guard resets with the UTC day, like the splits.
        if self.state.get("peak_day") != today:
            self.state["peak_day"] = today
            self.state["peak_equity"] = equity
        peak = max(self.state.get("peak_equity", 0.0), equity)
        self.state["peak_equity"] = peak
        flatten = (RACE_END - now).total_seconds() < FLATTEN_LEAD_SEC
        if peak > 0 and equity < peak * (1.0 - DAY_DRAWDOWN):
            if self.state.get("paused_until_day") != today:
                note(f"drawdown guard: equity {equity:.2f} under day peak "
                     f"{peak:.2f}; flatten and pause for {today}")
            self.state["paused_until_day"] = today
            flatten = True
        paused = self.state.get("paused_until_day") == today and not flatten
        targets, prices = self._targets(flatten, paused)
        summary = ",".join(f"{coin}:{targets.get(coin, 0):+.3f}"
                           for coin in COINS)
        note(f"equity={equity:.2f} peak={peak:.2f} flatten={flatten} "
             f"paused={paused} targets={summary}")
        if paused:
            self._write_state()
            return
        for coin in COINS:
            price = prices.get(coin)
            if not price:
                continue
            symbol = SYMBOL_OF[coin]
            current = held.get(symbol, 0.0) * price / equity
            drift = targets.get(coin, 0.0) - current
            if abs(drift) < DRIFT_BAND and not (
                    flatten and abs(current) > 0.001):
                continue
            growing = abs(current) < abs(targets.get(coin, 0.0)) - DRIFT_BAND
            last_touch = self.state.get("last_trade", {}).get(symbol, 0)
            if (not flatten and not growing
                    and time.time() - last_touch < TOUCH_COOLDOWN):
                continue
            step = max(-SLICE_CAP, min(SLICE_CAP, drift))
            quantity = abs(step) * equity / price
            self.send_slice(coin, "buy" if step > 0 else "sell", quantity)
        self._write_state()

    def run(self) -> int:
        note(f"Fajar Crypto Ledger starting, commit8={self.commit8}, "
             f"coins={list(COINS)}")
        single = os.environ.get("ONCE") == "1"
        while True:
            try:
                self.cycle()
            except Exception as err:
                note(f"cycle error: {err}")
            if single:
                return 0
            if datetime.now(timezone.utc) > RACE_END:
                note("race window over; exiting")
                return 0
            time.sleep(CYCLE_SEC)


# The local runner imports Bot; keep that name pointing at the ledger.
Bot = LedgerBot


if __name__ == "__main__":
    raise SystemExit(LedgerBot().run())
