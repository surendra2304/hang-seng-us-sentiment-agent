# Hang Seng & U.S. Stocks — CrewAI Sentiment Agent

Internship assignment (TZURONI LTD / CrowdWisdomTrading): a CrewAI-based
sentiment-analysis agent covering two markets — Hong Kong (Hang Seng) and
U.S. stocks — with five assets per exchange. It collects social discussion
from the previous 10 days, adds the latest news per asset, aligns posts to
price bars, and reports per ticker: current price, sentiment + direction,
paper position, support/resistance, and a next-day (n+1) price prediction
with a check procedure against the actual outcome.

## Assets

| Exchange | Tickers |
|---|---|
| HKEX (Hang Seng) | 0700.HK Tencent, 9988.HK Alibaba, 3690.HK Meituan, 1299.HK AIA, 0005.HK HSBC |
| NASDAQ | AAPL, NVDA, TSLA, MSFT, AMZN |

Chosen for liquidity and discussion volume. Hong Kong listings have no
StockTwits stream under their HK ticker, so in the keyless fallback route
social discussion is collected on the U.S.-listed proxy (TCEHY, BABA,
MPNGY, HSBC; AIA has none and honestly reports zero) and labelled as such.
Prices always come from the primary listing.

## Architecture (CrewAI)

`src/crew.py` defines four agents in a sequential crew, each owning
deterministic Python tools so outputs are grounded in collected data:

1. **Social & News Collector** — Apify actors for X/Reddit + Exa news
   (primary route), keyless fallbacks otherwise.
2. **Sentiment Analyst** — transparent lexicon scoring + author
   Bullish/Bearish tags, engagement/follower-weighted aggregation.
3. **Technical Analyst** — post-to-bar alignment, support/resistance,
   paper position, n+1 prediction.
4. **Report Writer** — per-exchange visual report sorted by mentions,
   sentiment score, direction.

## Data routes

**Primary (brief) route** — activates automatically when tokens are set:

- Social: Apify actor `apidojo/tweet-scraper` (X/Twitter search by
  ticker/cashtag/keywords) and `trudax/reddit-scraper-lite` (Reddit),
  capturing UTC timestamp, text, engagement, author followers.
- News: Exa search API (`POST https://api.exa.ai/search`, `x-api-key`).

**Fallback route** — no tokens needed, used for the committed sample run
because no Apify/Exa tokens were available in the build environment:

