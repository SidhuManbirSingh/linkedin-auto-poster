"""Publish the next queued LinkedIn post from posts.csv using the LinkedIn Posts API."""

import csv
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
POSTS_FILE = BASE_DIR / "posts.csv"
STATE_FILE = BASE_DIR / "state.json"

LINKEDIN_USERINFO_URL = "https://api.linkedin.com/v2/userinfo"
LINKEDIN_POSTS_URL = "https://api.linkedin.com/rest/posts"
MIN_SCHEDULE_HOURS = 36

# Reserved characters in LinkedIn's Little Text format (excluding '#' for hashtags,
# which is handled separately so #Hashtag remains clickable).
RESERVED_CHARS_RE = re.compile(r"([\\|{}@\[\]()<>*_~])")
STANDALONE_HASH_RE = re.compile(r"#(?![A-Za-z0-9_])")


def escape_little_text(text: str) -> str:
    """Escape LinkedIn Little Text reserved characters while keeping #hashtags clickable."""
    escaped = RESERVED_CHARS_RE.sub(r"\\\1", text)
    return STANDALONE_HASH_RE.sub(r"\\#", escaped)


def load_posts(path: Path) -> list[str]:
    """Load non-empty post texts from the 'Text' column of posts.csv."""
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames or "Text" not in reader.fieldnames:
            raise ValueError(f"Expected 'Text' column in {path}, found {reader.fieldnames}")
        return [row["Text"].strip() for row in reader if row.get("Text", "").strip()]


def load_state(path: Path) -> dict:
    """Load queue state from state.json, initializing defaults if missing."""
    if not path.exists():
        return {"next_index": 0, "last_posted_at": None}
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    return {
        "next_index": int(data.get("next_index", 0)),
        "last_posted_at": data.get("last_posted_at"),
    }


def save_state(path: Path, state: dict) -> None:
    """Persist updated queue state to state.json."""
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(state, handle, indent=2)
        handle.write("\n")


def should_skip_for_schedule(state: dict) -> bool:
    """Guard against back-to-back scheduled runs on 31-day month transitions."""
    if os.getenv("GITHUB_EVENT_NAME") != "schedule":
        return False
    last_posted = state.get("last_posted_at")
    if not last_posted:
        return False
    last_dt = datetime.fromisoformat(last_posted.replace("Z", "+00:00"))
    elapsed_hours = (datetime.now(timezone.utc) - last_dt).total_seconds() / 3600
    if elapsed_hours < MIN_SCHEDULE_HOURS:
        print(
            f"Skipping scheduled run: last post was {elapsed_hours:.1f}h ago "
            f"(minimum {MIN_SCHEDULE_HOURS}h)."
        )
        return True
    return False


def get_author_urn(token: str) -> str:
    """Resolve the LinkedIn author URN from env var or the OpenID userinfo endpoint."""
    configured = os.getenv("LINKEDIN_PERSON_URN", "").strip()
    if configured:
        return configured if configured.startswith("urn:li:") else f"urn:li:person:{configured}"

    req = urllib.request.Request(
        LINKEDIN_USERINFO_URL,
        headers={"Authorization": f"Bearer {token}"},
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        profile = json.loads(resp.read().decode("utf-8"))
    sub = profile.get("sub")
    if not sub:
        raise RuntimeError(f"Missing 'sub' in LinkedIn userinfo response: {profile}")
    return f"urn:li:person:{sub}"


def publish_post(token: str, author_urn: str, commentary: str) -> str:
    """Publish a public post via LinkedIn /rest/posts and return the post ID."""
    api_version = os.getenv("LINKEDIN_API_VERSION", "202611").strip() or "202611"
    payload = {
        "author": author_urn,
        "commentary": commentary,
        "visibility": "PUBLIC",
        "distribution": {
            "feedDistribution": "MAIN_FEED",
            "targetEntities": [],
            "thirdPartyDistributionChannels": [],
        },
        "lifecycleState": "PUBLISHED",
        "isReshareDisabledByCreator": False,
    }
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        LINKEDIN_POSTS_URL,
        data=body,
        headers={
            "Authorization": f"Bearer {token}",
            "LinkedIn-Version": api_version,
            "X-Restli-Protocol-Version": "2.0.0",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.headers.get("x-restli-id", "(no x-restli-id header)")


def main() -> int:
    dry_run = "--dry-run" in sys.argv or os.getenv("DRY_RUN", "").lower() == "true"
    posts = load_posts(POSTS_FILE)
    state = load_state(STATE_FILE)

    idx = state["next_index"]
    if idx >= len(posts):
        print(f"Queue complete: all {len(posts)} posts have been published.")
        return 0

    if not dry_run and should_skip_for_schedule(state):
        return 0

    raw_text = posts[idx]
    escaped_text = escape_little_text(raw_text)

    if dry_run:
        print(f"[DRY RUN] Post {idx + 1}/{len(posts)}")
        print("--- RAW TEXT ---")
        print(raw_text)
        print("--- ESCAPED COMMENTARY ---")
        print(escaped_text)
        return 0

    token = os.getenv("LINKEDIN_ACCESS_TOKEN", "").strip()
    if not token:
        print(
            "Error: LINKEDIN_ACCESS_TOKEN is not set. Add it to GitHub Actions secrets.",
            file=sys.stderr,
        )
        return 1

    try:
        author_urn = get_author_urn(token)
        post_id = publish_post(token, author_urn, escaped_text)
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        print(f"LinkedIn API error {exc.code}: {err_body}", file=sys.stderr)
        if exc.code in (401, 403):
            print(
                "Hint: Regenerate your 60-day LINKEDIN_ACCESS_TOKEN with "
                "'openid', 'profile', and 'w_member_social' scopes.",
                file=sys.stderr,
            )
        return 1

    state["next_index"] = idx + 1
    state["last_posted_at"] = datetime.now(timezone.utc).isoformat()
    save_state(STATE_FILE, state)
    print(f"Published post {idx + 1}/{len(posts)} successfully. ID: {post_id}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
