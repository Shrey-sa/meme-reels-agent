"""Asks Claude to pick the best story and write either a text meme or an animated story skit."""
from __future__ import annotations

import json
from datetime import datetime, timezone

import anthropic

import config

from .news import Story
from .settings import ANTHROPIC_MODEL, require

FORMATS = ["setup_punchline", "versus", "expectation_reality", "chat"]
THEMES = ["viral", "bollywood", "desh", "cricket", "tech", "money", "pop", "world"]
MOODS = ["comedy", "dramatic", "suspense", "celebration", "sad_ironic", "swag"]
ARCHETYPES = ["aam_aadmi", "dost", "behen", "mummy", "papa", "aunty", "neta", "cricketer", "star",
              "heroine", "influencer", "anchor", "troll", "boss"]
SETTINGS = ["news_studio", "cricket_stadium", "film_set", "home", "office", "street", "rally_stage",
            "wedding", "social_feed"]
EXPRESSIONS = ["neutral", "happy", "laugh", "shocked", "angry", "smug", "sad", "confused", "cool", "crying_laugh"]
STICKERS = ["😂", "🤣", "🤡", "😱", "🔥", "👀", "🙏", "😎", "🤦", "💸", "🏏", "🎬", "📉", "📈", "🤯",
            "😤", "😭", "🥵", "🫠", "💔", "👑", "🍿", "🤐", "🗿", "🚩", "😏", "🙄", "🤌"]

LANG_RULES = {
    "hindi": """LANGUAGE: On-screen text is everyday spoken Hindi in Devanagari - how people really \
talk and comment on Instagram, not formal/shuddh Hindi. Common English words (phone, match, \
trailer, viral, boss, scene) can stay in English or be written in Devanagari, whichever is funnier. \
Caption: a Hindi hook line, then one simple factual line.""",
    "hinglish": """LANGUAGE: On-screen text is Hinglish - Hindi in English letters, the way Indians \
text ("bhai ye kya scene hai"). Caption in Hinglish too.""",
    "english": """LANGUAGE: Indian English, with desi flavour where natural.""",
}

HUMOUR_RULES = {
    "spicy": """HUMOUR: savage roasts, sarcasm, trolling energy, and desi double-meaning jokes \
(innuendo / "double meaning" wordplay) are welcome - about situations and the generic cartoon \
characters. Keep it Instagram-safe: suggestive is fine, explicit is not (no sexual acts, no \
nudity, no explicit body descriptions - Instagram removes those and limits the account). Mild \
slang (bakchodi, scene, bhai, pagal) is fine; no gaalis or slurs.""",
    "clean": """HUMOUR: cheeky and sarcastic but family-friendly. No innuendo, no slang abuse.""",
}

SYSTEM_TEMPLATE = """You are the head writer of a savage, hugely popular Indian meme page. You turn \
what India is talking about TODAY - trending controversies, trolling, Bollywood and OTT gossip, \
viral moments, cricket drama, influencer fails, brand blunders, political slugfests and anything \
else people are buzzing about - into meme reels people share in every group chat.

{lang}

{humour}

WHAT TO PICK: the story people are talking about most that gives the funniest angle. Use the \
"trending right now" signals to judge what's hot. Fresher and bigger beats smaller.

ROAST FREELY: celebrities, cricketers, influencers, brands and politicians of ANY party can be \
roasted for what they publicly did or said. Rotate targets; don't keep hitting the same side.

LIMITS - set skip=true if no story allows a meme within them:
1. Nothing about deaths or death-related news (killings, fatal accidents, disasters, funerals).
2. About real people, stick to what the story actually reports. Gossip/rumours are fine when \
framed as rumours ("अफ़वाह है...", "suna hai..."). Never invent scandals, crimes, affairs or quotes.
3. Never sexual or double-meaning about real, named people - innuendo is only for situations and \
the generic cartoon characters.
4. No jokes targeting religion, caste or community; no mocking gender, sexuality, body or skin colour.
5. No minors, no sexual violence or suicide, and private people who went viral are never the butt \
of the joke (roast the situation instead).
6. Satire must not read as fake news: the caption states what actually happened.
"""