- Social: StockTwits public stream API (same captured fields, plus the
  author's own Bullish/Bearish tag).
- News: Google News RSS headlines.
- Prices (both routes): Yahoo Finance chart API, daily bars, 3 months.

Every record carries its `source`; `outputs/manifest.json` records which
route produced each asset's data and any gaps. Nothing is fabricated: an
empty source is reported as zero mentions / "no data".

## Setup & run

```bash
pip install -r requirements.txt
python main.py            # collect -> analyse -> outputs/report.html
python main.py --check outputs/predictions.json   # n+1 outcome check
python -m unittest discover -s tests              # 9 tests
```

With tokens for the primary route:

```bash
export APIFY_TOKEN=...    # Apify free tier
export EXA_API_KEY=...    # Exa free tier
python main.py
```

Real CrewAI crew execution (optional; needs an LLM key):

```bash
pip install -r requirements-crewai.txt
export OPENAI_API_KEY=...   # or GEMINI_API_KEY
python main.py --crew
```

Without crewai/an LLM key, `--crew` falls back to the identical
deterministic pipeline, so reviewers can reproduce everything keyless.

## Method notes

- **Sentiment:** finance lexicon with negation flip and intensifier
  scaling, tanh-squashed to [-1, 1]; StockTwits author tags override the
  lexicon for that post. Aggregation weights posts by log-scaled author
  followers + engagement. Direction: bullish > +0.08, bearish < -0.08.
- **Support/resistance:** nearest swing low/high inside the last 20 bars.
- **Paper position:** long only if sentiment bullish *and* 5-day trend up;
  short only if both bearish/down; otherwise flat. Not investment advice.
- **n+1 prediction:** `0.5 × 5-day mean return + sentiment × daily
  volatility × 0.25`, clipped to ±2 volatility. A stated baseline, checked
  against the actual next close via `--check` once it prints.

## Sample run — 2026-12-17 14:24 UTC (fallback route)

| Ticker | Name | Price | Mentions | Sentiment | Direction | Position | Support | Resistance | Predicted n+1 |
|---|---|---|---|---|---|---|---|---|---|
| 0700.HK | Tencent Holdings | 342.0 HKD | 8 | +0.606 | bullish | flat | 340.0 | 343.4 | 342.10 (+0.03%) |
| 9988.HK | Alibaba Group | 82.0 HKD | 360* | +0.063 | neutral | flat | 81.65 | 82.2 | 81.71 (-0.36%) |
| 3690.HK | Meituan | 68.05 HKD | 0 | n/a | no data | flat | 67.7 | 68.1 | 68.10 (+0.07%) |
| 1299.HK | AIA Group | 69.3 HKD | 0 | n/a | no data | flat | 68.6 | 69.7 | 68.82 (-0.70%) |
| 0005.HK | HSBC Holdings | 117.2 HKD | 3 | 0.000 | neutral | flat | 115.5 | 117.5 | 116.19 (-0.86%) |
| AAPL | Apple Inc. | 326.57 USD | 360* | +0.163 | bullish | flat | 323.2 | 328.5 | 324.29 (-0.70%) |
| NVDA | NVIDIA Corp. | 123.28 USD | 360* | +0.351 | bullish | flat | 119.11 | 123.57 | 123.32 (+0.03%) |
| TSLA | Tesla Inc. | 363.56 USD | 360* | +0.222 | bullish | long (paper) | 358.93 | 366.54 | 365.97 (+0.66%) |
| MSFT | Microsoft Corp. | 422.29 USD | 360* | +0.182 | bullish | flat | 421.42 | 426.3 | 419.31 (-0.71%) |
| AMZN | Amazon.com Inc. | 250.29 USD | 360* | +0.203 | bullish | flat | 249.19 | 251.8 | 249.89 (-0.16%) |

\* Mention counts are capped at the 360 most recent posts inside the
10-day window (12 StockTwits pages) — high-volume U.S. names hit the cap,
so their counts are a floor, not the full 10-day total. HK social counts
come from the ADR/OTC proxies named above; Meituan's proxy had no posts
in the window and AIA has no proxy, hence honest zeros. Latest news (5
headlines per asset) is in `outputs/results.json` and the HTML report.

**n+1 check status:** predictions are based on the 2026-12-17 HK close /
2026-12-16 U.S. close; the next sessions had not printed at submission
time, so all checks are `pending` — run
`python main.py --check outputs/predictions.json` after the next close to
score them. No outcome is claimed before it exists.

## Outputs

- `outputs/report.html` — visual per-exchange report (open in a browser)
- `outputs/sentiment_hkex.png`, `outputs/sentiment_nasdaq.png` — charts
- `outputs/results.json` — full per-ticker results incl. news
- `outputs/posts.csv` — every collected post (UTC time, text, engagement,
  author followers, sentiment, aligned bar date)
- `outputs/predictions.json`, `outputs/manifest.json`

## Limitations

- Sample run used the fallback route (no Apify/Exa tokens in the build
  environment); the primary Apify/Exa code path is implemented and
  actor IDs verified against the public Apify API, but was not executed
  end-to-end with a live token.
- Lexicon sentiment is transparent but crude (sarcasm, cashtag spam and
  non-English posts are weakly handled); author tags help where present.
- Mention cap (360) truncates high-volume names; HK social coverage via
  ADR proxies understates local discussion.
- The n+1 model is a baseline for checking, not a trading signal.
