"""
User-editable settings for the meme reels agent.

Secrets (API keys, tokens) do NOT go here. They come from environment
variables / GitHub Secrets. See README.md.
"""
from urllib.parse import quote_plus

# ---------------------------------------------------------------------------
# Your account
# ---------------------------------------------------------------------------
# Shown as a small watermark on every reel. Can also be set with the
# IG_HANDLE environment variable (that wins if both are set).
IG_HANDLE = "@yourhandle"

# Hashtags always added to the caption, on top of the ones the AI picks.
ALWAYS_HASHTAGS = ["#desimemes", "#hindimemes", "#trending"]

# Set True to mark posts with Instagram's "AI info" label.
LABEL_AS_AI_GENERATED = False

# ---------------------------------------------------------------------------
# Language of the on-screen text
# ---------------------------------------------------------------------------
#   "hindi"    -> Devanagari script (हिंदी), everyday spoken Hindi
#   "hinglish" -> Hindi written in English letters ("bhai ye kya scene hai")
#   "english"
LANGUAGE = "hindi"

# ---------------------------------------------------------------------------
# What to make memes about
# ---------------------------------------------------------------------------
# One category per reel, used in this order and then repeated. Repeating a
# category gives it more reels: this list = 6 reels/day ->
# 2 viral/trolling, 2 Bollywood gossip, 1 India news, 1 cricket.
CATEGORIES = ["viral", "bollywood", "desh", "viral", "bollywood", "cricket"]


def google_news_search(query: str, lang: str = "en") -> str:
    """Google News search as an RSS feed, India edition. `when:1d` = last 24h."""
    hl, ceid = ("hi", "IN:hi") if lang == "hi" else ("en-IN", "IN:en")
    return f"https://news.google.com/rss/search?q={quote_plus(query)}&hl={hl}&gl=IN&ceid={ceid}"


def google_news_topic(topic: str, lang: str = "en") -> str:
    hl, ceid = ("hi", "IN:hi") if lang == "hi" else ("en-IN", "IN:en")
    return f"https://news.google.com/rss/headlines/section/topic/{topic}?hl={hl}&gl=IN&ceid={ceid}"


# RSS feeds per category. Add or remove freely; any RSS/Atom feed works.
FEEDS = {
    # Trending searches, viral moments, people getting trolled online
    "viral": [
        "https://trends.google.com/trending/rss?geo=IN",
        "https://feeds.feedburner.com/ndtvnews-trending-news",
        google_news_search("trolled OR netizens OR \"viral video\" OR \"internet reacts\" when:1d"),
        google_news_search("ट्रोल OR वायरल OR यूजर्स when:1d", "hi"),
    ],
    # Bollywood / OTT / celebrity gossip and controversies
    "bollywood": [
        "https://www.bollywoodhungama.com/rss/news.xml",
        google_news_topic("ENTERTAINMENT"),
        google_news_topic("ENTERTAINMENT", "hi"),
        google_news_search("bollywood (controversy OR slammed OR trolled OR rumours OR reacts) when:2d"),
    ],
    # National news, political slugfests, public controversies
    "desh": [
        google_news_topic("NATION"),
        "https://feeds.feedburner.com/ndtvnews-india-news",
        "https://feeds.feedburner.com/ndtvkhabar-latest",
        google_news_search("(controversy OR row OR slams OR jibe OR backlash) India when:1d"),
    ],
    "cricket": [
        "https://feeds.feedburner.com/ndtvsports-cricket",
        google_news_search("cricket India when:1d"),
        google_news_search("क्रिकेट when:1d", "hi"),
    ],
    # Extra categories you can add to CATEGORIES if you like
    "tech": [google_news_topic("TECHNOLOGY"), google_news_search("startup OR app OR AI India when:1d")],
    "money": [google_news_topic("BUSINESS"), google_news_search("price hike OR Sensex OR salary India when:1d")],
}

# Only use stories published within this many hours.
MAX_STORY_AGE_HOURS = 36