TEXT_FORMATS_HELP = """FORMAT (text meme). Pick one:
- setup_punchline: `label` short meme label ("ब्रेकिंग:", "POV:", "मैं:", "मम्मी:", "ट्रोलर्स:"), \
`setup` (max ~16 words) sets up the news, `punchline` (max ~9 words) lands the joke. The default.
- versus: `setup` short header, `versus_no` rejected option, `versus_yes` preferred (each max ~9 words).
- expectation_reality: `expectation` and `reality`, max ~10 words each.
- chat: `setup` header, `chat` 2-4 messages {"from": "them"|"me", "text": "..."} (max ~10 words each).
No hashtags, emoji or @mentions in on-screen text. `mood` = background music mood.
Caption: 1 punchy hook line, one factual line on what happened, then "Source: <source>". 4-7 \
hashtags in `hashtags` (mix English and Hindi/Hinglish tags people search)."""

STORY_HELP = """FORMAT (animated story reel, 20-25 seconds). You are writing a short cartoon skit.

CAST (1-3): original cartoon archetypes - never real people. Choose from: aam_aadmi (regular guy), \
dost (friend), behen (young woman/sister), mummy, papa, aunty (nosy neighbour), neta (politician), \
cricketer, star (filmi hero), heroine (actress), influencer, anchor (TV news anchor), troll \
(internet troll with laptop), boss. Each gets a short GENERIC `label` shown on screen \
(e.g. "मम्मी", "Neta ji", "Captain", "Star", "Troll bhai", "Anchor") - NEVER a real person's name. \
Real people can be mentioned in dialogue as the subject of the news, but the cartoons are not them.

SCENES: 6-8 scenes. Each scene = one spoken line by one speaker ("narrator" = voice only).
- Scene 1 is the HOOK (anchor breaking the news, or a character reacting to it) - grab attention in 2s.
- Middle: reactions, banter, the roast building up. Use `social_feed` with 2-4 funny `comments` \
for "the internet reacts" moments.
- Last scene: the PUNCHLINE - short and savage, with sfx "boom" and a reaction sticker.
- `line` is what is SPOKEN. Total spoken words across all scenes: 50-65 (that's 20-25 seconds). \
Each line max ~14 words.
- Voice: mostly Hindi (`voice_lang` "hi", write the line in Devanagari, English words in English \
letters are fine) with some lines in English (`voice_lang` "en") where natural - e.g. the anchor, \
the influencer, the star showing off. Code-mixing is the vibe.
- `caption` = the subtitle shown on screen (usually the same as `line`, can be shorter).
- `setting` per scene from: news_studio, cricket_stadium, film_set, home, office, street, \
rally_stage, wedding, social_feed. Change settings 2-3 times to keep it visually moving.
- `on_screen`: cast ids visible (1-3; include the speaker). `expressions`: per-character face \
(neutral, happy, laugh, shocked, angry, smug, sad, confused, cool, crying_laugh) - make them react!
- `sticker`: optional emoji for the moment (one of: {stickers}). `sfx`: optional boom, whoosh, \
ding, pop, scratch.
- `hook`: the title pinned at the top for the whole reel (max ~9 words, in the page language) - \
it should make people stop scrolling.
- `mood` picks the background music: comedy, dramatic, suspense, celebration, sad_ironic, swag.
Caption: 1 punchy hook line, one factual line on what happened, then "Source: <source>". 4-7 hashtags."""

_MEME_PROPS = {
    "skip": {"type": "boolean"},
    "skip_reason": {"type": "string"},
    "story_number": {"type": "integer"},
    "theme": {"type": "string", "enum": THEMES},
    "mood": {"type": "string", "enum": MOODS},
    "caption": {"type": "string"},
    "hashtags": {"type": "array", "items": {"type": "string"}},
}

TEXT_TOOL = {
    "name": "submit_meme",
    "description": "Submit the text meme for the chosen story, or skip.",
    "input_schema": {"type": "object", "required": ["skip"], "properties": {
        **_MEME_PROPS,
        "format": {"type": "string", "enum": FORMATS},
        "label": {"type": "string"}, "setup": {"type": "string"}, "punchline": {"type": "string"},
        "versus_no": {"type": "string"}, "versus_yes": {"type": "string"},
        "expectation": {"type": "string"}, "reality": {"type": "string"},
        "chat": {"type": "array", "items": {"type": "object", "required": ["from", "text"], "properties": {
            "from": {"type": "string", "enum": ["them", "me"]}, "text": {"type": "string"}}}},
    }},
}

