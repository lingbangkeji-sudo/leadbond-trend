"""Inspect a GitHub repository to verify Agent/Codex Skills (SKILL.md) and build install commands.

Python 3.9+, standard library only.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import sys
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit


def _load_common():
    spec = importlib.util.spec_from_file_location("leadbond_common", Path(__file__).resolve().with_name("common.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


common = _load_common()

REPO_SLUG_RE = re.compile(r"^([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)$")
SKILL_NAME_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}$")
PARENT_REF_RE = re.compile(r"(?:\.\./|\.\.\\)")


def parse_repo_target(target: str) -> tuple[str, str, str | None, str | None]:
    """Parse 'owner/repo' or GitHub URL into (owner, repo, branch, subpath)."""
    raw = target.strip().rstrip("/")
    m = REPO_SLUG_RE.fullmatch(raw)
    if m:
        return m.group(1), m.group(2).removesuffix(".git"), None, None

    parts = urlsplit(raw)
    if parts.scheme in {"http", "https"} and (parts.hostname or "").lower() in {"github.com", "www.github.com"}:
        segs = [s for s in parts.path.split("/") if s]
        if len(segs) >= 2:
            owner = segs[0]
            repo = segs[1].removesuffix(".git")
            branch = None
            subpath = None
            if len(segs) >= 4 and segs[2] in {"tree", "blob"}:
                branch = segs[3]
                if len(segs) > 4:
                    subpath = "/".join(segs[4:])
            return owner, repo, branch, subpath
    raise ValueError(f"无法识别 GitHub 仓库标识：{target}（请传入 owner/repo 或 github.com 链接）")


def parse_frontmatter(markdown_text: str) -> tuple[dict[str, str], str]:
    """Parse YAML frontmatter key-value pairs using standard library only."""
    text = markdown_text.lstrip("\ufeff")
    match = re.match(r"^---\r?\n(.*?)\r?\n---\r?\n?(.*)$", text, re.S)
    if not match:
        return {}, text
    fm_raw, body = match.group(1), match.group(2)
    meta: dict[str, str] = {}
    current_key: str | None = None
    multiline_buf: list[str] = []

    def _flush():
        nonlocal current_key, multiline_buf
        if current_key is not None and multiline_buf:
            meta[current_key] = " ".join(line.strip() for line in multiline_buf if line.strip())
        current_key = None
        multiline_buf = []

    for line in fm_raw.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if current_key is not None and (line.startswith(" ") or line.startswith("\t")):
            multiline_buf.append(line.strip())
            continue
        _flush()
        kv = re.match(r"^([A-Za-z0-9_-]+)\s*:\s*(.*)$", line)
        if not kv:
            continue
        key, val = kv.group(1).strip(), kv.group(2).strip()
        if val in {">", "|", ">-", "|-"}:
            current_key = key
            multiline_buf = []
        else:
            if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
                val = val[1:-1]
            meta[key] = val.strip()
    _flush()
    return meta, body


def _github_headers() -> dict[str, str]:
    headers = {"Accept": "application/vnd.github+json"}
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token and token.strip():
        headers["Authorization"] = f"Bearer {token.strip()}"
    return headers


def inspect_repository(target: str, *, branch_override: str | None = None) -> dict:
    owner, repo, url_branch, subpath = parse_repo_target(target)
    headers = _github_headers()
    repo_url = f"https://github.com/{owner}/{repo}"
    result: dict = {
        "status": "error",
        "repo": f"{owner}/{repo}",
        "repo_url": repo_url,
        "readme_url": f"{repo_url}#readme",
        "releases_url": f"{repo_url}/releases",
        "branch": branch_override or url_branch,
        "checked_at": common.utc_now_iso(),
        "skills": [],
    }

    # 1. Fetch repository metadata (default branch, stars, license)
    try:
        meta = common.fetch_json(
            f"https://api.github.com/repos/{owner}/{repo}",
            timeout=12.0,
            max_bytes=512_000,
            headers=headers,
            allowed_hosts={"api.github.com"},
        )
        branch = branch_override or url_branch or meta.get("default_branch") or "main"
        result.update(
            branch=branch,
            description=meta.get("description") or "",
            stars=meta.get("stargazers_count"),
            license=(meta.get("license") or {}).get("spdx_id") if isinstance(meta.get("license"), dict) else None,
        )
    except HTTPError as exc:
        if exc.code == 404:
            result["error"] = "仓库不存在或非公开仓库（HTTP 404）"
            return result
        if exc.code == 403:
            result["warning"] = "GitHub API 触发匿名限流（HTTP 403），回退至常见路径直连核验"
            branch = branch_override or url_branch or "main"
            result["branch"] = branch
        else:
            result["error"] = f"GitHub API 返回 HTTP {exc.code}"
            return result
    except common.NETWORK_ERRORS:
        result["error"] = "暂时无法连接 GitHub API，请检查网络连接"
        return result

    # 2. Discover SKILL.md paths via Git Tree API (or raw fallback)
    all_paths: list[str] = []
    skill_md_paths: list[str] = []
    tree_truncated = False

    if "warning" not in result:
        try:
            tree = common.fetch_json(
                f"https://api.github.com/repos/{owner}/{repo}/git/trees/{branch}?recursive=1",
                timeout=15.0,
                max_bytes=4_000_000,
                headers=headers,
                allowed_hosts={"api.github.com"},
            )
            tree_truncated = bool(tree.get("truncated"))
            for node in tree.get("tree", []):
                p = node.get("path")
                if isinstance(p, str):
                    all_paths.append(p)
                    if p == "SKILL.md" or p.endswith("/SKILL.md"):
                        skill_md_paths.append(p)
        except HTTPError as exc:
            result["warning"] = f"无法读取仓库目录树（HTTP {exc.code}），回退至常见路径核验"
        except common.NETWORK_ERRORS:
            result["error"] = "读取仓库目录树时网络中断"
            return result

    if not skill_md_paths and "warning" in result:
        candidates = ["SKILL.md", f"skills/{repo}/SKILL.md"]
        if subpath:
            clean_sub = subpath.removesuffix("/SKILL.md")
            candidates.insert(0, f"{clean_sub}/SKILL.md")
        for cand in dict.fromkeys(candidates):
            try:
                raw_url = f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{cand}"
                common.fetch_text(raw_url, timeout=8.0, max_bytes=200_000, allowed_hosts={"raw.githubusercontent.com"})
                skill_md_paths.append(cand)
            except (HTTPError, ValueError, *common.NETWORK_ERRORS):
                continue

    if subpath:
        norm_sub = subpath.removesuffix("/SKILL.md").strip("/")
        scoped = [p for p in skill_md_paths if p == f"{norm_sub}/SKILL.md" or p.startswith(f"{norm_sub}/")]
        if scoped:
            skill_md_paths = scoped

    # 3. Validate each discovered SKILL.md
    verified_skills = []
    for spath in skill_md_paths[:20]:
        raw_url = f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{spath}"
        skill_dir = spath.rsplit("/", 1)[0] if "/" in spath else ""
        tree_url = f"{repo_url}/tree/{branch}/{skill_dir}" if skill_dir else f"{repo_url}/tree/{branch}"
        try:
            content = common.fetch_text(
                raw_url,
                timeout=10.0,
                max_bytes=512_000,
                allowed_hosts={"raw.githubusercontent.com"},
            )
        except (HTTPError, ValueError, *common.NETWORK_ERRORS) as exc:
            verified_skills.append(
                {
                    "skill_md_path": spath,
                    "directory": skill_dir or ".",
                    "tree_url": tree_url,
                    "valid": False,
                    "issues": [f"无法读取 SKILL.md：{exc}"],
                }
            )
            continue

        fm, body = parse_frontmatter(content)
        name = (fm.get("name") or "").strip()
        desc = (fm.get("description") or "").strip()
        issues: list[str] = []
        if not name:
            issues.append("缺少有效的 frontmatter name 字段")
        elif not SKILL_NAME_RE.fullmatch(name):
            issues.append(f"name '{name}' 格式不符合常规 Skill 命名规范")
        if not desc:
            issues.append("缺少有效的 frontmatter description 字段")

        # Inspect sibling files inside this skill directory
        prefix = f"{skill_dir}/" if skill_dir else ""
        bundled = [
            p[len(prefix):]
            for p in all_paths
            if (not prefix or p.startswith(prefix)) and p != spath
        ]
        has_scripts = any(p.startswith("scripts/") for p in bundled)
        has_agents_yaml = any(p.startswith("agents/") for p in bundled)
        has_parent_ref = bool(PARENT_REF_RE.search(body))
        if has_parent_ref:
            issues.append("SKILL.md 文本中出现相对上级目录引用（../），安装前需确认是否依赖目录外文件")

        valid = bool(name and desc and SKILL_NAME_RE.fullmatch(name))
        entry = {
            "name": name or None,
            "description": desc or None,
            "skill_md_path": spath,
            "directory": skill_dir or ".",
            "tree_url": tree_url,
            "raw_skill_url": raw_url,
            "valid": valid,
            "self_contained": valid and not has_parent_ref,
            "has_scripts": has_scripts,
            "has_agents_config": has_agents_yaml,
            "bundled_files_count": len(bundled),
            "bundled_preview": bundled[:12],
            "issues": issues,
        }
        if valid:
            entry["install_command"] = f"$skill-installer 请安装这个 Skill：{tree_url}"
            entry["example_prompt"] = f"${name} 请展示你的核心能力并运行一次快速示例"
        verified_skills.append(entry)

    result.update(
        status="ok",
        is_skill_repo=any(s.get("valid") for s in verified_skills),
        skill_count=len(verified_skills),
        tree_truncated=tree_truncated,
        skills=verified_skills,
    )
    return result


def main() -> int:
    cli = argparse.ArgumentParser(description="核验 GitHub 仓库中可安装的 Codex / Agent Skills，输出 JSON。")
    cli.add_argument("target", help="GitHub 仓库（owner/repo 或完整 GitHub URL）")
    cli.add_argument("--branch", default=None, help="指定核验分支（默认读取仓库默认分支）")
    args = cli.parse_args()

    try:
        result = inspect_repository(args.target, branch_override=args.branch)
    except ValueError as exc:
        cli.error(str(exc))

    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    return int(result["status"] == "error")


if __name__ == "__main__":
    raise SystemExit(main())
