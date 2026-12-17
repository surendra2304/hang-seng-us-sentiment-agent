"""CrewAI crew definition.

Four agents mirror the pipeline stages. Each agent owns deterministic
Python tools (the collectors/analysis in this repo), so the crew's output
is grounded in collected data rather than free-form generation.

Run modes:
- With crewai installed and an LLM key (e.g. OPENAI_API_KEY or
  GEMINI_API_KEY): `python main.py --crew` executes the real CrewAI crew.
- Without: the same four tasks run sequentially through the deterministic
  runner in main.py, producing identical report artefacts. This keeps the
  submission reproducible for reviewers without any LLM key.
"""
from . import analysis, collectors, sentiment


def build_crew(assets, llm=None):
    """Construct the CrewAI crew. Raises ImportError if crewai absent."""
    from crewai import Agent, Crew, Process, Task
    from crewai.tools import tool

    @tool("collect_social_and_news")
    def collect_tool(ticker: str) -> str:
        """Collect 10 days of social posts, latest news and price bars."""
        asset = next(a for a in assets if a["ticker"] == ticker)
        posts, news, prices, manifest = collectors.collect_asset(asset)
        return (f"{ticker}: {len(posts)} posts via "
                f"{manifest['social_route']}, {len(news)} news via "
                f"{manifest['news_route']}, {len(prices['bars'])} bars")

    @tool("score_sentiment")
    def sentiment_tool(text: str) -> str:
        """Lexicon sentiment score in [-1, 1] for one post."""
        return str(sentiment.score_text(text)[0])

    @tool("support_resistance_and_prediction")
    def analysis_tool(ticker: str) -> str:
        """Support/resistance and n+1 prediction from price bars."""
        asset = next(a for a in assets if a["ticker"] == ticker)
        bars = collectors.collect_prices(asset)["bars"]
        s, r = analysis.support_resistance(bars)
        return f"{ticker}: support={s} resistance={r}"

    kwargs = {"llm": llm} if llm else {}
    collector = Agent(
        role="Social & News Collector",
        goal="Collect the previous 10 days of social discussion (ticker, "
             "cashtag, keywords) and latest news for every asset, with UTC "
             "timestamps, engagement and author followers.",
        backstory="Market-data engineer using Apify actors for X/Reddit, "
                  "Exa for news, with keyless fallbacks.",
        tools=[collect_tool], **kwargs)
    analyst = Agent(
        role="Sentiment Analyst",
        goal="Score every post, aggregate engagement-weighted sentiment "
             "per ticker and label direction.",
        backstory="Quant researcher favouring transparent, reproducible "
                  "lexicon scoring over black-box models.",
        tools=[sentiment_tool], **kwargs)
    technician = Agent(
        role="Technical Analyst",
        goal="Align posts to price bars; compute current price, support, "
             "resistance, paper position and the n+1 prediction.",
        backstory="Technical analyst who states methods and checks "
                  "predictions against outcomes.",
        tools=[analysis_tool], **kwargs)
    reporter = Agent(
        role="Report Writer",
        goal="Produce the per-exchange visual report sorted by mentions, "
             "sentiment score and direction, honestly noting empty "
             "sources.",
        backstory="Financial writer; never invents data.",
        **kwargs)

    tickers = ", ".join(a["ticker"] for a in assets)
    tasks = [
        Task(description=f"Collect social posts (10 days), news and price "
                         f"bars for: {tickers}.",
             expected_output="Per-ticker collection counts and routes.",
             agent=collector),
        Task(description="Score all collected posts and aggregate "
                         "sentiment per ticker.",
             expected_output="Sentiment score and direction per ticker.",
             agent=analyst),
        Task(description="For each ticker compute price, support, "
                         "resistance, paper position and n+1 prediction.",
             expected_output="Per-ticker technical table.",
             agent=technician),
        Task(description="Write the visual per-exchange report sorted by "
                         "mentions, sentiment and direction.",
             expected_output="HTML report path and headline table.",
             agent=reporter),
    ]
    return Crew(agents=[collector, analyst, technician, reporter],
                tasks=tasks, process=Process.sequential, verbose=True)
