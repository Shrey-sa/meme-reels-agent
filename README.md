# Meme Reels Agent 🎬

An agent that turns **what India is talking about today** into **Hindi meme reels** and posts them to your Instagram. It covers trending controversies, trolling, Bollywood gossip, cricket drama, politics and whatever else is buzzing. You approve each reel from your phone.

```
 6 times a day, timed for Indian prime time
 ┌──────────────┐   ┌────────────────┐   ┌──────────────────┐   ┌──────────────────┐   ┌─────────────┐
 │ News + what's│ → │ Claude picks   │ → │ 20-25s animated  │ → │ Sent to you on   │ → │ You tap ✅   │ → posted
 │ trending on  │   │ the hottest    │   │ cartoon skit,    │   │ Telegram with    │   │ Post or ❌   │   to Instagram
 │ X, YouTube,  │   │ story & writes │   │ Hindi + English  │   │ Post / Skip      │   │ Skip         │   as a Reel
 │ Google       │   │ the script     │   │ voices + music   │   │ buttons          │   │              │
 └──────────────┘   └────────────────┘   └──────────────────┘   └──────────────────┘   └─────────────┘
```

### Three reel styles (mix set in `config.py`)
- **🤖 Photoreal AI actors (about 20–25 s, about $1.50 per reel).** Google Gemini creates a new cast of realistic **fictional** people for each story: a believable "Neta ji", "filmi star", "news anchor" or "Mummy". It puts them in the story's locations, such as a premiere red carpet, a news studio or a living room. Gemini Omni then turns each shot into a talking video with real lip-sync, and the agent adds the hook title, subtitles, "internet reacts" comment scenes, stickers, sound effects and mood music on top. These reels are automatically posted with Instagram's **AI info** label and carry a small "AI · satire" tag.
- **🎭 Cartoon story reels (20–25 s, free).** These are cartoon skits with original characters: Mummy, Papa, Neta ji, the Cricketer, the Filmi Star, the Heroine, the Influencer, the News Anchor, the Troll, the Boss, Bhai, Behen and the nosy Aunty. The characters:
  - talk with **lip-synced Hindi + Indian-English voices** (code-mixed, like real desi banter)
  - react with expressions (shocked, smug, angry, crying-laughing…) and gestures
  - appear across 9 sets: news studio, cricket stadium, film set, home, office, chai-tapri street, rally stage, shaadi, and an "internet reacts" comment section with troll comments popping in

  Each reel also gets **karaoke-style subtitles**, emoji stickers, sound effects (boom, whoosh, record scratch), camera punches, and **background music matched to the story's mood** (comedy, dramatic, suspense, celebration, sad-ironic or swag).
- **📝 Quick text memes (7–9 s).** `ब्रेकिंग: / POV: / मम्मी:` → punchline, ✗/✓ versus, उम्मीद vs हकीकत, and chat formats, now with music too.

See `examples/`. Everything is drawn from scratch, so there are no copyrighted templates or photos.

### Content
- **Topics:** trolling and viral moments, Bollywood/OTT gossip, cricket, politics (any party gets roasted), plus anything trending.
- **Humour:** savage roasts and desi double-meaning jokes. The innuendo stays about situations and the cartoon characters, and is kept suggestive rather than explicit, because Instagram removes explicit content and limits the account.
- **Always skipped:** anything death-related.
- **Also kept out, because these are what get Indian meme pages taken down or sued:**
  - invented scandals or fake quotes about real people. Rumours are fine when framed as rumours.
  - sexual jokes about real, named people
  - religion, caste and communal jokes
  - minors
  - private people who went viral
- **Real people are never drawn, generated or animated.** Both the AI actors and the cartoons are fictional people playing roles, with generic labels ("Neta ji", "Star", "Captain"); the real person is only talked about. A realistic AI version of a real celebrity or politician saying things they never said would be a deepfake. That gets accounts banned and invites legal trouble. Google's models also refuse recognisable real people.
- **Nothing posts without your tap.**

### Runs free
It runs on **GitHub Actions**, so there's no server and your computer can stay off. It posts through **Instagram's official API**, which is the safe way to automate posting.

---

## What you need (about 30–45 minutes, once)

