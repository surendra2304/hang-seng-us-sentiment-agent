import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src import analysis, sentiment  # noqa: E402


class TestSentiment(unittest.TestCase):
    def test_bullish_text(self):
        self.assertGreater(sentiment.score_text("bullish breakout, buy")[0], 0)

    def test_bearish_text(self):
        self.assertLess(sentiment.score_text("bearish crash, sell")[0], 0)

    def test_negation_flips(self):
        self.assertLess(sentiment.score_text("not bullish at all")[0], 0)

    def test_no_signal(self):
        self.assertEqual(sentiment.score_text("the company reported")[0], 0.0)

    def test_author_tag_overrides(self):
        post = {"text": "crash dump sell", "sentiment_tag": "Bullish"}
        self.assertEqual(sentiment.score_post(post), 1.0)

    def test_aggregate_empty(self):
        agg = sentiment.aggregate([])
        self.assertEqual(agg["direction"], "no data")
        self.assertIsNone(agg["sentiment_score"])


def _bars(closes):
    return [{"date": f"2026-12-{i + 1:02d}", "open": c, "high": c * 1.01,
             "low": c * 0.99, "close": c, "volume": 1000}
            for i, c in enumerate(closes)]


class TestAnalysis(unittest.TestCase):
    def test_support_below_resistance_above(self):
        bars = _bars([100 + i for i in range(25)])
        s, r = analysis.support_resistance(bars)
        self.assertLess(s, bars[-1]["close"])
        self.assertGreater(r, bars[-1]["close"] - 1)

    def test_prediction_shape(self):
        pred = analysis.predict_next_day(_bars([100 + i for i in range(25)]),
                                         0.5)
        self.assertIn("predicted_next_close", pred)
        self.assertGreater(pred["predicted_next_close"], 0)

    def test_check_pending_then_checked(self):
        bars = _bars([100 + i for i in range(25)])
        pred = analysis.predict_next_day(bars, 0.0)
        self.assertEqual(analysis.check_prediction(pred, bars)["status"],
                         "pending")
        later = bars + [{"date": "2026-12-26", "open": 126, "high": 127,
                         "low": 125, "close": 126, "volume": 1}]
        checked = analysis.check_prediction(pred, later)
        self.assertEqual(checked["status"], "checked")
        self.assertEqual(checked["actual_close"], 126)


if __name__ == "__main__":
    unittest.main()
