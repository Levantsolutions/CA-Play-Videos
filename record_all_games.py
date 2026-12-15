#!/usr/bin/env python3
"""
Clean Arcade 121-Game Automated Real-Gameplay Recorder
Discovers all games directly from https://cleanarcade.com, plays every game twice
(Take 1 and Take 2), and saves crisp 1080x1920 (9:16) H.264 MP4 clips ready for
Instagram Reels, TikTok, and YouTube Shorts.

Usage:
  python3 record_all_games.py --out-dir videos --take1-lang ar --take2-lang en
  python3 record_all_games.py --shard 0 --total-shards 10
  python3 record_all_games.py --filter ca-studio-global-cup,dream-room-makeover
"""

import argparse
import asyncio
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlparse

from playwright.async_api import Page, async_playwright

HOME_URL = "https://cleanarcade.com/"
VIEWPORT = {"width": 540, "height": 960}
RECORD_SIZE = {"width": 1080, "height": 1920}

START_SELECTORS = [
    'button[data-start="true"]',
    'button[data-testid="picker-start-btn"]',
    'button:has-text("Play")',
    'button:has-text("Start")',
    'button:has-text("Quick Match")',
    'button:has-text("1 Player")',
    'button:has-text("Solo")',
    'button:has-text("Continue")',
    'button:has-text("ابدأ")',
    'button:has-text("العب")',
    'button:has-text("مباراة")',
    'button:has-text("متابعة")',
    '.start-btn',
    '#start-btn',
    '#play-btn',
]

CONTINUE_SELECTORS = [
    'button:has-text("Next")',
    'button:has-text("Play Again")',
    'button:has-text("Retry")',
    'button:has-text("Continue")',
    'button:has-text("التالي")',
    'button:has-text("العب مجددا")',
    'button:has-text("إعادة")',
    'button:has-text("متابعة")',
]


def slug_from_url(url: str) -> str:
    path = urlparse(url).path
    name = Path(path).stem
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", name).strip("-").lower()
    return slug or "game"


async def discover_games(browser) -> List[Dict[str, str]]:
    """Crawl https://cleanarcade.com/ and return all unique game URLs and titles."""
    context = await browser.new_context(viewport={"width": 1280, "height": 900})
    page = await context.new_page()
    await page.goto(HOME_URL, wait_until="domcontentloaded", timeout=60000)
    await page.wait_for_timeout(2500)

    raw_links = await page.evaluate(
        """() => {
            const anchors = Array.from(document.querySelectorAll('a[href]'));
            return anchors
                .map(a => {
                    const href = a.getAttribute('href') || '';
                    const card = a.closest('article, .game-card, .card, li, div');
                    const heading = card ? card.querySelector('h1, h2, h3, h4, .title, .game-title') : null;
                    const title = (heading && heading.textContent) || a.getAttribute('aria-label') || a.textContent || '';
                    return { href, title: title.trim().replace(/\\s+/g, ' ') };
                })
                .filter(item => /games\\/[a-zA-Z0-9_-]+\\.html/i.test(item.href));
        }"""
    )
    await context.close()

    seen = {}
    for item in raw_links:
        full_url = urljoin(HOME_URL, item["href"]).split("?")[0].split("#")[0]
        slug = slug_from_url(full_url)
        if slug not in seen:
            title = item["title"]
            if not title or title.lower() in {"play", "العب"}:
                title = slug.replace("-", " ").title()
            seen[slug] = {"slug": slug, "title": title, "url": full_url}

    games = sorted(seen.values(), key=lambda g: g["slug"])
    print(f"Discovered {len(games)} games on {HOME_URL}")
    return games


async def dismiss_intro_and_start(page: Page):
    """Click start/play buttons and unlock WebAudio / canvas focus."""
    await page.wait_for_timeout(1800)
    cx, cy = VIEWPORT["width"] // 2, VIEWPORT["height"] // 2

    # Try clicking visible start buttons (up to 2 screens deep, e.g., splash -> mode picker)
    for _ in range(2):
        clicked = False
        for sel in START_SELECTORS:
            try:
                loc = page.locator(sel)
                if await loc.count() > 0 and await loc.first.is_visible():
                    await loc.first.click(timeout=1500)
                    await page.wait_for_timeout(900)
                    clicked = True
                    break
            except Exception:
                pass
        if not clicked:
            # Tap center and lower-center of canvas to start canvas-drawn start buttons
            await page.mouse.click(cx, cy)
            await page.wait_for_timeout(500)
            await page.mouse.click(cx, int(VIEWPORT["height"] * 0.65))
            await page.wait_for_timeout(700)
            break


