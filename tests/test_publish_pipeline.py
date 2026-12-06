#!/usr/bin/env python3
"""Single-Drop Inbox 전체 시나리오 자동 시험 (25개 테스트, Python 3.12+ unittest)"""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from scripts.process_publish_package import (
    ALLOWED_CATEGORIES,
    ARTICLE_DATA_ALLOWED_KEYS,
    ARTICLE_ITEM_ALLOWED_KEYS,
    ASSET_ALLOWED_KEYS,
    MAX_INLINE_ASSETS,
    MAX_TITLE_LEN,
    PKG_ALLOWED_KEYS,
    PRIORITY_MAX,
    PRIORITY_MIN,
    SCOPE_ALLOWED_KEYS,
    SOURCE_ALLOWED_KEYS,
    ValidationError,
    apply_packages,
    build_site,
    compute_site_fingerprint,
    is_site_deploy_pending,
    push_status_and_deploy_state,
    record_deploy_state,
    record_status,
    sync_and_push,
    validate_package,
    validate_svg,
    verify_live,
    verify_site_live,
)
from scripts.watchdog_pull import load_heartbeat_with_cutoff

VALID_SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 450"><rect width="800" height="450" fill="#fff"/></svg>'
ALT_SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 450"><rect width="800" height="450" fill="#000"/></svg>'


def make_article(art_id="20261207-news-1", category="news", art_type="뉴스", title="테스트 기사", body=None, image=None):
    data = {
        "id": art_id,
        "title": title,
        "category": category,
        "date": "2026-12-07",
        "type": art_type,
        "priority": 80,
        "summary": "요약 내용",
        "body": body or ["첫 번째 문단입니다."],
        "sources": [{"label": "공식 원문", "url": "https://example.org/news/1"}],
        "tags": ["김포"],
    }
    if image is not None:
        data["image"] = image
    return data


def make_pkg(slot="2026-12-07T08", status="publish", articles=None, unchanged_reason="", local_res="ok", party_res="ok"):
    return {
        "schema_version": "1.0",
        "slot": slot,
        "status": status,
        "scope_checks": {
            "gimpo_local": {"result": local_res, "checked_count": 3},
            "rebuilding_party_national": {"result": party_res, "checked_count": 2},
        },
        "unchanged_reason": unchanged_reason,
        "articles": articles if articles is not None else [],
    }


