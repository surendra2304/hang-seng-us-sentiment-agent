"""Data collectors.

Primary route (per brief): Apify actors for X/Twitter + Reddit social posts,
Exa for latest news. Both activate automatically when APIFY_TOKEN /
EXA_API_KEY are present in the environment.

Fallback route (no tokens): StockTwits public stream API for social posts
and Google News RSS for headlines, so the pipeline is runnable and
reproducible by anyone. Every record carries its `source`, and the run
manifest records which route produced the committed sample run. Nothing is
fabricated: a source that returns nothing yields zero records, reported
as such.

Prices: Yahoo Finance chart API (free, no key), primary listing.
"""
import os
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote_plus

import requests

from .config import APIFY_REDDIT_ACTOR, APIFY_TWITTER_ACTOR, LOOKBACK_DAYS

HEADERS = {"User-Agent": "Mozilla/5.0 (research; sentiment-agent/1.0)"}
TIMEOUT = 30


def _cutoff():
    return datetime.now(timezone.utc) - timedelta(days=LOOKBACK_DAYS)


def _iso(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------- Apify ---
def _apify_run(actor, run_input, token, max_wait=300):
    """Start an actor run, poll to completion, return dataset items."""
    base = "https://api.apify.com/v2"
    r = requests.post(f"{base}/acts/{actor.replace('/', '~')}/runs",
                      params={"token": token}, json=run_input,
                      headers=HEADERS, timeout=TIMEOUT)
    r.raise_for_status()
    run = r.json()["data"]
    deadline = time.time() + max_wait
    while run["status"] in ("READY", "RUNNING") and time.time() < deadline:
        time.sleep(5)
        run = requests.get(f"{base}/actor-runs/{run['id']}",
                           params={"token": token}, headers=HEADERS,
                           timeout=TIMEOUT).json()["data"]
    if run["status"] != "SUCCEEDED":
        raise RuntimeError(f"Apify actor {actor} ended {run['status']}")
    items = requests.get(
        f"{base}/datasets/{run['defaultDatasetId']}/items",
        params={"token": token, "format": "json"}, headers=HEADERS,
        timeout=TIMEOUT).json()
    return items if isinstance(items, list) else []


def _normalise(item, source, ticker):
    """Map varied actor output shapes onto the common post schema."""
    text = item.get("text") or item.get("body") or item.get("title") or ""
    created = (item.get("createdAt") or item.get("created_at")
               or item.get("createdUtc") or item.get("date"))
    author = item.get("author") or {}
    if isinstance(author, str):
        author = {"username": author}
    followers = (author.get("followers") or author.get("followersCount")
                 or item.get("authorFollowers"))
    engagement = sum(int(item.get(k) or 0) for k in
                     ("likeCount", "retweetCount", "replyCount",
                      "quoteCount", "score", "numComments", "upvotes"))
    return {"ticker": ticker, "source": source, "text": text,
            "created_at_utc": created,
            "author": author.get("username") or author.get("userName"),
            "author_followers": followers, "engagement": engagement,
            "sentiment_tag": None,
            "url": item.get("url") or item.get("tweetUrl")
                   or item.get("permalink")}


def collect_apify(asset, token, max_items=60):
    """X/Twitter + Reddit posts for one asset via Apify actors."""
    posts, errors = [], []
    query = " OR ".join(asset["keywords"])
    try:
        items = _apify_run(APIFY_TWITTER_ACTOR, {
            "searchTerms": [query], "maxItems": max_items,
            "sort": "Latest", "tweetLanguage": "en"}, token)
        posts += [_normalise(i, "apify_twitter", asset["ticker"])
                  for i in items]
    except Exception as e:  # keep the other source alive
        errors.append(f"twitter actor: {e}")
    try:
        items = _apify_run(APIFY_REDDIT_ACTOR, {
            "startUrls": [{"url": "https://www.reddit.com/search/?q="
                           + quote_plus(query) + "&sort=new&t=week"}],
            "maxItems": max_items}, token)
        posts += [_normalise(i, "apify_reddit", asset["ticker"])
                  for i in items]
    except Exception as e:
        errors.append(f"reddit actor: {e}")
    cutoff = _cutoff()
    kept = []
    for p in posts:
        try:
            dt = datetime.fromisoformat(
                str(p["created_at_utc"]).replace("Z", "+00:00"))
            p["created_at_utc"] = _iso(dt)
            if dt >= cutoff and p["text"]:
                kept.append(p)
        except (TypeError, ValueError):
            continue
    return kept, errors


# ------------------------------------------------------------ StockTwits ---
def collect_stocktwits(asset, max_pages=12):
    """Public StockTwits stream for the asset's social symbol, 10 days."""
    symbol = asset.get("social_symbol")
    if not symbol:
        return [], ["no StockTwits symbol for this listing"]
    cutoff, posts, max_id = _cutoff(), [], None
    for _ in range(max_pages):
        url = f"https://api.stocktwits.com/api/2/streams/symbol/{symbol}.json"
        params = {"max": max_id} if max_id else {}
        r = requests.get(url, params=params, headers=HEADERS,
                         timeout=TIMEOUT)
        if r.status_code == 404:
            return [], [f"StockTwits symbol {symbol} not found"]
        r.raise_for_status()
        data = r.json()
        msgs = data.get("messages", [])
        if not msgs:
            break
        stop = False
        for m in msgs:
            dt = datetime.strptime(m["created_at"], "%Y-%m-%dT%H:%M:%SZ")
            dt = dt.replace(tzinfo=timezone.utc)
            if dt < cutoff:
                stop = True
                continue
            tag = ((m.get("entities") or {}).get("sentiment") or {}).get("basic")
            user = m.get("user") or {}
            posts.append({
                "ticker": asset["ticker"], "source": "stocktwits",
                "social_symbol": symbol, "text": m.get("body", ""),
                "created_at_utc": _iso(dt),
                "author": user.get("username"),
                "author_followers": user.get("followers"),
                "engagement": (m.get("likes") or {}).get("total", 0)
                              if isinstance(m.get("likes"), dict) else 0,
                "sentiment_tag": tag,
                "url": f"https://stocktwits.com/{user.get('username')}"
                       f"/message/{m.get('id')}"})
        cursor = data.get("cursor") or {}
        max_id = cursor.get("max")
        if stop or not cursor.get("more") or not max_id:
            break
        time.sleep(0.6)  # be polite to the public endpoint
    return posts, []


# ------------------------------------------------------------------ news ---
def collect_news_exa(asset, api_key, num=5):
    """Latest news per asset via Exa search API."""
    r = requests.post("https://api.exa.ai/search",
                      headers={**HEADERS, "x-api-key": api_key,
                               "Content-Type": "application/json"},
                      json={"query": f"{asset['name']} {asset['ticker']} "
                                     "stock latest news",
                            "numResults": num, "category": "news",
                            "startPublishedDate": _iso(_cutoff())},
                      timeout=TIMEOUT)
    r.raise_for_status()
    return [{"ticker": asset["ticker"], "source": "exa",
             "title": x.get("title"), "url": x.get("url"),
             "published_at": x.get("publishedDate")}
            for x in r.json().get("results", [])]


def collect_news_rss(asset, num=5):
    """Fallback headlines via Google News RSS (real, keyless)."""
    q = quote_plus(f"{asset['name']} {asset['ticker']} stock news when:10d")
    url = (f"https://news.google.com/rss/search?q={q}"
           "&hl=en-US&gl=US&ceid=US:en")
    r = None
    for attempt in range(3):
        r = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
        if r.status_code == 200:
            break
        time.sleep(2 * (attempt + 1))
    r.raise_for_status()
    root = ET.fromstring(r.content)
    out = []
    for item in root.iter("item"):
        title = item.findtext("title") or ""
        if any(s in title.lower() for s in
               ("stock price, news, quote", "stock price, news &",
                "quotes & news", "stock forum")):
            continue  # quote/profile pages, not news
        pub = item.findtext("pubDate")
        try:
            published = _iso(parsedate_to_datetime(pub))
        except (TypeError, ValueError):
            published = pub
        out.append({"ticker": asset["ticker"], "source": "google_news_rss",
                    "title": item.findtext("title"),
                    "url": item.findtext("link"),
                    "published_at": published})
        if len(out) >= num:
            break
    return out


# ---------------------------------------------------------------- prices ---
def collect_prices(asset, range_="3mo"):
    """Daily OHLCV bars from Yahoo Finance chart API, primary listing."""
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/"
           f"{asset['ticker']}?range={range_}&interval=1d")
    r = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
    r.raise_for_status()
    result = r.json()["chart"]["result"][0]
    meta, quote = result["meta"], result["indicators"]["quote"][0]
    bars = []
    for i, ts in enumerate(result.get("timestamp", [])):
        close = quote["close"][i]
        if close is None:
            continue
        bars.append({
            "date": datetime.fromtimestamp(ts, timezone.utc)
                            .strftime("%Y-%m-%d"),
            "open": quote["open"][i], "high": quote["high"][i],
            "low": quote["low"][i], "close": close,
            "volume": quote["volume"][i]})
    return {"currency": meta.get("currency"),
            "regular_market_price": meta.get("regularMarketPrice"),
            "bars": bars}


