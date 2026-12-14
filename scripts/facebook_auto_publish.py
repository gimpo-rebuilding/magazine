import html
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

RSS_URL = os.environ.get("RSS_URL", "https://gimpo-rebuilding.github.io/magazine/rss.xml")
SITE_BASE_URL = os.environ.get("SITE_BASE_URL", "https://gimpo-rebuilding.github.io/magazine").rstrip("/")
ARTICLES_DIR = Path(os.environ.get("ARTICLES_DIR", "articles"))
PAGE_ID = os.environ.get("FB_PAGE_ID", "1419273054612017")
FB_TOKEN = os.environ.get("FB_TOKEN", "")
STATE_PATH = Path(os.environ.get("STATE_PATH", "state/facebook_published.json"))
MODE = os.environ.get("RUN_MODE", "publish")  # publish | dry_run | bootstrap
ENABLED = os.environ.get("FB_AUTO_PUBLISH_ENABLED", "false").lower() == "true"
MAX_POSTS = int(os.environ.get("MAX_POSTS_PER_RUN", "3"))
TOKEN_EXPIRES_AT = os.environ.get("FB_TOKEN_EXPIRES_AT", "2027-02-12")
GRAPH_API_VERSION = "v27.0"
UA = {"User-Agent": "GimpoMagazine-FB-Bot/1.1"}


def normalize_url(url: str) -> str:
    parsed = urllib.parse.urlsplit(url.strip())
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, parsed.path, "", ""))


def check_token_expiry() -> None:
    try:
        exp = datetime.strptime(TOKEN_EXPIRES_AT, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        days_left = (exp - datetime.now(timezone.utc)).days
        if days_left <= 14:
            print(f"::warning::Facebook 페이지 토큰 만료 임박 ({TOKEN_EXPIRES_AT}, 남은 일수: {days_left}일)")
    except ValueError:
        pass


def fetch_rss_items(url: str) -> list[dict]:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=20) as res:
        root = ET.fromstring(res.read())

    items = []
    for item in root.findall("./channel/item"):
        title = html.unescape((item.findtext("title") or "").strip())
        raw_link = (item.findtext("link") or "").strip()
        pub_raw = (item.findtext("pubDate") or "").strip()
        if not raw_link:
            continue

        pub_ts = None
        if pub_raw:
            try:
                pub_ts = parsedate_to_datetime(pub_raw).astimezone(timezone.utc).isoformat()
            except Exception:
                pub_ts = None

        items.append({
            "url": normalize_url(raw_link),
            "title": title,
            "pub_ts": pub_ts,
        })
    return items


def collect_local_article_urls() -> list[str]:
    if not ARTICLES_DIR.exists():
        return []
    urls = []
    for p in sorted(ARTICLES_DIR.glob("*.html")):
        urls.append(normalize_url(f"{SITE_BASE_URL}/articles/{p.name}"))
    return urls


def verify_live_and_og(url: str) -> tuple[bool, str]:
    """FB-F06: 기사 URL 200 응답 + og:title/og:image 존재 + og:image 200 응답 검증"""
    req = urllib.request.Request(url, headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=20) as res:
            if not (200 <= res.status < 300):
                return False, f"HTTP {res.status}"
            body = res.read().decode("utf-8", errors="ignore")
    except Exception as exc:
        return False, f"URL 접속 실패({type(exc).__name__})"

    og_title = re.search(r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)["\']', body, re.I)
    if not og_title:
        return False, "og:title 누락"

    og_image = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']', body, re.I)
    if og_image:
        img_url = html.unescape(og_image.group(1).strip())
        if img_url.startswith("/"):
            img_url = f"{urllib.parse.urlsplit(url).scheme}://{urllib.parse.urlsplit(url).netloc}{img_url}"
        try:
            img_req = urllib.request.Request(img_url, method="HEAD", headers=UA)
            with urllib.request.urlopen(img_req, timeout=15) as img_res:
                if not (200 <= img_res.status < 300):
                    return False, f"og:image HTTP {img_res.status}"
        except Exception:
            return False, "og:image 접근 불가"

    return True, "OK"