| | What | Cost |
|---|---|---|
| 1 | Instagram **Professional** account (Business or Creator) linked to a **Facebook Page** | free |
| 2 | A **Meta developer app** (to get an Instagram API token) | free |
| 3 | A **Telegram bot** (your approval inbox) | free |
| 4 | An **Anthropic API key** (writes the memes) | pay-as-you-go, one short request per reel |
| 5 | A **GitHub** account (runs everything on a schedule) | free |
| 6 | *Optional:* **Google Cloud project or Gemini API key** (photoreal AI actors) | about $1.50 per AI reel. Google Cloud's $300 free trial covers about 180–200 AI reels |
| 7 | *Optional:* **YouTube Data API key** (YouTube Trending India) | free |
| 8 | *Optional:* **X API bearer token** (X/Twitter trends India) | pay-per-use, about $0.01 a call, so roughly $2/month at 6 reels a day |
| 9 | *Optional:* **ElevenLabs** key for more expressive voices | paid. The free Microsoft Edge voices are used otherwise |

---

## Setup

### 1. Make your Instagram a Professional account
Instagram app → **Settings → Account type and tools → Switch to professional account** (Creator or Business).

### 2. Link it to a Facebook Page
Create a Facebook Page if you don't have one (it can be a simple page for the meme account).
Then in the Instagram app: **Edit profile → Page → Connect**, and choose that Page.
(You can also do it from the Page's settings under *Linked accounts → Instagram*.)

### 3. Get your Instagram API token
1. Go to **developers.facebook.com → My Apps → Create app**. Choose the option for managing Instagram content **with Facebook Login** (Meta renames these options sometimes; pick the Instagram / Business one that mentions Facebook Login).
2. In the app, open **App settings → Basic** and note the **App ID** and **App Secret**.
3. Open **Tools → Graph API Explorer**, select your app, then **Get Token → Get User Access Token** with these permissions:
   `instagram_basic`, `instagram_content_publish`, `pages_show_list`, `pages_read_engagement`, `business_management`
   Click **Generate Access Token**, and when Facebook asks, tick your Page and your Instagram account.
4. Copy the token, then on your computer run:
   ```bash
   pip install requests
   python scripts/get_instagram_token.py APP_ID APP_SECRET PASTE_TOKEN_HERE
   ```
   It prints your **`IG_USER_ID`** and a long-lived **`IG_ACCESS_TOKEN`**, which normally doesn't expire.
   You're the app's admin, so this works for your own account without Meta's app review.

### 4. Create your Telegram approval bot
1. In Telegram, message **@BotFather**, send `/newbot`, and follow the prompts. Copy the **bot token**.
2. Open your new bot and press **Start** (or send "hi").
3. Get your chat id. Open `https://api.telegram.org/bot<YOUR_BOT_TOKEN>/getUpdates` in a browser and copy the number after `"chat":{"id":`.
   *(Or put the token in `.env` and run `python -m agent telegram-id`.)*

### 5. Get an Anthropic API key
At **console.anthropic.com → API Keys**, create a key and add a little credit.

### 6. Put it on GitHub
1. Create a new repository and upload all these files, keeping the folder structure, including the `.github` folder.
   - **Public repo (recommended):** GitHub Actions minutes are unlimited. Your keys stay private in Secrets either way.
   - **Private repo:** the free plan gives you 2,000 minutes a month. In `.github/workflows/agent.yml`, change `*/30 * * * *` to `0 * * * *` (check approvals hourly) to stay under it.
2. **Settings → Secrets and variables → Actions → New repository secret.** Add these five:
   `ANTHROPIC_API_KEY`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `IG_USER_ID`, `IG_ACCESS_TOKEN`
3. Same page, **Variables** tab: add `IG_HANDLE` = `@youraccount` (it's printed small on every reel).
4. **Actions** tab → enable workflows → **meme-reels-agent → Run workflow** (action: `generate`).
   Within a few minutes, a reel lands in Telegram. 🎉

### 7. Optional: photoreal AI actors (Google Gemini)
Your Claude credits pay for the writing; the AI actors need Google. There are two ways to connect it. **Route A can run on Google Cloud's free-trial credit.**

**Route A: Google Cloud / Vertex AI (works with the $300 free trial)**
1. Go to **console.cloud.google.com** and start the free trial. It gives new accounts $300 of credit for 90 days. It asks for a card to verify you, but doesn't charge it unless you upgrade.
2. Create a project and note its **Project ID**.
3. Go to **APIs & Services → Library**, search **Vertex AI API** (Google is renaming it **Agent Platform API**) and click **Enable**.
4. Go to **IAM & Admin → Service Accounts → Create service account**. Give it the role **Vertex AI User** (or Agent Platform User). Then open it, go to **Keys → Add key → Create new key → JSON**, and a key file downloads.
5. Add these GitHub Secrets:
   - `GCP_PROJECT`: the Project ID
   - `GCP_SA_KEY`: the whole contents of the JSON key file, pasted as-is

At about $1.50 per AI reel, $300 covers roughly 180–200 AI reels. With the default 50% mix that's 3 AI reels a day, so the credit lasts about 2 months. Set `"ai_real": 0.33` in `STYLE_MIX` to make it last the full 90 days. When the credit or the trial ends, AI reels quietly switch to cartoon reels unless you upgrade the account.

**Route B: Gemini API key (paid)**
Get a key at **aistudio.google.com**, turn on billing, and add it as the `GEMINI_API_KEY` secret. The $300 trial credit **can't** pay for this route.

**Either way:**
- `STYLE_MIX` in `config.py` sets how many reels use AI actors. `0` switches them off.
- Hindi: the AI actors speak their own lines (`AI_SPEECH = "omni"`) with real lip-sync. Google rates English as its strongest language. If the Hindi sounds off, set `AI_SPEECH = "dub"` to lay our Hindi voices on top.
- Each AI reel's Telegram message shows its estimated cost. If Google fails or refuses a shot, you get the cartoon version of the same story instead.

### 8. Optional: trending signals and premium voices
Add any of these as repository **Secrets**; each one is skipped if missing:
- `YOUTUBE_API_KEY`: in Google Cloud Console, create a project, enable **YouTube Data API v3**, then **Credentials → API key**. Free; one call per reel.
- `X_BEARER_TOKEN`: from the X developer console (developer.x.com). Buy a few dollars of credits; the trends call is pay-per-use.
- `ELEVENLABS_API_KEY` plus **Variables** `ELEVENLABS_VOICE_MALE` and `ELEVENLABS_VOICE_FEMALE` (voice IDs from your ElevenLabs voice library) for premium voices.

Instagram and Facebook don't offer an API for trending topics. Instagram's hashtag data needs Meta's app review and is only approved for brand-campaign use. So "trending" comes from X, YouTube and Google Trends India, which closely track what's blowing up on Instagram.

From then on, it makes a reel at about **8am, 11am, 2pm, 5pm, 8pm and 10pm IST**. Each one shows up in Telegram with the story and caption:
- **✅ Post to Instagram:** it's published at the next approvals check (within about 30 minutes) and the message updates with the link.
- **❌ Skip:** it's discarded.
- Send **`/new`** to the bot to get an extra reel at the next check. Use `/new real`, `/new cartoon` or `/new text` to pick the style.

> GitHub's scheduled runs can be a few minutes late at busy times. That's normal.

---

## Try it on your own computer first (optional)

Needs Python 3.10+ and ffmpeg (`brew install ffmpeg`, `sudo apt install ffmpeg`, or `winget install ffmpeg`).

```bash
pip install -r requirements.txt
python -m agent demo                 # renders a sample story reel + 4 text reels into out/ (no keys needed)
python -m agent generate --style cartoon --no-send   # a cartoon story reel from today's news
python -m agent generate --style ai_real --no-send   # an AI-actor reel (needs Google, see step 7)
cp .env.example .env                 # then fill in your keys
python -m agent check                # tests Anthropic, Telegram and Instagram access
python -m agent generate --no-send   # makes a real reel from today's news, without sending it
python -m agent generate             # makes one and sends it to Telegram
python -m agent approvals            # processes your Post/Skip taps
```

### Want instant posting? Run it always-on instead
On any always-on machine (a cheap VPS, a Raspberry Pi, an old laptop):
```bash
python -m agent daemon
```
This makes `REELS_PER_DAY` reels (default 6) and posts **the moment** you tap ✅.
If you use this, **disable the GitHub workflow** so the two don't compete for Telegram updates.

---

## Customise (`config.py`)

- `LANGUAGE`: `"hindi"` (Devanagari, default), `"hinglish"` (Hindi in English letters), or `"english"`.
- `STYLE_MIX`: the share of AI-actor, cartoon and text reels (default 50 / 35 / 15).
- `AI_SPEECH`, `AI_VIDEO_RESOLUTION` (`360p` is about 2x cheaper, but softer), `AI_MAX_SHOTS`: AI actor settings.
- `HUMOUR`: `"spicy"` (roasts + double meaning) or `"clean"`.
- `VOICEOVER`, `VOICE_SPEED`, `NARRATOR_GENDER`, `VOICE_OVERRIDES`: voice settings.
- `CATEGORIES`: the daily mix. Repeat a category to get more of it, e.g. add another `"bollywood"`. `"tech"` and `"money"` are also available.
- `FEEDS`: where stories come from. The `google_news_search("...")` helper turns any search into a feed, e.g. `google_news_search("IPL when:1d")` or `google_news_search("Bigg Boss when:1d")`.
- `BLOCKED_WORDS` (English + Hindi): headlines containing these are never used. Mostly death-related words.
- `ALWAYS_HASHTAGS`, `IG_HANDLE`, `LABEL_AS_AI_GENERATED`.
- `PUNCHLINE_SOUND`, `MUSIC_VOLUME`. Put royalty-free tracks in `assets/music/` for background music.
- Posting schedule: the first `cron` line in `.github/workflows/agent.yml`. Times are UTC; IST = UTC + 5:30.
- The AI's sense of humour and rules: the `SYSTEM` prompt in `agent/writer.py`.

## Good to know

- **Music:** drop any tracks into `assets/music/<mood>/`, including Bollywood songs if you choose. Name a file `song@45.mp3` to start it at the hook (0:45). Each mood falls back to an original generated loop. Instagram's in-app music library can't be attached through the API, so the song travels inside the video file, where Instagram's audio matching can catch it: copyrighted songs may get the reel muted or removed after posting. That risk is highest on Business accounts, so use a **Creator** account if you go this route. See `assets/music/README.txt`. You can also add a trending sound yourself in the Instagram app after the reel is posted, if you like.
- **Voices** use Microsoft Edge's free neural voices through `edge-tts` (Hindi: Madhur, Swara; Indian English: Prabhat, Neerja), with pitch and speed tweaked per character. If the voice service is ever unreachable, the reel is still made with music and subtitles, and the Telegram message flags it.
- **Rendering time:** a cartoon reel takes about a minute to render on GitHub Actions. An AI-actor reel takes about 5–10 minutes, mostly waiting for Google to generate the clips.
- **Limits:** Instagram allows up to 100 API posts per 24 hours, so 6 a day is well within it.
- **If posting fails** (for example, you changed your Facebook password and the token was revoked), the Telegram message says so. Redo step 3 and update the `IG_ACCESS_TOKEN` secret.
- **You're the publisher.** The filters and AI rules make bad picks rare, but read each reel before tapping ✅. Gossip and controversy move fast, and a story can turn out to be false. If a joke depends on a rumour, skip it when in doubt.
- **Hindi text** uses the Khand, Baloo 2 and Mukta fonts. These are open-licence (SIL OFL), as are the English fonts; licences are in `assets/fonts/`. Correct Hindi letter-joining needs `libraqm`, which the GitHub workflow installs. If you run it on your own computer and the agent says it's missing, run `brew install libraqm` (Mac) or `sudo apt install libraqm0` (Linux).

## Files

```
config.py                  ← your settings
agent/news.py              RSS fetching + safety filter
agent/writer.py            Claude picks the story and writes the meme or the skit
agent/render.py            text-meme reels (Pillow + ffmpeg)
agent/story.py             animated story reels: timing, lip-sync, subtitles, camera
agent/cartoon.py           the cartoon characters (expressions, gestures, mouth shapes)
agent/sets.py              scene backgrounds + emoji stickers
agent/tts.py               Hindi / English voices
agent/audio.py             mood music, sound effects, voice/music mix
agent/trends.py            YouTube + X trending signals
agent/gemini.py            Google Gemini: AI actor images + talking video clips
agent/realstory.py         photoreal AI-actor reels: shots, trimming, subtitles, assembly
agent/telegram.py          approval inbox
agent/instagram.py         publishes Reels via the official API
agent/main.py              commands: generate / approvals / daemon / demo / check
scripts/get_instagram_token.py
.github/workflows/agent.yml
examples/                  sample reels of each format
```
