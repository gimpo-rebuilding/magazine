#!/usr/bin/env python3
"""Single-Drop Inbox 발행 패키지 검증·병합·공개배포 검증·사이트 빌드·Git 재시도 스크립트 (Python 3.12 stdlib)"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from article_video import validate_videos
from typing import Any, Callable

KST = timezone(timedelta(hours=9))
ROOT = Path(__file__).resolve().parent.parent

ALLOWED_CATEGORIES = {"news", "administration", "culture", "party", "column"}
PROTECTED_TYPES = {"칼럼", "특별기획", "기획연재"}
ALLOWED_SVG_PREFIXES = ("assets/images/infographics/", "assets/images/figures/")
MAX_SVG_BYTES = 200 * 1024

ALLOWED_SVG_TAGS = {
    "svg", "g", "defs", "title", "desc",
    "rect", "circle", "ellipse", "line", "polyline", "polygon", "path",
    "text", "tspan", "lineargradient", "radialgradient", "stop",
    "clippath", "mask", "image",
}
ALLOWED_SVG_ATTRS = {
    "xmlns", "viewbox", "width", "height", "id", "class", "role", "aria-label",
    "x", "y", "x1", "y1", "x2", "y2", "cx", "cy", "r", "rx", "ry", "dx", "dy",
    "d", "points", "fill", "fill-opacity", "fill-rule", "stroke", "stroke-width",
    "stroke-opacity", "stroke-linecap", "stroke-linejoin", "stroke-dasharray",
    "opacity", "transform", "font-family", "font-size", "font-weight",
    "text-anchor", "dominant-baseline", "letter-spacing",
    "offset", "stop-color", "href", "stop-opacity", "gradientunits", "clip-path", "mask",
    "preserveaspectratio",
}
ALLOWED_XMLNS = {"http://www.w3.org/2000/svg", "http://www.w3.org/XML/1998/namespace"}

PUBLIC_ROOT_FILES = (
    "index.html", "citizen.html", "voice.html", "greeting.html", "admin.html",
    "sitemap.xml", "rss.xml", "manifest.webmanifest", "sw.js",
)
PUBLIC_ROOT_DIRS = ("articles", "assets", "config", "content")
OPTIONAL_STR_FIELDS = ("image", "imageAlt", "imageCaption", "thumbnailType", "imagePlacement")

SLOT_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T(08|18)$")
DATE_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
ID_RE = re.compile(r"^[a-z0-9-]+$")
SVG_PATH_RE = re.compile(r"^assets/images/(infographics|figures)/[a-z0-9-]+\.svg$")

PKG_ALLOWED_KEYS = {"schema_version", "slot", "status", "scope_checks", "unchanged_reason", "failure_code", "articles"}
SCOPE_ALLOWED_KEYS = {"result", "checked_count", "note"}
ARTICLE_ITEM_ALLOWED_KEYS = {"action", "data", "inline_assets"}
ASSET_ALLOWED_KEYS = {"path", "role", "content"}
SOURCE_ALLOWED_KEYS = {"label", "url"}
ARTICLE_DATA_ALLOWED_KEYS = {
    "id", "title", "category", "date", "updated", "type", "priority", "summary",
    "body", "sources", "tags", "image", "imageAlt", "imageCaption",
    "thumbnailType", "imagePlacement", "headings", "figures", "videos",
}
PRIORITY_MIN, PRIORITY_MAX = 1, 200
MAX_TITLE_LEN = 150
MAX_INLINE_ASSETS = 6


class ValidationError(Exception):
    def __init__(self, code: str, message: str, kind: str = "permanent"):
        super().__init__(message)
        self.code = code
        self.kind = kind


class _ArticleHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.og_titles: list[str] = []
        self.text_chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "meta":
            attr_map = {k.lower(): (v or "") for k, v in attrs}
            if attr_map.get("property", "").lower() == "og:title":
                self.og_titles.append(attr_map.get("content", ""))

    def handle_data(self, data: str) -> None:
        if data:
            self.text_chunks.append(data)


def parse_html_title_and_og(html_text: str) -> tuple[list[str], str]:
    parser = _ArticleHTMLParser()
    parser.feed(html_text)
    parser.close()
    return parser.og_titles, "".join(parser.text_chunks)


def is_strict_int(val: Any) -> bool:
    return isinstance(val, int) and not isinstance(val, bool)


def is_valid_date(val: Any) -> bool:
    if not isinstance(val, str) or not DATE_RE.match(val):
        return False
    try:
        datetime.strptime(val, "%Y-%m-%d")
        return True
    except ValueError:
        return False


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def compute_site_fingerprint(root: Path = ROOT) -> str:
    h = hashlib.sha256()
    files: list[Path] = []
    for fname in PUBLIC_ROOT_FILES:
        p = root / fname
        if p.is_file():
            files.append(p)
    for dname in PUBLIC_ROOT_DIRS:
        d = root / dname
        if d.is_dir():
            for p in sorted(d.rglob("*")):
                if p.is_file():
                    files.append(p)
    for p in sorted(files, key=lambda x: x.relative_to(root).as_posix()):
        rel = p.relative_to(root).as_posix().encode("utf-8")
        h.update(rel)
        h.update(b"\x00")
        h.update(p.read_bytes())
        h.update(b"\x00")
    return h.hexdigest()


def is_site_deploy_pending(root: Path = ROOT) -> bool:
    state_path = root / "status" / "deploy-state.json"
    current_fp = compute_site_fingerprint(root)
    if not state_path.exists():
        return True
    try:
        st = load_json(state_path)
        return st.get("deployed_site_sha256") != current_fp
    except Exception:
        return True


def record_deploy_state(commit_sha: str, deployed_site_sha256: str, root: Path = ROOT) -> int:
    """F30: 최신 main 재계산 금지 — 실제 배포된 사이트 지문(deployed_site_sha256)만 기록"""
    if not deployed_site_sha256:
        raise ValueError("deployed_site_sha256 must not be empty")
    state_path = root / "status" / "deploy-state.json"
    state_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "deployed_site_sha256": deployed_site_sha256,
        "commit_sha": commit_sha,
        "recorded_at": datetime.now(KST).isoformat(timespec="seconds"),
    }
    state_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


def load_protected_ids(root: Path) -> set[str]:
    cfg_path = root / "config" / "site.json"
    protected: set[str] = set()
    if not cfg_path.exists():
        return protected
    try:
        cfg = load_json(cfg_path)
    except Exception:
        return protected
    for key in ("coverStory", "coverStoryId", "todaysIssueId"):
        val = cfg.get(key)
        if isinstance(val, str) and val.strip():
            protected.add(val.strip())
    for key in ("featuredIds", "protectedIds", "pinnedIds"):
        val = cfg.get(key)
        if isinstance(val, list):
            for item in val:
                if isinstance(item, str) and item.strip():
                    protected.add(item.strip())
    return protected


def is_protected_article(article: dict[str, Any], protected_ids: set[str]) -> bool:
    if article.get("category") == "column" or article.get("protected") is True:
        return True
    art_type = str(article.get("type", ""))
    if art_type in PROTECTED_TYPES or "기획" in art_type:
        return True
    return article.get("id") in protected_ids


def collect_local_image_refs(article: dict[str, Any]) -> list[str]:
    refs: list[str] = []
    img = article.get("image")
    if isinstance(img, str) and img.startswith("assets/"):
        refs.append(img)
    figs = article.get("figures")
    if isinstance(figs, list):
        for fig in figs:
            if isinstance(fig, dict):
                f_img = fig.get("image")
                if isinstance(f_img, str) and f_img.startswith("assets/") and f_img not in refs:
                    refs.append(f_img)
    return refs


def validate_svg(path_str: str, content: str) -> None:
    if not isinstance(path_str, str) or not isinstance(content, str):
        raise ValidationError("SVG_TYPE_INVALID", "SVG 경로/내용은 문자열이어야 함")
    if ".." in path_str or path_str.startswith("/") or "\\" in path_str:
        raise ValidationError("SVG_PATH_TRAVERSAL", f"잘못된 경로: {path_str}")
    if not SVG_PATH_RE.match(path_str) or not path_str.startswith(ALLOWED_SVG_PREFIXES):
        raise ValidationError("SVG_PATH_DENIED", f"허용되지 않은 SVG 경로: {path_str}")

    raw = content.encode("utf-8")
    if len(raw) < 20 or len(raw) > MAX_SVG_BYTES:
        raise ValidationError("SVG_SIZE_INVALID", f"SVG 크기 범위 초과({len(raw)}B): {path_str}")
    if re.search(r"<!DOCTYPE|<!ENTITY|<\?xml-stylesheet", content, re.IGNORECASE):
        raise ValidationError("SVG_PROLOG_BLOCKED", f"금지된 XML 선언 포함: {path_str}")

    try:
        root = ET.fromstring(content)
    except ET.ParseError as exc:
        raise ValidationError("SVG_INVALID_XML", f"XML 파싱 실패({path_str}): {exc}") from exc

    if root.tag.split("}")[-1].lower() != "svg":
        raise ValidationError("SVG_ROOT_INVALID", f"루트 태그가 svg가 아님: {path_str}")

    for elem in root.iter():
        if "}" in elem.tag:
            ns = elem.tag.split("}")[0].lstrip("{")
            if ns not in ALLOWED_XMLNS:
                raise ValidationError("SVG_DISALLOWED_NS", f"허용되지 않은 네임스페이스: {ns}")
        local_tag = elem.tag.split("}")[-1].lower()
        if local_tag not in ALLOWED_SVG_TAGS:
            raise ValidationError("SVG_TAG_NOT_ALLOWED", f"허용 목록 외 태그 <{local_tag}>: {path_str}")

        for attr_name, attr_val in elem.attrib.items():
            attr_local = attr_name.split("}")[-1].lower()
            val_stripped = attr_val.strip()
            val_lower = val_stripped.lower()
            if attr_local not in ALLOWED_SVG_ATTRS:
                raise ValidationError("SVG_ATTR_NOT_ALLOWED", f"허용 목록 외 속성({attr_local}): {path_str}")
            if attr_local == "xmlns":
                if val_stripped not in ALLOWED_XMLNS:
                    raise ValidationError("SVG_DISALLOWED_NS", f"허용되지 않은 xmlns: {val_stripped}")
                continue
            if attr_local == "href":
                # 의원 프로필 사진 등 내장 이미지(data URI)만 허용, 외부 참조 금지
                if not re.fullmatch(r"data:image/(jpeg|png);base64,[A-Za-z0-9+/=]+", val_stripped):
                    raise ValidationError("SVG_EXTERNAL_REF", f"내장 이미지 외 href 금지: {path_str}")
                continue
            if any(tok in val_lower for tok in ("javascript:", "vbscript:", "data:", "http://", "https://", "//", "..", "@import", "expression(")):
                raise ValidationError("SVG_EXTERNAL_REF", f"외부 참조/스크립트 금지({attr_local}): {path_str}")
            if "url(" in val_lower and not re.fullmatch(r"url\(#[-a-zA-Z0-9_]+\)", val_stripped):
                raise ValidationError("SVG_EXTERNAL_URL", f"내부 ID(#) 외 url() 참조 금지: {path_str}")


def validate_package(pkg: Any, expected_slot: str) -> None:
    if not isinstance(pkg, dict):
        raise ValidationError("SCHEMA_ROOT_TYPE", "패키지 최상위는 객체여야 함")
    if set(pkg.keys()) - PKG_ALLOWED_KEYS:
        raise ValidationError("SCHEMA_EXTRA_KEYS", "허용되지 않은 최상위 키 포함")
    if pkg.get("schema_version") != "1.0":
        raise ValidationError("SCHEMA_VERSION", "schema_version은 '1.0'이어야 함")

    slot = pkg.get("slot", "")
    if not isinstance(slot, str) or not SLOT_RE.match(slot) or slot != expected_slot:
        raise ValidationError("SLOT_MISMATCH", f"슬롯 불일치: expected={expected_slot}, got={slot}")

    status = pkg.get("status")
    if status not in {"publish", "unchanged", "failed"}:
        raise ValidationError("INVALID_STATUS", f"허용되지 않은 status: {status}")

    scopes = pkg.get("scope_checks")
    if not isinstance(scopes, dict) or set(scopes.keys()) != {"gimpo_local", "rebuilding_party_national"}:
        raise ValidationError("INVALID_SCOPE_KEYS", "scope_checks 2개 키 필수")
    for key in ("gimpo_local", "rebuilding_party_national"):
        sc = scopes[key]
        if not isinstance(sc, dict) or (set(sc.keys()) - SCOPE_ALLOWED_KEYS):
            raise ValidationError("INVALID_SCOPE_OBJ", f"scope_checks.{key} 구조 오류")
        if sc.get("result") not in {"ok", "error", "incomplete"}:
            raise ValidationError("INVALID_SCOPE_RESULT", f"scope_checks.{key}.result 오류")
        if not is_strict_int(sc.get("checked_count")) or sc["checked_count"] < 0:
            raise ValidationError("INVALID_CHECKED_COUNT", f"scope_checks.{key}.checked_count 오류")
        if "note" in sc and (not isinstance(sc["note"], str) or len(sc["note"]) > 200):
            raise ValidationError("INVALID_SCOPE_NOTE", f"scope_checks.{key}.note 오류")

    if "unchanged_reason" in pkg and (not isinstance(pkg["unchanged_reason"], str) or len(pkg["unchanged_reason"]) > 500):
        raise ValidationError("INVALID_UNCHANGED_REASON", "unchanged_reason 오류")
    if "failure_code" in pkg and (not isinstance(pkg["failure_code"], str) or len(pkg["failure_code"]) > 64):
        raise ValidationError("INVALID_FAILURE_CODE", "failure_code 오류")

    articles = pkg.get("articles")
    if not isinstance(articles, list):
        raise ValidationError("INVALID_ARTICLES", "articles는 배열이어야 함")
    if status == "failed":
        return

    for key in ("gimpo_local", "rebuilding_party_national"):
        if scopes[key]["result"] != "ok":
            err_code = "SCOPE_NOT_OK_FOR_UNCHANGED" if status == "unchanged" else "SCOPE_NOT_OK_FOR_PUBLISH"
            raise ValidationError(err_code, f"취재 미완료({key}) 상태에서 {status} 불가")

    if status == "unchanged":
        if articles:
            raise ValidationError("UNCHANGED_WITH_ARTICLES", "unchanged 상태에서 articles는 비어있어야 함")
        if not str(pkg.get("unchanged_reason", "")).strip():
            raise ValidationError("MISSING_UNCHANGED_REASON", "unchanged_reason 누락")
        return

    if not articles:
        raise ValidationError("EMPTY_PUBLISH", "publish 상태이나 articles가 비어있음")

    seen_ids: set[str] = set()
    seen_svg_hashes: dict[str, str] = {}

    for item in articles:
        if not isinstance(item, dict) or (set(item.keys()) - ARTICLE_ITEM_ALLOWED_KEYS):
            raise ValidationError("INVALID_ARTICLE_ITEM", "articles 항목 구조 오류")
        action = item.get("action")
        if action not in {"create", "update"}:
            raise ValidationError("INVALID_ACTION", f"허용되지 않은 action: {action}")

        data = item.get("data")
        if not isinstance(data, dict) or (set(data.keys()) - ARTICLE_DATA_ALLOWED_KEYS):
            raise ValidationError("INVALID_ARTICLE_DATA_KEYS", "기사 data 구조 오류")

        art_id = data.get("id", "")
        if not isinstance(art_id, str) or not ID_RE.match(art_id) or art_id in seen_ids:
            raise ValidationError("INVALID_OR_DUP_ID", f"잘못되었거나 중복된 ID: {art_id}")
        seen_ids.add(art_id)

        if data.get("category") not in ALLOWED_CATEGORIES:
            raise ValidationError("INVALID_CATEGORY", f"허용되지 않은 category: {data.get('category')}")
        if data.get("category") == "column":
            raise ValidationError("PROTECTED_COLUMN", "발행인 칼럼(column)은 자동발행 불가")
        if not is_valid_date(data.get("date")):
            raise ValidationError("INVALID_DATE", f"유효하지 않은 date: {data.get('date')}")
        if "updated" in data and not is_valid_date(data["updated"]):
            raise ValidationError("INVALID_UPDATED_DATE", f"유효하지 않은 updated: {data.get('updated')}")
        if not is_strict_int(data.get("priority")) or not (PRIORITY_MIN <= data["priority"] <= PRIORITY_MAX):
            raise ValidationError("INVALID_PRIORITY", f"priority는 {PRIORITY_MIN}~{PRIORITY_MAX} 정수 필수: {art_id}")

        for req in ("title", "type", "summary"):
            val = data.get(req)
            if not isinstance(val, str) or not val.strip():
                raise ValidationError("MISSING_FIELD", f"필수 문자열 누락({req}): {art_id}")
        if len(data["title"]) > MAX_TITLE_LEN:
            raise ValidationError("TITLE_TOO_LONG", f"제목 {MAX_TITLE_LEN}자 초과: {art_id}")

        # F33: 선택적 이미지 관련 필드의 문자열 자료형 검증
        for opt_k in OPTIONAL_STR_FIELDS:
            if opt_k in data and not isinstance(data[opt_k], str):
                raise ValidationError("INVALID_OPTIONAL_STR", f"{opt_k}는 문자열이어야 함: {art_id}")

        body = data.get("body")
        if not isinstance(body, list) or not body or not all(isinstance(p, str) and p.strip() for p in body):
            raise ValidationError("INVALID_BODY", f"body는 비어있지 않은 문자열 배열 필수: {art_id}")

        sources = data.get("sources")
        if not isinstance(sources, list) or not sources:
            raise ValidationError("INVALID_SOURCES", f"sources 누락: {art_id}")
        for src in sources:
            if not isinstance(src, dict) or (set(src.keys()) - SOURCE_ALLOWED_KEYS):
                raise ValidationError("INVALID_SOURCE_ITEM", f"출처 구조 오류: {art_id}")
            if not isinstance(src.get("label"), str) or not src["label"].strip() or not isinstance(src.get("url"), str) or not src["url"].startswith(("http://", "https://")):
                raise ValidationError("INVALID_SOURCE_ITEM", f"출처 label/url 오류: {art_id}")

        if "tags" in data:
            tags = data["tags"]
            if not isinstance(tags, list) or not all(isinstance(t, str) and t.strip() for t in tags):
                raise ValidationError("INVALID_TAGS", f"tags는 비어있지 않은 문자열 배열: {art_id}")
        if "headings" in data and not isinstance(data["headings"], dict):
            raise ValidationError("INVALID_HEADINGS", f"headings는 객체여야 함: {art_id}")
        if "figures" in data and not isinstance(data["figures"], list):
            raise ValidationError("INVALID_FIGURES", f"figures는 배열이어야 함: {art_id}")

        try:
            validate_videos(data)
            if any(v.get("provider")=="upload" for v in data.get("videos",[])):
                raise ValueError("MP4 direct upload is administrator-only")
        except ValueError as exc:
            raise ValidationError("INVALID_VIDEO", f"{art_id}: {exc}") from exc

        assets = item.get("inline_assets", [])
        if not isinstance(assets, list) or len(assets) > MAX_INLINE_ASSETS:
            raise ValidationError("INVALID_INLINE_ASSETS", f"inline_assets는 최대 {MAX_INLINE_ASSETS}개 배열: {art_id}")
        for asset in assets:
            if not isinstance(asset, dict) or (set(asset.keys()) - ASSET_ALLOWED_KEYS):
                raise ValidationError("INVALID_ASSET_ITEM", f"inline_assets 항목 구조 오류: {art_id}")
            if asset.get("role") not in {"thumbnail", "figure"}:
                raise ValidationError("INVALID_ASSET_ROLE", f"role은 thumbnail/figure만 허용: {art_id}")
            a_path = asset.get("path", "")
            a_content = asset.get("content", "")
            validate_svg(a_path, a_content)
            c_hash = sha256_bytes(a_content.encode("utf-8"))
            if a_path in seen_svg_hashes and seen_svg_hashes[a_path] != c_hash:
                raise ValidationError("DUPLICATE_SVG_PATH", f"동일 패키지 내 중복 SVG 경로에 상이한 내용 지정: {a_path}")
            seen_svg_hashes[a_path] = c_hash


def discover_pending(root: Path = ROOT) -> list[dict[str, str]]:
    incoming_dir = root / "incoming" / "publish"
    status_dir = root / "status" / "publish"
    if not incoming_dir.exists():
        return []
    pending: list[dict[str, str]] = []
    for path in sorted(incoming_dir.glob("*.json")):
        slot = path.stem
        if not SLOT_RE.match(slot):
            continue
        pkg_hash = sha256_bytes(path.read_bytes())
        status_file = status_dir / f"{slot}.json"
        if status_file.exists():
            try:
                st = load_json(status_file)
                if st.get("package_sha256") == pkg_hash:
                    if st.get("status") in {"success", "unchanged"}:
                        continue
                    if st.get("status") == "failed" and st.get("error_kind") == "permanent":
                        continue
            except Exception:
                pass
        pending.append({"slot": slot, "path": str(path.relative_to(root)), "package_sha256": pkg_hash})
    return pending


def apply_packages(dry_run: bool, manifest_out: Path | None, root: Path = ROOT) -> int:
    articles_path = root / "content" / "articles.json"
    store = load_json(articles_path)
    articles_list: list[dict[str, Any]] = store.get("articles", [])
    before_count = len(articles_list)
    by_id: dict[str, int] = {a["id"]: idx for idx, a in enumerate(articles_list)}
    protected_ids = load_protected_ids(root)
    virtual_assets: dict[str, bytes] = {}

    pending = discover_pending(root)
    processed_records: list[dict[str, Any]] = []
    mutated = False
    needs_deploy = False
    has_failures = False

    for entry in pending:
        slot = entry["slot"]
        pkg_path = root / entry["path"]
        pkg_hash = entry["package_sha256"]
        record: dict[str, Any] = {
            "slot": slot,
            "package_sha256": pkg_hash,
            "result": "pending",
            "published_ids": [],
            "asset_paths": [],
            "error_code": "",
            "error_kind": "",
        }

        try:
            pkg = load_json(pkg_path)
            validate_package(pkg, slot)
        except ValidationError as exc:
            record["result"] = "failed"
            record["error_code"] = exc.code
            record["error_kind"] = exc.kind
            has_failures = True
            processed_records.append(record)
            continue
        except Exception:
            record["result"] = "failed"
            record["error_code"] = "JSON_PARSE_ERROR"
            record["error_kind"] = "permanent"
            has_failures = True
            processed_records.append(record)
            continue

        if pkg["status"] == "failed":
            record["result"] = "failed"
            record["error_code"] = pkg.get("failure_code") or "REPORTED_FAILED"
            record["error_kind"] = "permanent"
            has_failures = True
            processed_records.append(record)
            continue

        if pkg["status"] == "unchanged":
            record["result"] = "unchanged"
            processed_records.append(record)
            continue

        try:
            staged_assets: list[tuple[str, bytes]] = []
            staged_articles = list(articles_list)
            staged_by_id = dict(by_id)
            pub_ids: list[str] = []
            slot_asset_paths: list[str] = []
            slot_mutated = False

            for item in pkg["articles"]:
                action = item["action"]
                data = item["data"]
                art_id = data["id"]

                existing_refs: set[str] = set()
                if art_id in staged_by_id:
                    existing_refs.update(collect_local_image_refs(staged_articles[staged_by_id[art_id]]))

                other_articles_refs: set[str] = set()
                for other_art in staged_articles:
                    if other_art.get("id") != art_id:
                        other_articles_refs.update(collect_local_image_refs(other_art))

                for asset in item.get("inline_assets", []):
                    rel_path = asset["path"]
                    a_bytes = asset["content"].encode("utf-8")
                    disk_path = root / rel_path
                    if rel_path in virtual_assets:
                        existing_bytes = virtual_assets[rel_path]
                    elif disk_path.exists():
                        existing_bytes = disk_path.read_bytes()
                    else:
                        existing_bytes = None

                    if existing_bytes is not None:
                        if sha256_bytes(existing_bytes) != sha256_bytes(a_bytes):
                            if rel_path in other_articles_refs:
                                raise ValidationError("SHARED_ASSET_OVERWRITE_BLOCKED", f"타 기사 공유 이미지 덮어쓰기 차단: {rel_path}")
                            if not (action == "update" and rel_path in existing_refs):
                                raise ValidationError("ASSET_OVERWRITE_BLOCKED", f"기존 이미지 덮어쓰기 차단: {rel_path}")
                            slot_mutated = True
                    else:
                        slot_mutated = True

                    staged_assets.append((rel_path, a_bytes))
                    if rel_path not in slot_asset_paths:
                        slot_asset_paths.append(rel_path)

                if art_id in staged_by_id:
                    existing = staged_articles[staged_by_id[art_id]]
                    if is_protected_article(existing, protected_ids):
                        raise ValidationError("PROTECTED_ARTICLE", f"보호 대상 기사 수정 차단: {art_id}")
                    merged = {**existing, **data}
                    if action == "create":
                        if canonical_json(existing) == canonical_json(merged):
                            pub_ids.append(art_id)
                            for ref in collect_local_image_refs(merged):
                                if ref not in slot_asset_paths:
                                    slot_asset_paths.append(ref)
                            continue
                        raise ValidationError("ID_CONFLICT", f"기존 ID와 다른 데이터로 create 시도: {art_id}")
                    else:
                        if canonical_json(existing) != canonical_json(merged):
                            staged_articles[staged_by_id[art_id]] = merged
                            slot_mutated = True
                else:
                    if action == "update":
                        raise ValidationError("UPDATE_TARGET_NOT_FOUND", f"갱신 대상 ID 미존재: {art_id}")
                    if is_protected_article(data, protected_ids):
                        raise ValidationError("PROTECTED_ARTICLE", f"보호 유형 기사 자동 생성 차단: {art_id}")
                    staged_articles.insert(0, data)
                    staged_by_id = {a["id"]: i for i, a in enumerate(staged_articles)}
                    slot_mutated = True

                pub_ids.append(art_id)
                for ref in collect_local_image_refs(staged_articles[staged_by_id[art_id]]):
                    if ref not in slot_asset_paths:
                        slot_asset_paths.append(ref)

            if len(staged_articles) < before_count:
                raise ValidationError("ARTICLE_LOSS_DETECTED", "기존 기사 수 감소 감지")

            for rel_path, a_bytes in staged_assets:
                virtual_assets[rel_path] = a_bytes
                if not dry_run:
                    disk_path = root / rel_path
                    if not disk_path.exists() or sha256_bytes(disk_path.read_bytes()) != sha256_bytes(a_bytes):
                        disk_path.parent.mkdir(parents=True, exist_ok=True)
                        disk_path.write_bytes(a_bytes)
                        slot_mutated = True

            articles_list = staged_articles
            by_id = staged_by_id
            if slot_mutated:
                mutated = True
            needs_deploy = True
            record["result"] = "ready_for_verify"
            record["published_ids"] = pub_ids
            record["asset_paths"] = slot_asset_paths

        except ValidationError as exc:
            record["result"] = "failed"
            record["error_code"] = exc.code
            record["error_kind"] = exc.kind
            has_failures = True

        processed_records.append(record)

    if mutated and not dry_run:
        store["articles"] = articles_list
        store["updated"] = datetime.now(KST).strftime("%Y-%m-%d")
        articles_path.write_text(json.dumps(store, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    site_deploy_pending = is_site_deploy_pending(root)
    manifest_data = {
        "processed": processed_records,
        "mutated": mutated,
        "needs_deploy": needs_deploy,
        "site_deploy_pending": site_deploy_pending,
        "should_deploy": needs_deploy or site_deploy_pending,
        "total_articles": len(articles_list),
        "has_failures": has_failures,
    }
    if manifest_out:
        manifest_out.parent.mkdir(parents=True, exist_ok=True)
        manifest_out.write_text(json.dumps(manifest_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


def run_git_retry(
    attempt_fn: Callable[[int], bool],
    max_attempts: int = 5,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> bool:
    for attempt in range(1, max_attempts + 1):
        if attempt_fn(attempt):
            return True
        if attempt < max_attempts:
            sleep_fn(3)
    return False


def _run_cmd(cmd: list[str], cwd: Path = ROOT, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=cwd, text=True, capture_output=True, check=check)


def sync_and_push(
    event_name: str,
    manifest_path: Path,
    max_attempts: int = 5,
    root: Path = ROOT,
    cmd_runner: Callable[..., subprocess.CompletedProcess[str]] = _run_cmd,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> int:
    def _attempt(attempt: int) -> bool:
        cmd_runner(["git", "fetch", "origin", "main"], cwd=root, check=True)
        cmd_runner(["git", "reset", "--hard", "origin/main"], cwd=root, check=True)
        cmd_runner(["git", "clean", "-fd"], cwd=root, check=True)

        apply_packages(False, manifest_path, root)
        manifest = load_json(manifest_path)

        if manifest["mutated"] or event_name in {"push", "workflow_dispatch"}:
            cmd_runner([sys.executable, "scripts/generate_seo.py"], cwd=root, check=True)
            cmd_runner([sys.executable, "scripts/validate.py"], cwd=root, check=True)

        cmd_runner(
            ["git", "add", "content/articles.json", "assets/images/", "articles/", "index.html", "sitemap.xml", "rss.xml"],
            cwd=root,
            check=True,
        )
        diff = cmd_runner(["git", "diff", "--cached", "--quiet"], cwd=root, check=False)
        if diff.returncode == 0:
            return True

        cmd_runner(["git", "commit", "-m", "chore(publish): apply package and refresh SEO"], cwd=root, check=True)
        push = cmd_runner(["git", "push", "origin", "main"], cwd=root, check=False)
        if push.returncode == 0:
            return True
        print(f"[RETRY {attempt}/{max_attempts}] git push conflict; reapplying on latest main...", file=sys.stderr)
        return False

    ok = run_git_retry(_attempt, max_attempts=max_attempts, sleep_fn=sleep_fn)
    if not ok:
        print(f"ERROR: git push failed after {max_attempts} full reapply attempts.", file=sys.stderr)
        return 1
    return 0


def push_status_and_deploy_state(
    manifest_path: Path | None,
    commit_sha: str,
    deployed_site_sha256: str = "",
    max_attempts: int = 5,
    root: Path = ROOT,
    cmd_runner: Callable[..., subprocess.CompletedProcess[str]] = _run_cmd,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> int:
    """F30: reset 후 최신 main 지문을 재계산하지 않고, 배포 시점에 확정된 deployed_site_sha256만 기록"""
    def _attempt(attempt: int) -> bool:
        cmd_runner(["git", "fetch", "origin", "main"], cwd=root, check=True)
        cmd_runner(["git", "reset", "--hard", "origin/main"], cwd=root, check=True)
        cmd_runner(["git", "clean", "-fd"], cwd=root, check=True)

        if manifest_path and manifest_path.exists():
            record_status(manifest_path, commit_sha, root)
        if deployed_site_sha256:
            record_deploy_state(commit_sha, deployed_site_sha256, root)

        cmd_runner(["git", "add", "status/"], cwd=root, check=True)
        diff = cmd_runner(["git", "diff", "--cached", "--quiet"], cwd=root, check=False)
        if diff.returncode == 0:
            return True

        cmd_runner(["git", "commit", "-m", "chore(status): record publish and deploy state"], cwd=root, check=True)
        push = cmd_runner(["git", "push", "origin", "main"], cwd=root, check=False)
        return push.returncode == 0

    ok = run_git_retry(_attempt, max_attempts=max_attempts, sleep_fn=sleep_fn)
    if not ok:
        print(f"ERROR: status push failed after {max_attempts} attempts.", file=sys.stderr)
        return 1
    return 0


def build_site(output_dir: Path, fingerprint_out: Path | None = None, root: Path = ROOT) -> str:
    """F10·F30: 공개 _site 구성과 동시에 실제 배포 대상 지문을 확정·저장"""
    fp = compute_site_fingerprint(root)
    if output_dir.exists():
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    for fname in PUBLIC_ROOT_FILES:
        src = root / fname
        if src.exists():
            shutil.copy2(src, output_dir / fname)
    for dname in PUBLIC_ROOT_DIRS:
        src_dir = root / dname
        if src_dir.exists():
            shutil.copytree(src_dir, output_dir / dname)
    if fingerprint_out:
        fingerprint_out.parent.mkdir(parents=True, exist_ok=True)
        fingerprint_out.write_text(fp + "\n", encoding="utf-8")
    return fp


def http_get(url: str, timeout: int = 15) -> tuple[int, bytes]:
    sep = "&" if "?" in url else "?"
    req = urllib.request.Request(
        f"{url}{sep}_v={int(time.time())}",
        headers={"User-Agent": "gimpo-magazine-verifier/1.0", "Cache-Control": "no-cache"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, resp.read()


def verify_site_live(
    base_url: str,
    retries: int = 6,
    delay: int = 15,
    root: Path = ROOT,
    fetcher: Callable[[str], tuple[int, bytes]] = http_get,
) -> int:
    """수동 변경 포함 모든 배포에 대해 공개 핵심 파일(index.html·articles.json·rss.xml·sitemap.xml) SHA-256 일치 검증"""
    base = base_url.rstrip("/")
    targets = [rel for rel in ("index.html", "content/articles.json", "rss.xml", "sitemap.xml") if (root / rel).is_file()]
    if not targets:
        return 0

    last_err = ""
    for attempt in range(1, retries + 1):
        try:
            for rel in targets:
                expected_hash = sha256_bytes((root / rel).read_bytes())
                code, live_bytes = fetcher(f"{base}/{rel}")
                if code != 200 or sha256_bytes(live_bytes) != expected_hash:
                    raise RuntimeError(f"공개 핵심 파일 불일치({code}): {rel}")
            return 0
        except Exception as exc:
            last_err = str(exc)
            if attempt < retries:
                time.sleep(delay)

    print(f"[FAIL] 공개 사이트 배포 검증 실패: {last_err}", file=sys.stderr)
    return 1


def verify_live(base_url: str, manifest_path: Path, retries: int, delay: int, root: Path = ROOT, fetcher=http_get) -> int:
    manifest = load_json(manifest_path)
    base = base_url.rstrip("/")
    local_articles = {a["id"]: a for a in load_json(root / "content" / "articles.json").get("articles", [])}

    for rec in manifest.get("processed", []):
        if rec["result"] != "ready_for_verify":
            continue

        last_err = ""
        verified = False
        for attempt in range(1, retries + 1):
            try:
                code, raw_json = fetcher(f"{base}/content/articles.json")
                if code != 200:
                    raise RuntimeError(f"articles.json HTTP {code}")
                live_articles = {a["id"]: a for a in json.loads(raw_json.decode("utf-8")).get("articles", [])}

                _, rss_bytes = fetcher(f"{base}/rss.xml")
                _, sm_bytes = fetcher(f"{base}/sitemap.xml")
                rss_text = rss_bytes.decode("utf-8")
                sm_text = sm_bytes.decode("utf-8")
                ET.fromstring(rss_bytes)
                ET.fromstring(sm_bytes)

                all_assets: list[str] = list(rec.get("asset_paths", []))
                for art_id in rec["published_ids"]:
                    expected = local_articles[art_id]
                    live_art = live_articles.get(art_id)
                    if not live_art or canonical_json(live_art) != canonical_json(expected):
                        raise RuntimeError(f"공개 articles.json 전체 데이터 불일치: {art_id}")

                    h_code, html_bytes = fetcher(f"{base}/articles/{art_id}.html")
                    if h_code != 200:
                        raise RuntimeError(f"정적 HTML HTTP {h_code}: {art_id}")
                    og_titles, body_text = parse_html_title_and_og(html_bytes.decode("utf-8"))
                    if expected["title"] not in og_titles or expected["title"] not in body_text:
                        raise RuntimeError(f"정적 HTML 제목/OG 불일치: {art_id}")
                    if f"articles/{art_id}.html" not in sm_text or f"articles/{art_id}.html" not in rss_text:
                        raise RuntimeError(f"Sitemap/RSS 미반영: {art_id}")

                    for ref in collect_local_image_refs(expected):
                        if ref not in all_assets:
                            all_assets.append(ref)

                for asset_path in all_assets:
                    local_file = root / asset_path
                    if not local_file.exists():
                        raise RuntimeError(f"로컬 참조 이미지 미존재: {asset_path}")
                    expected_hash = sha256_bytes(local_file.read_bytes())
                    a_code, asset_bytes = fetcher(f"{base}/{asset_path}")
                    if a_code != 200 or sha256_bytes(asset_bytes) != expected_hash:
                        raise RuntimeError(f"공개 이미지 SHA-256 불일치({a_code}): {asset_path}")

                verified = True
                break
            except Exception as exc:
                last_err = str(exc)
                if attempt < retries:
                    time.sleep(delay)

        if verified:
            rec["result"] = "success"
            rec["error_code"] = ""
            rec["error_kind"] = ""
        else:
            rec["result"] = "failed"
            rec["error_code"] = "LIVE_VERIFY_FAILED"
            rec["error_kind"] = "transient"
            manifest["has_failures"] = True
            print(f"[FAIL] {rec['slot']} 공개 배포 검증 실패: {last_err}", file=sys.stderr)

    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


def record_status(manifest_path: Path, commit_sha: str, root: Path = ROOT) -> int:
    manifest = load_json(manifest_path)
    status_dir = root / "status" / "publish"
    incoming_dir = root / "incoming" / "publish"
    status_dir.mkdir(parents=True, exist_ok=True)
    now_iso = datetime.now(KST).isoformat(timespec="seconds")

    for rec in manifest.get("processed", []):
        pkg_file = incoming_dir / f"{rec['slot']}.json"
        if not pkg_file.exists():
            continue
        if sha256_bytes(pkg_file.read_bytes()) != rec["package_sha256"]:
            continue

        status_val = rec["result"]
        error_code = rec.get("error_code", "")
        error_kind = rec.get("error_kind", "")
        if status_val not in {"success", "unchanged", "failed"}:
            status_val = "failed"
            error_code = error_code or "PIPELINE_ABORTED"
            error_kind = error_kind or "transient"

        payload = {
            "slot": rec["slot"],
            "status": status_val,
            "package_sha256": rec["package_sha256"],
            "commit_sha": commit_sha,
            "published_ids": rec.get("published_ids", []),
            "error_code": error_code,
            "error_kind": error_kind,
            "recorded_at": now_iso,
        }
        out = status_dir / f"{rec['slot']}.json"
        out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_apply = sub.add_parser("apply")
    p_apply.add_argument("--dry-run", action="store_true")
    p_apply.add_argument("--manifest", type=Path, required=True)

    p_sync = sub.add_parser("sync-and-push")
    p_sync.add_argument("--event-name", required=True)
    p_sync.add_argument("--manifest", type=Path, required=True)
    p_sync.add_argument("--max-attempts", type=int, default=5)

    p_site = sub.add_parser("build-site")
    p_site.add_argument("--output", type=Path, required=True)
    p_site.add_argument("--fingerprint-out", type=Path, default=None)

    p_vsite = sub.add_parser("verify-site")
    p_vsite.add_argument("--base-url", required=True)
    p_vsite.add_argument("--retries", type=int, default=6)
    p_vsite.add_argument("--delay", type=int, default=15)

    p_verify = sub.add_parser("verify-live")
    p_verify.add_argument("--base-url", required=True)
    p_verify.add_argument("--manifest", type=Path, required=True)
    p_verify.add_argument("--retries", type=int, default=6)
    p_verify.add_argument("--delay", type=int, default=15)

    p_push_st = sub.add_parser("push-status")
    p_push_st.add_argument("--manifest", type=Path, required=True)
    p_push_st.add_argument("--commit-sha", required=True)
    p_push_st.add_argument("--deployed-site-sha256", default="")
    p_push_st.add_argument("--max-attempts", type=int, default=5)

    args = parser.parse_args()
    if args.cmd == "apply":
        return apply_packages(args.dry_run, args.manifest)
    if args.cmd == "sync-and-push":
        return sync_and_push(args.event_name, args.manifest, args.max_attempts)
    if args.cmd == "build-site":
        build_site(args.output, args.fingerprint_out)
        return 0
    if args.cmd == "verify-site":
        return verify_site_live(args.base_url, args.retries, args.delay)
    if args.cmd == "verify-live":
        return verify_live(args.base_url, args.manifest, args.retries, args.delay)
    if args.cmd == "push-status":
        return push_status_and_deploy_state(args.manifest, args.commit_sha, args.deployed_site_sha256, args.max_attempts)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