def fetch_recent_fb_links() -> dict[str, str]:
    """FB-F03: 최근 페이스북 게시물 25건에서 이미 게시된 URL -> Post ID 매핑 조회"""
    if not FB_TOKEN:
        return {}
    qs = urllib.parse.urlencode({"fields": "id,attachments{unshimmed_url,url}", "limit": "25"})
    req = urllib.request.Request(
        f"https://graph.facebook.com/{GRAPH_API_VERSION}/{PAGE_ID}/posts?{qs}",
        headers={"Authorization": f"Bearer {FB_TOKEN}"},
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as res:
            data = json.loads(res.read().decode("utf-8"))
    except Exception:
        return {}

    found = {}
    for post in data.get("data", []):
        pid = post.get("id", "")
        for att in post.get("attachments", {}).get("data", []):
            for key in ("unshimmed_url", "url"):
                u = att.get(key)
                if u:
                    found[normalize_url(u)] = pid
    return found


def post_link_to_facebook(url: str) -> str:
    """단순 링크 공유 (FB-F04: 유효한 Post ID 반환 검증)"""
    if not FB_TOKEN:
        raise RuntimeError("FACEBOOK_PAGE_ACCESS_TOKEN 누락")

    payload = urllib.parse.urlencode({"link": url}).encode("utf-8")
    req = urllib.request.Request(
        f"https://graph.facebook.com/{GRAPH_API_VERSION}/{PAGE_ID}/feed",
        data=payload,
        headers={
            "Authorization": f"Bearer {FB_TOKEN}",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as res:
            body = json.loads(res.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"Facebook API HTTP {exc.code}") from None

    post_id = str(body.get("id", "")).strip()
    if not post_id or "_" not in post_id:
        raise RuntimeError("Facebook API 응답에 유효한 게시물 ID가 없습니다.")
    return post_id


def load_state() -> dict:
    if not STATE_PATH.exists():
        return {}
    return json.loads(STATE_PATH.read_text(encoding="utf-8"))


def save_state(state: dict) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    check_token_expiry()
    now_iso = datetime.now(timezone.utc).isoformat()

    # FB-F05: 스위치 OFF 시 수동 publish도 차단
    if MODE == "publish" and not ENABLED:
        print("BLOCKED: FB_AUTO_PUBLISH_ENABLED가 true가 아닙니다. publish 실행을 중단합니다.")
        return 1

    rss_items = fetch_rss_items(RSS_URL)

    # FB-F01: RSS + 로컬 articles/*.html 전체를 합산해 기준선 등록
    if MODE == "bootstrap":
        state = load_state() or {"version": 2, "bootstrap_cutoff": now_iso, "published": {}}
        state.setdefault("bootstrap_cutoff", now_iso)
        published = state.setdefault("published", {})

        all_urls = {item["url"]: item["title"] for item in rss_items}
        for local_url in collect_local_article_urls():
            all_urls.setdefault(local_url, "")

        added = 0
        for url, title in sorted(all_urls.items()):
            if url not in published:
                published[url] = {
                    "title": title,
                    "fb_post_id": None,
                    "status": "bootstrapped",
                    "recorded_at": now_iso,
                }
                added += 1

        save_state(state)
        print(f"BOOTSTRAP 완료: 신규 {added}건 등록 (원장 총 {len(published)}건)")
        return 0

    if not STATE_PATH.exists():
        print("ERROR: 발행 원장이 없습니다. 먼저 bootstrap 모드를 1회 실행하세요.")
        return 1

    state = load_state()
    published = state.setdefault("published", {})
    cutoff = state.get("bootstrap_cutoff")

    # 미게시 기사 필터링 (기준선 이전 과거 기사 자동 제외)
    pending = []
    for item in reversed(rss_items):
        if item["url"] in published:
            continue
        if cutoff and item["pub_ts"] and item["pub_ts"] <= cutoff:
            continue
        pending.append(item)

    if not pending:
        print("신규 기사 없음. 종료합니다.")
        return 0

    targets = pending[:MAX_POSTS]
    print(f"미게시 {len(pending)}건 중 이번 실행 대상: {len(targets)}건 (모드: {MODE})")

    recent_fb = fetch_recent_fb_links() if MODE == "publish" else {}
    changed = False
    errors = 0

    for item in targets:
        url = item["url"]

        # FB-F03: 이미 페이스북에 올라간 URL이면 재게시 없이 원장만 복구
        if url in recent_fb:
            published[url] = {
                "title": item["title"],
                "fb_post_id": recent_fb[url],
                "status": "reconciled",
                "recorded_at": datetime.now(timezone.utc).isoformat(),
            }
            changed = True
            print(f"RECONCILED (기게시 확인): {url} (Post ID: {recent_fb[url]})")
            continue

        ok, reason = verify_live_and_og(url)
        if not ok:
            print(f"SKIP (배포/OG 미완료 - {reason}): {url}")
            continue

        if MODE == "dry_run":
            print(f"[DRY-RUN] 게시 예정: {url}")
            continue

        try:
            post_id = post_link_to_facebook(url)
            published[url] = {
                "title": item["title"],
                "fb_post_id": post_id,
                "status": "published",
                "recorded_at": datetime.now(timezone.utc).isoformat(),
            }
            changed = True
            print(f"PASS 게시 완료: {url} (Post ID: {post_id})")
        except Exception as exc:
            errors += 1
            print(f"FAIL 게시 실패: {url} - {exc}")

    if changed:
        save_state(state)

    return 1 if errors > 0 else 0


if __name__ == "__main__":
    sys.exit(main())
