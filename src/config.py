"""Asset universe: five liquid, heavily discussed names per exchange.

Hong Kong names have no StockTwits stream under their HK ticker, so social
discussion is collected on the U.S.-listed ADR/OTC proxy where one exists and
is labelled as such in every output. Prices always come from the primary
listing (Yahoo Finance chart API).
"""

ASSETS = [
    # --- Hong Kong (Hang Seng constituents) ---
    {"ticker": "0700.HK", "name": "Tencent Holdings", "exchange": "HKEX",
     "currency": "HKD", "social_symbol": "TCEHY",
     "keywords": ["Tencent", "0700.HK", "$TCEHY"]},
    {"ticker": "9988.HK", "name": "Alibaba Group", "exchange": "HKEX",
     "currency": "HKD", "social_symbol": "BABA",
     "keywords": ["Alibaba", "9988.HK", "$BABA"]},
    {"ticker": "3690.HK", "name": "Meituan", "exchange": "HKEX",
     "currency": "HKD", "social_symbol": "MPNGY",
     "keywords": ["Meituan", "3690.HK", "$MPNGY"]},
    {"ticker": "1299.HK", "name": "AIA Group", "exchange": "HKEX",
     "currency": "HKD", "social_symbol": None,
     "keywords": ["AIA Group", "1299.HK"]},
    {"ticker": "0005.HK", "name": "HSBC Holdings", "exchange": "HKEX",
     "currency": "HKD", "social_symbol": "HSBC",
     "keywords": ["HSBC", "0005.HK", "$HSBC"]},
    # --- United States ---
    {"ticker": "AAPL", "name": "Apple Inc.", "exchange": "NASDAQ",
     "currency": "USD", "social_symbol": "AAPL",
     "keywords": ["Apple", "$AAPL", "AAPL stock"]},
    {"ticker": "NVDA", "name": "NVIDIA Corp.", "exchange": "NASDAQ",
     "currency": "USD", "social_symbol": "NVDA",
     "keywords": ["NVIDIA", "$NVDA", "NVDA stock"]},
    {"ticker": "TSLA", "name": "Tesla Inc.", "exchange": "NASDAQ",
     "currency": "USD", "social_symbol": "TSLA",
     "keywords": ["Tesla", "$TSLA", "TSLA stock"]},
    {"ticker": "MSFT", "name": "Microsoft Corp.", "exchange": "NASDAQ",
     "currency": "USD", "social_symbol": "MSFT",
     "keywords": ["Microsoft", "$MSFT", "MSFT stock"]},
    {"ticker": "AMZN", "name": "Amazon.com Inc.", "exchange": "NASDAQ",
     "currency": "USD", "social_symbol": "AMZN",
     "keywords": ["Amazon", "$AMZN", "AMZN stock"]},
]

# Apify actors used when APIFY_TOKEN is set (IDs verified against the public
# Apify API, https://api.apify.com/v2/acts/<actor>).
APIFY_TWITTER_ACTOR = "apidojo/tweet-scraper"
APIFY_REDDIT_ACTOR = "trudax/reddit-scraper-lite"

LOOKBACK_DAYS = 10
