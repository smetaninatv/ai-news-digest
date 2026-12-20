"""Source list for the daily AI digest.

Each source has a section (where its items go in the email), a kind (which
parser reads it) and a URL. Optional `keywords` keep only items whose title or
summary mentions one of them (case-insensitive), for broad feeds like AWS
What's New or the GitHub blog.
"""

ANTHROPIC = "Anthropic"
AWS = "AWS"
MICROSOFT = "Microsoft"
DEV = "Dev & architecture"
OTHER = "Other AI news"

SECTIONS = [ANTHROPIC, AWS, MICROSOFT, DEV, OTHER]

AWS_KEYWORDS = [
    "bedrock", "sagemaker", "amazon q", "agentcore", "nova", "trainium",
    "inferentia", "kiro", "generative ai", "genai", " ai ", "ai-", "agent",
    "llm", "model", "machine learning", "claude", "anthropic", "mcp",
]
MS_KEYWORDS = [
    "ai", "copilot", "foundry", "openai", "agent", "model", "llm", "mcp",
    "semantic kernel", "autogen", "claude", "anthropic",
]
GITHUB_KEYWORDS = ["copilot", "ai", "agent", "model", "mcp", "claude", "llm"]


def gnews(query):
    """Google News search feed. {days} is filled in by the collector from --days."""
    from urllib.parse import quote_plus
    q = quote_plus(query) + "+when:{days}d"
    return "https://news.google.com/rss/search?q=%s&hl=en-US&gl=US&ceid=US:en" % q


def youtube(channel_id):
    return "https://www.youtube.com/feeds/videos.xml?channel_id=" + channel_id