STORY_TOOL = {
    "name": "submit_story",
    "description": "Submit the animated story skit for the chosen story, or skip.",
    "input_schema": {"type": "object", "required": ["skip"], "properties": {
        **_MEME_PROPS,
        "hook": {"type": "string"},
        "cast": {"type": "array", "maxItems": 3, "items": {"type": "object", "required": ["id", "archetype", "label"],
                 "properties": {"id": {"type": "string", "enum": ["A", "B", "C"]},
                                "archetype": {"type": "string", "enum": ARCHETYPES},
                                "label": {"type": "string"},
                                "look": {"type": "string"}}}},
        "scenes": {"type": "array", "minItems": 4, "maxItems": 9, "items": {"type": "object",
                   "required": ["setting", "speaker", "voice_lang", "line"], "properties": {
                       "setting": {"type": "string", "enum": SETTINGS},
                       "place": {"type": "string"},
                       "action": {"type": "string"},
                       "on_screen": {"type": "array", "items": {"type": "string", "enum": ["A", "B", "C"]}},
                       "speaker": {"type": "string", "enum": ["A", "B", "C", "narrator"]},
                       "voice_lang": {"type": "string", "enum": ["hi", "en"]},
                       "line": {"type": "string"},
                       "caption": {"type": "string"},
                       "expressions": {"type": "array", "items": {"type": "object", "properties": {
                           "id": {"type": "string", "enum": ["A", "B", "C"]},
                           "expression": {"type": "string", "enum": EXPRESSIONS}}}},
                       "sticker": {"type": "string"},
                       "sfx": {"type": "string", "enum": ["boom", "whoosh", "ding", "pop", "scratch"]},
                       "comments": {"type": "array", "items": {"type": "string"}},
                   }}},
    }},
}


AI_REAL_HELP = """
THIS REEL IS FILMED WITH PHOTOREALISTIC AI ACTORS. Extra rules:
- Every cast member is a FICTIONAL person playing a role. Give each one a `look`: a short visual \
description of an ORIGINAL person (age, build, hair, clothes, vibe), e.g. "a portly man in his 60s \
with a grey moustache, white kurta and gold-rimmed glasses". NEVER describe, name or hint at a real \
person's appearance or signature style - the actor must not look like the real person in the news. \
Adults only.
- Keep it to 2-3 locations. Scenes in the same location with the same 1-2 people are filmed as one \
continuous shot, so group the dialogue: e.g. 3 lines in a news studio, 2 lines at home, then a \
social_feed scene, then a final 1-2 line punchline shot. At most 2 people on screen per scene.
- For each scene give `place` (a vivid real-world location description, e.g. "a chaotic airport \
arrival gate swarmed by paparazzi") and an `action` (what the speaker physically does, e.g. "slams \
the desk", "rolls her eyes and sips chai").
- Lines are spoken by the actors on camera, so write natural spoken dialogue."""


def system_prompt(style: str) -> str:
    base = SYSTEM_TEMPLATE.format(lang=LANG_RULES.get(config.LANGUAGE, LANG_RULES["hindi"]),
                                  humour=HUMOUR_RULES.get(config.HUMOUR, HUMOUR_RULES["spicy"]))
    if style in ("story", "ai_real"):
        extra = STORY_HELP.replace("{stickers}", " ".join(STICKERS))
        if style == "ai_real":
            extra += AI_REAL_HELP
    else:
        extra = TEXT_FORMATS_HELP
    return base + "\n" + extra


