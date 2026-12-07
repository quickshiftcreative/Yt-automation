import os

# Load local config.env if running on a laptop/local machine
try:
    from dotenv import load_dotenv
    if os.path.exists("config.env"):
        load_dotenv("config.env")
    elif os.path.exists(".env"):
        load_dotenv(".env")
except ImportError:
    pass

PROJECT_NAME = "My automation YT"
CHANNEL_NAME = "Quick Shift Creative"
TARGET_REGION = "US"

# ==============================================================================
# 1. API KEYS & CREDENTIALS (Loaded from GitHub Secrets or local config.env)
# ==============================================================================
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
PIXABAY_API_KEY = os.getenv("PIXABAY_API_KEY", "").strip()
YOUTUBE_TOKEN_JSON = os.getenv("YOUTUBE_TOKEN_JSON", "").strip()

# Optional Keys (System works without them, unlocks extra features when added)
YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY", "").strip()
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()

# ==============================================================================
# 2. RUNTIME & WEEKLY CONTENT SLOT SETTINGS
# ==============================================================================
# Slots: "auto", "news_long", "ai_tutorial_long", "news_short", "gta6_short", "trending_game_short"
VIDEO_SLOT = os.getenv("VIDEO_SLOT", "auto").strip().lower()
NEWS_CATEGORY = os.getenv("NEWS_CATEGORY", "auto").strip().lower()      # "auto", "ai", "tech", "gaming", "us_trends"
VIDEO_FORMAT = os.getenv("VIDEO_FORMAT", "horizontal").strip().lower()  # "horizontal" (16:9) or "shorts" (9:16)
VOICE_STYLE = os.getenv("VOICE_STYLE", "male_us").strip().lower()       # "male_us", "deep_us", "female_us"
PRIVACY_STATUS = os.getenv("PRIVACY_STATUS", "public").strip().lower()  # "public", "unlisted", or "private"
CUSTOM_TOPIC = os.getenv("CUSTOM_TOPIC", "").strip()

# Weekly Target Mix (1 News Long, 1 AI Tutorial Long, 1 News Short, 2 GTA 6 Shorts, 1 Trending Game Short)
WEEKLY_SLOT_TARGETS = {
    "news_long": 1,
    "ai_tutorial_long": 1,
    "news_short": 1,
    "gta6_short": 2,
    "trending_game_short": 1,
}

# ==============================================================================
# 3. DIRECTORIES & STATE FILES
# ==============================================================================
WORK_DIR = "temp_work"
OUTPUT_DIR = "output"
HISTORY_FILE = "history.json"
STRATEGY_FILE = "strategy_memory.json"
TOKEN_FILE = "token.json"

# ==============================================================================
# 4. US NEURAL VOICES & ANTI-CRASH TTS SETTINGS (Fixes Edge-TTS 1006 Rate Limit)
# ==============================================================================
VOICE_MAP = {
    "male_us": "en-US-AndrewNeural",        # Crisp, high-energy US Tech/Gaming host
    "deep_us": "en-US-ChristopherNeural",   # Authoritative US News Bulletin anchor
    "female_us": "en-US-AvaNeural",         # Modern, engaging US Tech & AI presenter
    "cohost_us": "en-US-EmmaNeural",        # Secondary US host for interactive banter/debates
}

FALLBACK_VOICES = [
    "en-US-GuyNeural",
    "en-US-AriaNeural",
    "en-US-BrianNeural",
    "en-US-JennyNeural",
]

TTS_CONCURRENCY_LIMIT = 2      # Prevents cloud IP 1006 disconnects
TTS_BEAT_DELAY_SEC = 0.65      # Smooth pacing between requests
TTS_MAX_RETRIES = 3

# ==============================================================================
# 5. SEMANTIC ANTI-REPEAT LOCK (Blocks repeated topics like Nvidia)
# ==============================================================================
ANTI_REPEAT_LOOKBACK = int(os.getenv("ANTI_REPEAT_LOOKBACK", "15"))
TOPIC_COOLDOWN_HOURS = int(os.getenv("TOPIC_COOLDOWN_HOURS", "120"))  # 5-day block on same entity/angle

