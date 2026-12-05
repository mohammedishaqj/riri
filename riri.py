#!/usr/bin/env python3
"""Riri: 100% open-source, zero-cost AI Personal-Brand & Launch Engine."""

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

PLATFORMS = [
    "hacker_news",
    "x_threads",
    "linkedin",
    "instagram",
    "youtube_shorts",
    "devto_hashnode",
]

PLATFORM_INSTRUCTIONS = {
    "hacker_news": "Format as a 'Show HN' post: concise technical title, 2-sentence explanation of the problem & architecture, zero marketing hype, invite technical feedback.",
    "x_threads": "Format for X/Threads: under 280 characters, punchy 1-line hook, 1-line solution, 2 hashtags max.",
    "linkedin": "Format for LinkedIn: founder-style story (Hook -> Problem -> Solution -> Takeaway), short readable paragraphs, 3-5 hashtags.",
    "instagram": "Format for Instagram: scroll-stopping first line for a Reel/carousel caption, short bullet points, 8-10 niche hashtags at the bottom.",
    "youtube_shorts": "Format as a 30-second YouTube Shorts / Reel script with timestamps: [0:00-0:03 HOOK], [0:03-0:20 DEMO], [0:20-0:30 CTA].",
    "devto_hashnode": "Format as a Dev.to / Hashnode markdown article with # Title, ## The Problem, ## The Solution, and ## Quick Start.",
}

DEFAULT_PROFILE = {
    "name": "Tech Founder",
    "voice": "direct, builder-focused, concise, no fluff",
    "niche": "developer tools, Linux, open-source, AI",
}


def load_profile(path: Path) -> dict:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return DEFAULT_PROFILE


def call_ollama(prompt: str, model: str = "llama3.2") -> str | None:
    url = "http://localhost:11434/api/generate"
    payload = json.dumps({"model": model, "prompt": prompt, "stream": False}).encode("utf-8")
    req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data.get("response", "").strip()
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
        return None


def fallback_draft(platform: str, title: str, summary: str, profile: dict) -> str:
    voice = profile.get("voice", "direct")
    if platform == "hacker_news":
        return f"Show HN: {title} – {summary[:120]}\n\nBuilt this to solve a real workflow pain point. Zero-cost & open-source."
    if platform == "x_threads":
        return f"Just shipped {title}.\n\n{summary[:180]}\n\nOpen-source & free. Feedback welcome!"
    if platform == "linkedin":
        return f"I built {title} ({voice}).\n\nProblem & Solution:\n{summary[:300]}\n\nCheck it out on GitHub."
    if platform == "instagram":
        return f"{title} — built in public.\n\n{summary[:150]}\n\n#opensource #dev #techfounder"
    if platform == "youtube_shorts":
        return f"[HOOK - 0:03] Stop wasting time on this.\n[DEMO - 0:20] Here is {title}: {summary[:120]}\n[CTA - 0:05] Link in bio / GitHub."
    return f"# {title}\n\n{summary}\n"