async def maybe_click_continue(page: Page):
    """If a round finishes mid-recording, click Next/Retry so gameplay keeps moving."""
    for sel in CONTINUE_SELECTORS:
        try:
            loc = page.locator(sel)
            if await loc.count() > 0 and await loc.first.is_visible():
                await loc.first.click(timeout=800)
                await page.wait_for_timeout(400)
                return
        except Exception:
            pass


async def play_global_cup(page: Page, take_num: int, duration_sec: int):
    """Custom verified controls for CA Studio Global Cup (11v11 match or penalty shootout)."""
    if take_num == 2:
        # Penalty shootout choreography
        aim_seq = [
            (["ArrowRight", "ArrowUp"], 0.45),
            (["ArrowLeft", "ArrowUp"], 0.45),
            (["ArrowRight", "ArrowUp"], 0.40),
        ]
        elapsed = 0.0
        idx = 0
        while elapsed < duration_sec:
            aim_keys, aim_t = aim_seq[idx % len(aim_seq)]
            for k in aim_keys:
                await page.keyboard.down(k)
            await asyncio.sleep(aim_t)
            await page.keyboard.down("KeyD")
            await asyncio.sleep(0.30)
            await page.keyboard.up("KeyD")
            for k in aim_keys:
                await page.keyboard.up(k)
            await asyncio.sleep(3.5)
            elapsed += aim_t + 3.8
            idx += 1
    else:
        moves = [
            (["ArrowRight", "KeyW"], 1.3, "KeyS"),
            (["ArrowUp", "ArrowRight", "KeyW"], 1.5, "KeyF"),
            (["ArrowRight", "KeyW"], 1.4, "KeyD"),
            (["ArrowDown", "ArrowRight", "KeyW"], 1.3, "KeyS"),
            (["ArrowRight", "KeyW"], 1.1, "KeyV"),
            (["ArrowUp", "ArrowRight", "KeyW"], 1.5, "KeyD"),
        ]
        elapsed = 0.0
        idx = 0
        while elapsed < duration_sec:
            hold_keys, hold_t, action_k = moves[idx % len(moves)]
            for k in hold_keys:
                await page.keyboard.down(k)
            await asyncio.sleep(hold_t)
            await page.keyboard.down(action_k)
            await asyncio.sleep(0.26 if action_k == "KeyD" else 0.12)
            await page.keyboard.up(action_k)
            for k in hold_keys:
                await page.keyboard.up(k)
            await asyncio.sleep(0.30)
            elapsed += hold_t + 0.56
            idx += 1


async def get_play_area(page: Page) -> Tuple[float, float, float, float]:
    """Return bounding box (x, y, w, h) of the main canvas or viewport fallback."""
    try:
        canvas = page.locator("canvas").first
        if await canvas.count() > 0 and await canvas.is_visible():
            box = await canvas.bounding_box()
            if box and box["width"] > 100 and box["height"] > 100:
                return box["x"], box["y"], box["width"], box["height"]
    except Exception:
        pass
    return 0.0, 0.0, float(VIEWPORT["width"]), float(VIEWPORT["height"])


async def play_universal(page: Page, slug: str, take_num: int, duration_sec: int):
    """
    Universal hybrid gameplay driver for arcade, puzzle, board, sports, and touch games.
    Uses a deterministic seed per (slug, take_num) so Take 1 and Take 2 show distinct moments.
    """
    rng = random.Random(f"{slug}-take-{take_num}")
    bx, by, bw, bh = await get_play_area(page)

    dir_keys = ["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"]
    wasd_keys = ["KeyA", "KeyD", "KeyW", "KeyS"]
    action_keys = ["Space", "Enter", "KeyD", "KeyS"]

    elapsed = 0.0
    step = 0

    while elapsed < duration_sec:
        mode = step % 4

        if mode == 0:
            # Smooth touch/mouse drag or swipe across the play area (great for slicers, golf, pool, puzzles)
            x1 = bx + bw * rng.uniform(0.22, 0.78)
            y1 = by + bh * rng.uniform(0.28, 0.75)
            x2 = bx + bw * rng.uniform(0.18, 0.82)
            y2 = by + bh * rng.uniform(0.22, 0.78)
            await page.mouse.move(x1, y1)
            await page.mouse.down()
            await page.mouse.move(x2, y2, steps=10)
            await page.mouse.up()
            await asyncio.sleep(0.45)
            elapsed += 0.65

        elif mode == 1:
            # Directional hold + action tap (great for runners, racers, fighters, sports)
            k1 = rng.choice(dir_keys)
            k2 = rng.choice(wasd_keys)
            act = rng.choice(action_keys)
            hold = rng.uniform(0.55, 1.1)
            await page.keyboard.down(k1)
            await page.keyboard.down(k2)
            await asyncio.sleep(hold)
            await page.keyboard.press(act)
            await page.keyboard.up(k1)
            await page.keyboard.up(k2)
            await asyncio.sleep(0.25)
            elapsed += hold + 0.35

        elif mode == 2:
            # Rhythmic multi-taps on interactive playfield zones (great for board, match-3, tap, dress-up)
            for _ in range(3):
                tx = bx + bw * rng.uniform(0.20, 0.80)
                ty = by + bh * rng.uniform(0.25, 0.78)
                await page.mouse.click(tx, ty)
                await asyncio.sleep(0.28)
            elapsed += 0.90

        else:
            # Quick lane switch / jump / secondary tap + check for round-end Continue buttons
            k = rng.choice(dir_keys)
            await page.keyboard.down(k)
            await asyncio.sleep(0.45)
            await page.keyboard.press("Space")
            await page.keyboard.up(k)
            await maybe_click_continue(page)
            await asyncio.sleep(0.30)
            elapsed += 0.85

        step += 1


