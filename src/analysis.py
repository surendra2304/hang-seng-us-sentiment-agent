"""Per-ticker analysis: support/resistance, paper position, n+1 prediction.

Prediction method (stated, deliberately simple): next-day return =
0.5 * mean daily return of the last 5 sessions (drift) + sentiment_score *
daily_volatility * 0.25 (sentiment tilt), clipped to +/- 2 * volatility.
It is a baseline to be checked against the actual next close, not a claim
of forecasting skill. `check_prediction` performs that check when the
n+1 bar exists.
"""
import math
import statistics


def support_resistance(bars, window=20):
    """Nearest swing support/resistance from the last `window` bars."""
    recent = bars[-window:]
    if not recent:
        return None, None
    close = recent[-1]["close"]
    lows = sorted(b["low"] for b in recent if b["low"] is not None)
    highs = sorted(b["high"] for b in recent if b["high"] is not None)
    support = max([x for x in lows if x < close], default=lows[0] if lows else None)
    resistance = min([x for x in highs if x > close],
                     default=highs[-1] if highs else None)
    return (round(support, 4) if support else None,
            round(resistance, 4) if resistance else None)


def daily_returns(bars):
    closes = [b["close"] for b in bars]
    return [closes[i] / closes[i - 1] - 1 for i in range(1, len(closes))
            if closes[i - 1]]


def predict_next_day(bars, sentiment_score):
    """Return dict with predicted n+1 close and the inputs used."""
    if len(bars) < 6:
        return None
    close = bars[-1]["close"]
    rets = daily_returns(bars)
    drift = statistics.mean(rets[-5:])
    vol = statistics.pstdev(rets[-20:]) if len(rets) >= 20 else \
        statistics.pstdev(rets)
    tilt = (sentiment_score or 0.0) * vol * 0.25
    pred_ret = max(-2 * vol, min(2 * vol, 0.5 * drift + tilt))
    return {"base_date": bars[-1]["date"], "base_close": round(close, 4),
            "predicted_next_close": round(close * (1 + pred_ret), 4),
            "predicted_return_pct": round(pred_ret * 100, 3),
            "drift_5d_pct": round(drift * 100, 3),
            "daily_volatility_pct": round(vol * 100, 3),
            "sentiment_tilt_pct": round(tilt * 100, 3),
            "method": "0.5*5d drift + sentiment*vol*0.25, clipped to +/-2vol"}


def check_prediction(prediction, bars):
    """Compare a stored prediction with the actual next bar, if present."""
    if not prediction:
        return {"status": "no prediction"}
    later = [b for b in bars if b["date"] > prediction["base_date"]]
    if not later:
        return {"status": "pending",
                "note": "n+1 session has not printed yet; re-run "
                        "`python main.py --check outputs/predictions.json` "
                        "after the next close."}
    actual = later[0]
    err = (actual["close"] - prediction["predicted_next_close"]) \
        / prediction["predicted_next_close"] * 100
    direction_hit = ((actual["close"] - prediction["base_close"])
                     * (prediction["predicted_next_close"]
                        - prediction["base_close"]) > 0)
    return {"status": "checked", "actual_date": actual["date"],
            "actual_close": actual["close"],
            "error_pct": round(err, 3), "direction_hit": direction_hit}


def paper_position(sentiment_score, bars):
    """Paper position implied by sentiment + 5-day trend. Not advice."""
    if sentiment_score is None or len(bars) < 6:
        return "flat (insufficient data)"
    trend = bars[-1]["close"] / bars[-6]["close"] - 1
    if sentiment_score > 0.08 and trend > 0:
        return "long (paper)"
    if sentiment_score < -0.08 and trend < 0:
        return "short (paper)"
    return "flat (signals disagree or neutral)"


def align_posts_to_bars(posts, bars):
    """Attach each post to the trading bar of its UTC date (or prior bar)."""
    dates = [b["date"] for b in bars]
    aligned = []
    for p in posts:
        day = (p.get("created_at_utc") or "")[:10]
        bar_date = max([d for d in dates if d <= day], default=None)
        aligned.append({**p, "aligned_bar_date": bar_date})
    return aligned
