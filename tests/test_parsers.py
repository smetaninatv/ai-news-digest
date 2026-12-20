import unittest
from datetime import datetime, timezone

from digest import parsers

RSS = """<?xml version="1.0"?>
<rss version="2.0"><channel><title>Blog</title>
<item><title>Amazon Bedrock adds &lt;b&gt;new&lt;/b&gt; model</title>
<link>https://aws.amazon.com/blogs/aws/bedrock-new-model/</link>
<pubDate>Thu, 17 Dec 2026 18:30:00 GMT</pubDate>
<description><![CDATA[<p>Now with <b>agents</b>.</p>]]></description></item>
<item><title>No date</title><link>https://example.com/x</link></item>
</channel></rss>"""

ATOM = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:media="http://search.yahoo.com/mrss/">
<entry><title>v2.1.349</title><link rel="alternate" href="https://github.com/anthropics/claude-code/releases/tag/v2.1.349"/>
<updated>2026-12-16T18:15:00Z</updated><content type="html">&lt;p&gt;Added MCP event subscriptions&lt;/p&gt;</content></entry>
<entry><title>Talk</title><link rel="alternate" href="https://www.youtube.com/watch?v=abc"/>
<published>2026-12-18T08:00:32+00:00</published><updated>2026-12-18T09:00:00+00:00</updated>
<media:group><media:description>Agents in production</media:description></media:group></entry>
</feed>"""

ANTHROPIC_LIKE = """
<article class="featured"><a href="/conjectures"><h2>Introducing Claude Conjectures</h2><p>Open catalog.</p></a></article>
<article><header><a href="/news/announcements">Announcements</a><time>Dec 10, 2026</time></header>
<a href="/news/risk-report-updates"><h3>Risk report update</h3></a></article>
<ul>
<li><a class="t" href="/conjectures"><span><h3>Introducing Claude Conjectures</h3></span></a>
<a href="/conjectures"><p>Open catalog of candidate discoveries.</p></a>
<a href="/news/announcements">Announcements</a><time>Dec 17, 2026</time>
<div><h3>Introducing Claude Conjectures</h3></div></li>
<li><a href="/news/arm"><h3>Model Hardware Standard with Arm</h3></a><p>Arm.</p><time>Dec 16, 2026</time></li>
</ul>"""

MISTRAL_LIKE = """
<a href="/news/mistral-5/" class="suggestion">Mistral 5. Nano and Flash</a>
<div data-title="x"><a href="/news/mistral-5/" class="flex lg:group-data-[x=&quot;true&quot;]/post:flex-row [&>svg]:w-4">
<img src="data:image/png;base64,AAAA"><div><p>Research</p><h2>Mistral 5. Nano and Flash</h2></div>
<footer><p>December 17, 2026</p><p>By Mistral</p></footer></a></div>"""

RELEASEBOT = (
    'x={id:1,slug:"2.1.349-24840",release_details:{is_release:true,release_name:"2.1.349",'
    'release_number:"2.1.349",release_summary:"Claude Code adds opt-in MCP event subscriptions.",'
    'release_deep_source:null},created_at:"2026-12-17T07:17:45.841214+00:00",release_date:null,'
    'release_content:"- Added \\"things\\"",product:{id:9,slug:"claude-code",vendor:{id:470,slug:"anthropic",'
    'display_name:"Anthropic"},display_name:"Claude Code"},source:{id:1}},'
    '{id:2,slug:"talk-instead-of-type-19619",release_details:{is_release:false,release_name:"Talk instead of type",'
    'release_number:null,release_summary:"Claude adds beta Quick write.",release_deep_source:"https://claude.com/x"},'
    'created_at:"2026-12-18T07:07:18+00:00",release_date:"2026-12-17T00:00:00",release_content:"",'
    'product:{id:3,slug:"claude",vendor:{id:470,slug:"anthropic",display_name:"Anthropic"},display_name:"Claude"},source:{id:2}}'
)


class DateTests(unittest.TestCase):
    def test_formats(self):
        utc = timezone.utc
        self.assertEqual(parsers.parse_date("Thu, 17 Dec 2026 18:30:00 GMT"),
                         datetime(2026, 12, 17, 18, 30, tzinfo=utc))
        self.assertEqual(parsers.parse_date("2026-12-18T05:00:13.155Z"),
                         datetime(2026, 12, 18, 5, 0, 13, tzinfo=utc))
        self.assertEqual(parsers.parse_date("2026-12-17"), datetime(2026, 12, 17, tzinfo=utc))
        self.assertEqual(parsers.parse_date("Dec 17, 2026"), datetime(2026, 12, 17, tzinfo=utc))
        self.assertEqual(parsers.parse_date("December 17, 2026"), datetime(2026, 12, 17, tzinfo=utc))
        d = parsers.parse_date("2026-12-17T09:00:06-07:00")
        self.assertEqual(d.astimezone(utc).hour, 16)
        self.assertIsNone(parsers.parse_date("soon"))
        self.assertIsNone(parsers.parse_date(""))

    def test_clean_text(self):
        self.assertEqual(parsers.clean_text("<p>a &amp; <b>b</b></p>"), "a & b")
        self.assertTrue(parsers.clean_text("word " * 100, 20).endswith("…"))


class FeedTests(unittest.TestCase):
    def test_rss(self):
        items = parsers.parse_feed(RSS)
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]["title"], "Amazon Bedrock adds new model")
        self.assertEqual(items[0]["summary"], "Now with agents.")
        self.assertEqual(items[0]["published"].day, 17)
        self.assertIsNone(items[1]["published"])

    def test_atom_and_youtube(self):
        items = parsers.parse_feed(ATOM)
        self.assertEqual(items[0]["url"], "https://github.com/anthropics/claude-code/releases/tag/v2.1.349")
        self.assertIn("MCP event subscriptions", items[0]["summary"])
        # published wins over updated
        self.assertEqual(items[1]["published"].hour, 8)
        self.assertEqual(items[1]["summary"], "Agents in production")


class HtmlListTests(unittest.TestCase):
    def test_anthropic_layout_takes_the_cards_own_date(self):
        items = parsers.parse_html_list(ANTHROPIC_LIKE, r"^/(news|conjectures)/?[\w\-]*$",
                                        "https://www.anthropic.com")
        by_url = {i["url"]: i for i in items}
        conj = by_url["https://www.anthropic.com/conjectures"]
        self.assertEqual(conj["published"].date().isoformat(), "2026-12-17")
        self.assertEqual(conj["title"], "Introducing Claude Conjectures")
        self.assertEqual(by_url["https://www.anthropic.com/news/arm"]["published"].day, 16)
        self.assertNotIn("https://www.anthropic.com/news/announcements", by_url)

    def test_mistral_layout_with_gt_in_class(self):
        items = parsers.parse_html_list(MISTRAL_LIKE, r"^/news/[\w\-]+/?$", "https://mistral.ai")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["title"], "Mistral 5. Nano and Flash")
        self.assertEqual(items[0]["published"].date().isoformat(), "2026-12-17")
        self.assertEqual(items[0]["url"], "https://mistral.ai/news/mistral-5/")


class OtherParserTests(unittest.TestCase):
    def test_releasebot(self):
        items = parsers.parse_releasebot(RELEASEBOT)
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]["title"], "Claude Code 2.1.349")
        self.assertIn("MCP event subscriptions", items[0]["summary"])
        self.assertEqual(items[0]["url"], "https://releasebot.io/updates/anthropic#2.1.349-24840")
        self.assertEqual(items[1]["title"], "Claude Talk instead of type")
        self.assertEqual(items[1]["url"], "https://claude.com/x")
        self.assertEqual(items[1]["published"].hour, 7)

    def test_hf_api(self):
        text = ('{"allBlogs":[{"slug":"nemotron-decide-handoff","title":"Fine-Tuning Nemotron for Model Handoff",'
                '"publishedAt":"2026-12-17T22:51:03.854Z","url":"/blog/nvidia/nemotron-decide-handoff"}],'
                '"communityBlogPosts":[]}')
        items = parsers.parse_hf_api(text)
        self.assertEqual(items[0]["url"], "https://huggingface.co/blog/nvidia/nemotron-decide-handoff")
        self.assertEqual(items[0]["published"].hour, 22)

    def test_perplexity(self):
        text = ('"publishedAt":"2026-12-17","slug":"introducing-perplexity-for-engineering",'
                '"summary":"A coding agent that \\"switches\\" models.","title":"Introducing Perplexity for Engineering"},'
                '"x":{"publishedAt":"2026-12-17","slug":"introducing-perplexity-for-engineering",'
                '"summary":"dup","title":"dup"}')
        items = parsers.parse_perplexity(text)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["title"], "Introducing Perplexity for Engineering")
        self.assertIn('"switches"', items[0]["summary"])

    def test_aie_catalog(self):
        text = ("<url><loc>https://ai.engineer/talks/hD9-V56FNRI-ai-agents-are-just-distributed-systems-now</loc></url>"
                "<url><loc>https://ai.engineer/speakers/x</loc></url>")
        items = parsers.parse_aie_catalog(text)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["url"], "https://www.youtube.com/watch?v=hD9-V56FNRI")
        self.assertEqual(items[0]["slug"], "ai-agents-are-just-distributed-systems-now")

    def test_github_repos(self):
        text = ('[{"name":"rattle","full_name":"anthropics/rattle","html_url":"https://github.com/anthropics/rattle",'
                '"description":null,"fork":false,"private":false,"created_at":"2026-12-17T15:10:54Z"},'
                '{"name":"via-align","full_name":"anthropics/via-align","html_url":"https://github.com/anthropics/via-align",'
                '"description":"Fast search &amp; alignment of protein structures.","fork":false,"created_at":"2026-12-14T20:02:35Z"},'
                '{"name":"x","full_name":"anthropics/x","html_url":"https://github.com/anthropics/x",'
                '"description":"a fork","fork":true,"created_at":"2026-12-17T10:00:00Z"}]')
        items = parsers.parse_github_repos(text)
        self.assertEqual([i["url"] for i in items],
                         ["https://github.com/anthropics/rattle", "https://github.com/anthropics/via-align"])
        self.assertEqual(items[0]["title"], "New open-source repo: anthropics/rattle")
        self.assertEqual(items[0]["summary"], "")
        self.assertEqual(items[0]["published"].hour, 15)
        self.assertEqual(items[1]["summary"], "Fast search & alignment of protein structures.")


if __name__ == "__main__":
    unittest.main()