def collect_asset(asset):
    """Full collection for one asset; route chosen by available tokens."""
    manifest = {"ticker": asset["ticker"], "errors": []}
    apify_token, exa_key = os.getenv("APIFY_TOKEN"), os.getenv("EXA_API_KEY")
    if apify_token:
        posts, errors = collect_apify(asset, apify_token)
        manifest["social_route"] = "apify"
        manifest["errors"] += errors
        if not posts:  # fall back rather than report empty when data exists
            fb, fb_err = collect_stocktwits(asset)
            if fb:
                posts, manifest["social_route"] = fb, "stocktwits_fallback"
            manifest["errors"] += fb_err
    else:
        posts, errors = collect_stocktwits(asset)
        manifest["social_route"] = "stocktwits"
        manifest["errors"] += errors
    if exa_key:
        try:
            news, manifest["news_route"] = collect_news_exa(asset, exa_key), "exa"
        except Exception as e:
            manifest["errors"].append(f"exa: {e}")
            news, manifest["news_route"] = collect_news_rss(asset), "rss_fallback"
    else:
        try:
            news = collect_news_rss(asset)
            manifest["news_route"] = "google_news_rss"
        except Exception as e:
            manifest["errors"].append(f"news rss: {e}")
            news, manifest["news_route"] = [], "google_news_rss_failed"
    prices = collect_prices(asset)
    manifest["posts_collected"] = len(posts)
    manifest["news_collected"] = len(news)
    manifest["price_bars"] = len(prices["bars"])
    return posts, news, prices, manifest