class TestPublishPipelineFull(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "content").mkdir()
        (self.root / "config").mkdir()
        (self.root / "incoming" / "publish").mkdir(parents=True)
        (self.root / "status" / "publish").mkdir(parents=True)
        (self.root / "assets" / "images" / "infographics").mkdir(parents=True)
        self.manifest = self.root / "manifest.json"

        initial_articles = {
            "updated": "2026-12-06",
            "articles": [
                make_article("20261206-existing", title="기존 기사"),
                make_article("20261206-special", art_type="특별기획", title="광역교통망 특별기획"),
            ],
        }
        (self.root / "content" / "articles.json").write_text(json.dumps(initial_articles, ensure_ascii=False), encoding="utf-8")
        (self.root / "config" / "site.json").write_text(json.dumps({"coverStoryId": "20261206-special"}), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def write_pkg(self, slot: str, pkg: dict):
        p = self.root / "incoming" / "publish" / f"{slot}.json"
        p.write_text(json.dumps(pkg, ensure_ascii=False), encoding="utf-8")
        return p

    def test_01_zero_pending_manifest(self):
        apply_packages(False, self.manifest, self.root)
        m = json.loads(self.manifest.read_text(encoding="utf-8"))
        self.assertEqual(m["processed"], [])
        self.assertFalse(m["mutated"])
        self.assertFalse(m["needs_deploy"])
        self.assertFalse(m["has_failures"])

    def test_02_create_new_article_success(self):
        img = "assets/images/infographics/20261207-new-1.svg"
        art = make_article("20261207-new-1", image=img)
        self.write_pkg("2026-12-07T08", make_pkg(articles=[{"action": "create", "data": art, "inline_assets": [{"path": img, "role": "thumbnail", "content": VALID_SVG}]}]))
        apply_packages(False, self.manifest, self.root)
        m = json.loads(self.manifest.read_text(encoding="utf-8"))
        self.assertTrue(m["mutated"])
        self.assertTrue(m["needs_deploy"])
        self.assertTrue((self.root / img).exists())

    def test_03_update_existing_article(self):
        updated = make_article("20261206-existing", title="기존 기사(수정)")
        self.write_pkg("2026-12-07T08", make_pkg(articles=[{"action": "update", "data": updated}]))
        apply_packages(False, self.manifest, self.root)
        store = json.loads((self.root / "content" / "articles.json").read_text(encoding="utf-8"))
        self.assertEqual(store["articles"][0]["title"], "기존 기사(수정)")

    def test_04_idempotent_repeat_after_success(self):
        art = make_article("20261207-idem")
        self.write_pkg("2026-12-07T08", make_pkg(articles=[{"action": "create", "data": art}]))
        apply_packages(False, self.manifest, self.root)
        m = json.loads(self.manifest.read_text(encoding="utf-8"))
        m["processed"][0]["result"] = "success"
        self.manifest.write_text(json.dumps(m), encoding="utf-8")
        record_status(self.manifest, "abc123", self.root)

        apply_packages(False, self.manifest, self.root)
        m2 = json.loads(self.manifest.read_text(encoding="utf-8"))
        self.assertEqual(m2["processed"], [])
        self.assertFalse(m2["needs_deploy"])

    def test_05_deploy_failure_recovery_retriggers_deploy(self):
        art = make_article("20261207-recover")
        self.write_pkg("2026-12-07T08", make_pkg(articles=[{"action": "create", "data": art}]))
        apply_packages(False, self.manifest, self.root)
        m = json.loads(self.manifest.read_text(encoding="utf-8"))
        m["processed"][0]["result"] = "failed"
        m["processed"][0]["error_code"] = "LIVE_VERIFY_FAILED"
        m["processed"][0]["error_kind"] = "transient"
        self.manifest.write_text(json.dumps(m), encoding="utf-8")
        record_status(self.manifest, "sha1", self.root)

        apply_packages(False, self.manifest, self.root)
        m2 = json.loads(self.manifest.read_text(encoding="utf-8"))
        self.assertFalse(m2["mutated"])
        self.assertTrue(m2["needs_deploy"])
        self.assertEqual(m2["processed"][0]["result"], "ready_for_verify")

    def test_06_create_id_conflict_blocked(self):
        self.write_pkg("2026-12-07T08", make_pkg(articles=[{"action": "create", "data": make_article("20261206-existing", title="충돌")}]))
        apply_packages(False, self.manifest, self.root)
        m = json.loads(self.manifest.read_text(encoding="utf-8"))
        self.assertEqual(m["processed"][0]["error_code"], "ID_CONFLICT")

    def test_07_protected_special_article_blocked(self):
        self.write_pkg("2026-12-07T08", make_pkg(articles=[{"action": "update", "data": make_article("20261206-special", art_type="특별기획", title="수정")}]))
        apply_packages(False, self.manifest, self.root)
        m = json.loads(self.manifest.read_text(encoding="utf-8"))
        self.assertEqual(m["processed"][0]["error_code"], "PROTECTED_ARTICLE")

    def test_08_atomic_rollback_on_partial_error(self):
        good = make_article("20261207-good")
        bad = make_article("20261206-special", art_type="특별기획", title="침해")
        self.write_pkg("2026-12-07T08", make_pkg(articles=[{"action": "create", "data": good}, {"action": "update", "data": bad}]))
        apply_packages(False, self.manifest, self.root)
        store = json.loads((self.root / "content" / "articles.json").read_text(encoding="utf-8"))
        self.assertEqual(len(store["articles"]), 2)

    def test_09_existing_image_overwrite_blocked(self):
        img = "assets/images/infographics/shared.svg"
        (self.root / img).write_text(VALID_SVG, encoding="utf-8")
        self.write_pkg("2026-12-07T08", make_pkg(articles=[{"action": "create", "data": make_article("20261207-i"), "inline_assets": [{"path": img, "role": "thumbnail", "content": ALT_SVG}]}]))
        apply_packages(False, self.manifest, self.root)
        m = json.loads(self.manifest.read_text(encoding="utf-8"))
        self.assertEqual(m["processed"][0]["error_code"], "ASSET_OVERWRITE_BLOCKED")

    def test_10_duplicate_svg_path_in_same_package_blocked(self):
        img = "assets/images/infographics/dup.svg"
        a1 = {"action": "create", "data": make_article("20261207-a1"), "inline_assets": [{"path": img, "role": "thumbnail", "content": VALID_SVG}]}
        a2 = {"action": "create", "data": make_article("20261207-a2"), "inline_assets": [{"path": img, "role": "thumbnail", "content": ALT_SVG}]}
        self.write_pkg("2026-12-07T08", make_pkg(articles=[a1, a2]))
        apply_packages(False, self.manifest, self.root)
        m = json.loads(self.manifest.read_text(encoding="utf-8"))
        self.assertEqual(m["processed"][0]["error_code"], "DUPLICATE_SVG_PATH")

    def test_11_publish_requires_both_scopes_ok(self):
        self.write_pkg("2026-12-07T08", make_pkg(articles=[{"action": "create", "data": make_article("20261207-s")}], party_res="incomplete"))
        apply_packages(False, self.manifest, self.root)
        m = json.loads(self.manifest.read_text(encoding="utf-8"))
        self.assertEqual(m["processed"][0]["error_code"], "SCOPE_NOT_OK_FOR_PUBLISH")

    def test_12_svg_allowlist_blocks_style(self):
        with self.assertRaises(ValidationError):
            validate_svg("assets/images/infographics/a.svg", '<svg xmlns="http://www.w3.org/2000/svg"><style>rect{fill:red}</style></svg>')

    def test_13_verify_live_checks_referenced_existing_image_sha256(self):
        ref_img = "assets/images/infographics/existing-ref.svg"
        (self.root / ref_img).write_text(VALID_SVG, encoding="utf-8")
        art = make_article("20261207-ref", image=ref_img)
        self.write_pkg("2026-12-07T08", make_pkg(articles=[{"action": "create", "data": art}]))
        apply_packages(False, self.manifest, self.root)

        def fake_fetcher(url):
            if "articles.json" in url:
                return 200, (self.root / "content" / "articles.json").read_bytes()
            if "rss.xml" in url or "sitemap.xml" in url:
                return 200, "<xml>articles/20261207-ref.html</xml>".encode("utf-8")
            if "20261207-ref.html" in url:
                return 200, '<meta property="og:title" content="테스트 기사"/><h1>테스트 기사</h1>'.encode("utf-8")
            if ref_img in url:
                return 200, ALT_SVG.encode("utf-8")
            return 404, b""

        verify_live("https://example.org", self.manifest, retries=1, delay=0, root=self.root, fetcher=fake_fetcher)
        m = json.loads(self.manifest.read_text(encoding="utf-8"))
        self.assertEqual(m["processed"][0]["error_code"], "LIVE_VERIFY_FAILED")

    def test_14_record_status_skips_stale_package(self):
        p = self.write_pkg("2026-12-07T08", make_pkg(status="unchanged", unchanged_reason="초기"))
        apply_packages(False, self.manifest, self.root)
        p.write_text(json.dumps(make_pkg(status="unchanged", unchanged_reason="수정됨"), ensure_ascii=False), encoding="utf-8")
        record_status(self.manifest, "sha1", self.root)
        self.assertFalse((self.root / "status" / "publish" / "2026-12-07T08.json").exists())

    def test_15_sync_and_push_retry_exhaustion(self):
        self.write_pkg("2026-12-07T08", make_pkg(articles=[{"action": "create", "data": make_article("20261207-push")}]))
        push_attempts = []

        def fake_runner(cmd, cwd=None, check=True):
            if cmd[:2] == ["git", "diff"]:
                return subprocess.CompletedProcess(cmd, 1, "", "")
            if cmd[:2] == ["git", "push"]:
                push_attempts.append(cmd)
                return subprocess.CompletedProcess(cmd, 1, "", "rejected")
            return subprocess.CompletedProcess(cmd, 0, "", "")

        rc = sync_and_push("schedule", self.manifest, max_attempts=5, root=self.root, cmd_runner=fake_runner, sleep_fn=lambda _: None)
        self.assertEqual(rc, 1)
        self.assertEqual(len(push_attempts), 5)

    def test_16_multiple_slots_sequential(self):
        self.write_pkg("2026-12-07T08", make_pkg("2026-12-07T08", articles=[{"action": "create", "data": make_article("20261207-s1")}]))
        self.write_pkg("2026-12-07T18", make_pkg("2026-12-07T18", status="unchanged", unchanged_reason="신규 없음"))
        apply_packages(False, self.manifest, self.root)
        m = json.loads(self.manifest.read_text(encoding="utf-8"))
        self.assertEqual([r["slot"] for r in m["processed"]], ["2026-12-07T08", "2026-12-07T18"])

    def test_17_watchdog_real_function_cutoff(self):
        called = []
        res_old = load_heartbeat_with_cutoff(
            "publish", "2026-12-06T18",
            local_loader=lambda p: (called.append(("local", str(p))), {"status": "success"})[1],
            public_fetcher=lambda s: (called.append(("public", s)), {"status": "failed"})[1],
            cutoff="2026-12-07T08",
        )
        res_new = load_heartbeat_with_cutoff(
            "publish", "2026-12-07T08",
            local_loader=lambda p: (called.append(("local", str(p))), {"status": "success"})[1],
            public_fetcher=lambda s: (called.append(("public", s)), {"status": "unchanged"})[1],
            cutoff="2026-12-07T08",
        )
        self.assertEqual(res_old["status"], "success")
        self.assertEqual(res_new["status"], "unchanged")
        self.assertEqual(called[0][0], "local")
        self.assertEqual(called[1][0], "public")

    def test_18_dry_run_no_mutation_and_site_isolation(self):
        before = (self.root / "content" / "articles.json").read_text(encoding="utf-8")
        self.write_pkg("2026-12-07T08", make_pkg(articles=[{"action": "create", "data": make_article("20261207-dry")}]))
        apply_packages(True, self.manifest, self.root)
        self.assertEqual(before, (self.root / "content" / "articles.json").read_text(encoding="utf-8"))

        (self.root / "index.html").write_text("<html></html>", encoding="utf-8")
        (self.root / "editor.html").write_text("<html>old</html>", encoding="utf-8")
        out_site = self.root / "_site"
        build_site(out_site, root=self.root)
        self.assertTrue((out_site / "index.html").exists())
        self.assertFalse((out_site / "editor.html").exists())

    def test_19_manual_change_deploy_failure_auto_recovery(self):
        (self.root / "index.html").write_text("<html>v1</html>", encoding="utf-8")
        fp_v1 = compute_site_fingerprint(self.root)
        record_deploy_state("sha-v1", fp_v1, self.root)
        self.assertFalse(is_site_deploy_pending(self.root))

        (self.root / "index.html").write_text("<html>v2</html>", encoding="utf-8")
        apply_packages(False, self.manifest, self.root)
        m = json.loads(self.manifest.read_text(encoding="utf-8"))
        self.assertTrue(m["site_deploy_pending"])
        self.assertTrue(m["should_deploy"])

    def test_20_shared_image_across_articles_overwrite_blocked(self):
        shared_img = "assets/images/infographics/common.svg"
        (self.root / shared_img).write_text(VALID_SVG, encoding="utf-8")
        store = json.loads((self.root / "content" / "articles.json").read_text(encoding="utf-8"))
        store["articles"][0]["image"] = shared_img
        store["articles"][1]["image"] = shared_img
        (self.root / "content" / "articles.json").write_text(json.dumps(store, ensure_ascii=False), encoding="utf-8")

        upd = make_article("20261206-existing", title="수정", image=shared_img)
        self.write_pkg("2026-12-07T08", make_pkg(articles=[{"action": "update", "data": upd, "inline_assets": [{"path": shared_img, "role": "thumbnail", "content": ALT_SVG}]}]))
        apply_packages(False, self.manifest, self.root)
        m = json.loads(self.manifest.read_text(encoding="utf-8"))
        self.assertEqual(m["processed"][0]["error_code"], "SHARED_ASSET_OVERWRITE_BLOCKED")

    def test_21_verify_live_escaped_html_title_passes(self):
        special_title = '김포 "교통" & <도시> 정책'
        art = make_article("20261207-esc", title=special_title)
        self.write_pkg("2026-12-07T08", make_pkg(articles=[{"action": "create", "data": art}]))
        apply_packages(False, self.manifest, self.root)

        escaped_html = (
            '<html><head><meta property="og:title" content="김포 &quot;교통&quot; &amp; &lt;도시&gt; 정책"/></head>'
            '<body><h1>김포 &quot;교통&quot; &amp; &lt;도시&gt; 정책</h1></body></html>'
        )
        def fake_fetcher(url):
            if "articles.json" in url:
                return 200, (self.root / "content" / "articles.json").read_bytes()
            if "rss.xml" in url or "sitemap.xml" in url:
                return 200, "<xml>articles/20261207-esc.html</xml>".encode("utf-8")
            if "20261207-esc.html" in url:
                return 200, escaped_html.encode("utf-8")
            return 404, b""

        verify_live("https://example.org", self.manifest, retries=1, delay=0, root=self.root, fetcher=fake_fetcher)
        m = json.loads(self.manifest.read_text(encoding="utf-8"))
        self.assertEqual(m["processed"][0]["result"], "success")

    # F33: 스키마 파일 미존재 시 생략 금지(즉시 실패) + 상수 정합성 검증
    def test_22_dry_run_virtual_asset_conflict_and_schema_sync(self):
        img = "assets/images/infographics/multi.svg"
        self.write_pkg("2026-12-07T08", make_pkg("2026-12-07T08", articles=[{"action": "create", "data": make_article("20261207-m1"), "inline_assets": [{"path": img, "role": "thumbnail", "content": VALID_SVG}]}]))
        self.write_pkg("2026-12-07T18", make_pkg("2026-12-07T18", articles=[{"action": "create", "data": make_article("20261207-m2"), "inline_assets": [{"path": img, "role": "thumbnail", "content": ALT_SVG}]}]))
        apply_packages(True, self.manifest, self.root)
        m = json.loads(self.manifest.read_text(encoding="utf-8"))
        self.assertEqual(m["processed"][0]["result"], "ready_for_verify")
        self.assertEqual(m["processed"][1]["error_code"], "ASSET_OVERWRITE_BLOCKED")
        self.assertFalse((self.root / img).exists())

        schema_path = Path(__file__).resolve().parent.parent / "schemas" / "publish-package.schema.json"
        self.assertTrue(schema_path.exists(), f"스키마 파일 누락: {schema_path}")
        sc = json.loads(schema_path.read_text(encoding="utf-8"))
        self.assertEqual(set(sc["properties"].keys()), PKG_ALLOWED_KEYS)
        self.assertEqual(set(sc["$defs"]["scopeCheck"]["properties"].keys()), SCOPE_ALLOWED_KEYS)
        art_item = sc["properties"]["articles"]["items"]["properties"]
        self.assertEqual(set(art_item.keys()), ARTICLE_ITEM_ALLOWED_KEYS)
        self.assertEqual(set(art_item["data"]["properties"].keys()), ARTICLE_DATA_ALLOWED_KEYS)
        self.assertEqual(set(art_item["data"]["properties"]["category"]["enum"]), ALLOWED_CATEGORIES)
        self.assertEqual(art_item["data"]["properties"]["priority"]["minimum"], PRIORITY_MIN)
        self.assertEqual(art_item["data"]["properties"]["priority"]["maximum"], PRIORITY_MAX)
        self.assertEqual(art_item["data"]["properties"]["title"]["maxLength"], MAX_TITLE_LEN)
        self.assertEqual(art_item["inline_assets"]["maxItems"], MAX_INLINE_ASSETS)
        self.assertEqual(set(art_item["inline_assets"]["items"]["properties"].keys()), ASSET_ALLOWED_KEYS)
        self.assertEqual(set(art_item["data"]["properties"]["sources"]["items"]["properties"].keys()), SOURCE_ALLOWED_KEYS)

    # F30 회귀시험: 배포 도중 외부 커밋이 main에 도착해도 실제 배포 지문(v1)만 기록되어 다음 실행에서 v2 배포 감지
    def test_23_external_commit_during_deploy_records_actual_deployed_fp(self):
        (self.root / "index.html").write_text("<html>v1-deployed</html>", encoding="utf-8")
        fp_file = self.root / "deployed_fp.txt"
        deployed_fp = build_site(self.root / "_site", fingerprint_out=fp_file, root=self.root)

        # 배포 진행 중 외부 커밋(v2)이 origin/main에 반영된 상황 시뮬레이션
        def fake_runner(cmd, cwd=None, check=True):
            if cmd[:3] == ["git", "reset", "--hard"]:
                (self.root / "index.html").write_text("<html>v2-external-commit</html>", encoding="utf-8")
            if cmd[:2] == ["git", "diff"]:
                return subprocess.CompletedProcess(cmd, 1, "", "")
            return subprocess.CompletedProcess(cmd, 0, "", "")

        rc = push_status_and_deploy_state(
            manifest_path=None,
            commit_sha="sha-v1",
            deployed_site_sha256=deployed_fp,
            root=self.root,
            cmd_runner=fake_runner,
            sleep_fn=lambda _: None,
        )
        self.assertEqual(rc, 0)
        st = json.loads((self.root / "status" / "deploy-state.json").read_text(encoding="utf-8"))
        self.assertEqual(st["deployed_site_sha256"], deployed_fp)
        self.assertNotEqual(st["deployed_site_sha256"], compute_site_fingerprint(self.root))
        self.assertTrue(is_site_deploy_pending(self.root))

    # F33 회귀시험: 선택적 이미지 관련 필드 비정상 자료형(image: 123 등) 차단 및 정상 입력 통과 비교
    def test_24_optional_image_fields_type_validation_parity(self):
        valid_art = make_article("20261207-opt-ok", image="assets/images/a.png")
        valid_art.update({
            "imageAlt": "대체 텍스트",
            "imageCaption": "출처 캡션",
            "thumbnailType": "photo",
            "imagePlacement": "thumbnail-only",
        })
        validate_package(make_pkg(articles=[{"action": "create", "data": valid_art}]), "2026-12-07T08")

        bad_cases = [
            ("image", 123),
            ("imageAlt", ["not-str"]),
            ("imageCaption", 456),
            ("thumbnailType", True),
            ("imagePlacement", {"k": "v"}),
        ]
        for field_name, bad_val in bad_cases:
            bad_art = make_article("20261207-opt-bad")
            bad_art[field_name] = bad_val
            with self.assertRaises(ValidationError) as ctx:
                validate_package(make_pkg(articles=[{"action": "create", "data": bad_art}]), "2026-12-07T08")
            self.assertEqual(ctx.exception.code, "INVALID_OPTIONAL_STR", f"{field_name}={bad_val} 차단 실패")

    # 수동 변경 배포의 공개 사이트 SHA-256 검증 시험 (성공/실패 분기)
    def test_25_verify_site_live_for_manual_deployments(self):
        (self.root / "index.html").write_text("<html>manual-v2</html>", encoding="utf-8")
        (self.root / "rss.xml").write_text("<rss/>", encoding="utf-8")
        (self.root / "sitemap.xml").write_text("<urlset/>", encoding="utf-8")

        def ok_fetcher(url):
            for rel in ("index.html", "content/articles.json", "rss.xml", "sitemap.xml"):
                if url.endswith(rel):
                    return 200, (self.root / rel).read_bytes()
            return 404, b""

        self.assertEqual(verify_site_live("https://example.org", retries=1, delay=0, root=self.root, fetcher=ok_fetcher), 0)

        def stale_fetcher(url):
            if url.endswith("index.html"):
                return 200, b"<html>manual-v1-stale</html>"
            return ok_fetcher(url)

        self.assertEqual(verify_site_live("https://example.org", retries=1, delay=0, root=self.root, fetcher=stale_fetcher), 1)


if __name__ == "__main__":
    unittest.main()
