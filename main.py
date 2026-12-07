import os
import re
import shutil
import time
import traceback
import requests
from PIL import Image

import config as cfg_mod
from config import (
    PROJECT_NAME,
    CHANNEL_NAME,
    WORK_DIR,
    OUTPUT_DIR,
    CUSTOM_TOPIC,
    GEMINI_API_KEY,
    TELEGRAM_BOT_TOKEN,
    TELEGRAM_CHAT_ID,
    TELEGRAM_APPROVAL_TIMEOUT,
)
from trending_engine import fetch_trending_topics, resolve_active_slot, save_history
from script_ai import generate_video_blueprint
from voice_engine import generate_scene_voices_and_srt
from media_fetcher import fetch_article_image, fetch_stock_image, resolve_creator_attribution
from thumbnail_maker import create_thumbnail
from video_builder import build_final_video
from youtube_uploader import (
    get_youtube_service,
    post_engagement_comment,
    sync_channel_branding,
    upload_video_with_thumbnail,
)
from learning_engine import (
    get_endscreen_pair,
    load_strategy_memory,
    mark_channel_branding_synced,
    pick_smart_publish_time,
    pick_thumbnail_experiment_config,
    record_scheduled_slot,
    record_thumbnail_experiment,
    run_48h_seo_self_healing,
    run_weekly_channel_seo_audit,
    should_sync_channel_branding,
    update_strategy_from_youtube,
)


def _send_telegram_msg(text):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return False
    try:
        r = requests.post(
            f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage",
            json={
                "chat_id": TELEGRAM_CHAT_ID,
                "text": str(text)[:3900],
                "disable_web_page_preview": True,
            },
            timeout=10,
        )
        return r.status_code == 200
    except Exception:
        return False


def _interactive_telegram_topic_picker(active_slot, trending_topics):
    """
    Optional 1-tap phone control: sends top 3 live US topics to Telegram and waits
    up to TELEGRAM_APPROVAL_TIMEOUT seconds for a reply ('1', '2', '3', or custom text).
    Auto-continues with #1 topic if unattended.
    """
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID or not trending_topics:
        return trending_topics, ""

    timeout_sec = max(0, int(TELEGRAM_APPROVAL_TIMEOUT or 0))
    if timeout_sec <= 0:
        return trending_topics, ""

    base_url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}"
    last_update_id = 0
    try:
        flush = requests.get(f"{base_url}/getUpdates", params={"offset": -1, "timeout": 1}, timeout=6).json()
        for upd in flush.get("result", []):
            last_update_id = max(last_update_id, int(upd.get("update_id", 0)))
    except Exception:
        pass

    top_picks = trending_topics[:3]
    lines = [
        f"🎬 {CHANNEL_NAME} — Next Slot: {active_slot.upper()}",
        f"Reply 1, 2, or 3 within {timeout_sec}s (or type your own topic):",
        "",
    ]
    for idx, item in enumerate(top_picks, 1):
        clean_item = re.sub(r"^\[[^\]]+\]\s*", "", item).strip()
        lines.append(f"{idx}. {clean_item[:110]}")

    if not _send_telegram_msg("\n".join(lines)):
        return trending_topics, ""

    print(f"[Telegram] Waiting up to {timeout_sec}s for topic selection (auto-picks #1 if idle)...")
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        try:
            poll_wait = min(15, max(2, int(deadline - time.time())))
            resp = requests.get(
                f"{base_url}/getUpdates",
                params={"offset": last_update_id + 1, "timeout": poll_wait},
                timeout=poll_wait + 5,
            )
            if resp.status_code != 200:
                time.sleep(2)
                continue
            for upd in resp.json().get("result", []):
                last_update_id = max(last_update_id, int(upd.get("update_id", 0)))
                msg = upd.get("message") or {}
                if str(msg.get("chat", {}).get("id", "")) != str(TELEGRAM_CHAT_ID):
                    continue
                reply = str(msg.get("text", "")).strip()
                if not reply:
                    continue
                if reply in ("1", "2", "3") and int(reply) <= len(top_picks):
                    chosen_idx = int(reply) - 1
                    chosen_line = top_picks[chosen_idx]
                    reordered = [chosen_line] + [t for i, t in enumerate(trending_topics) if i != chosen_idx]
                    _send_telegram_msg(f"✅ Locked Topic #{reply}: {chosen_line[:120]}")
                    print(f"[Telegram] User picked topic #{reply}: {chosen_line[:80]}")
                    return reordered, ""
                if len(reply) >= 4 and not reply.startswith("/"):
                    _send_telegram_msg(f"✅ Locked Custom Topic: {reply[:120]}")
                    print(f"[Telegram] User sent custom topic: {reply[:80]}")
                    return trending_topics, reply
        except Exception:
            time.sleep(2)

    print("[Telegram] No reply before timeout — proceeding automatically with #1 top-ranked topic.")
    return trending_topics, ""


