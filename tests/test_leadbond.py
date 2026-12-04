"""Unit tests for LeadBondTrend v2 scripts. Python 3.9+, standard library unittest."""

from __future__ import annotations

import importlib.util
import json
import unittest
from pathlib import Path


SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "skills" / "leadbond-trend" / "scripts"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(f"test_lb_{name}", SCRIPTS_DIR / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


common = _load("common")
trending = _load("trending")
hotlists = _load("hotlists")
radar = _load("radar")
localize = _load("localize")
visualize = _load("visualize")
inspect_skill = _load("inspect_skill")


class TestCommon(unittest.TestCase):
    def test_web_url_and_domain(self):
        self.assertEqual(common.web_url("https://www.example.com/a?b=1"), "https://www.example.com/a?b=1")
        self.assertIsNone(common.web_url("javascript:alert(1)"))
        self.assertIsNone(common.web_url("https://user@example.com/"))
        self.assertEqual(common.extract_domain("https://www.github.com/openai/codex"), "github.com")

    def test_match_fields_any_all_exclude(self):
        inc = common.term_patterns(["ai", "agent"])
        exc = common.term_patterns(["tutorial"])
        ok_any, m_any = common.match_fields(["Open AI coding tool"], inc, exc, match_mode="any")
        self.assertTrue(ok_any)
        self.assertEqual(m_any, ["ai"])

        ok_all_fail, _ = common.match_fields(["Open AI coding tool"], inc, exc, match_mode="all")
        self.assertFalse(ok_all_fail)

        ok_all_pass, m_all = common.match_fields(["AI Agent runtime"], inc, exc, match_mode="all")
        self.assertTrue(ok_all_pass)
        self.assertEqual(m_all, ["ai", "agent"])

        ok_exc, _ = common.match_fields(["AI Agent tutorial"], inc, exc, match_mode="any")
        self.assertFalse(ok_exc)


class TestTrending(unittest.TestCase):
    def test_tolerant_parser_handles_unclosed_optional_tags(self):
        sample_html = """
        <article class="Box-row">
          <h2><a href="/acme/video-agent">acme / video-agent</a></h2>
          <p>Fast AI video agent framework<br>with CLI
          <div>
            <span itemprop="programmingLanguage">Python</span>
            <a href="/acme/video-agent/stargazers"> 12,345 </a>
            <a href="/acme/video-agent/forks"> 890 </a>
            <span>1,200 stars today</span>
          </div>
        </article>
        """
        parser = trending.TrendingParser("daily")
        parser.feed(sample_html)
        parser.close()
        self.assertIsNone(parser.row)
        self.assertEqual(len(parser.rows), 1)
        row = parser.rows[0]
        self.assertEqual(row["name"], "acme/video-agent")
        self.assertEqual(row["language"], "Python")
        self.assertEqual(row["stars"], 12345)
        self.assertEqual(row["forks"], 890)
        self.assertEqual(row["stars_gained"], 1200)

    def test_board_url_and_filter_repos(self):
        url = trending.board_url("weekly", language="C++", spoken_language="zh")
        self.assertEqual(url, "https://github.com/trending/c%2B%2B?since=weekly&spoken_language_code=zh")
        repos = [
            {"name": "a/one", "description": "AI agent", "language": "Python", "stars": 150},
            {"name": "b/two", "description": "AI agent pro", "language": "Rust", "stars": 800},
        ]
        filtered = trending.filter_repos(repos, ["ai", "agent"], [], match_mode="all", min_stars=500, limit=5)
        self.assertEqual(len(filtered), 1)
        self.assertEqual(filtered[0]["name"], "b/two")
        self.assertEqual(filtered[0]["matched_terms"], ["ai", "agent"])


class TestHotlistsParsers(unittest.TestCase):
    def test_resolve_sources(self):
        self.assertEqual(hotlists.resolve_sources("default"), ["hackernews", "baidu"])
        self.assertEqual(hotlists.resolve_sources("v2ex,huggingface,v2ex"), ["v2ex", "huggingface"])
        with self.assertRaises(ValueError):
            hotlists.resolve_sources("nonexistent_platform")

    def test_parse_baidu_html(self):
        state = {
            "tab": "realtime",
            "data": {
                "cards": [
                    {
                        "component": "rankList",
                        "typeName": "realtime",
                        "content": [
                            {"isTop": True, "index": 0, "word": "置顶", "url": "https://www.baidu.com/top"},
                            {
                                "isTop": False,
                                "index": 0,
                                "word": "英伟达发布新芯片",
                                "url": "https://www.baidu.com/s?wd=nvidia",
                                "desc": "GPU 算力大幅提升",
                                "hotScore": "7808467",
                                "hotTag": "3",
                                "hotChange": "up",
                            },
                        ],
                    }
                ]
            },
        }
        page = f"<html><!--s-data:{json.dumps(state, ensure_ascii=False)}--></html>"
        rows, missing, count = hotlists.parse_baidu_html(page)
        self.assertEqual(count, 1)
        self.assertEqual(missing, [])
        self.assertEqual(rows[0]["rank"], 1)
        self.assertEqual(rows[0]["hot_score"], 7808467)
        self.assertEqual(rows[0]["hot_tag"], "热")
        self.assertEqual(rows[0]["hot_change"], "up")

    def test_parse_new_sources(self):
        v2_rows, _, _ = hotlists.parse_v2ex_payload(
            [{"id": 100, "title": "Rust 重写 CLI", "url": "https://www.v2ex.com/t/100", "replies": 42, "created": 1700000000, "node": {"title": "程序员", "name": "programmer"}, "member": {"username": "alice"}}]
        )
        self.assertEqual(v2_rows[0]["replies"], 42)
        self.assertEqual(v2_rows[0]["node"], "程序员")

        hf_rows, _, _ = hotlists.parse_huggingface_payload(
            [{"title": "AnyFlow 2.0", "publishedAt": "2026-12-02T19:00:00Z", "numComments": 3, "paper": {"id": "2612.05524", "upvotes": 88, "ai_summary": "Video diffusion", "ai_keywords": ["diffusion", "video"]}}]
        )
        self.assertEqual(hf_rows[0]["upvotes"], 88)
        self.assertEqual(hf_rows[0]["arxiv_url"], "https://arxiv.org/abs/2612.05524")

        lb_rows, _, _ = hotlists.parse_lobsters_payload(
            [{"short_id": "abc123", "title": "Zig 0.14", "url": "https://ziglang.org", "comments_url": "https://lobste.rs/s/abc123", "score": 65, "comment_count": 21, "tags": ["zig"]}]
        )
        self.assertEqual(lb_rows[0]["score"], 65)
        self.assertEqual(lb_rows[0]["tags"], ["zig"])

        jj_rows, _, _ = hotlists.parse_juejin_payload(
            {"err_no": 0, "data": [{"content": {"content_id": "7714", "title": "前端工程化", "brief": "实践总结"}, "content_counter": {"hot_rank": 4203, "view": 6334, "like": 72}, "author": {"name": "bob"}}]}
        )
        self.assertEqual(jj_rows[0]["hot_rank"], 4203)
        self.assertEqual(jj_rows[0]["url"], "https://juejin.cn/post/7714")

        tt_rows, _, _ = hotlists.parse_toutiao_payload(
            {"data": [{"ClusterIdStr": "999", "Title": "AI 医疗突破", "LabelDesc": "热", "HotValue": "30135382", "Url": "https://www.toutiao.com/trending/999/"}]}
        )
        self.assertEqual(tt_rows[0]["hot_score"], 30135382)
        self.assertEqual(tt_rows[0]["hot_tag"], "热")


class TestRadarAndVisualize(unittest.TestCase):
    def _sample_snapshots(self):
        prev = {
            "generated_at": "2026-12-04T06:00:00+00:00",
            "status": "ok",
            "sources": {
                "github": {
                    "source_id": "github",
                    "source_name": "GitHub Trending",
                    "category": "code",
                    "metric_label": "stars",
                    "status": "ok",
                    "latency_ms": 800,
                    "scanned_count": 2,
                    "matched_count": 2,
                    "entries": [
                        {"entry_key": "github:nvidia/tensor-demo", "source_id": "github", "rank": 5, "title": "nvidia/tensor-demo", "url": "https://github.com/nvidia/tensor-demo", "description": "CUDA inference engine", "language": "Python", "tags": ["Python"], "primary_metric": 3000, "primary_metric_label": "stars", "rankings": [{"period": "daily", "rank": 5, "stars_gained": 400}, {"period": "weekly", "rank": 8, "stars_gained": 1200}]},
                        {"entry_key": "github:old/repo", "source_id": "github", "rank": 2, "title": "old/repo", "url": "https://github.com/old/repo", "description": "Legacy tool", "language": "Go", "tags": ["Go"], "primary_metric": 900, "primary_metric_label": "stars"},
                    ],
                },
                "baidu": {
                    "source_id": "baidu",
                    "source_name": "百度热搜",
                    "category": "cn",
                    "metric_label": "热度值",
                    "status": "ok",
                    "latency_ms": 220,
                    "scanned_count": 2,
                    "matched_count": 2,
                    "entries": [
                        {"entry_key": "baidu:英伟达发布下一代芯片", "source_id": "baidu", "rank": 1, "title": "英伟达发布下一代芯片", "url": "https://www.baidu.com/s?wd=1", "description": "算力新突破", "tags": ["热"], "primary_metric": 7000000, "primary_metric_label": "热度值"},
                    ],
                },
            },
        }
        curr = {
            "generated_at": "2026-12-04T07:00:00+00:00",
            "status": "ok",
            "sources": {
                "github": {
                    "source_id": "github",
                    "source_name": "GitHub Trending",
                    "category": "code",
                    "metric_label": "stars",
                    "status": "ok",
                    "latency_ms": 750,
                    "scanned_count": 2,
                    "matched_count": 2,
                    "entries": [
                        {"entry_key": "github:nvidia/tensor-demo", "source_id": "github", "rank": 1, "title": "nvidia/tensor-demo", "url": "https://github.com/nvidia/tensor-demo", "description": "CUDA inference engine", "language": "Python", "tags": ["Python"], "primary_metric": 3600, "primary_metric_label": "stars", "rankings": [{"period": "daily", "rank": 1, "stars_gained": 600}, {"period": "weekly", "rank": 4, "stars_gained": 1800}]},
                        {"entry_key": "github:acme/xss-test", "source_id": "github", "rank": 3, "title": "acme/<script>alert(1)</script>", "url": "https://github.com/acme/xss-test", "description": "New Rust CLI", "language": "Rust", "tags": ["Rust"], "primary_metric": 500, "primary_metric_label": "stars"},
                    ],
                },
                "baidu": {
                    "source_id": "baidu",
                    "source_name": "百度热搜",
                    "category": "cn",
                    "metric_label": "热度值",
                    "status": "ok",
                    "latency_ms": 190,
                    "scanned_count": 1,
                    "matched_count": 1,
                    "entries": [
                        {"entry_key": "baidu:英伟达发布下一代芯片", "source_id": "baidu", "rank": 4, "title": "英伟达发布下一代芯片", "url": "https://www.baidu.com/s?wd=1", "description": "算力新突破", "tags": ["热"], "primary_metric": 6500000, "primary_metric_label": "热度值"},
                    ],
                },
            },
        }
        return prev, curr

    def test_bilingual_overlap_and_diff_and_visualization(self):
        prev, curr = self._sample_snapshots()
        curr["overlaps"] = radar.detect_overlaps(curr["sources"])
        curr["analytics"] = radar.compute_analytics(curr["sources"])
        curr["diff"] = radar.compute_diff(curr, prev)

        # Bilingual overlap: GitHub "nvidia/tensor-demo" + Baidu "英伟达发布下一代芯片"
        topics = [o["topic"] for o in curr["overlaps"]]
        self.assertTrue(any("NVIDIA" in t for t in topics), f"Expected NVIDIA bilingual overlap, got {topics}")

        # Diff calculations
        summary = curr["diff"]["summary"]
        self.assertEqual(summary["rising"], 1)   # nvidia #5 -> #1 (+4)
        self.assertEqual(summary["falling"], 1)  # baidu #1 -> #4 (-3)
        self.assertEqual(summary["new"], 1)      # acme/xss-test
        self.assertEqual(summary["dropped"], 1)  # old/repo
        self.assertEqual(curr["diff"]["top_rising"][0]["rank_delta"], 4)
        self.assertEqual(curr["diff"]["top_rising"][0]["metric_delta"], 600)

        # Markdown output includes Mermaid charts and bars
        md = visualize.render_markdown(curr)
        self.assertIn("```mermaid", md)
        self.assertIn("xychart-beta", md)
        self.assertIn("flowchart LR", md)
        self.assertIn("▲ +4", md)

        # HTML output includes inline SVG charts, Chinese reading guides, and escapes </script> safely
        html_doc = visualize.render_html(curr)
        self.assertIn("<!DOCTYPE html>", html_doc)
        self.assertIn("排名跃迁斜率轨迹图", html_doc)
        self.assertIn("跨平台话题共振星图", html_doc)
        self.assertIn("本期观潮导读", html_doc)
        self.assertIn("读图指引", html_doc)
        self.assertNotIn("<script>alert(1)</script>", html_doc)


class TestLocalize(unittest.TestCase):
    def test_chinese_detection_fallback_and_annotations(self):
        self.assertTrue(localize.is_mostly_chinese("微信明确：禁止账号多开"))
        self.assertFalse(localize.is_mostly_chinese("Keeping HTTPS Connections Safe in Chrome"))

        summary = localize.build_fallback_summary_zh(
            "github",
            {
                "title": "acme/Claude-BugHunter",
                "description": "Automated security vulnerability scanner",
                "language": "Python",
                "primary_metric": 12500,
                "primary_metric_label": "星标",
                "rankings": [{"period": "daily", "rank": 1, "stars_gained": 420}],
            },
        )
        self.assertIn("GitHub 开源项目", summary)
        self.assertIn("Python", summary)
        self.assertIn("Claude", summary)

        payload = {
            "status": "ok",
            "sources": {
                "hackernews": {
                    "source_id": "hackernews",
                    "source_name": "Hacker News",
                    "status": "ok",
                    "entries": [
                        {"entry_key": "hackernews:1", "rank": 1, "title": "Rust Kernel Guide", "url": "https://example.com", "primary_metric": 99}
                    ],
                }
            },
            "overlaps": [],
        }
        localize.localize_payload(
            payload,
            annotations={
                "briefing_zh": "定制中文总评",
                "entries": {"hackernews:1": {"title_zh": "Rust 内核指南", "summary_zh": "深入讲解 Rust 编写内核模块"}},
            },
        )
        self.assertEqual(payload["briefing_zh"], "定制中文总评")
        self.assertEqual(payload["sources"]["hackernews"]["source_name"], "Hacker News 极客榜")
        self.assertEqual(payload["sources"]["hackernews"]["entries"][0]["title_zh"], "Rust 内核指南")


class TestInspectSkill(unittest.TestCase):
    def test_parse_repo_target(self):
        self.assertEqual(inspect_skill.parse_repo_target("owner/repo"), ("owner", "repo", None, None))
        self.assertEqual(
            inspect_skill.parse_repo_target("https://github.com/lingbangkeji-sudo/leadbond-trend/tree/main/skills/leadbond-trend"),
            ("lingbangkeji-sudo", "leadbond-trend", "main", "skills/leadbond-trend"),
        )
        with self.assertRaises(ValueError):
            inspect_skill.parse_repo_target("https://example.com/not-github")

    def test_parse_frontmatter(self):
        md = "---\nname: leadbond-trend\ndescription: >\n  Line one\n  Line two\n---\n# Body\n"
        fm, body = inspect_skill.parse_frontmatter(md)
        self.assertEqual(fm["name"], "leadbond-trend")
        self.assertEqual(fm["description"], "Line one Line two")
        self.assertIn("# Body", body)


if __name__ == "__main__":
    unittest.main()