def build_take_url(base_url: str, slug: str, take_num: int, lang: str) -> str:
    if slug == "ca-studio-global-cup":
        if take_num == 2:
            return f"{base_url}?ca-embed=1&lang={lang}&demo=penalty"
        return f"{base_url}?ca-embed=1&lang={lang}&autostart=1"
    return f"{base_url}?ca-embed=1&lang={lang}&autostart=1"


def transcode_to_mp4(raw_webm: Path, out_mp4: Path, speed: float = 1.15):
    """Trim initial load frames and encode a crisp, compact 1080x1920 MP4."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg not found on PATH.")

    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    vf = (
        f"trim=start=2.2,setpts=(PTS-STARTPTS)/{speed:.2f},"
        "scale=1080:1920:force_original_aspect_ratio=increase,"
        "crop=1080:1920,fps=30"
    )
    cmd = [
        ffmpeg, "-y",
        "-i", str(raw_webm),
        "-vf", vf,
        "-an",
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "24",
        "-maxrate", "1800k",
        "-bufsize", "3600k",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


async def record_single_take(
    browser,
    game: Dict[str, str],
    take_num: int,
    lang: str,
    duration_sec: int,
    out_mp4: Path,
) -> Dict:
    url = build_take_url(game["url"], game["slug"], take_num, lang)
    locale = "ar-QA" if lang == "ar" else "en-US"

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        context = await browser.new_context(
            viewport=VIEWPORT,
            device_scale_factor=2,
            locale=locale,
            record_video_dir=str(tmp_dir),
            record_video_size=RECORD_SIZE,
        )
        page = await context.new_page()
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=60000)
            await dismiss_intro_and_start(page)
            if game["slug"] == "ca-studio-global-cup":
                await play_global_cup(page, take_num, duration_sec)
            else:
                await play_universal(page, game["slug"], take_num, duration_sec)
        finally:
            video = page.video
            await context.close()

        raw_webm = Path(await video.path())
        transcode_to_mp4(raw_webm, out_mp4)

    size_mb = round(out_mp4.stat().st_size / (1024 * 1024), 2)
    return {
        "take": take_num,
        "lang": lang,
        "url": url,
        "file": str(out_mp4).replace("\\", "/"),
        "size_mb": size_mb,
        "recorded_at": datetime.now(timezone.utc).isoformat(),
    }


def rebuild_catalog(out_dir: Path):
    """Scan out_dir for all recorded game folders and write videos/catalog.json."""
    entries = []
    if out_dir.exists():
        for game_dir in sorted(p for p in out_dir.iterdir() if p.is_dir()):
            meta_file = game_dir / "meta.json"
            if meta_file.exists():
                try:
                    entries.append(json.loads(meta_file.read_text(encoding="utf-8")))
                    continue
                except Exception:
                    pass
            mp4s = sorted(game_dir.glob("*.mp4"))
            if mp4s:
                entries.append({
                    "slug": game_dir.name,
                    "files": [str(m.relative_to(out_dir.parent)).replace("\\", "/") for m in mp4s],
                })

    catalog = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_games_recorded": len(entries),
        "total_videos": sum(len(e.get("takes", e.get("files", []))) for e in entries),
        "games": entries,
    }
    catalog_path = out_dir / "catalog.json"
    catalog_path.write_text(json.dumps(catalog, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Updated {catalog_path} ({catalog['total_games_recorded']} games, {catalog['total_videos']} videos)")


async def run(args):
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.rebuild_catalog_only:
        rebuild_catalog(out_dir)
        return

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=[
                "--use-gl=angle",
                "--use-angle=swiftshader",
                "--enable-webgl",
                "--ignore-gpu-blocklist",
                "--autoplay-policy=no-user-gesture-required",
            ],
        )

        games = await discover_games(browser)

        if args.filter:
            wanted = {s.strip().lower() for s in args.filter.split(",") if s.strip()}
            games = [g for g in games if g["slug"] in wanted]
            print(f"Filtered to {len(games)} games: {[g['slug'] for g in games]}")

        if args.total_shards > 1:
            games = [g for idx, g in enumerate(games) if idx % args.total_shards == args.shard]
            print(f"Shard {args.shard}/{args.total_shards}: assigned {len(games)} games")

        for idx, game in enumerate(games, start=1):
            slug = game["slug"]
            game_dir = out_dir / slug
            game_dir.mkdir(parents=True, exist_ok=True)
            meta_path = game_dir / "meta.json"

            existing_meta = {}
            if meta_path.exists():
                try:
                    existing_meta = json.loads(meta_path.read_text(encoding="utf-8"))
                except Exception:
                    existing_meta = {}

            takes_by_num = {t["take"]: t for t in existing_meta.get("takes", []) if isinstance(t, dict) and "take" in t}
            take_configs = [(1, args.take1_lang), (2, args.take2_lang)]

            print(f"[{idx}/{len(games)}] {game['title']} ({slug})")
            for take_num, lang in take_configs:
                out_mp4 = game_dir / f"{slug}_take{take_num}.mp4"
                if out_mp4.exists() and not args.force_rerecord:
                    print(f"  Take {take_num}: already exists ({out_mp4}), skipping.")
                    if take_num not in takes_by_num:
                        takes_by_num[take_num] = {
                            "take": take_num,
                            "lang": lang,
                            "url": build_take_url(game["url"], slug, take_num, lang),
                            "file": str(out_mp4).replace("\\", "/"),
                            "size_mb": round(out_mp4.stat().st_size / (1024 * 1024), 2),
                        }
                    continue

                try:
                    print(f"  Take {take_num} ({lang}): recording {args.duration}s...")
                    info = await record_single_take(
                        browser=browser,
                        game=game,
                        take_num=take_num,
                        lang=lang,
                        duration_sec=args.duration,
                        out_mp4=out_mp4,
                    )
                    takes_by_num[take_num] = info
                    print(f"  Take {take_num}: saved {out_mp4} ({info['size_mb']} MB)")
                except Exception as exc:
                    print(f"  Take {take_num} FAILED for {slug}: {exc}", file=sys.stderr)
                    takes_by_num[take_num] = {
                        "take": take_num,
                        "lang": lang,
                        "error": str(exc),
                    }

            meta = {
                "slug": slug,
                "title": game["title"],
                "url": game["url"],
                "takes": [takes_by_num[k] for k in sorted(takes_by_num)],
            }
            meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")

        await browser.close()

    rebuild_catalog(out_dir)


def parse_args():
    parser = argparse.ArgumentParser(description="Record real gameplay for all 121 Clean Arcade games (2 takes each).")
    parser.add_argument("--out-dir", default="videos", help="Output directory for recorded MP4s (default: videos)")
    parser.add_argument("--take1-lang", default="ar", choices=["ar", "en", "fr", "de", "tr"], help="Language for Take 1")
    parser.add_argument("--take2-lang", default="en", choices=["ar", "en", "fr", "de", "tr"], help="Language for Take 2")
    parser.add_argument("--duration", type=int, default=22, help="Gameplay recording duration per take in seconds")
    parser.add_argument("--shard", type=int, default=0, help="Shard index (0-based) for parallel GitHub Actions runs")
    parser.add_argument("--total-shards", type=int, default=1, help="Total parallel shards")
    parser.add_argument("--filter", default="", help="Optional comma-separated game slugs to record only specific games")
    parser.add_argument("--force-rerecord", action="store_true", help="Overwrite existing MP4s instead of skipping them")
    parser.add_argument("--rebuild-catalog-only", action="store_true", help="Only rebuild videos/catalog.json from disk")
    return parser.parse_args()


if __name__ == "__main__":
    asyncio.run(run(parse_args()))