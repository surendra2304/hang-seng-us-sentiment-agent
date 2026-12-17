"""Visual report: per-exchange HTML tables + matplotlib charts.

Each exchange table is sorted by mentions (desc), then sentiment score
(desc), then direction, as the brief requires.
"""
import html
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402


def sort_rows(rows):
    return sorted(rows, key=lambda r: (-(r["mentions"] or 0),
                                       -(r["sentiment_score"] or -2),
                                       r["direction"]))


def chart(rows, exchange, path):
    rows = sort_rows(rows)
    labels = [r["ticker"] for r in rows]
    scores = [r["sentiment_score"] or 0 for r in rows]
    mentions = [r["mentions"] for r in rows]
    colours = ["#1a9850" if s > 0.08 else "#d73027" if s < -0.08
               else "#969696" for s in scores]
    fig, ax1 = plt.subplots(figsize=(9, 4.2))
    ax1.bar(labels, scores, color=colours, alpha=0.85,
            label="sentiment score")
    ax1.axhline(0, color="black", linewidth=0.8)
    ax1.set_ylim(-1, 1)
    ax1.set_ylabel("sentiment score [-1, 1]")
    ax2 = ax1.twinx()
    ax2.plot(labels, mentions, color="#225ea8", marker="o",
             label="mentions (10d)")
    ax2.set_ylabel("mentions")
    ax1.set_title(f"{exchange} — sentiment & mentions, previous 10 days")
    fig.tight_layout()
    fig.savefig(path, dpi=140)
    plt.close(fig)
    return path


def _table(rows):
    head = ("<tr><th>Ticker</th><th>Name</th><th>Price</th><th>Mentions</th>"
            "<th>Sentiment</th><th>Direction</th><th>Position</th>"
            "<th>Support</th><th>Resistance</th>"
            "<th>Predicted n+1</th></tr>")
    body = ""
    for r in sort_rows(rows):
        score = ("n/a" if r["sentiment_score"] is None
                 else f"{r['sentiment_score']:+.3f}")
        pred = r.get("prediction") or {}
        body += (
            f"<tr><td>{html.escape(r['ticker'])}</td>"
            f"<td>{html.escape(r['name'])}</td>"
            f"<td>{r['current_price']} {r['currency']}</td>"
            f"<td>{r['mentions']}</td><td>{score}</td>"
            f"<td>{html.escape(r['direction'])}</td>"
            f"<td>{html.escape(r['position'])}</td>"
            f"<td>{r['support']}</td><td>{r['resistance']}</td>"
            f"<td>{pred.get('predicted_next_close', 'n/a')}</td></tr>")
    return f"<table>{head}{body}</table>"


def _news(rows):
    items = ""
    for r in rows:
        for n in r.get("news", [])[:3]:
            items += (f"<li><b>{html.escape(r['ticker'])}</b> — "
                      f"<a href='{html.escape(n.get('url') or '#')}'>"
                      f"{html.escape(n.get('title') or '')}</a> "
                      f"<small>({html.escape(str(n.get('published_at')))}, "
                      f"{html.escape(n.get('source', ''))})</small></li>")
    return f"<ul>{items}</ul>" if items else "<p>No news collected.</p>"


def write_html(rows, manifest, out_dir, generated_at):
    os.makedirs(out_dir, exist_ok=True)
    sections = ""
    for exchange in ("HKEX", "NASDAQ"):
        ex_rows = [r for r in rows if r["exchange"] == exchange]
        if not ex_rows:
            continue
        png = f"sentiment_{exchange.lower()}.png"
        chart(ex_rows, exchange, os.path.join(out_dir, png))
        title = "Hong Kong (Hang Seng)" if exchange == "HKEX" \
            else "United States"
        sections += (f"<h2>{title}</h2><img src='{png}' "
                     f"style='max-width:100%'>{_table(ex_rows)}"
                     f"<h3>Latest news</h3>{_news(ex_rows)}")
    notes = "".join(
        f"<li>{html.escape(m['ticker'])}: social via "
        f"{html.escape(m['social_route'])} ({m['posts_collected']} posts), "
        f"news via {html.escape(m['news_route'])} "
        f"({m['news_collected']})"
        + (f"; notes: {html.escape('; '.join(m['errors']))}"
           if m["errors"] else "") + "</li>"
        for m in manifest)
    doc = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8">
<title>Hang Seng &amp; U.S. Sentiment Report</title>
<style>body{{font-family:system-ui,sans-serif;margin:2rem;max-width:1100px}}
table{{border-collapse:collapse;width:100%}}th,td{{border:1px solid #ccc;
padding:6px 8px;text-align:left}}th{{background:#f0f0f0}}</style></head>
<body><h1>Hang Seng &amp; U.S. Stocks — Social Sentiment Report</h1>
<p>Generated {html.escape(generated_at)} UTC. Social window: previous
10 days. Tables sorted by mentions, then sentiment score, then direction.
Sentiment: transparent lexicon + author Bullish/Bearish tags,
engagement/follower-weighted. Position is a paper signal, not advice.
n+1 prediction method: 0.5 x 5-day drift + sentiment x volatility x 0.25,
clipped to +/-2 volatility; checked against the actual next close when it
prints (see predictions.json / <code>main.py --check</code>).</p>
{sections}
<h2>Collection manifest (honest routes &amp; gaps)</h2><ul>{notes}</ul>
</body></html>"""
    path = os.path.join(out_dir, "report.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(doc)
    return path
