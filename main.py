#!/usr/bin/env python3
"""Hang Seng & U.S. sentiment agent — entry point.

Usage:
  python main.py                 # collect, analyse, write outputs/
  python main.py --crew          # same, via the CrewAI crew (needs
                                 # crewai + an LLM key); falls back to
                                 # the deterministic runner with a note
  python main.py --check outputs/predictions.json
                                 # check stored n+1 predictions against
                                 # actual next closes

Tokens (optional, activate the brief's primary route):
  APIFY_TOKEN   -> Apify actors apidojo/tweet-scraper (X) and
                   trudax/reddit-scraper-lite (Reddit)
  EXA_API_KEY   -> Exa news search
Without them, keyless fallbacks (StockTwits, Google News RSS) are used
and recorded in outputs/manifest.json.
"""
import argparse
import csv
import json
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src import analysis, collectors, report, sentiment  # noqa: E402
from src.config import ASSETS  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "outputs")


def run_pipeline():
    rows, all_posts, manifest, predictions = [], [], [], {}
    for asset in ASSETS:
        posts, news, prices, man = collectors.collect_asset(asset)
        manifest.append(man)
        for p in posts:
            sentiment.score_post(p)
        posts = analysis.align_posts_to_bars(posts, prices["bars"])
        all_posts += posts
        agg = sentiment.aggregate(posts)
        bars = prices["bars"]
        support, resistance = analysis.support_resistance(bars)
        prediction = analysis.predict_next_day(bars, agg["sentiment_score"])
        predictions[asset["ticker"]] = prediction
        rows.append({
            "ticker": asset["ticker"], "name": asset["name"],
            "exchange": asset["exchange"], "currency": asset["currency"],
            "current_price": prices["regular_market_price"]
                             or (bars[-1]["close"] if bars else None),
            "last_bar_date": bars[-1]["date"] if bars else None,
            **agg, "position": analysis.paper_position(
                agg["sentiment_score"], bars),
            "support": support, "resistance": resistance,
            "prediction": prediction,
            "prediction_check": analysis.check_prediction(prediction, bars),
            "news": news,
            "social_route": man["social_route"],
            "news_route": man["news_route"]})
        print(f"{asset['ticker']}: {agg['mentions']} posts, "
              f"sentiment={agg['sentiment_score']}, {agg['direction']}")
    os.makedirs(OUT, exist_ok=True)
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with open(os.path.join(OUT, "results.json"), "w") as f:
        json.dump({"generated_at_utc": generated, "rows": rows}, f,
                  indent=2, default=str)
    with open(os.path.join(OUT, "predictions.json"), "w") as f:
        json.dump(predictions, f, indent=2)
    with open(os.path.join(OUT, "manifest.json"), "w") as f:
        json.dump({"generated_at_utc": generated, "assets": manifest},
                  f, indent=2)
    with open(os.path.join(OUT, "posts.csv"), "w", newline="") as f:
        fields = ["ticker", "source", "social_symbol", "created_at_utc",
                  "aligned_bar_date", "author", "author_followers",
                  "engagement", "sentiment_tag", "sentiment",
                  "sentiment_source", "text", "url"]
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(all_posts)
    path = report.write_html(rows, manifest, OUT, generated)
    print(f"Report: {path}")
    return rows


def check(path):
    with open(path) as f:
        predictions = json.load(f)
    for asset in ASSETS:
        pred = predictions.get(asset["ticker"])
        bars = collectors.collect_prices(asset)["bars"]
        print(asset["ticker"], analysis.check_prediction(pred, bars))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--crew", action="store_true",
                    help="run through CrewAI if available")
    ap.add_argument("--check", metavar="PREDICTIONS_JSON")
    args = ap.parse_args()
    if args.check:
        check(args.check)
        return
    if args.crew:
        try:
            from src.crew import build_crew
            print(build_crew(ASSETS).kickoff())
        except Exception as e:
            print(f"CrewAI run unavailable ({e}); running the identical "
                  "deterministic pipeline instead.")
    run_pipeline()


if __name__ == "__main__":
    main()