# ==============================================================================
# 6. GAMING, GTA 6 & WHITELISTED CREATOR ATTRIBUTION
# ==============================================================================
# Creators with open fan-clip policies or Creative Commons gaming content
APPROVED_GAMING_CREATORS = [
    {"name": "Asmongold", "handle": "@AsmongoldTV", "channel_id": "UCQeRaHA3BinSrZMember"},
    {"name": "Ludwig", "handle": "@ludwig", "channel_id": "UCrPseYLGpNygVi34QpGNqpA"},
    {"name": "MoistCr1TiKaL", "handle": "@penguinz0", "channel_id": "UCq6VFHwMzcMXbuKyG7SQYIg"},
    {"name": "GTA Series Videos", "handle": "@GTASeriesVideos", "channel_id": "UCu22PljfYuIdANVGXQTu4Lw"},
    {"name": "NoCopyrightGameplays", "handle": "@NoCopyrightGameplays", "channel_id": "UCEickjZj99-JJIU8_IJ7J-Q"},
]

GAMING_SUBREDDITS = [
    "GTA6",
    "GTA",
    "gaming",
    "pcgaming",
    "PS5",
    "Games",
]

AI_TUTORIAL_TOPICS_SEED = [
    "AI automation workflows that save 10 hours a week",
    "Free AI tools that replace expensive software",
    "How to build automated AI agents with zero coding",
    "Hidden Gemini and ChatGPT productivity tricks",
    "AI video, voice, and content creation pipeline secrets",
]

AUTO_CREDIT_FOOTER = (
    "\n----------------------------------------\n"
    "🎮 Gameplay / Reaction Credit: {creator_name} ({creator_handle})\n"
    "🔗 Original Source: {source_url}\n"
    "Commentary, editing, and analysis by {channel_name}.\n"
    "----------------------------------------\n"
)

# ==============================================================================
# 7. 48-HOUR SMART SELF-HEALING SEO BRAIN
# ==============================================================================
ENABLE_48H_SEO_AUDIT = os.getenv("ENABLE_48H_SEO_AUDIT", "true").strip().lower() == "true"
SEO_LOOKBACK_HOURS = 48           # Scans all uploads from last 48 hours
SEO_MIN_AGE_HOURS = 6             # Waits 6h after upload before judging views
SEO_LOW_VIEW_THRESHOLD = 350      # Videos below this are compared against 48h Winner
SEO_MAX_UPDATES_PER_VIDEO = 2     # Cooldown cap so YouTube algorithm isn't disrupted
SEO_MAX_UPDATES_PER_RUN = 3       # Max videos optimized per automation run

# ==============================================================================
# 8. VIEWER & TELEGRAM INTERACTIVE CONTROLS
# ==============================================================================
ENABLE_DUAL_HOST_DEBATE = True        # Two-host back-and-forth energy
ENABLE_AUTO_PINNED_COMMENT = True     # Posts an engaging question/poll comment after upload
ENABLE_PAUSE_AND_SPOT = True          # Adds 1.5s "Pause & Read" / Hype Meter visual hooks
TELEGRAM_APPROVAL_TIMEOUT = int(os.getenv("TELEGRAM_APPROVAL_TIMEOUT", "180"))  # 3 min wait, auto-continues if idle

# YouTube Category IDs (Auto-selected based on slot/topic)
YOUTUBE_CATEGORIES = {
    "tech": "28",          # Science & Technology
    "ai": "28",            # Science & Technology
    "ai_tutorial": "28",   # Science & Technology
    "gaming": "20",        # Gaming
    "gta6": "20",          # Gaming
    "news": "25",          # News & Politics
    "entertainment": "24", # Entertainment
}


def is_short_slot():
    return VIDEO_FORMAT == "shorts" or VIDEO_SLOT.endswith("_short")


def get_resolution():
    if is_short_slot():
        return (1080, 1920)
    return (1920, 1080)
