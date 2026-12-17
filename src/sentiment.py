"""Transparent lexicon sentiment scorer.

Deliberately simple and reproducible: a finance word list, negation flip
within a 3-token window, intensifier scaling, and a tanh squash to [-1, 1].
StockTwits posts also carry the author's own Bullish/Bearish tag when set;
that tag overrides the lexicon for that post (recorded as source='tag').
"""
import math
import re

POSITIVE = {
    "bullish", "buy", "buying", "long", "calls", "moon", "rocket", "surge",
    "surging", "rally", "rallies", "breakout", "beat", "beats", "strong",
    "growth", "profit", "profits", "upgrade", "upgraded", "outperform",
    "accumulate", "undervalued", "cheap", "gain", "gains", "up", "higher",
    "record", "soar", "soaring", "jump", "jumps", "positive", "great",
    "excellent", "win", "winning", "momentum", "support", "bounce",
    "recovery", "recover", "boom", "hot", "love", "best", "opportunity",
}
NEGATIVE = {
    "bearish", "sell", "selling", "short", "puts", "crash", "crashing",
    "drop", "drops", "fall", "falls", "falling", "down", "lower", "weak",
    "miss", "misses", "downgrade", "downgraded", "underperform", "loss",
    "losses", "overvalued", "expensive", "dump", "dumping", "tank",
    "tanking", "plunge", "plunging", "negative", "bad", "terrible",
    "avoid", "risk", "risky", "decline", "declining", "cut", "cuts",
    "warning", "fear", "panic", "bubble", "dead", "worst", "hate",
    "resistance", "reject", "rejected", "slowdown", "layoffs",
}
NEGATORS = {"not", "no", "never", "isn't", "isnt", "don't", "dont", "won't",
            "wont", "can't", "cant", "without"}
INTENSIFIERS = {"very", "extremely", "super", "huge", "massive", "really",
                "strongly", "big"}

_TOKEN = re.compile(r"[a-z']+")


def score_text(text):
    """Return (score in [-1, 1], n_positive_hits, n_negative_hits)."""
    tokens = _TOKEN.findall((text or "").lower())
    raw = 0.0
    pos = neg = 0
    for i, tok in enumerate(tokens):
        weight = 0.0
        if tok in POSITIVE:
            weight, pos = 1.0, pos + 1
        elif tok in NEGATIVE:
            weight, neg = -1.0, neg + 1
        if weight:
            window = tokens[max(0, i - 3):i]
            if any(w in NEGATORS for w in window):
                weight = -weight
            if any(w in INTENSIFIERS for w in window):
                weight *= 1.5
            raw += weight
    if pos + neg == 0:
        return 0.0, 0, 0
    return math.tanh(raw / 2.0), pos, neg


def score_post(post):
    """Score one collected post dict in place; returns the score."""
    tag = (post.get("sentiment_tag") or "").strip().lower()
    if tag == "bullish":
        post["sentiment"], post["sentiment_source"] = 1.0, "author_tag"
    elif tag == "bearish":
        post["sentiment"], post["sentiment_source"] = -1.0, "author_tag"
    else:
        s, _, _ = score_text(post.get("text", ""))
        post["sentiment"], post["sentiment_source"] = round(s, 4), "lexicon"
    return post["sentiment"]


def aggregate(posts):
    """Engagement/follower-weighted mean sentiment and direction label."""
    if not posts:
        return {"mentions": 0, "sentiment_score": None,
                "direction": "no data", "bullish": 0, "bearish": 0,
                "neutral": 0}
    num = den = 0.0
    bull = bear = neutral = 0
    for p in posts:
        s = p.get("sentiment", 0.0)
        # log-scaled reach weight so one viral post cannot dominate
        reach = 1.0 + math.log1p(max(p.get("author_followers") or 0, 0)) / 5.0
        reach += math.log1p(max(p.get("engagement") or 0, 0)) / 5.0
        num += s * reach
        den += reach
        if s > 0.05:
            bull += 1
        elif s < -0.05:
            bear += 1
        else:
            neutral += 1
    score = round(num / den, 4) if den else 0.0
    direction = ("bullish" if score > 0.08 else
                 "bearish" if score < -0.08 else "neutral")
    return {"mentions": len(posts), "sentiment_score": score,
            "direction": direction, "bullish": bull, "bearish": bear,
            "neutral": neutral}