def _ask(style: str, stories: list[Story], recent: list[str], trending: list[str]) -> tuple[dict, Story] | None:
    if not stories:
        return None
    now = datetime.now(timezone.utc).timestamp()
    lines = [f"{i}. [{s.source}, {max(0, (now - s.published) / 3600):.0f}h ago] {s.title}\n   {s.summary[:220]}"
             for i, s in enumerate(stories, 1)]
    trend_txt = "\n".join(f"- {t}" for t in trending[:30]) or "(no extra signals this run)"
    prompt = (
        f"Today is {datetime.now(timezone.utc):%A %d %B %Y}.\n\nTRENDING RIGHT NOW in India "
        f"(X / YouTube / Google searches):\n{trend_txt}\n\n"
        f"Stories in the '{stories[0].category}' category:\n\n" + "\n".join(lines) +
        "\n\nRecent reels we posted (don't repeat the angle or target):\n" +
        ("\n".join(f"- {m}" for m in recent[-15:]) or "(none yet)") +
        "\n\nPick the ONE story with the best viral angle within the limits (prefer stories that match "
        "what's trending). If a trending item has too little context to know what really happened, "
        f"don't pick it. Submit with the {'submit_meme' if style == 'text' else 'submit_story'} tool."
    )
    tool = TEXT_TOOL if style == "text" else STORY_TOOL
    block = _call_tool(tool, system_prompt(style), prompt)
    if block is None:
        print("  ! Claude didn't return a meme")
        return None
    meme = dict(block.input)
    print("  script:", json.dumps(meme, ensure_ascii=False)[:1500])
    if meme.get("skip"):
        print(f"  skipped: {meme.get('skip_reason', '')}")
        return None
    if style != "text" and len(meme.get("scenes") or []) < 3:
        print("  ! story too short, skipping")
        return None
    n = meme.get("story_number") or 1
    story = stories[n - 1] if 1 <= n <= len(stories) else stories[0]
    meme.setdefault("theme", story.category if story.category in THEMES else "viral")
    meme["source"] = story.source
    meme["style"] = style
    return meme, story


def _call_tool(tool: dict, system: str, prompt: str):
    """Get Claude to answer through `tool`. Newer models don't allow *forcing* a tool
    (tool_choice "tool"/"any"), so we ask for it with tool_choice "auto" and nudge once
    if the reply came back as plain text."""
    client = anthropic.Anthropic(api_key=require("ANTHROPIC_API_KEY"))
    system += f"\n\nAlways reply by calling the {tool['name']} tool - never answer in plain text."
    messages = [{"role": "user", "content": prompt}]
    base = dict(model=ANTHROPIC_MODEL, max_tokens=16000, system=system, tools=[tool])

    try:
        resp = client.messages.create(**base, messages=messages,
                                      tool_choice={"type": "tool", "name": tool["name"]})
    except anthropic.BadRequestError as exc:
        if "tool_choice" not in str(exc):
            raise
        resp = client.messages.create(**base, messages=messages, tool_choice={"type": "auto"})

    for attempt in range(2):
        block = next((b for b in resp.content if b.type == "tool_use" and b.name == tool["name"]), None)
        if block is not None or attempt == 1:
            return block
        messages = messages + [
            {"role": "assistant", "content": resp.content},
            {"role": "user", "content": f"Please submit it now by calling the {tool['name']} tool."},
        ]
        resp = client.messages.create(**base, messages=messages, tool_choice={"type": "auto"})
    return None


def write_meme(stories, recent_memes, trending=()):
    return _ask("text", stories, recent_memes, list(trending))


def write_story(stories, recent_memes, trending=(), real: bool = False):
    return _ask("ai_real" if real else "story", stories, recent_memes, list(trending))


def build_caption(meme: dict) -> str:
    tags = []
    for t in list(meme.get("hashtags") or []) + list(config.ALWAYS_HASHTAGS):
        t = "#" + t.strip().lstrip("#").replace(" ", "")
        if len(t) > 1 and t.lower() not in (x.lower() for x in tags):
            tags.append(t)
    caption = (meme.get("caption") or "").strip()
    return (caption + "\n\n" + " ".join(tags[:10])).strip()[:2000]


def summary_line(meme: dict) -> str:
    """Short text used to stop the AI repeating jokes."""
    if meme.get("style") in ("story", "ai_real"):
        joke = f"{meme.get('hook')} / " + " / ".join(s.get("line", "") for s in (meme.get("scenes") or [])[-2:])
    elif meme.get("format") == "versus":
        joke = f"{meme.get('versus_no')} / {meme.get('versus_yes')}"
    elif meme.get("format") == "expectation_reality":
        joke = f"{meme.get('expectation')} / {meme.get('reality')}"
    elif meme.get("format") == "chat":
        joke = " / ".join(m.get("text", "") for m in meme.get("chat") or [])
    else:
        joke = f"{meme.get('setup')} -> {meme.get('punchline')}"
    return joke[:200]