SOURCES = [
    # --- Anthropic ---
    dict(name="Anthropic News", section=ANTHROPIC, kind="html_list",
         url="https://www.anthropic.com/news",
         link_re=r"^/(news|conjectures|research|institute)/?[\w\-]*$", base="https://www.anthropic.com"),
    dict(name="Anthropic Engineering", section=ANTHROPIC, kind="html_list",
         url="https://www.anthropic.com/engineering",
         link_re=r"^/(engineering|research)/[\w\-]+$", base="https://www.anthropic.com"),
    dict(name="Releasebot (Anthropic)", section=ANTHROPIC, kind="releasebot",
         url="https://releasebot.io/updates/anthropic"),
    dict(name="Claude Code releases", section=ANTHROPIC, kind="feed", title_prefix="Claude Code ",
         url="https://github.com/anthropics/claude-code/releases.atom"),
    # New open-source projects (e.g. Rattle/AnTT) are announced as repos, not blog posts.
    dict(name="Anthropic GitHub (new repos)", section=ANTHROPIC, kind="github_repos",
         url="https://api.github.com/orgs/anthropics/repos?sort=created&direction=desc&per_page=30"),
    dict(name="Anthropic (YouTube)", section=ANTHROPIC, kind="feed", video=True,
         url=youtube("UCrDwWp7EBBv4NwvScIpBDOA")),
    dict(name="Google News: Anthropic", section=ANTHROPIC, kind="feed", max_items=12,
         url=gnews("Anthropic OR \"Claude AI\" OR \"Claude Code\"")),

    # --- AWS ---
    dict(name="AWS News Blog", section=AWS, kind="feed", keywords=AWS_KEYWORDS,
         url="https://aws.amazon.com/blogs/aws/feed/"),
    dict(name="AWS ML Blog", section=AWS, kind="feed",
         url="https://aws.amazon.com/blogs/machine-learning/feed/"),
    dict(name="AWS What's New", section=AWS, kind="feed", keywords=AWS_KEYWORDS,
         url="https://aws.amazon.com/about-aws/whats-new/recent/feed/"),
    dict(name="Google News: AWS AI", section=AWS, kind="feed", max_items=8,
         url=gnews("\"Amazon Bedrock\" OR \"AWS AI\" OR AgentCore OR \"Amazon Nova\"")),

    # --- Microsoft ---
    dict(name="Microsoft Foundry Blog", section=MICROSOFT, kind="feed",
         url="https://devblogs.microsoft.com/foundry/feed/"),
    dict(name="Microsoft Source (AI)", section=MICROSOFT, kind="feed", keywords=MS_KEYWORDS,
         url="https://news.microsoft.com/source/feed/"),
    dict(name="GitHub Blog", section=MICROSOFT, kind="feed", keywords=GITHUB_KEYWORDS,
         url="https://github.blog/feed/"),
    dict(name="GitHub Changelog", section=MICROSOFT, kind="feed", keywords=GITHUB_KEYWORDS,
         url="https://github.blog/changelog/feed/"),
    dict(name="Microsoft Developer (YouTube)", section=MICROSOFT, kind="feed", video=True,
         keywords=MS_KEYWORDS, url=youtube("UCsMica-v34Irf9KVTh6xx-g")),
    dict(name="Google News: Microsoft AI", section=MICROSOFT, kind="feed", max_items=8,
         url=gnews("\"Microsoft AI\" OR \"GitHub Copilot\" OR \"Azure AI Foundry\" OR \"Microsoft Foundry\"")),

    # --- Dev & architecture ---
    dict(name="Hugging Face Blog", section=DEV, kind="hf_api",
         url="https://huggingface.co/api/blog?limit=50"),
    dict(name="LangChain Blog", section=DEV, kind="feed", max_items=4,
         url="https://www.langchain.com/blog/rss.xml"),
    dict(name="Latent Space", section=DEV, kind="feed",
         url="https://www.latent.space/feed"),
    dict(name="Perplexity Blog", section=DEV, kind="perplexity",
         url="https://www.perplexity.ai/hub/blog"),
    dict(name="Hamel Husain (evals)", section=DEV, kind="feed",
         url="https://hamel.dev/index.xml"),
    # Bare "Perplexity"/"Cursor" matched game guides; keep every term AI-specific.
    dict(name="Google News: dev tools", section=DEV, kind="feed", max_items=8,
         url=gnews("\"coding agent\" OR \"AI coding\" OR \"LLM evals\" OR \"AI evals\" "
                   "OR \"Cursor AI\" OR LangChain OR \"Perplexity AI\"")),
    dict(name="AI Engineer (YouTube)", section=DEV, kind="feed", video=True,
         url=youtube("UCLKPca3kwwd-B59HNr-_lvA")),
    # Hands-on creator channels (Claude Code, agents, evals walkthroughs).
    dict(name="Nate Herk (YouTube)", section=DEV, kind="feed", video=True,
         url=youtube("UC2ojq-nuP8ceeHqiroeKhBA")),
    dict(name="IndyDevDan (YouTube)", section=DEV, kind="feed", video=True,
         url=youtube("UC_x36zCEGilGpB1m-V4gmjg")),
    dict(name="Cole Medin (YouTube)", section=DEV, kind="feed", video=True,
         url=youtube("UCMwVTLZIRRUyyVrkjDpn4pA")),
    dict(name="AI Jason (YouTube)", section=DEV, kind="feed", video=True,
         url=youtube("UCrXSVX9a1mj8l0CMLwKgMVw")),
    dict(name="LangChain (YouTube)", section=DEV, kind="feed", video=True,
         url=youtube("UCC-lyoTfSrcJzA1ab3APAgw")),
    dict(name="AI Engineer talk catalog", section=DEV, kind="aie_catalog",
         url="https://ai.engineer/sitemap.xml"),

    # --- Other AI news ---
    dict(name="The Neuron", section=OTHER, kind="feed",
         url="https://www.theneuron.ai/feed/"),
    dict(name="Google AI Blog", section=OTHER, kind="feed",
         url="https://blog.google/technology/ai/rss/"),
    dict(name="Google Developers Blog", section=OTHER, kind="feed", keywords=["ai", "gemini", "gemma", "model", "agent"],
         url="https://developers.googleblog.com/feeds/posts/default"),
    dict(name="OpenAI News", section=OTHER, kind="feed",
         url="https://openai.com/news/rss.xml"),
    dict(name="Mistral News", section=OTHER, kind="html_list",
         url="https://mistral.ai/news", link_re=r"^/news/[\w\-]+/?$", base="https://mistral.ai"),
    dict(name="Thinking Machines News", section=OTHER, kind="html_list",
         url="https://thinkingmachines.ai/news/", link_re=r"^/(news|blog)/[\w\-]+/?$",
         base="https://thinkingmachines.ai"),
    dict(name="Google News: AI launches", section=OTHER, kind="feed", max_items=10,
         url=gnews("AI model launch OR \"open-weight\" OR \"AI agent\" launch")),
]

# Topics used to rank evergreen talk picks from the AI Engineer catalog.
# Architecture words weigh more: the owner wants dev/architect material.
TALK_KEYWORDS = {
    "distributed": 3, "architecture": 3, "systems": 2, "system": 2, "infrastructure": 2,
    "reliability": 2, "durable": 2, "orchestration": 2, "scaling": 1, "production": 1,
    "agents": 2, "agent": 2, "agentic": 1, "harness": 2, "mcp": 2, "claude": 2,
    "evals": 1, "context": 1, "memory": 1, "multi": 1, "workflows": 1,
}