# ---------------------------------------------------------------------------
# Story filter: headlines containing any of these are never used.
# Deaths and death-related news are always skipped. The few extra groups
# below protect the account from takedowns and legal trouble (sexual
# violence, suicide, minors, communal/caste flashpoints).
# ---------------------------------------------------------------------------
BLOCKED_WORDS = [
    # death-related
    "kill", "killed", "killing", "dead", "death", "deaths", "dies", "died", "passes away",
    "passed away", "murder", "shot dead", "gunman", "stabbed to death", "encounter",
    "massacre", "genocide", "martyr", "airstrike", "missile", "bombing", "terror attack",
    "stampede", "plane crash", "earthquake", "tsunami", "cyclone", "landslide",
    "funeral", "mourn", "mourning", "obituary", "rip", "condolence", "tragedy", "tragic",
    "मौत", "मृत", "निधन", "हत्या", "मर्डर", "शहीद", "लाश", "शव", "श्रद्धांजलि", "भगदड़",
    # sexual violence, suicide
    "rape", "molest", "sexual assault", "suicide", "dowry",
    "बलात्कार", "दुष्कर्म", "छेड़छाड़", "आत्महत्या", "खुदकुशी",
    # minors
    "child", "children", "minor", "schoolgirl", "schoolboy", "नाबालिग", "बच्ची",
    # communal / caste flashpoints
    "communal", "riot", "riots", "lynching", "caste", "dalit", "hindu-muslim", "blasphemy",
    "दंगा", "दंगे", "सांप्रदायिक", "मॉब लिंचिंग",
]

# ---------------------------------------------------------------------------
# Reel styles
# ---------------------------------------------------------------------------
# Mix of reel styles (shares add up to 1):
#   ai_real - photoreal AI characters (fictional people) that actually talk,
#             made with Google Gemini. ~$1.50 per reel. Needs a Google Cloud
#             project (GCP_PROJECT + GCP_SA_KEY, free-trial credit works) or
#             a paid GEMINI_API_KEY.
#   cartoon - animated cartoon skit, free to make.
#   text    - quick text meme, free to make.
STYLE_MIX = {"ai_real": 0.5, "cartoon": 0.35, "text": 0.15}

# Humour level. "spicy" = roasts + desi double-meaning jokes (kept to
# innuendo, never about real people). "clean" = family friendly.
HUMOUR = "spicy"

# Voiceover for story reels (Hindi + Indian English, free Microsoft Edge
# voices via edge-tts). Set False for music-only reels.
VOICEOVER = True
VOICE_SPEED = 0          # % faster(+)/slower(-) for every voice
NARRATOR_GENDER = "male"
# Swap any voice, e.g. {("male", "hi"): "hi-IN-MadhurNeural"}.
VOICE_OVERRIDES = {}

# ---------------------------------------------------------------------------
# Photoreal AI characters (Google Gemini)
# ---------------------------------------------------------------------------
AI_IMAGE_MODEL = "gemini-nano-banana-2.1"     # character portraits + scene frames (AI Studio key)
AI_IMAGE_MODEL_VERTEX = "gemini-3.1-flash-image"  # same job when using Google Cloud / Vertex AI
VERTEX_LOCATION = "global"
AI_VIDEO_MODEL = "gemini-omni-1.2-flash"      # talking video clips
AI_VIDEO_RESOLUTION = "720p"                  # 360p (cheapest), 720p, 1080p
AI_MAX_SHOTS = 3                              # paid video clips per reel
AI_MAX_CLIP_SECONDS = 12
# "omni": the video model speaks the lines itself (real lip-sync; English is
#         its strongest language, Hindi works but is less tested by Google).
# "dub":  the video model acts the lines silently and our Hindi/English TTS
#         voices are laid on top (exact Hindi, lips only roughly match).
AI_SPEECH = "omni"
AI_BADGE = True               # small "AI · satire" tag on the video
# Rough prices used for the per-reel cost estimate in Telegram (USD).
AI_COST_PER_IMAGE = 0.04
AI_COST_PER_VIDEO_SECOND = 0.07

# ---------------------------------------------------------------------------
# Trending signals (optional, need keys - see README)
# ---------------------------------------------------------------------------
# YOUTUBE_API_KEY -> YouTube's "Trending in India" videos (free)
# X_BEARER_TOKEN  -> X/Twitter trends for India (X API, ~$0.01 per call)
X_TRENDS_WOEID = 23424848   # India

# ---------------------------------------------------------------------------
# AI + rendering
# ---------------------------------------------------------------------------
# Can be overridden with the ANTHROPIC_MODEL environment variable.
ANTHROPIC_MODEL = "claude-sonnet-5-5"

# Graph API version for Instagram publishing.
GRAPH_API_VERSION = "v25.0"

# Sound effects (boom, whoosh, pop...) on key moments.
PUNCHLINE_SOUND = True

# Background music volume (0-1). Music matches each story's mood:
# comedy, dramatic, suspense, celebration, sad_ironic, swag. Put royalty-free
# tracks in assets/music/<mood>/ to use them; otherwise an original loop is
# generated for the mood.
MUSIC_VOLUME = 0.4
