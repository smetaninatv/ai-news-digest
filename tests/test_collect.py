import json
import os
import tempfile
import unittest
from datetime import date, datetime, timezone

from digest import collect

FEED = """<rss><channel>
<item><title>In window late</title><link>https://a.com/1</link><pubDate>Fri, 18 Dec 2026 23:30:00 GMT</pubDate></item>
<item><title>Too old</title><link>https://a.com/2</link><pubDate>Mon, 14 Dec 2026 10:00:00 GMT</pubDate></item>
<item><title>Too new</title><link>https://a.com/3</link><pubDate>Sat, 19 Dec 2026 00:00:00 GMT</pubDate></item>
<item><title>Same story - Reuters</title><link>https://a.com/4?utm_source=x</link><pubDate>Thu, 17 Dec 2026 10:00:00 GMT</pubDate></item>
</channel></rss>"""

FEED2 = """<rss><channel>
<item><title>Same story - Bloomberg</title><link>https://b.com/9</link><pubDate>Thu, 17 Dec 2026 11:00:00 GMT</pubDate></item>
<item><title>Bedrock launch</title><link>https://b.com/10</link><pubDate>Thu, 17 Dec 2026 12:00:00 GMT</pubDate></item>
<item><title>S3 storage class</title><link>https://b.com/11</link><pubDate>Thu, 17 Dec 2026 12:00:00 GMT</pubDate></item>
</channel></rss>"""


def item(title, when, url=None):
    return {"title": title, "url": url or "https://x.com/" + title.replace(" ", "-"),
            "published": when, "summary": ""}


class WindowTests(unittest.TestCase):
    def test_window_is_london_days(self):
        start, end = collect.window(date(2026, 12, 18), 2)
        self.assertEqual(start.isoformat(), "2026-12-17T00:00:00+00:00")
        self.assertEqual(end.isoformat(), "2026-12-19T00:00:00+00:00")

    def test_summer_time(self):
        start, end = collect.window(date(2026, 7, 1), 1)
        self.assertEqual(start.astimezone(timezone.utc).isoformat(), "2026-06-30T23:00:00+00:00")


class SelectTests(unittest.TestCase):
    def setUp(self):
        self.start, self.end = collect.window(date(2026, 12, 18), 2)

    def test_keywords(self):
        src = {"keywords": ["bedrock", " ai "]}
        self.assertTrue(collect.matches_keywords({"title": "Amazon Bedrock update"}, src["keywords"]))
        self.assertTrue(collect.matches_keywords({"title": "New AI tools"}, src["keywords"]))
        self.assertFalse(collect.matches_keywords({"title": "Said hello to the mail team"}, src["keywords"]))
        self.assertFalse(collect.matches_keywords({"title": "S3 storage class"}, src["keywords"]))

    def test_seen_items_are_dropped(self):
        when = datetime(2026, 12, 18, 9, tzinfo=timezone.utc)
        items = [item("old news", when), item("fresh news", when)]
        seen = {collect.norm_url(items[0]["url"]): "2026-12-17"}
        out = collect.select({}, items, self.start, self.end, seen)
        self.assertEqual([i["title"] for i in out], ["fresh news"])

    def test_youtube_shorts_are_dropped_from_video_sources(self):
        when = datetime(2026, 12, 18, 9, tzinfo=timezone.utc)
        items = [item("short", when, "https://www.youtube.com/shorts/K18gbE4VI6Q"),
                 item("video", when, "https://www.youtube.com/watch?v=9WxDKVf3DWY")]
        out = collect.select({"video": True}, items, self.start, self.end, {})
        self.assertEqual([i["title"] for i in out], ["video"])

    def test_cap_is_per_day_and_keeps_feed_order(self):
        d17 = datetime(2026, 12, 17, 9, tzinfo=timezone.utc)
        d18 = datetime(2026, 12, 18, 9, tzinfo=timezone.utc)
        items = [item("big 18", d18), item("minor 18", d18.replace(hour=20)), item("big 17", d17), item("minor 17", d17)]
        out = collect.select({"max_items": 1}, items, self.start, self.end, {})
        self.assertEqual([i["title"] for i in out], ["big 18", "big 17"])

    def test_norms(self):
        self.assertEqual(collect.norm_url("https://www.a.com/x/?utm_source=1"), "a.com/x")
        self.assertEqual(collect.norm_url("https://r.io/u#frag"), "r.io/u#frag")
        self.assertEqual(collect.norm_url("https://www.youtube.com/watch?v=AbC&utm_source=x"), "youtube.com/watch?v=abc")
        self.assertEqual(collect.norm_title("Same story - Reuters"), collect.norm_title("Same story - Bloomberg"))

    def test_talk_picks_rank_and_skip_seen(self):
        talks = [dict(slug=s, url="https://www.youtube.com/watch?v=" + s[:3], title=s, page="")
                 for s in ["cooking-with-llms", "ai-agents-are-just-distributed-systems-now", "agents-in-production"]]
        picks = collect.pick_talks(talks, {})
        self.assertEqual(picks[0]["slug"], "ai-agents-are-just-distributed-systems-now")
        self.assertNotIn("cooking-with-llms", [p["slug"] for p in picks])
        seen = {collect.norm_url(picks[0]["url"]): "2026-12-18"}
        self.assertEqual(collect.pick_talks(talks, seen)[0]["slug"], "agents-in-production")