def fetch_live_trends(limit: int = 30) -> list[str]:
    trends: list[str] = []
    # 1. Hacker News top stories
    try:
        with urllib.request.urlopen("https://hacker-news.firebaseio.com/v0/topstories.json", timeout=5) as resp:
            ids = json.loads(resp.read().decode("utf-8"))[:limit]
        for item_id in ids:
            with urllib.request.urlopen(f"https://hacker-news.firebaseio.com/v0/item/{item_id}.json", timeout=5) as r:
                item = json.loads(r.read().decode("utf-8"))
                if item and item.get("title"):
                    trends.append(item["title"])
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
        pass

    # 2. Reddit r/programming & r/LocalLLaMA hot posts (if under limit)
    for sub in ("programming", "LocalLLaMA"):
        if len(trends) >= limit:
            break
        try:
            req = urllib.request.Request(
                f"https://www.reddit.com/r/{sub}/hot.json?limit=15",
                headers={"User-Agent": "riri-cli/0.2"},
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            for post in data.get("data", {}).get("children", []):
                title = post.get("data", {}).get("title")
                if title and len(trends) < limit:
                    trends.append(title)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
            pass

    # 3. Optional: agent-reach CLI if installed (pulls X/YouTube/web trends)
    import shutil
    import subprocess
    if shutil.which("agent-reach") and len(trends) < limit:
        for channel, query in (("youtube", "AI developer tools"), ("x", "open source AI")):
            if len(trends) >= limit:
                break
            try:
                res = subprocess.run(
                    ["agent-reach", channel, "search", query],
                    capture_output=True, text=True, timeout=10, check=False,
                )
                if res.returncode == 0 and res.stdout.strip():
                    data = json.loads(res.stdout)
                    items = data if isinstance(data, list) else data.get("results", [])
                    for item in items[:5]:
                        title = item.get("title") or item.get("text")
                        if title and len(trends) < limit:
                            trends.append(str(title)[:120])
            except (OSError, TimeoutError, json.JSONDecodeError):
                pass

    return trends[:limit]


def generate_for_platform(
    platform: str,
    title: str,
    source_text: str,
    profile: dict,
    model: str,
    use_ai: bool,
    trends: list[str] | None = None,
) -> str:
    if use_ai:
        trend_ctx = f"\nCurrent trending tech topics: {', '.join(trends)}\n" if trends else ""
        plat_guide = PLATFORM_INSTRUCTIONS.get(platform, "")
        prompt = (
            f"You are Riri, an AI launch & content engine. "
            f"Author voice: {profile.get('voice')}. Niche: {profile.get('niche')}.\n"
            f"Platform: {platform}. Rules: {plat_guide}\n"
            f"Topic: '{title}'.{trend_ctx}\n"
            f"Source material:\n{source_text[:1500]}\n"
        )
        ai_out = call_ollama(prompt, model=model)
        if ai_out:
            return ai_out
    return fallback_draft(platform, title, source_text.strip().splitlines()[0] if source_text.strip() else title, profile)


def cmd_launch(args: argparse.Namespace) -> int:
    source_path = Path(args.source)
    if not source_path.exists():
        print(f"Error: {source_path} not found.", file=sys.stderr)
        return 1

    source_text = source_path.read_text(encoding="utf-8", errors="ignore")
    profile = load_profile(Path(args.profile))
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    trends = fetch_live_trends() if getattr(args, "trends", False) else []
    if trends:
        print(f"Loaded {len(trends)} live trends from Hacker News.")

    for platform in PLATFORMS:
        content = generate_for_platform(
            platform=platform,
            title=args.title,
            source_text=source_text,
            profile=profile,
            model=args.model,
            use_ai=not args.offline,
            trends=trends,
        )
        out_file = out_dir / f"{platform}.md"
        out_file.write_text(content + "\n", encoding="utf-8")
        print(f"Generated {out_file}")

    return 0


def cmd_schedule(args: argparse.Namespace) -> int:
    import os
    import time

    queue_file = Path(args.queue)
    if args.add:
        out_dir = Path(args.dir)
        if not out_dir.exists():
            print(f"Error: {out_dir} not found.", file=sys.stderr)
            return 1
        queue = json.loads(queue_file.read_text(encoding="utf-8")) if queue_file.exists() else []
        now = time.time()
        for idx, md_file in enumerate(sorted(out_dir.glob("*.md"))):
            queue.append({
                "platform": md_file.stem,
                "content": md_file.read_text(encoding="utf-8"),
                "publish_at": now + idx * args.interval_hours * 3600,
                "status": "pending",
            })
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        print(f"Queued {len(queue)} posts in {queue_file} (every {args.interval_hours}h).")
        return 0

    if args.run:
        if not queue_file.exists():
            print("Queue is empty.")
            return 0
        webhook_url = os.environ.get("RIRI_WEBHOOK_URL", "").strip()
        queue = json.loads(queue_file.read_text(encoding="utf-8"))
        now = time.time()
        for item in queue:
            if item["status"] == "pending" and item["publish_at"] <= now:
                if webhook_url:
                    status, _ = post_json(webhook_url, {"platform": item["platform"], "content": item["content"]})
                    print(f"[scheduled] {item['platform']}: HTTP {status}")
                    item["status"] = "published"
                else:
                    print(f"[dry-run] {item['platform']} is due (set RIRI_WEBHOOK_URL to publish).")
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        return 0

    print("Use --add to queue posts or --run to publish due posts.")
    return 0


def cmd_render(args: argparse.Namespace) -> int:
    import shutil
    import subprocess

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    title = args.title.replace("'", "")
    hook = args.hook.replace("'", "")

    img_out = out_dir / "post_image.png"
    if shutil.which("magick"):
        subprocess.run(
            [
                "magick", "-size", "1080x1080", "xc:#0f172a",
                "-gravity", "center", "-fill", "#38bdf8", "-pointsize", "64",
                "-annotate", "+0-80", title,
                "-fill", "#f8fafc", "-pointsize", "36",
                "-annotate", "+0+60", hook,
                str(img_out),
            ],
            check=False,
        )
        if img_out.exists():
            print(f"Rendered {img_out}")
    else:
        print("Warning: ImageMagick ('magick') not found; skipping image render.")

    vid_out = out_dir / "reel.mp4"
    if shutil.which("ffmpeg"):
        if args.bg and Path(args.bg).exists():
            vf = (
                "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
                f"drawtext=text='{title}':fontcolor=white:fontsize=64:x=(w-text_w)/2:y=h*0.35,"
                f"drawtext=text='{hook}':fontcolor=#38bdf8:fontsize=40:x=(w-text_w)/2:y=h*0.45"
            )
            cmd = ["ffmpeg", "-y", "-i", args.bg, "-t", "10", "-vf", vf, "-c:a", "copy", str(vid_out)]
        else:
            vf = (
                f"drawtext=text='{title}':fontcolor=white:fontsize=64:x=(w-text_w)/2:y=h*0.40,"
                f"drawtext=text='{hook}':fontcolor=#38bdf8:fontsize=40:x=(w-text_w)/2:y=h*0.50"
            )
            cmd = ["ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=#0f172a:s=1080x1920:d=8", "-vf", vf, str(vid_out)]
        subprocess.run(cmd, capture_output=True, check=False)
        if vid_out.exists():
            print(f"Rendered {vid_out}")
    else:
        print("Warning: ffmpeg not found; skipping video render.")

    return 0


def cmd_schedule(args: argparse.Namespace) -> int:
    import os
    import time

    queue_file = Path(args.queue)
    if args.add:
        out_dir = Path(args.dir)
        if not out_dir.exists():
            print(f"Error: {out_dir} not found.", file=sys.stderr)
            return 1
        queue = json.loads(queue_file.read_text(encoding="utf-8")) if queue_file.exists() else []
        now = time.time()
        for idx, md_file in enumerate(sorted(out_dir.glob("*.md"))):
            queue.append({
                "platform": md_file.stem,
                "content": md_file.read_text(encoding="utf-8"),
                "publish_at": now + idx * args.interval_hours * 3600,
                "status": "pending",
            })
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        print(f"Queued {len(queue)} posts in {queue_file} (every {args.interval_hours}h).")
        return 0

    if args.run:
        if not queue_file.exists():
            print("Queue is empty.")
            return 0
        webhook_url = os.environ.get("RIRI_WEBHOOK_URL", "").strip()
        queue = json.loads(queue_file.read_text(encoding="utf-8"))
        now = time.time()
        for item in queue:
            if item["status"] == "pending" and item["publish_at"] <= now:
                if webhook_url:
                    status, _ = post_json(webhook_url, {"platform": item["platform"], "content": item["content"]})
                    print(f"[scheduled] {item['platform']}: HTTP {status}")
                    item["status"] = "published"
                else:
                    print(f"[dry-run] {item['platform']} is due (set RIRI_WEBHOOK_URL to publish).")
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        return 0

    print("Use --add to queue posts or --run to publish due posts.")
    return 0


def cmd_consult(args: argparse.Namespace) -> int:
    idea = args.idea or input("What is your idea, product, or topic? ").strip()
    goal = args.goal or input("What is your goal? (e.g. GitHub stars, followers, leads): ").strip() or "engagement & growth"
    audience = args.audience or input("Who is your target audience? (e.g. developers, founders): ").strip() or "tech builders & founders"

    profile = load_profile(Path(args.profile))
    trends = fetch_live_trends() if args.trends else []
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    strategy_prompt = (
        f"You are Riri, a senior Social Media Consultancy Firm. "
        f"Client voice: {profile.get('voice')}. Niche: {profile.get('niche')}.\n"
        f"Idea: {idea}\nGoal: {goal}\nTarget Audience: {audience}\n"
        f"Live Trends: {', '.join(trends[:10]) if trends else 'N/A'}\n"
        "Give: 1) Best 3 platforms & why, 2) 3 high-converting hook angles, 3) Posting schedule."
    )
    strategy = call_ollama(strategy_prompt, model=args.model) if not args.offline else None
    if not strategy:
        strategy = (
            f"# Riri Consultancy Strategy\n\n"
            f"- **Idea:** {idea}\n- **Goal:** {goal}\n- **Audience:** {audience}\n\n"
            f"## Top 3 Platforms\n1. **X / Threads** — fast hooks & developer reach\n"
            f"2. **LinkedIn** — founder credibility & B2B leads\n"
            f"3. **YouTube Shorts / Instagram Reels** — high-discovery video\n"
        )
    (out_dir / "strategy.md").write_text(strategy + "\n", encoding="utf-8")
    print(f"Generated {out_dir / 'strategy.md'}")

    source_text = f"Idea: {idea}\nGoal: {goal}\nAudience: {audience}"
    for platform in PLATFORMS:
        content = generate_for_platform(
            platform=platform,
            title=idea,
            source_text=source_text,
            profile=profile,
            model=args.model,
            use_ai=not args.offline,
            trends=trends,
        )
        out_file = out_dir / f"{platform}.md"
        out_file.write_text(content + "\n", encoding="utf-8")
        print(f"Generated {out_file}")

    return 0


def cmd_schedule(args: argparse.Namespace) -> int:
    import os
    import time

    queue_file = Path(args.queue)
    if args.add:
        out_dir = Path(args.dir)
        if not out_dir.exists():
            print(f"Error: {out_dir} not found.", file=sys.stderr)
            return 1
        queue = json.loads(queue_file.read_text(encoding="utf-8")) if queue_file.exists() else []
        now = time.time()
        for idx, md_file in enumerate(sorted(out_dir.glob("*.md"))):
            queue.append({
                "platform": md_file.stem,
                "content": md_file.read_text(encoding="utf-8"),
                "publish_at": now + idx * args.interval_hours * 3600,
                "status": "pending",
            })
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        print(f"Queued {len(queue)} posts in {queue_file} (every {args.interval_hours}h).")
        return 0

    if args.run:
        if not queue_file.exists():
            print("Queue is empty.")
            return 0
        webhook_url = os.environ.get("RIRI_WEBHOOK_URL", "").strip()
        queue = json.loads(queue_file.read_text(encoding="utf-8"))
        now = time.time()
        for item in queue:
            if item["status"] == "pending" and item["publish_at"] <= now:
                if webhook_url:
                    status, _ = post_json(webhook_url, {"platform": item["platform"], "content": item["content"]})
                    print(f"[scheduled] {item['platform']}: HTTP {status}")
                    item["status"] = "published"
                else:
                    print(f"[dry-run] {item['platform']} is due (set RIRI_WEBHOOK_URL to publish).")
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        return 0

    print("Use --add to queue posts or --run to publish due posts.")
    return 0


def cmd_render(args: argparse.Namespace) -> int:
    import shutil
    import subprocess

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    title = args.title.replace("'", "")
    hook = args.hook.replace("'", "")

    img_out = out_dir / "post_image.png"
    if shutil.which("magick"):
        subprocess.run(
            [
                "magick", "-size", "1080x1080", "xc:#0f172a",
                "-gravity", "center", "-fill", "#38bdf8", "-pointsize", "64",
                "-annotate", "+0-80", title,
                "-fill", "#f8fafc", "-pointsize", "36",
                "-annotate", "+0+60", hook,
                str(img_out),
            ],
            check=False,
        )
        if img_out.exists():
            print(f"Rendered {img_out}")
    else:
        print("Warning: ImageMagick ('magick') not found; skipping image render.")

    vid_out = out_dir / "reel.mp4"
    if shutil.which("ffmpeg"):
        if args.bg and Path(args.bg).exists():
            vf = (
                "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
                f"drawtext=text='{title}':fontcolor=white:fontsize=64:x=(w-text_w)/2:y=h*0.35,"
                f"drawtext=text='{hook}':fontcolor=#38bdf8:fontsize=40:x=(w-text_w)/2:y=h*0.45"
            )
            cmd = ["ffmpeg", "-y", "-i", args.bg, "-t", "10", "-vf", vf, "-c:a", "copy", str(vid_out)]
        else:
            vf = (
                f"drawtext=text='{title}':fontcolor=white:fontsize=64:x=(w-text_w)/2:y=h*0.40,"
                f"drawtext=text='{hook}':fontcolor=#38bdf8:fontsize=40:x=(w-text_w)/2:y=h*0.50"
            )
            cmd = ["ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=#0f172a:s=1080x1920:d=8", "-vf", vf, str(vid_out)]
        subprocess.run(cmd, capture_output=True, check=False)
        if vid_out.exists():
            print(f"Rendered {vid_out}")
    else:
        print("Warning: ffmpeg not found; skipping video render.")

    return 0


def cmd_schedule(args: argparse.Namespace) -> int:
    import os
    import time

    queue_file = Path(args.queue)
    if args.add:
        out_dir = Path(args.dir)
        if not out_dir.exists():
            print(f"Error: {out_dir} not found.", file=sys.stderr)
            return 1
        queue = json.loads(queue_file.read_text(encoding="utf-8")) if queue_file.exists() else []
        now = time.time()
        for idx, md_file in enumerate(sorted(out_dir.glob("*.md"))):
            queue.append({
                "platform": md_file.stem,
                "content": md_file.read_text(encoding="utf-8"),
                "publish_at": now + idx * args.interval_hours * 3600,
                "status": "pending",
            })
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        print(f"Queued {len(queue)} posts in {queue_file} (every {args.interval_hours}h).")
        return 0

    if args.run:
        if not queue_file.exists():
            print("Queue is empty.")
            return 0
        webhook_url = os.environ.get("RIRI_WEBHOOK_URL", "").strip()
        queue = json.loads(queue_file.read_text(encoding="utf-8"))
        now = time.time()
        for item in queue:
            if item["status"] == "pending" and item["publish_at"] <= now:
                if webhook_url:
                    status, _ = post_json(webhook_url, {"platform": item["platform"], "content": item["content"]})
                    print(f"[scheduled] {item['platform']}: HTTP {status}")
                    item["status"] = "published"
                else:
                    print(f"[dry-run] {item['platform']} is due (set RIRI_WEBHOOK_URL to publish).")
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        return 0

    print("Use --add to queue posts or --run to publish due posts.")
    return 0


def post_json(url: str, payload: dict, headers: dict[str, str] | None = None) -> tuple[int, str]:
    req_headers = {"Content-Type": "application/json", **(headers or {})}
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=req_headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status, resp.read().decode("utf-8", errors="ignore")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", errors="ignore")
    except urllib.error.URLError as exc:
        return 0


def cmd_schedule(args: argparse.Namespace) -> int:
    import os
    import time

    queue_file = Path(args.queue)
    if args.add:
        out_dir = Path(args.dir)
        if not out_dir.exists():
            print(f"Error: {out_dir} not found.", file=sys.stderr)
            return 1
        queue = json.loads(queue_file.read_text(encoding="utf-8")) if queue_file.exists() else []
        now = time.time()
        for idx, md_file in enumerate(sorted(out_dir.glob("*.md"))):
            queue.append({
                "platform": md_file.stem,
                "content": md_file.read_text(encoding="utf-8"),
                "publish_at": now + idx * args.interval_hours * 3600,
                "status": "pending",
            })
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        print(f"Queued {len(queue)} posts in {queue_file} (every {args.interval_hours}h).")
        return 0

    if args.run:
        if not queue_file.exists():
            print("Queue is empty.")
            return 0
        webhook_url = os.environ.get("RIRI_WEBHOOK_URL", "").strip()
        queue = json.loads(queue_file.read_text(encoding="utf-8"))
        now = time.time()
        for item in queue:
            if item["status"] == "pending" and item["publish_at"] <= now:
                if webhook_url:
                    status, _ = post_json(webhook_url, {"platform": item["platform"], "content": item["content"]})
                    print(f"[scheduled] {item['platform']}: HTTP {status}")
                    item["status"] = "published"
                else:
                    print(f"[dry-run] {item['platform']} is due (set RIRI_WEBHOOK_URL to publish).")
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        return 0

    print("Use --add to queue posts or --run to publish due posts.")
    return 0


def cmd_render(args: argparse.Namespace) -> int:
    import shutil
    import subprocess

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    title = args.title.replace("'", "")
    hook = args.hook.replace("'", "")

    img_out = out_dir / "post_image.png"
    if shutil.which("magick"):
        subprocess.run(
            [
                "magick", "-size", "1080x1080", "xc:#0f172a",
                "-gravity", "center", "-fill", "#38bdf8", "-pointsize", "64",
                "-annotate", "+0-80", title,
                "-fill", "#f8fafc", "-pointsize", "36",
                "-annotate", "+0+60", hook,
                str(img_out),
            ],
            check=False,
        )
        if img_out.exists():
            print(f"Rendered {img_out}")
    else:
        print("Warning: ImageMagick ('magick') not found; skipping image render.")

    vid_out = out_dir / "reel.mp4"
    if shutil.which("ffmpeg"):
        if args.bg and Path(args.bg).exists():
            vf = (
                "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
                f"drawtext=text='{title}':fontcolor=white:fontsize=64:x=(w-text_w)/2:y=h*0.35,"
                f"drawtext=text='{hook}':fontcolor=#38bdf8:fontsize=40:x=(w-text_w)/2:y=h*0.45"
            )
            cmd = ["ffmpeg", "-y", "-i", args.bg, "-t", "10", "-vf", vf, "-c:a", "copy", str(vid_out)]
        else:
            vf = (
                f"drawtext=text='{title}':fontcolor=white:fontsize=64:x=(w-text_w)/2:y=h*0.40,"
                f"drawtext=text='{hook}':fontcolor=#38bdf8:fontsize=40:x=(w-text_w)/2:y=h*0.50"
            )
            cmd = ["ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=#0f172a:s=1080x1920:d=8", "-vf", vf, str(vid_out)]
        subprocess.run(cmd, capture_output=True, check=False)
        if vid_out.exists():
            print(f"Rendered {vid_out}")
    else:
        print("Warning: ffmpeg not found; skipping video render.")

    return 0


def cmd_schedule(args: argparse.Namespace) -> int:
    import os
    import time

    queue_file = Path(args.queue)
    if args.add:
        out_dir = Path(args.dir)
        if not out_dir.exists():
            print(f"Error: {out_dir} not found.", file=sys.stderr)
            return 1
        queue = json.loads(queue_file.read_text(encoding="utf-8")) if queue_file.exists() else []
        now = time.time()
        for idx, md_file in enumerate(sorted(out_dir.glob("*.md"))):
            queue.append({
                "platform": md_file.stem,
                "content": md_file.read_text(encoding="utf-8"),
                "publish_at": now + idx * args.interval_hours * 3600,
                "status": "pending",
            })
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        print(f"Queued {len(queue)} posts in {queue_file} (every {args.interval_hours}h).")
        return 0

    if args.run:
        if not queue_file.exists():
            print("Queue is empty.")
            return 0
        webhook_url = os.environ.get("RIRI_WEBHOOK_URL", "").strip()
        queue = json.loads(queue_file.read_text(encoding="utf-8"))
        now = time.time()
        for item in queue:
            if item["status"] == "pending" and item["publish_at"] <= now:
                if webhook_url:
                    status, _ = post_json(webhook_url, {"platform": item["platform"], "content": item["content"]})
                    print(f"[scheduled] {item['platform']}: HTTP {status}")
                    item["status"] = "published"
                else:
                    print(f"[dry-run] {item['platform']} is due (set RIRI_WEBHOOK_URL to publish).")
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        return 0

    print("Use --add to queue posts or --run to publish due posts.")
    return 0


def cmd_consult(args: argparse.Namespace) -> int:
    idea = args.idea or input("What is your idea, product, or topic? ").strip()
    goal = args.goal or input("What is your goal? (e.g. GitHub stars, followers, leads): ").strip() or "engagement & growth"
    audience = args.audience or input("Who is your target audience? (e.g. developers, founders): ").strip() or "tech builders & founders"

    profile = load_profile(Path(args.profile))
    trends = fetch_live_trends() if args.trends else []
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    strategy_prompt = (
        f"You are Riri, a senior Social Media Consultancy Firm. "
        f"Client voice: {profile.get('voice')}. Niche: {profile.get('niche')}.\n"
        f"Idea: {idea}\nGoal: {goal}\nTarget Audience: {audience}\n"
        f"Live Trends: {', '.join(trends[:10]) if trends else 'N/A'}\n"
        "Give: 1) Best 3 platforms & why, 2) 3 high-converting hook angles, 3) Posting schedule."
    )
    strategy = call_ollama(strategy_prompt, model=args.model) if not args.offline else None
    if not strategy:
        strategy = (
            f"# Riri Consultancy Strategy\n\n"
            f"- **Idea:** {idea}\n- **Goal:** {goal}\n- **Audience:** {audience}\n\n"
            f"## Top 3 Platforms\n1. **X / Threads** — fast hooks & developer reach\n"
            f"2. **LinkedIn** — founder credibility & B2B leads\n"
            f"3. **YouTube Shorts / Instagram Reels** — high-discovery video\n"
        )
    (out_dir / "strategy.md").write_text(strategy + "\n", encoding="utf-8")
    print(f"Generated {out_dir / 'strategy.md'}")

    source_text = f"Idea: {idea}\nGoal: {goal}\nAudience: {audience}"
    for platform in PLATFORMS:
        content = generate_for_platform(
            platform=platform,
            title=idea,
            source_text=source_text,
            profile=profile,
            model=args.model,
            use_ai=not args.offline,
            trends=trends,
        )
        out_file = out_dir / f"{platform}.md"
        out_file.write_text(content + "\n", encoding="utf-8")
        print(f"Generated {out_file}")

    return 0


def cmd_schedule(args: argparse.Namespace) -> int:
    import os
    import time

    queue_file = Path(args.queue)
    if args.add:
        out_dir = Path(args.dir)
        if not out_dir.exists():
            print(f"Error: {out_dir} not found.", file=sys.stderr)
            return 1
        queue = json.loads(queue_file.read_text(encoding="utf-8")) if queue_file.exists() else []
        now = time.time()
        for idx, md_file in enumerate(sorted(out_dir.glob("*.md"))):
            queue.append({
                "platform": md_file.stem,
                "content": md_file.read_text(encoding="utf-8"),
                "publish_at": now + idx * args.interval_hours * 3600,
                "status": "pending",
            })
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        print(f"Queued {len(queue)} posts in {queue_file} (every {args.interval_hours}h).")
        return 0

    if args.run:
        if not queue_file.exists():
            print("Queue is empty.")
            return 0
        webhook_url = os.environ.get("RIRI_WEBHOOK_URL", "").strip()
        queue = json.loads(queue_file.read_text(encoding="utf-8"))
        now = time.time()
        for item in queue:
            if item["status"] == "pending" and item["publish_at"] <= now:
                if webhook_url:
                    status, _ = post_json(webhook_url, {"platform": item["platform"], "content": item["content"]})
                    print(f"[scheduled] {item['platform']}: HTTP {status}")
                    item["status"] = "published"
                else:
                    print(f"[dry-run] {item['platform']} is due (set RIRI_WEBHOOK_URL to publish).")
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        return 0

    print("Use --add to queue posts or --run to publish due posts.")
    return 0


def cmd_render(args: argparse.Namespace) -> int:
    import shutil
    import subprocess

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    title = args.title.replace("'", "")
    hook = args.hook.replace("'", "")

    img_out = out_dir / "post_image.png"
    if shutil.which("magick"):
        subprocess.run(
            [
                "magick", "-size", "1080x1080", "xc:#0f172a",
                "-gravity", "center", "-fill", "#38bdf8", "-pointsize", "64",
                "-annotate", "+0-80", title,
                "-fill", "#f8fafc", "-pointsize", "36",
                "-annotate", "+0+60", hook,
                str(img_out),
            ],
            check=False,
        )
        if img_out.exists():
            print(f"Rendered {img_out}")
    else:
        print("Warning: ImageMagick ('magick') not found; skipping image render.")

    vid_out = out_dir / "reel.mp4"
    if shutil.which("ffmpeg"):
        if args.bg and Path(args.bg).exists():
            vf = (
                "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
                f"drawtext=text='{title}':fontcolor=white:fontsize=64:x=(w-text_w)/2:y=h*0.35,"
                f"drawtext=text='{hook}':fontcolor=#38bdf8:fontsize=40:x=(w-text_w)/2:y=h*0.45"
            )
            cmd = ["ffmpeg", "-y", "-i", args.bg, "-t", "10", "-vf", vf, "-c:a", "copy", str(vid_out)]
        else:
            vf = (
                f"drawtext=text='{title}':fontcolor=white:fontsize=64:x=(w-text_w)/2:y=h*0.40,"
                f"drawtext=text='{hook}':fontcolor=#38bdf8:fontsize=40:x=(w-text_w)/2:y=h*0.50"
            )
            cmd = ["ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=#0f172a:s=1080x1920:d=8", "-vf", vf, str(vid_out)]
        subprocess.run(cmd, capture_output=True, check=False)
        if vid_out.exists():
            print(f"Rendered {vid_out}")
    else:
        print("Warning: ffmpeg not found; skipping video render.")

    return 0


def cmd_schedule(args: argparse.Namespace) -> int:
    import os
    import time

    queue_file = Path(args.queue)
    if args.add:
        out_dir = Path(args.dir)
        if not out_dir.exists():
            print(f"Error: {out_dir} not found.", file=sys.stderr)
            return 1
        queue = json.loads(queue_file.read_text(encoding="utf-8")) if queue_file.exists() else []
        now = time.time()
        for idx, md_file in enumerate(sorted(out_dir.glob("*.md"))):
            queue.append({
                "platform": md_file.stem,
                "content": md_file.read_text(encoding="utf-8"),
                "publish_at": now + idx * args.interval_hours * 3600,
                "status": "pending",
            })
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        print(f"Queued {len(queue)} posts in {queue_file} (every {args.interval_hours}h).")
        return 0

    if args.run:
        if not queue_file.exists():
            print("Queue is empty.")
            return 0
        webhook_url = os.environ.get("RIRI_WEBHOOK_URL", "").strip()
        queue = json.loads(queue_file.read_text(encoding="utf-8"))
        now = time.time()
        for item in queue:
            if item["status"] == "pending" and item["publish_at"] <= now:
                if webhook_url:
                    status, _ = post_json(webhook_url, {"platform": item["platform"], "content": item["content"]})
                    print(f"[scheduled] {item['platform']}: HTTP {status}")
                    item["status"] = "published"
                else:
                    print(f"[dry-run] {item['platform']} is due (set RIRI_WEBHOOK_URL to publish).")
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        return 0

    print("Use --add to queue posts or --run to publish due posts.")
    return 0, str(exc.reason)


def cmd_publish(args: argparse.Namespace) -> int:
    out_dir = Path(args.dir)
    if not out_dir.exists():
        print(f"Error: {out_dir} not found. Run 'riri launch' first.", file=sys.stderr)
        return 1

    import os
    import subprocess
    webhook_url = os.environ.get("RIRI_WEBHOOK_URL", "").strip()
    devto_key = os.environ.get("DEVTO_API_KEY", "").strip()
    editor = os.environ.get("EDITOR", "nano")

    if not webhook_url and not devto_key:
        print("No publishing credentials set. Set RIRI_WEBHOOK_URL (n8n/Make/Zapier) or DEVTO_API_KEY.")
        return 1

    published = 0
    for md_file in sorted(out_dir.glob("*.md")):
        content = md_file.read_text(encoding="utf-8")
        if not args.yes:
            print(f"\n--- [{md_file.stem}] ---\n{content.strip()}\n")
            choice = input("Approve? [y]es / [e]dit / [s]kip: ").strip().lower()
            if choice == "e":
                subprocess.run([editor, str(md_file)], check=False)
                content = md_file.read_text(encoding="utf-8")
            elif choice != "y":
                print(f"Skipped {md_file.stem}.")
                continue

        if webhook_url:
            status, _ = post_json(webhook_url, {"platform": md_file.stem, "content": content})
            print(f"[webhook] {md_file.stem}: HTTP {status}")
            published += 1

        if devto_key and md_file.name == "devto_hashnode.md":
            title = content.splitlines()[0].lstrip("# ").strip() or "New Project"
            status, _ = post_json(
                "https://dev.to/api/articles",
                {"article": {"title": title, "body_markdown": content, "published": True}},
                headers={"api-key": devto_key},
            )
            print(f"[dev.to] HTTP {status}")
            published += 1

    return 0


def cmd_schedule(args: argparse.Namespace) -> int:
    import os
    import time

    queue_file = Path(args.queue)
    if args.add:
        out_dir = Path(args.dir)
        if not out_dir.exists():
            print(f"Error: {out_dir} not found.", file=sys.stderr)
            return 1
        queue = json.loads(queue_file.read_text(encoding="utf-8")) if queue_file.exists() else []
        now = time.time()
        for idx, md_file in enumerate(sorted(out_dir.glob("*.md"))):
            queue.append({
                "platform": md_file.stem,
                "content": md_file.read_text(encoding="utf-8"),
                "publish_at": now + idx * args.interval_hours * 3600,
                "status": "pending",
            })
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        print(f"Queued {len(queue)} posts in {queue_file} (every {args.interval_hours}h).")
        return 0

    if args.run:
        if not queue_file.exists():
            print("Queue is empty.")
            return 0
        webhook_url = os.environ.get("RIRI_WEBHOOK_URL", "").strip()
        queue = json.loads(queue_file.read_text(encoding="utf-8"))
        now = time.time()
        for item in queue:
            if item["status"] == "pending" and item["publish_at"] <= now:
                if webhook_url:
                    status, _ = post_json(webhook_url, {"platform": item["platform"], "content": item["content"]})
                    print(f"[scheduled] {item['platform']}: HTTP {status}")
                    item["status"] = "published"
                else:
                    print(f"[dry-run] {item['platform']} is due (set RIRI_WEBHOOK_URL to publish).")
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        return 0

    print("Use --add to queue posts or --run to publish due posts.")
    return 0


def cmd_render(args: argparse.Namespace) -> int:
    import shutil
    import subprocess

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    title = args.title.replace("'", "")
    hook = args.hook.replace("'", "")

    img_out = out_dir / "post_image.png"
    if shutil.which("magick"):
        subprocess.run(
            [
                "magick", "-size", "1080x1080", "xc:#0f172a",
                "-gravity", "center", "-fill", "#38bdf8", "-pointsize", "64",
                "-annotate", "+0-80", title,
                "-fill", "#f8fafc", "-pointsize", "36",
                "-annotate", "+0+60", hook,
                str(img_out),
            ],
            check=False,
        )
        if img_out.exists():
            print(f"Rendered {img_out}")
    else:
        print("Warning: ImageMagick ('magick') not found; skipping image render.")

    vid_out = out_dir / "reel.mp4"
    if shutil.which("ffmpeg"):
        if args.bg and Path(args.bg).exists():
            vf = (
                "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
                f"drawtext=text='{title}':fontcolor=white:fontsize=64:x=(w-text_w)/2:y=h*0.35,"
                f"drawtext=text='{hook}':fontcolor=#38bdf8:fontsize=40:x=(w-text_w)/2:y=h*0.45"
            )
            cmd = ["ffmpeg", "-y", "-i", args.bg, "-t", "10", "-vf", vf, "-c:a", "copy", str(vid_out)]
        else:
            vf = (
                f"drawtext=text='{title}':fontcolor=white:fontsize=64:x=(w-text_w)/2:y=h*0.40,"
                f"drawtext=text='{hook}':fontcolor=#38bdf8:fontsize=40:x=(w-text_w)/2:y=h*0.50"
            )
            cmd = ["ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=#0f172a:s=1080x1920:d=8", "-vf", vf, str(vid_out)]
        subprocess.run(cmd, capture_output=True, check=False)
        if vid_out.exists():
            print(f"Rendered {vid_out}")
    else:
        print("Warning: ffmpeg not found; skipping video render.")

    return 0


def cmd_schedule(args: argparse.Namespace) -> int:
    import os
    import time

    queue_file = Path(args.queue)
    if args.add:
        out_dir = Path(args.dir)
        if not out_dir.exists():
            print(f"Error: {out_dir} not found.", file=sys.stderr)
            return 1
        queue = json.loads(queue_file.read_text(encoding="utf-8")) if queue_file.exists() else []
        now = time.time()
        for idx, md_file in enumerate(sorted(out_dir.glob("*.md"))):
            queue.append({
                "platform": md_file.stem,
                "content": md_file.read_text(encoding="utf-8"),
                "publish_at": now + idx * args.interval_hours * 3600,
                "status": "pending",
            })
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        print(f"Queued {len(queue)} posts in {queue_file} (every {args.interval_hours}h).")
        return 0

    if args.run:
        if not queue_file.exists():
            print("Queue is empty.")
            return 0
        webhook_url = os.environ.get("RIRI_WEBHOOK_URL", "").strip()
        queue = json.loads(queue_file.read_text(encoding="utf-8"))
        now = time.time()
        for item in queue:
            if item["status"] == "pending" and item["publish_at"] <= now:
                if webhook_url:
                    status, _ = post_json(webhook_url, {"platform": item["platform"], "content": item["content"]})
                    print(f"[scheduled] {item['platform']}: HTTP {status}")
                    item["status"] = "published"
                else:
                    print(f"[dry-run] {item['platform']} is due (set RIRI_WEBHOOK_URL to publish).")
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        return 0

    print("Use --add to queue posts or --run to publish due posts.")
    return 0


def cmd_consult(args: argparse.Namespace) -> int:
    idea = args.idea or input("What is your idea, product, or topic? ").strip()
    goal = args.goal or input("What is your goal? (e.g. GitHub stars, followers, leads): ").strip() or "engagement & growth"
    audience = args.audience or input("Who is your target audience? (e.g. developers, founders): ").strip() or "tech builders & founders"

    profile = load_profile(Path(args.profile))
    trends = fetch_live_trends() if args.trends else []
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    strategy_prompt = (
        f"You are Riri, a senior Social Media Consultancy Firm. "
        f"Client voice: {profile.get('voice')}. Niche: {profile.get('niche')}.\n"
        f"Idea: {idea}\nGoal: {goal}\nTarget Audience: {audience}\n"
        f"Live Trends: {', '.join(trends[:10]) if trends else 'N/A'}\n"
        "Give: 1) Best 3 platforms & why, 2) 3 high-converting hook angles, 3) Posting schedule."
    )
    strategy = call_ollama(strategy_prompt, model=args.model) if not args.offline else None
    if not strategy:
        strategy = (
            f"# Riri Consultancy Strategy\n\n"
            f"- **Idea:** {idea}\n- **Goal:** {goal}\n- **Audience:** {audience}\n\n"
            f"## Top 3 Platforms\n1. **X / Threads** — fast hooks & developer reach\n"
            f"2. **LinkedIn** — founder credibility & B2B leads\n"
            f"3. **YouTube Shorts / Instagram Reels** — high-discovery video\n"
        )
    (out_dir / "strategy.md").write_text(strategy + "\n", encoding="utf-8")
    print(f"Generated {out_dir / 'strategy.md'}")

    source_text = f"Idea: {idea}\nGoal: {goal}\nAudience: {audience}"
    for platform in PLATFORMS:
        content = generate_for_platform(
            platform=platform,
            title=idea,
            source_text=source_text,
            profile=profile,
            model=args.model,
            use_ai=not args.offline,
            trends=trends,
        )
        out_file = out_dir / f"{platform}.md"
        out_file.write_text(content + "\n", encoding="utf-8")
        print(f"Generated {out_file}")

    return 0


def cmd_schedule(args: argparse.Namespace) -> int:
    import os
    import time

    queue_file = Path(args.queue)
    if args.add:
        out_dir = Path(args.dir)
        if not out_dir.exists():
            print(f"Error: {out_dir} not found.", file=sys.stderr)
            return 1
        queue = json.loads(queue_file.read_text(encoding="utf-8")) if queue_file.exists() else []
        now = time.time()
        for idx, md_file in enumerate(sorted(out_dir.glob("*.md"))):
            queue.append({
                "platform": md_file.stem,
                "content": md_file.read_text(encoding="utf-8"),
                "publish_at": now + idx * args.interval_hours * 3600,
                "status": "pending",
            })
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        print(f"Queued {len(queue)} posts in {queue_file} (every {args.interval_hours}h).")
        return 0

    if args.run:
        if not queue_file.exists():
            print("Queue is empty.")
            return 0
        webhook_url = os.environ.get("RIRI_WEBHOOK_URL", "").strip()
        queue = json.loads(queue_file.read_text(encoding="utf-8"))
        now = time.time()
        for item in queue:
            if item["status"] == "pending" and item["publish_at"] <= now:
                if webhook_url:
                    status, _ = post_json(webhook_url, {"platform": item["platform"], "content": item["content"]})
                    print(f"[scheduled] {item['platform']}: HTTP {status}")
                    item["status"] = "published"
                else:
                    print(f"[dry-run] {item['platform']} is due (set RIRI_WEBHOOK_URL to publish).")
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        return 0

    print("Use --add to queue posts or --run to publish due posts.")
    return 0


def cmd_render(args: argparse.Namespace) -> int:
    import shutil
    import subprocess

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    title = args.title.replace("'", "")
    hook = args.hook.replace("'", "")

    img_out = out_dir / "post_image.png"
    if shutil.which("magick"):
        subprocess.run(
            [
                "magick", "-size", "1080x1080", "xc:#0f172a",
                "-gravity", "center", "-fill", "#38bdf8", "-pointsize", "64",
                "-annotate", "+0-80", title,
                "-fill", "#f8fafc", "-pointsize", "36",
                "-annotate", "+0+60", hook,
                str(img_out),
            ],
            check=False,
        )
        if img_out.exists():
            print(f"Rendered {img_out}")
    else:
        print("Warning: ImageMagick ('magick') not found; skipping image render.")

    vid_out = out_dir / "reel.mp4"
    if shutil.which("ffmpeg"):
        if args.bg and Path(args.bg).exists():
            vf = (
                "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
                f"drawtext=text='{title}':fontcolor=white:fontsize=64:x=(w-text_w)/2:y=h*0.35,"
                f"drawtext=text='{hook}':fontcolor=#38bdf8:fontsize=40:x=(w-text_w)/2:y=h*0.45"
            )
            cmd = ["ffmpeg", "-y", "-i", args.bg, "-t", "10", "-vf", vf, "-c:a", "copy", str(vid_out)]
        else:
            vf = (
                f"drawtext=text='{title}':fontcolor=white:fontsize=64:x=(w-text_w)/2:y=h*0.40,"
                f"drawtext=text='{hook}':fontcolor=#38bdf8:fontsize=40:x=(w-text_w)/2:y=h*0.50"
            )
            cmd = ["ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=#0f172a:s=1080x1920:d=8", "-vf", vf, str(vid_out)]
        subprocess.run(cmd, capture_output=True, check=False)
        if vid_out.exists():
            print(f"Rendered {vid_out}")
    else:
        print("Warning: ffmpeg not found; skipping video render.")

    return 0


def cmd_schedule(args: argparse.Namespace) -> int:
    import os
    import time

    queue_file = Path(args.queue)
    if args.add:
        out_dir = Path(args.dir)
        if not out_dir.exists():
            print(f"Error: {out_dir} not found.", file=sys.stderr)
            return 1
        queue = json.loads(queue_file.read_text(encoding="utf-8")) if queue_file.exists() else []
        now = time.time()
        for idx, md_file in enumerate(sorted(out_dir.glob("*.md"))):
            queue.append({
                "platform": md_file.stem,
                "content": md_file.read_text(encoding="utf-8"),
                "publish_at": now + idx * args.interval_hours * 3600,
                "status": "pending",
            })
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        print(f"Queued {len(queue)} posts in {queue_file} (every {args.interval_hours}h).")
        return 0

    if args.run:
        if not queue_file.exists():
            print("Queue is empty.")
            return 0
        webhook_url = os.environ.get("RIRI_WEBHOOK_URL", "").strip()
        queue = json.loads(queue_file.read_text(encoding="utf-8"))
        now = time.time()
        for item in queue:
            if item["status"] == "pending" and item["publish_at"] <= now:
                if webhook_url:
                    status, _ = post_json(webhook_url, {"platform": item["platform"], "content": item["content"]})
                    print(f"[scheduled] {item['platform']}: HTTP {status}")
                    item["status"] = "published"
                else:
                    print(f"[dry-run] {item['platform']} is due (set RIRI_WEBHOOK_URL to publish).")
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        return 0

    print("Use --add to queue posts or --run to publish due posts.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="riri",
        description="Riri: 100% open-source, zero-cost AI Personal-Brand & Launch Engine.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_launch = sub.add_parser("launch", help="Generate multi-platform launch content from a README or paper")
    p_launch.add_argument("--title", required=True, help="Project or paper title")
    p_launch.add_argument("--source", default="README.md", help="Path to README.md or notes")
    p_launch.add_argument("--profile", default="profile.json", help="Path to personal voice profile JSON")
    p_launch.add_argument("--out", default="output", help="Output directory for generated drafts")
    p_launch.add_argument("--model", default="llama3.2", help="Local Ollama model name")
    p_launch.add_argument("--offline", action="store_true", help="Use offline templates without calling Ollama")
    p_launch.add_argument("--trends", action="store_true", help="Fetch live Hacker News trends for hooks & hashtags")

    p_pub = sub.add_parser("publish", help="Auto-publish generated drafts via webhook (n8n/Make) or API")
    p_pub.add_argument("--dir", default="output", help="Directory containing generated .md drafts")
    p_pub.add_argument("--yes", "-y", action="store_true", help="Skip interactive approval prompt")

    p_consult = sub.add_parser("consult", help="Interactive social media consultancy mode (idea -> strategy + posts)")
    p_consult.add_argument("--idea", default="", help="Your idea, product, or topic")
    p_consult.add_argument("--goal", default="", help="Goal (e.g. GitHub stars, leads, followers)")
    p_consult.add_argument("--audience", default="", help="Target audience")
    p_consult.add_argument("--profile", default="profile.json", help="Path to personal voice profile JSON")
    p_consult.add_argument("--out", default="output", help="Output directory")
    p_consult.add_argument("--model", default="llama3.2", help="Local Ollama model name")
    p_consult.add_argument("--trends", action="store_true", help="Include live trends")
    p_consult.add_argument("--offline", action="store_true", help="Use offline templates")

    p_render = sub.add_parser("render", help="Render a 1080x1080 post image and 1080x1920 Reel video")
    p_render.add_argument("--title", required=True, help="Title text on the image/video")
    p_render.add_argument("--hook", default="Built in public. Open source.", help="Hook/subtitle text")
    p_render.add_argument("--bg", default="", help="Optional background .mp4 video path")
    p_render.add_argument("--out", default="output", help="Output directory")

    p_sched = sub.add_parser("schedule", help="Queue posts and auto-publish on schedule")
    p_sched.add_argument("--add", action="store_true", help="Add output/*.md drafts to schedule queue")
    p_sched.add_argument("--run", action="store_true", help="Publish all due posts in queue")
    p_sched.add_argument("--dir", default="output", help="Directory containing .md drafts")
    p_sched.add_argument("--queue", default="queue.json", help="Schedule queue JSON file")
    p_sched.add_argument("--interval-hours", type=float, default=4.0, help="Hours between queued posts")

    args = parser.parse_args()
    if args.command == "launch":
        return cmd_launch(args)
    if args.command == "publish":
        return cmd_publish(args)
    if args.command == "consult":
        return cmd_consult(args)
    if args.command == "render":
        return cmd_render(args)
    if args.command == "schedule":
        return cmd_schedule(args)
    return 0


def cmd_schedule(args: argparse.Namespace) -> int:
    import os
    import time

    queue_file = Path(args.queue)
    if args.add:
        out_dir = Path(args.dir)
        if not out_dir.exists():
            print(f"Error: {out_dir} not found.", file=sys.stderr)
            return 1
        queue = json.loads(queue_file.read_text(encoding="utf-8")) if queue_file.exists() else []
        now = time.time()
        for idx, md_file in enumerate(sorted(out_dir.glob("*.md"))):
            queue.append({
                "platform": md_file.stem,
                "content": md_file.read_text(encoding="utf-8"),
                "publish_at": now + idx * args.interval_hours * 3600,
                "status": "pending",
            })
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        print(f"Queued {len(queue)} posts in {queue_file} (every {args.interval_hours}h).")
        return 0

    if args.run:
        if not queue_file.exists():
            print("Queue is empty.")
            return 0
        webhook_url = os.environ.get("RIRI_WEBHOOK_URL", "").strip()
        queue = json.loads(queue_file.read_text(encoding="utf-8"))
        now = time.time()
        for item in queue:
            if item["status"] == "pending" and item["publish_at"] <= now:
                if webhook_url:
                    status, _ = post_json(webhook_url, {"platform": item["platform"], "content": item["content"]})
                    print(f"[scheduled] {item['platform']}: HTTP {status}")
                    item["status"] = "published"
                else:
                    print(f"[dry-run] {item['platform']} is due (set RIRI_WEBHOOK_URL to publish).")
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        return 0

    print("Use --add to queue posts or --run to publish due posts.")
    return 0


def cmd_render(args: argparse.Namespace) -> int:
    import shutil
    import subprocess

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    title = args.title.replace("'", "")
    hook = args.hook.replace("'", "")

    img_out = out_dir / "post_image.png"
    if shutil.which("magick"):
        subprocess.run(
            [
                "magick", "-size", "1080x1080", "xc:#0f172a",
                "-gravity", "center", "-fill", "#38bdf8", "-pointsize", "64",
                "-annotate", "+0-80", title,
                "-fill", "#f8fafc", "-pointsize", "36",
                "-annotate", "+0+60", hook,
                str(img_out),
            ],
            check=False,
        )
        if img_out.exists():
            print(f"Rendered {img_out}")
    else:
        print("Warning: ImageMagick ('magick') not found; skipping image render.")

    vid_out = out_dir / "reel.mp4"
    if shutil.which("ffmpeg"):
        if args.bg and Path(args.bg).exists():
            vf = (
                "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
                f"drawtext=text='{title}':fontcolor=white:fontsize=64:x=(w-text_w)/2:y=h*0.35,"
                f"drawtext=text='{hook}':fontcolor=#38bdf8:fontsize=40:x=(w-text_w)/2:y=h*0.45"
            )
            cmd = ["ffmpeg", "-y", "-i", args.bg, "-t", "10", "-vf", vf, "-c:a", "copy", str(vid_out)]
        else:
            vf = (
                f"drawtext=text='{title}':fontcolor=white:fontsize=64:x=(w-text_w)/2:y=h*0.40,"
                f"drawtext=text='{hook}':fontcolor=#38bdf8:fontsize=40:x=(w-text_w)/2:y=h*0.50"
            )
            cmd = ["ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=#0f172a:s=1080x1920:d=8", "-vf", vf, str(vid_out)]
        subprocess.run(cmd, capture_output=True, check=False)
        if vid_out.exists():
            print(f"Rendered {vid_out}")
    else:
        print("Warning: ffmpeg not found; skipping video render.")

    return 0


def cmd_schedule(args: argparse.Namespace) -> int:
    import os
    import time

    queue_file = Path(args.queue)
    if args.add:
        out_dir = Path(args.dir)
        if not out_dir.exists():
            print(f"Error: {out_dir} not found.", file=sys.stderr)
            return 1
        queue = json.loads(queue_file.read_text(encoding="utf-8")) if queue_file.exists() else []
        now = time.time()
        for idx, md_file in enumerate(sorted(out_dir.glob("*.md"))):
            queue.append({
                "platform": md_file.stem,
                "content": md_file.read_text(encoding="utf-8"),
                "publish_at": now + idx * args.interval_hours * 3600,
                "status": "pending",
            })
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        print(f"Queued {len(queue)} posts in {queue_file} (every {args.interval_hours}h).")
        return 0

    if args.run:
        if not queue_file.exists():
            print("Queue is empty.")
            return 0
        webhook_url = os.environ.get("RIRI_WEBHOOK_URL", "").strip()
        queue = json.loads(queue_file.read_text(encoding="utf-8"))
        now = time.time()
        for item in queue:
            if item["status"] == "pending" and item["publish_at"] <= now:
                if webhook_url:
                    status, _ = post_json(webhook_url, {"platform": item["platform"], "content": item["content"]})
                    print(f"[scheduled] {item['platform']}: HTTP {status}")
                    item["status"] = "published"
                else:
                    print(f"[dry-run] {item['platform']} is due (set RIRI_WEBHOOK_URL to publish).")
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        return 0

    print("Use --add to queue posts or --run to publish due posts.")
    return 0


def cmd_consult(args: argparse.Namespace) -> int:
    idea = args.idea or input("What is your idea, product, or topic? ").strip()
    goal = args.goal or input("What is your goal? (e.g. GitHub stars, followers, leads): ").strip() or "engagement & growth"
    audience = args.audience or input("Who is your target audience? (e.g. developers, founders): ").strip() or "tech builders & founders"

    profile = load_profile(Path(args.profile))
    trends = fetch_live_trends() if args.trends else []
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    strategy_prompt = (
        f"You are Riri, a senior Social Media Consultancy Firm. "
        f"Client voice: {profile.get('voice')}. Niche: {profile.get('niche')}.\n"
        f"Idea: {idea}\nGoal: {goal}\nTarget Audience: {audience}\n"
        f"Live Trends: {', '.join(trends[:10]) if trends else 'N/A'}\n"
        "Give: 1) Best 3 platforms & why, 2) 3 high-converting hook angles, 3) Posting schedule."
    )
    strategy = call_ollama(strategy_prompt, model=args.model) if not args.offline else None
    if not strategy:
        strategy = (
            f"# Riri Consultancy Strategy\n\n"
            f"- **Idea:** {idea}\n- **Goal:** {goal}\n- **Audience:** {audience}\n\n"
            f"## Top 3 Platforms\n1. **X / Threads** — fast hooks & developer reach\n"
            f"2. **LinkedIn** — founder credibility & B2B leads\n"
            f"3. **YouTube Shorts / Instagram Reels** — high-discovery video\n"
        )
    (out_dir / "strategy.md").write_text(strategy + "\n", encoding="utf-8")
    print(f"Generated {out_dir / 'strategy.md'}")

    source_text = f"Idea: {idea}\nGoal: {goal}\nAudience: {audience}"
    for platform in PLATFORMS:
        content = generate_for_platform(
            platform=platform,
            title=idea,
            source_text=source_text,
            profile=profile,
            model=args.model,
            use_ai=not args.offline,
            trends=trends,
        )
        out_file = out_dir / f"{platform}.md"
        out_file.write_text(content + "\n", encoding="utf-8")
        print(f"Generated {out_file}")

    return 0


def cmd_schedule(args: argparse.Namespace) -> int:
    import os
    import time

    queue_file = Path(args.queue)
    if args.add:
        out_dir = Path(args.dir)
        if not out_dir.exists():
            print(f"Error: {out_dir} not found.", file=sys.stderr)
            return 1
        queue = json.loads(queue_file.read_text(encoding="utf-8")) if queue_file.exists() else []
        now = time.time()
        for idx, md_file in enumerate(sorted(out_dir.glob("*.md"))):
            queue.append({
                "platform": md_file.stem,
                "content": md_file.read_text(encoding="utf-8"),
                "publish_at": now + idx * args.interval_hours * 3600,
                "status": "pending",
            })
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        print(f"Queued {len(queue)} posts in {queue_file} (every {args.interval_hours}h).")
        return 0

    if args.run:
        if not queue_file.exists():
            print("Queue is empty.")
            return 0
        webhook_url = os.environ.get("RIRI_WEBHOOK_URL", "").strip()
        queue = json.loads(queue_file.read_text(encoding="utf-8"))
        now = time.time()
        for item in queue:
            if item["status"] == "pending" and item["publish_at"] <= now:
                if webhook_url:
                    status, _ = post_json(webhook_url, {"platform": item["platform"], "content": item["content"]})
                    print(f"[scheduled] {item['platform']}: HTTP {status}")
                    item["status"] = "published"
                else:
                    print(f"[dry-run] {item['platform']} is due (set RIRI_WEBHOOK_URL to publish).")
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        return 0

    print("Use --add to queue posts or --run to publish due posts.")
    return 0


def cmd_render(args: argparse.Namespace) -> int:
    import shutil
    import subprocess

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    title = args.title.replace("'", "")
    hook = args.hook.replace("'", "")

    img_out = out_dir / "post_image.png"
    if shutil.which("magick"):
        subprocess.run(
            [
                "magick", "-size", "1080x1080", "xc:#0f172a",
                "-gravity", "center", "-fill", "#38bdf8", "-pointsize", "64",
                "-annotate", "+0-80", title,
                "-fill", "#f8fafc", "-pointsize", "36",
                "-annotate", "+0+60", hook,
                str(img_out),
            ],
            check=False,
        )
        if img_out.exists():
            print(f"Rendered {img_out}")
    else:
        print("Warning: ImageMagick ('magick') not found; skipping image render.")

    vid_out = out_dir / "reel.mp4"
    if shutil.which("ffmpeg"):
        if args.bg and Path(args.bg).exists():
            vf = (
                "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
                f"drawtext=text='{title}':fontcolor=white:fontsize=64:x=(w-text_w)/2:y=h*0.35,"
                f"drawtext=text='{hook}':fontcolor=#38bdf8:fontsize=40:x=(w-text_w)/2:y=h*0.45"
            )
            cmd = ["ffmpeg", "-y", "-i", args.bg, "-t", "10", "-vf", vf, "-c:a", "copy", str(vid_out)]
        else:
            vf = (
                f"drawtext=text='{title}':fontcolor=white:fontsize=64:x=(w-text_w)/2:y=h*0.40,"
                f"drawtext=text='{hook}':fontcolor=#38bdf8:fontsize=40:x=(w-text_w)/2:y=h*0.50"
            )
            cmd = ["ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=#0f172a:s=1080x1920:d=8", "-vf", vf, str(vid_out)]
        subprocess.run(cmd, capture_output=True, check=False)
        if vid_out.exists():
            print(f"Rendered {vid_out}")
    else:
        print("Warning: ffmpeg not found; skipping video render.")

    return 0


def cmd_schedule(args: argparse.Namespace) -> int:
    import os
    import time

    queue_file = Path(args.queue)
    if args.add:
        out_dir = Path(args.dir)
        if not out_dir.exists():
            print(f"Error: {out_dir} not found.", file=sys.stderr)
            return 1
        queue = json.loads(queue_file.read_text(encoding="utf-8")) if queue_file.exists() else []
        now = time.time()
        for idx, md_file in enumerate(sorted(out_dir.glob("*.md"))):
            queue.append({
                "platform": md_file.stem,
                "content": md_file.read_text(encoding="utf-8"),
                "publish_at": now + idx * args.interval_hours * 3600,
                "status": "pending",
            })
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        print(f"Queued {len(queue)} posts in {queue_file} (every {args.interval_hours}h).")
        return 0

    if args.run:
        if not queue_file.exists():
            print("Queue is empty.")
            return 0
        webhook_url = os.environ.get("RIRI_WEBHOOK_URL", "").strip()
        queue = json.loads(queue_file.read_text(encoding="utf-8"))
        now = time.time()
        for item in queue:
            if item["status"] == "pending" and item["publish_at"] <= now:
                if webhook_url:
                    status, _ = post_json(webhook_url, {"platform": item["platform"], "content": item["content"]})
                    print(f"[scheduled] {item['platform']}: HTTP {status}")
                    item["status"] = "published"
                else:
                    print(f"[dry-run] {item['platform']} is due (set RIRI_WEBHOOK_URL to publish).")
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        return 0

    print("Use --add to queue posts or --run to publish due posts.")
    return 0


def post_json(url: str, payload: dict, headers: dict[str, str] | None = None) -> tuple[int, str]:
    req_headers = {"Content-Type": "application/json", **(headers or {})}
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=req_headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status, resp.read().decode("utf-8", errors="ignore")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", errors="ignore")
    except urllib.error.URLError as exc:
        return 0


def cmd_schedule(args: argparse.Namespace) -> int:
    import os
    import time

    queue_file = Path(args.queue)
    if args.add:
        out_dir = Path(args.dir)
        if not out_dir.exists():
            print(f"Error: {out_dir} not found.", file=sys.stderr)
            return 1
        queue = json.loads(queue_file.read_text(encoding="utf-8")) if queue_file.exists() else []
        now = time.time()
        for idx, md_file in enumerate(sorted(out_dir.glob("*.md"))):
            queue.append({
                "platform": md_file.stem,
                "content": md_file.read_text(encoding="utf-8"),
                "publish_at": now + idx * args.interval_hours * 3600,
                "status": "pending",
            })
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        print(f"Queued {len(queue)} posts in {queue_file} (every {args.interval_hours}h).")
        return 0

    if args.run:
        if not queue_file.exists():
            print("Queue is empty.")
            return 0
        webhook_url = os.environ.get("RIRI_WEBHOOK_URL", "").strip()
        queue = json.loads(queue_file.read_text(encoding="utf-8"))
        now = time.time()
        for item in queue:
            if item["status"] == "pending" and item["publish_at"] <= now:
                if webhook_url:
                    status, _ = post_json(webhook_url, {"platform": item["platform"], "content": item["content"]})
                    print(f"[scheduled] {item['platform']}: HTTP {status}")
                    item["status"] = "published"
                else:
                    print(f"[dry-run] {item['platform']} is due (set RIRI_WEBHOOK_URL to publish).")
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        return 0

    print("Use --add to queue posts or --run to publish due posts.")
    return 0


def cmd_render(args: argparse.Namespace) -> int:
    import shutil
    import subprocess

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    title = args.title.replace("'", "")
    hook = args.hook.replace("'", "")

    img_out = out_dir / "post_image.png"
    if shutil.which("magick"):
        subprocess.run(
            [
                "magick", "-size", "1080x1080", "xc:#0f172a",
                "-gravity", "center", "-fill", "#38bdf8", "-pointsize", "64",
                "-annotate", "+0-80", title,
                "-fill", "#f8fafc", "-pointsize", "36",
                "-annotate", "+0+60", hook,
                str(img_out),
            ],
            check=False,
        )
        if img_out.exists():
            print(f"Rendered {img_out}")
    else:
        print("Warning: ImageMagick ('magick') not found; skipping image render.")

    vid_out = out_dir / "reel.mp4"
    if shutil.which("ffmpeg"):
        if args.bg and Path(args.bg).exists():
            vf = (
                "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
                f"drawtext=text='{title}':fontcolor=white:fontsize=64:x=(w-text_w)/2:y=h*0.35,"
                f"drawtext=text='{hook}':fontcolor=#38bdf8:fontsize=40:x=(w-text_w)/2:y=h*0.45"
            )
            cmd = ["ffmpeg", "-y", "-i", args.bg, "-t", "10", "-vf", vf, "-c:a", "copy", str(vid_out)]
        else:
            vf = (
                f"drawtext=text='{title}':fontcolor=white:fontsize=64:x=(w-text_w)/2:y=h*0.40,"
                f"drawtext=text='{hook}':fontcolor=#38bdf8:fontsize=40:x=(w-text_w)/2:y=h*0.50"
            )
            cmd = ["ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=#0f172a:s=1080x1920:d=8", "-vf", vf, str(vid_out)]
        subprocess.run(cmd, capture_output=True, check=False)
        if vid_out.exists():
            print(f"Rendered {vid_out}")
    else:
        print("Warning: ffmpeg not found; skipping video render.")

    return 0


def cmd_schedule(args: argparse.Namespace) -> int:
    import os
    import time

    queue_file = Path(args.queue)
    if args.add:
        out_dir = Path(args.dir)
        if not out_dir.exists():
            print(f"Error: {out_dir} not found.", file=sys.stderr)
            return 1
        queue = json.loads(queue_file.read_text(encoding="utf-8")) if queue_file.exists() else []
        now = time.time()
        for idx, md_file in enumerate(sorted(out_dir.glob("*.md"))):
            queue.append({
                "platform": md_file.stem,
                "content": md_file.read_text(encoding="utf-8"),
                "publish_at": now + idx * args.interval_hours * 3600,
                "status": "pending",
            })
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        print(f"Queued {len(queue)} posts in {queue_file} (every {args.interval_hours}h).")
        return 0

    if args.run:
        if not queue_file.exists():
            print("Queue is empty.")
            return 0
        webhook_url = os.environ.get("RIRI_WEBHOOK_URL", "").strip()
        queue = json.loads(queue_file.read_text(encoding="utf-8"))
        now = time.time()
        for item in queue:
            if item["status"] == "pending" and item["publish_at"] <= now:
                if webhook_url:
                    status, _ = post_json(webhook_url, {"platform": item["platform"], "content": item["content"]})
                    print(f"[scheduled] {item['platform']}: HTTP {status}")
                    item["status"] = "published"
                else:
                    print(f"[dry-run] {item['platform']} is due (set RIRI_WEBHOOK_URL to publish).")
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        return 0

    print("Use --add to queue posts or --run to publish due posts.")
    return 0


def cmd_consult(args: argparse.Namespace) -> int:
    idea = args.idea or input("What is your idea, product, or topic? ").strip()
    goal = args.goal or input("What is your goal? (e.g. GitHub stars, followers, leads): ").strip() or "engagement & growth"
    audience = args.audience or input("Who is your target audience? (e.g. developers, founders): ").strip() or "tech builders & founders"

    profile = load_profile(Path(args.profile))
    trends = fetch_live_trends() if args.trends else []
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    strategy_prompt = (
        f"You are Riri, a senior Social Media Consultancy Firm. "
        f"Client voice: {profile.get('voice')}. Niche: {profile.get('niche')}.\n"
        f"Idea: {idea}\nGoal: {goal}\nTarget Audience: {audience}\n"
        f"Live Trends: {', '.join(trends[:10]) if trends else 'N/A'}\n"
        "Give: 1) Best 3 platforms & why, 2) 3 high-converting hook angles, 3) Posting schedule."
    )
    strategy = call_ollama(strategy_prompt, model=args.model) if not args.offline else None
    if not strategy:
        strategy = (
            f"# Riri Consultancy Strategy\n\n"
            f"- **Idea:** {idea}\n- **Goal:** {goal}\n- **Audience:** {audience}\n\n"
            f"## Top 3 Platforms\n1. **X / Threads** — fast hooks & developer reach\n"
            f"2. **LinkedIn** — founder credibility & B2B leads\n"
            f"3. **YouTube Shorts / Instagram Reels** — high-discovery video\n"
        )
    (out_dir / "strategy.md").write_text(strategy + "\n", encoding="utf-8")
    print(f"Generated {out_dir / 'strategy.md'}")

    source_text = f"Idea: {idea}\nGoal: {goal}\nAudience: {audience}"
    for platform in PLATFORMS:
        content = generate_for_platform(
            platform=platform,
            title=idea,
            source_text=source_text,
            profile=profile,
            model=args.model,
            use_ai=not args.offline,
            trends=trends,
        )
        out_file = out_dir / f"{platform}.md"
        out_file.write_text(content + "\n", encoding="utf-8")
        print(f"Generated {out_file}")

    return 0


def cmd_schedule(args: argparse.Namespace) -> int:
    import os
    import time

    queue_file = Path(args.queue)
    if args.add:
        out_dir = Path(args.dir)
        if not out_dir.exists():
            print(f"Error: {out_dir} not found.", file=sys.stderr)
            return 1
        queue = json.loads(queue_file.read_text(encoding="utf-8")) if queue_file.exists() else []
        now = time.time()
        for idx, md_file in enumerate(sorted(out_dir.glob("*.md"))):
            queue.append({
                "platform": md_file.stem,
                "content": md_file.read_text(encoding="utf-8"),
                "publish_at": now + idx * args.interval_hours * 3600,
                "status": "pending",
            })
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        print(f"Queued {len(queue)} posts in {queue_file} (every {args.interval_hours}h).")
        return 0

    if args.run:
        if not queue_file.exists():
            print("Queue is empty.")
            return 0
        webhook_url = os.environ.get("RIRI_WEBHOOK_URL", "").strip()
        queue = json.loads(queue_file.read_text(encoding="utf-8"))
        now = time.time()
        for item in queue:
            if item["status"] == "pending" and item["publish_at"] <= now:
                if webhook_url:
                    status, _ = post_json(webhook_url, {"platform": item["platform"], "content": item["content"]})
                    print(f"[scheduled] {item['platform']}: HTTP {status}")
                    item["status"] = "published"
                else:
                    print(f"[dry-run] {item['platform']} is due (set RIRI_WEBHOOK_URL to publish).")
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        return 0

    print("Use --add to queue posts or --run to publish due posts.")
    return 0


def cmd_render(args: argparse.Namespace) -> int:
    import shutil
    import subprocess

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    title = args.title.replace("'", "")
    hook = args.hook.replace("'", "")

    img_out = out_dir / "post_image.png"
    if shutil.which("magick"):
        subprocess.run(
            [
                "magick", "-size", "1080x1080", "xc:#0f172a",
                "-gravity", "center", "-fill", "#38bdf8", "-pointsize", "64",
                "-annotate", "+0-80", title,
                "-fill", "#f8fafc", "-pointsize", "36",
                "-annotate", "+0+60", hook,
                str(img_out),
            ],
            check=False,
        )
        if img_out.exists():
            print(f"Rendered {img_out}")
    else:
        print("Warning: ImageMagick ('magick') not found; skipping image render.")

    vid_out = out_dir / "reel.mp4"
    if shutil.which("ffmpeg"):
        if args.bg and Path(args.bg).exists():
            vf = (
                "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
                f"drawtext=text='{title}':fontcolor=white:fontsize=64:x=(w-text_w)/2:y=h*0.35,"
                f"drawtext=text='{hook}':fontcolor=#38bdf8:fontsize=40:x=(w-text_w)/2:y=h*0.45"
            )
            cmd = ["ffmpeg", "-y", "-i", args.bg, "-t", "10", "-vf", vf, "-c:a", "copy", str(vid_out)]
        else:
            vf = (
                f"drawtext=text='{title}':fontcolor=white:fontsize=64:x=(w-text_w)/2:y=h*0.40,"
                f"drawtext=text='{hook}':fontcolor=#38bdf8:fontsize=40:x=(w-text_w)/2:y=h*0.50"
            )
            cmd = ["ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=#0f172a:s=1080x1920:d=8", "-vf", vf, str(vid_out)]
        subprocess.run(cmd, capture_output=True, check=False)
        if vid_out.exists():
            print(f"Rendered {vid_out}")
    else:
        print("Warning: ffmpeg not found; skipping video render.")

    return 0


def cmd_schedule(args: argparse.Namespace) -> int:
    import os
    import time

    queue_file = Path(args.queue)
    if args.add:
        out_dir = Path(args.dir)
        if not out_dir.exists():
            print(f"Error: {out_dir} not found.", file=sys.stderr)
            return 1
        queue = json.loads(queue_file.read_text(encoding="utf-8")) if queue_file.exists() else []
        now = time.time()
        for idx, md_file in enumerate(sorted(out_dir.glob("*.md"))):
            queue.append({
                "platform": md_file.stem,
                "content": md_file.read_text(encoding="utf-8"),
                "publish_at": now + idx * args.interval_hours * 3600,
                "status": "pending",
            })
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        print(f"Queued {len(queue)} posts in {queue_file} (every {args.interval_hours}h).")
        return 0

    if args.run:
        if not queue_file.exists():
            print("Queue is empty.")
            return 0
        webhook_url = os.environ.get("RIRI_WEBHOOK_URL", "").strip()
        queue = json.loads(queue_file.read_text(encoding="utf-8"))
        now = time.time()
        for item in queue:
            if item["status"] == "pending" and item["publish_at"] <= now:
                if webhook_url:
                    status, _ = post_json(webhook_url, {"platform": item["platform"], "content": item["content"]})
                    print(f"[scheduled] {item['platform']}: HTTP {status}")
                    item["status"] = "published"
                else:
                    print(f"[dry-run] {item['platform']} is due (set RIRI_WEBHOOK_URL to publish).")
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        return 0

    print("Use --add to queue posts or --run to publish due posts.")
    return 0, str(exc.reason)


def cmd_publish(args: argparse.Namespace) -> int:
    out_dir = Path(args.dir)
    if not out_dir.exists():
        print(f"Error: {out_dir} not found. Run 'riri launch' first.", file=sys.stderr)
        return 1

    import os
    import subprocess
    webhook_url = os.environ.get("RIRI_WEBHOOK_URL", "").strip()
    devto_key = os.environ.get("DEVTO_API_KEY", "").strip()
    editor = os.environ.get("EDITOR", "nano")

    if not webhook_url and not devto_key:
        print("No publishing credentials set. Set RIRI_WEBHOOK_URL (n8n/Make/Zapier) or DEVTO_API_KEY.")
        return 1

    published = 0
    for md_file in sorted(out_dir.glob("*.md")):
        content = md_file.read_text(encoding="utf-8")
        if not args.yes:
            print(f"\n--- [{md_file.stem}] ---\n{content.strip()}\n")
            choice = input("Approve? [y]es / [e]dit / [s]kip: ").strip().lower()
            if choice == "e":
                subprocess.run([editor, str(md_file)], check=False)
                content = md_file.read_text(encoding="utf-8")
            elif choice != "y":
                print(f"Skipped {md_file.stem}.")
                continue

        if webhook_url:
            status, _ = post_json(webhook_url, {"platform": md_file.stem, "content": content})
            print(f"[webhook] {md_file.stem}: HTTP {status}")
            published += 1

        if devto_key and md_file.name == "devto_hashnode.md":
            title = content.splitlines()[0].lstrip("# ").strip() or "New Project"
            status, _ = post_json(
                "https://dev.to/api/articles",
                {"article": {"title": title, "body_markdown": content, "published": True}},
                headers={"api-key": devto_key},
            )
            print(f"[dev.to] HTTP {status}")
            published += 1

    return 0


def cmd_schedule(args: argparse.Namespace) -> int:
    import os
    import time

    queue_file = Path(args.queue)
    if args.add:
        out_dir = Path(args.dir)
        if not out_dir.exists():
            print(f"Error: {out_dir} not found.", file=sys.stderr)
            return 1
        queue = json.loads(queue_file.read_text(encoding="utf-8")) if queue_file.exists() else []
        now = time.time()
        for idx, md_file in enumerate(sorted(out_dir.glob("*.md"))):
            queue.append({
                "platform": md_file.stem,
                "content": md_file.read_text(encoding="utf-8"),
                "publish_at": now + idx * args.interval_hours * 3600,
                "status": "pending",
            })
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        print(f"Queued {len(queue)} posts in {queue_file} (every {args.interval_hours}h).")
        return 0

    if args.run:
        if not queue_file.exists():
            print("Queue is empty.")
            return 0
        webhook_url = os.environ.get("RIRI_WEBHOOK_URL", "").strip()
        queue = json.loads(queue_file.read_text(encoding="utf-8"))
        now = time.time()
        for item in queue:
            if item["status"] == "pending" and item["publish_at"] <= now:
                if webhook_url:
                    status, _ = post_json(webhook_url, {"platform": item["platform"], "content": item["content"]})
                    print(f"[scheduled] {item['platform']}: HTTP {status}")
                    item["status"] = "published"
                else:
                    print(f"[dry-run] {item['platform']} is due (set RIRI_WEBHOOK_URL to publish).")
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        return 0

    print("Use --add to queue posts or --run to publish due posts.")
    return 0


def cmd_render(args: argparse.Namespace) -> int:
    import shutil
    import subprocess

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    title = args.title.replace("'", "")
    hook = args.hook.replace("'", "")

    img_out = out_dir / "post_image.png"
    if shutil.which("magick"):
        subprocess.run(
            [
                "magick", "-size", "1080x1080", "xc:#0f172a",
                "-gravity", "center", "-fill", "#38bdf8", "-pointsize", "64",
                "-annotate", "+0-80", title,
                "-fill", "#f8fafc", "-pointsize", "36",
                "-annotate", "+0+60", hook,
                str(img_out),
            ],
            check=False,
        )
        if img_out.exists():
            print(f"Rendered {img_out}")
    else:
        print("Warning: ImageMagick ('magick') not found; skipping image render.")

    vid_out = out_dir / "reel.mp4"
    if shutil.which("ffmpeg"):
        if args.bg and Path(args.bg).exists():
            vf = (
                "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
                f"drawtext=text='{title}':fontcolor=white:fontsize=64:x=(w-text_w)/2:y=h*0.35,"
                f"drawtext=text='{hook}':fontcolor=#38bdf8:fontsize=40:x=(w-text_w)/2:y=h*0.45"
            )
            cmd = ["ffmpeg", "-y", "-i", args.bg, "-t", "10", "-vf", vf, "-c:a", "copy", str(vid_out)]
        else:
            vf = (
                f"drawtext=text='{title}':fontcolor=white:fontsize=64:x=(w-text_w)/2:y=h*0.40,"
                f"drawtext=text='{hook}':fontcolor=#38bdf8:fontsize=40:x=(w-text_w)/2:y=h*0.50"
            )
            cmd = ["ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=#0f172a:s=1080x1920:d=8", "-vf", vf, str(vid_out)]
        subprocess.run(cmd, capture_output=True, check=False)
        if vid_out.exists():
            print(f"Rendered {vid_out}")
    else:
        print("Warning: ffmpeg not found; skipping video render.")

    return 0


def cmd_schedule(args: argparse.Namespace) -> int:
    import os
    import time

    queue_file = Path(args.queue)
    if args.add:
        out_dir = Path(args.dir)
        if not out_dir.exists():
            print(f"Error: {out_dir} not found.", file=sys.stderr)
            return 1
        queue = json.loads(queue_file.read_text(encoding="utf-8")) if queue_file.exists() else []
        now = time.time()
        for idx, md_file in enumerate(sorted(out_dir.glob("*.md"))):
            queue.append({
                "platform": md_file.stem,
                "content": md_file.read_text(encoding="utf-8"),
                "publish_at": now + idx * args.interval_hours * 3600,
                "status": "pending",
            })
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        print(f"Queued {len(queue)} posts in {queue_file} (every {args.interval_hours}h).")
        return 0

    if args.run:
        if not queue_file.exists():
            print("Queue is empty.")
            return 0
        webhook_url = os.environ.get("RIRI_WEBHOOK_URL", "").strip()
        queue = json.loads(queue_file.read_text(encoding="utf-8"))
        now = time.time()
        for item in queue:
            if item["status"] == "pending" and item["publish_at"] <= now:
                if webhook_url:
                    status, _ = post_json(webhook_url, {"platform": item["platform"], "content": item["content"]})
                    print(f"[scheduled] {item['platform']}: HTTP {status}")
                    item["status"] = "published"
                else:
                    print(f"[dry-run] {item['platform']} is due (set RIRI_WEBHOOK_URL to publish).")
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        return 0

    print("Use --add to queue posts or --run to publish due posts.")
    return 0


def cmd_consult(args: argparse.Namespace) -> int:
    idea = args.idea or input("What is your idea, product, or topic? ").strip()
    goal = args.goal or input("What is your goal? (e.g. GitHub stars, followers, leads): ").strip() or "engagement & growth"
    audience = args.audience or input("Who is your target audience? (e.g. developers, founders): ").strip() or "tech builders & founders"

    profile = load_profile(Path(args.profile))
    trends = fetch_live_trends() if args.trends else []
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    strategy_prompt = (
        f"You are Riri, a senior Social Media Consultancy Firm. "
        f"Client voice: {profile.get('voice')}. Niche: {profile.get('niche')}.\n"
        f"Idea: {idea}\nGoal: {goal}\nTarget Audience: {audience}\n"
        f"Live Trends: {', '.join(trends[:10]) if trends else 'N/A'}\n"
        "Give: 1) Best 3 platforms & why, 2) 3 high-converting hook angles, 3) Posting schedule."
    )
    strategy = call_ollama(strategy_prompt, model=args.model) if not args.offline else None
    if not strategy:
        strategy = (
            f"# Riri Consultancy Strategy\n\n"
            f"- **Idea:** {idea}\n- **Goal:** {goal}\n- **Audience:** {audience}\n\n"
            f"## Top 3 Platforms\n1. **X / Threads** — fast hooks & developer reach\n"
            f"2. **LinkedIn** — founder credibility & B2B leads\n"
            f"3. **YouTube Shorts / Instagram Reels** — high-discovery video\n"
        )
    (out_dir / "strategy.md").write_text(strategy + "\n", encoding="utf-8")
    print(f"Generated {out_dir / 'strategy.md'}")

    source_text = f"Idea: {idea}\nGoal: {goal}\nAudience: {audience}"
    for platform in PLATFORMS:
        content = generate_for_platform(
            platform=platform,
            title=idea,
            source_text=source_text,
            profile=profile,
            model=args.model,
            use_ai=not args.offline,
            trends=trends,
        )
        out_file = out_dir / f"{platform}.md"
        out_file.write_text(content + "\n", encoding="utf-8")
        print(f"Generated {out_file}")

    return 0


def cmd_schedule(args: argparse.Namespace) -> int:
    import os
    import time

    queue_file = Path(args.queue)
    if args.add:
        out_dir = Path(args.dir)
        if not out_dir.exists():
            print(f"Error: {out_dir} not found.", file=sys.stderr)
            return 1
        queue = json.loads(queue_file.read_text(encoding="utf-8")) if queue_file.exists() else []
        now = time.time()
        for idx, md_file in enumerate(sorted(out_dir.glob("*.md"))):
            queue.append({
                "platform": md_file.stem,
                "content": md_file.read_text(encoding="utf-8"),
                "publish_at": now + idx * args.interval_hours * 3600,
                "status": "pending",
            })
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        print(f"Queued {len(queue)} posts in {queue_file} (every {args.interval_hours}h).")
        return 0

    if args.run:
        if not queue_file.exists():
            print("Queue is empty.")
            return 0
        webhook_url = os.environ.get("RIRI_WEBHOOK_URL", "").strip()
        queue = json.loads(queue_file.read_text(encoding="utf-8"))
        now = time.time()
        for item in queue:
            if item["status"] == "pending" and item["publish_at"] <= now:
                if webhook_url:
                    status, _ = post_json(webhook_url, {"platform": item["platform"], "content": item["content"]})
                    print(f"[scheduled] {item['platform']}: HTTP {status}")
                    item["status"] = "published"
                else:
                    print(f"[dry-run] {item['platform']} is due (set RIRI_WEBHOOK_URL to publish).")
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        return 0

    print("Use --add to queue posts or --run to publish due posts.")
    return 0


def cmd_render(args: argparse.Namespace) -> int:
    import shutil
    import subprocess

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    title = args.title.replace("'", "")
    hook = args.hook.replace("'", "")

    img_out = out_dir / "post_image.png"
    if shutil.which("magick"):
        subprocess.run(
            [
                "magick", "-size", "1080x1080", "xc:#0f172a",
                "-gravity", "center", "-fill", "#38bdf8", "-pointsize", "64",
                "-annotate", "+0-80", title,
                "-fill", "#f8fafc", "-pointsize", "36",
                "-annotate", "+0+60", hook,
                str(img_out),
            ],
            check=False,
        )
        if img_out.exists():
            print(f"Rendered {img_out}")
    else:
        print("Warning: ImageMagick ('magick') not found; skipping image render.")

    vid_out = out_dir / "reel.mp4"
    if shutil.which("ffmpeg"):
        if args.bg and Path(args.bg).exists():
            vf = (
                "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
                f"drawtext=text='{title}':fontcolor=white:fontsize=64:x=(w-text_w)/2:y=h*0.35,"
                f"drawtext=text='{hook}':fontcolor=#38bdf8:fontsize=40:x=(w-text_w)/2:y=h*0.45"
            )
            cmd = ["ffmpeg", "-y", "-i", args.bg, "-t", "10", "-vf", vf, "-c:a", "copy", str(vid_out)]
        else:
            vf = (
                f"drawtext=text='{title}':fontcolor=white:fontsize=64:x=(w-text_w)/2:y=h*0.40,"
                f"drawtext=text='{hook}':fontcolor=#38bdf8:fontsize=40:x=(w-text_w)/2:y=h*0.50"
            )
            cmd = ["ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=#0f172a:s=1080x1920:d=8", "-vf", vf, str(vid_out)]
        subprocess.run(cmd, capture_output=True, check=False)
        if vid_out.exists():
            print(f"Rendered {vid_out}")
    else:
        print("Warning: ffmpeg not found; skipping video render.")

    return 0


def cmd_schedule(args: argparse.Namespace) -> int:
    import os
    import time

    queue_file = Path(args.queue)
    if args.add:
        out_dir = Path(args.dir)
        if not out_dir.exists():
            print(f"Error: {out_dir} not found.", file=sys.stderr)
            return 1
        queue = json.loads(queue_file.read_text(encoding="utf-8")) if queue_file.exists() else []
        now = time.time()
        for idx, md_file in enumerate(sorted(out_dir.glob("*.md"))):
            queue.append({
                "platform": md_file.stem,
                "content": md_file.read_text(encoding="utf-8"),
                "publish_at": now + idx * args.interval_hours * 3600,
                "status": "pending",
            })
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        print(f"Queued {len(queue)} posts in {queue_file} (every {args.interval_hours}h).")
        return 0

    if args.run:
        if not queue_file.exists():
            print("Queue is empty.")
            return 0
        webhook_url = os.environ.get("RIRI_WEBHOOK_URL", "").strip()
        queue = json.loads(queue_file.read_text(encoding="utf-8"))
        now = time.time()
        for item in queue:
            if item["status"] == "pending" and item["publish_at"] <= now:
                if webhook_url:
                    status, _ = post_json(webhook_url, {"platform": item["platform"], "content": item["content"]})
                    print(f"[scheduled] {item['platform']}: HTTP {status}")
                    item["status"] = "published"
                else:
                    print(f"[dry-run] {item['platform']} is due (set RIRI_WEBHOOK_URL to publish).")
        queue_file.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        return 0

    print("Use --add to queue posts or --run to publish due posts.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