def _resolve_slot_and_format():
    active_slot = resolve_active_slot()
    raw_fmt = os.getenv("VIDEO_FORMAT", "auto").strip().lower()

    if raw_fmt == "shorts" or active_slot.endswith("_short"):
        active_format = "shorts"
    elif raw_fmt == "horizontal":
        active_format = "horizontal"
    else:
        active_format = "shorts" if active_slot.endswith("_short") else "horizontal"

    os.environ["RESOLVED_VIDEO_SLOT"] = active_slot
    os.environ["VIDEO_SLOT"] = active_slot
    os.environ["VIDEO_FORMAT"] = active_format
    cfg_mod.VIDEO_SLOT = active_slot
    cfg_mod.VIDEO_FORMAT = active_format

    print(f"[Pipeline] Active Weekly Slot: {active_slot.upper()} | Format: {active_format.upper()}")
    return active_slot, active_format


def _build_chapters_text(beat_audio_info):
    if len(beat_audio_info) < 12:
        return ""
    step = max(5, len(beat_audio_info) // 6)
    picks = [0] + list(range(step, len(beat_audio_info) - 1, step)) + [len(beat_audio_info) - 1]
    seen = set()
    lines = ["\nChapters:"]
    for idx in picks:
        if idx in seen:
            continue
        seen.add(idx)
        bt = beat_audio_info[idx]
        t_sec = int(float(bt.get("start_time", 0)))
        mm, ss = divmod(t_sec, 60)
        lbl = (
            "Intro & Hook"
            if idx == 0
            else (
                "Final Takeaway"
                if idx == len(beat_audio_info) - 1
                else (bt.get("highlight_text") or bt.get("screen_tag") or "Key Update")
            )
        )
        lines.append(f"{mm:02d}:{ss:02d} {lbl[:48]}")
    return "\n".join(lines) + "\n"


def _build_watch_next_text(endscreen_pair):
    """Creates clickable Watch Next links for the 2 End-Screen videos (1 Top + 1 Boost)."""
    if not endscreen_pair:
        return ""
    lines = []
    top_v = endscreen_pair.get("top")
    boost_v = endscreen_pair.get("boost")
    if top_v and top_v.get("id"):
        lines.append(f"Top Breakdown: {top_v.get('title', 'Watch Now')} -> https://youtu.be/{top_v['id']}")
    if boost_v and boost_v.get("id"):
        lines.append(f"Don't Miss This: {boost_v.get('title', 'Watch Now')} -> https://youtu.be/{boost_v['id']}")
    if not lines:
        return ""
    return "\nWatch Next:\n" + "\n".join(lines) + "\n"


def _fetch_real_topic_thumbnail_bg(chosen_topic, fallback_query, work_dir):
    real_path = os.path.join(work_dir, "thumb_real_topic.jpg")
    if chosen_topic:
        art_img = fetch_article_image(chosen_topic, real_path)
        if art_img and os.path.exists(art_img):
            try:
                with Image.open(art_img) as im:
                    if im.width >= 640 and im.height >= 360:
                        print(f"[Thumbnail] Using REAL topic press image ({im.width}x{im.height})")
                        return art_img
            except Exception:
                pass

    stock_path = os.path.join(work_dir, "thumb_bg.jpg")
    print(f"[Thumbnail] Using HD topic editorial photo for '{fallback_query}'")
    return fetch_stock_image(fallback_query or "technology", stock_path, orientation="landscape")


def run_pipeline():
    print("=" * 65)
    print(f"Starting {PROJECT_NAME} | Channel: {CHANNEL_NAME}")
    print("=" * 65)

    youtube = get_youtube_service()
    print("[Pipeline] YouTube OAuth verified!")

    # 1. Sync stats, run 48h Winner vs Low-View SEO Brain, and 7-day full channel scan
    mem = update_strategy_from_youtube(youtube_service=youtube)
    run_48h_seo_self_healing(youtube_service=youtube, gemini_api_key=GEMINI_API_KEY)
    run_weekly_channel_seo_audit(youtube_service=youtube, gemini_api_key=GEMINI_API_KEY)

    # Sync Channel Branding once every 7 days: Country = IN (Monetization Safe) + Language = en-US
    if should_sync_channel_branding():
        if sync_channel_branding(
            youtube,
            winning_keywords=mem.get("winning_keywords", []),
            trailer_video_id=mem.get("best_long_video_id", ""),
        ):
            mark_channel_branding_synced()

    # 2. Resolve active weekly slot & format (News Long, AI Tutorial Long, News Short, GTA 6 Short, Trending Game Short)
    active_slot, active_format = _resolve_slot_and_format()

    if os.path.exists(WORK_DIR):
        shutil.rmtree(WORK_DIR)
    os.makedirs(WORK_DIR, exist_ok=True)
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    # 3. Fetch US YouTube demand + non-duplicate topics (with optional Telegram 1-tap approval)
    effective_custom_topic = CUSTOM_TOPIC
    trending_topics = [] if effective_custom_topic else fetch_trending_topics()
    if not effective_custom_topic and trending_topics:
        trending_topics, telegram_custom = _interactive_telegram_topic_picker(active_slot, trending_topics)
        if telegram_custom:
            effective_custom_topic = telegram_custom

    blueprint = generate_video_blueprint(trending_topics, custom_topic=effective_custom_topic)

    # 4. Synthesize Dual-Host US Neural Voices & pop captions
    captions_ass_path = os.path.join(WORK_DIR, "captions.ass")
    beat_audio_info, total_duration = generate_scene_voices_and_srt(
        blueprint["scenes"], WORK_DIR, captions_ass_path
    )
    print(f"[Pipeline] Total voiceover duration: {total_duration:.2f}s")

    # 5. Assemble SEO description, Watch Next links, Chapters, and Whitelisted Creator Attribution
    endscreen_pair = get_endscreen_pair() if active_format != "shorts" else {}
    credit_footer = resolve_creator_attribution(blueprint, slot=active_slot)

    final_desc = str(blueprint.get("description", "")).strip()
    if active_format != "shorts":
        watch_next_txt = _build_watch_next_text(endscreen_pair)
        if watch_next_txt:
            final_desc = f"{final_desc}\n{watch_next_txt}"
            print(f"[EndScreen] Added clickable Watch Next links:{watch_next_txt.strip()}")
        chapters_txt = _build_chapters_text(beat_audio_info)
        if chapters_txt and "00:00" not in final_desc:
            final_desc = f"{final_desc}\n{chapters_txt}"

    if "#" not in final_desc:
        if active_slot == "gta6_short":
            default_tags = "#Shorts #GTA6 #GrandTheftAutoVI #GamingNews #QuickShiftCreative"
        elif active_slot == "trending_game_short":
            default_tags = "#Shorts #Gaming #GamingNews #ViralGames #QuickShiftCreative"
        elif active_slot == "ai_tutorial_long":
            default_tags = "#AIAutomation #AITools #ArtificialIntelligence #Productivity #QuickShiftCreative"
        elif active_format == "shorts":
            default_tags = "#Shorts #TechNews #AINews #ViralNews #QuickShiftCreative"
        else:
            default_tags = "#TechNews #AINews #GamingNews #QuickShiftCreative"
        final_desc = f"{final_desc}\n\n{default_tags}"

    chosen_topic = blueprint.get("chosen_topic", effective_custom_topic or blueprint["title"])

    # 6. Generate AI A/B Thumbnail & Render Final Video
    thumb_cfg = pick_thumbnail_experiment_config(
        topic_text=f"{chosen_topic} {blueprint.get('title', '')}",
        category=blueprint.get("category", "tech"),
    )
    fetched_bg = _fetch_real_topic_thumbnail_bg(
        chosen_topic=chosen_topic,
        fallback_query=blueprint.get("thumbnail_query", "technology"),
        work_dir=WORK_DIR,
    )
    thumbnail_path = os.path.join(OUTPUT_DIR, "thumbnail.jpg")
    create_thumbnail(
        bg_image_path=fetched_bg,
        headline=blueprint.get("thumbnail_headline", "BIG SHIFT"),
        subtext=blueprint.get("thumbnail_subtext", ""),
        output_path=thumbnail_path,
        bulletin_badge=blueprint.get("bulletin_badge", "DAILY BRIEF"),
        font_name=thumb_cfg["font"],
        layout=thumb_cfg["layout"],
        accent=thumb_cfg["accent"],
        topic_prompt=blueprint.get("thumbnail_scene_prompt", chosen_topic),
        gemini_api_key=GEMINI_API_KEY,
    )

    final_video_path = os.path.join(OUTPUT_DIR, "final_video.mp4")
    build_final_video(
        beat_audio_info,
        captions_ass_path,
        WORK_DIR,
        final_video_path,
        music_direction=blueprint.get("music_direction", {}),
        chosen_topic=chosen_topic,
        debate_card=blueprint.get("debate_card", {}),
        endscreen_videos=endscreen_pair,
    )

    # 7. Smart US Golden-Hour Scheduling & Upload
    privacy = os.getenv("PRIVACY_STATUS", "unlisted").strip().lower()
    lead_mins = int(os.getenv("SCHEDULE_LEAD_MINUTES", "30") or "30")
    publish_at_iso = None
    sched_hour_et = None
    sched_date_key = None

    if privacy == "public":
        publish_at_iso, sched_summary, sched_hour_et, sched_date_key = pick_smart_publish_time(
            video_format=active_format,
            min_lead_minutes=max(30, lead_mins),
        )
        print(f"[SmartSchedule] {sched_summary}")
    else:
        _, preview_summary, _, _ = pick_smart_publish_time(
            video_format=active_format,
            min_lead_minutes=30,
        )
        print(f"[SmartSchedule Preview (Unlisted Run)] Next optimal US slot -> {preview_summary}")

    video_id = upload_video_with_thumbnail(
        video_path=final_video_path,
        thumbnail_path=thumbnail_path,
        title=blueprint["title"],
        description=final_desc,
        tags=blueprint.get("tags", []),
        category=blueprint.get("category", "tech"),
        publish_at_iso=publish_at_iso,
        credit_footer=credit_footer,
        pinned_comment="",
    )

    if privacy == "public":
        record_thumbnail_experiment(
            video_id=video_id,
            thumb_cfg=thumb_cfg,
            topic=chosen_topic,
            is_shorts=(active_format == "shorts"),
        )

    if privacy != "private" and not publish_at_iso:
        post_engagement_comment(youtube, video_id, blueprint.get("pinned_comment", ""))

    if publish_at_iso and sched_hour_et is not None and sched_date_key:
        record_scheduled_slot(active_format, sched_hour_et, sched_date_key, publish_at_iso)

    save_history(
        topic=chosen_topic,
        title=blueprint["title"],
        video_id=video_id,
        category=blueprint.get("category", "tech"),
        slot=active_slot,
    )

    yt_url = f"https://www.youtube.com/watch?v={video_id}"
    _send_telegram_msg(
        f"🚀 {CHANNEL_NAME} Uploaded!\n"
        f"Slot: {active_slot.upper()}\n"
        f"Title: {blueprint['title']}\n"
        f"Link: {yt_url}"
    )

    print("=" * 65)
    print(f"DONE! Live/Scheduled on {CHANNEL_NAME}: {yt_url}")
    print("=" * 65)


if __name__ == "__main__":
    try:
        run_pipeline()
    except Exception as exc:
        print(f"\n[ERROR] Pipeline failed: {exc}")
        traceback.print_exc()
        raise SystemExit(1)