class CollectTests(unittest.TestCase):
    def test_collect_with_fake_fetcher(self):
        sources = [
            dict(name="A", section="Anthropic", kind="feed", url="https://a.com/feed"),
            dict(name="B", section="AWS", kind="feed", url="https://b.com/feed", keywords=["bedrock"]),
            dict(name="Broken", section="Other AI news", kind="feed", url="https://c.com/feed"),
        ]
        pages = {"https://a.com/feed": FEED, "https://b.com/feed": FEED2}

        def fetcher(url):
            if url not in pages:
                raise RuntimeError("HTTP Error 503")
            return pages[url]

        res = collect.collect(date(2026, 12, 18), 2, {}, sources, fetcher)
        titles = [i["title"] for i in res["items"]]
        self.assertEqual(titles, ["Same story - Reuters", "In window late", "Bedrock launch"])
        self.assertIn("Broken", res["errors"])
        self.assertTrue(res["items"][1]["published"].startswith("2026-12-18T23:30"))
        md = collect.to_markdown(res)
        self.assertIn("## AWS (1)", md)
        self.assertIn("Sources that failed", md)

    def test_state_round_trip(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "state", "seen.json")
            old = {"stale.com/x": "2026-09-01", "youtube.com/watch?v=old": "2026-09-01"}
            collect.save_seen(path, old, date(2026, 12, 18), [item("Fresh", None, "https://n.com/a")])
            seen = collect.load_seen(path)
            self.assertIn("n.com/a", seen)
            self.assertIn("fresh", seen)
            self.assertNotIn("stale.com/x", seen)
            self.assertIn("youtube.com/watch?v=old", seen)

    def test_cli_writes_outputs(self):
        with tempfile.TemporaryDirectory() as d:
            orig = collect.collect
            collect.collect = lambda day, days, seen: {
                "date": day.isoformat(), "window": ["2026-12-17T00:00", "2026-12-19T00:00"],
                "items": [], "talk_picks": [], "errors": {}}
            try:
                collect.main(["--date", "2026-12-18", "--out", d, "--state", os.path.join(d, "s.json"),
                              "--update-state"])
            finally:
                collect.collect = orig
            with open(os.path.join(d, "2026-12-18.json")) as f:
                self.assertEqual(json.load(f)["date"], "2026-12-18")
            self.assertTrue(os.path.exists(os.path.join(d, "2026-12-18.md")))
            self.assertTrue(os.path.exists(os.path.join(d, "s.json")))


if __name__ == "__main__":
    unittest.main()
