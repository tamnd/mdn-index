#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# ///
"""
Generate a complete MDN Web Docs index (README.md) by scanning a local
mdn/content repository. Every article gets a link and a one-sentence
description extracted from its content.

Usage:
    uv run src/generate.py /path/to/mdn-content
    uv run src/generate.py /path/to/mdn-content -o README.md
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import OrderedDict, defaultdict
from pathlib import Path

MDN_BASE_URL = "https://developer.mozilla.org/en-US/docs"


# ──────────────────────────────────────────────
# Article extraction
# ──────────────────────────────────────────────


def _strip_outer_quotes(s: str) -> str:
    """Strip one matching pair of outer quotes only."""
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'":
        return s[1:-1]
    return s


def extract_articles(content_dir: Path) -> list[dict]:
    """Walk all index.md files under content_dir and extract metadata + first sentence."""
    en_us = content_dir / "files" / "en-us"
    if not en_us.is_dir():
        print(f"Error: {en_us} is not a directory", file=sys.stderr)
        sys.exit(1)

    articles = []

    for root, _dirs, files in os.walk(en_us):
        if "index.md" not in files:
            continue

        path = Path(root) / "index.md"
        try:
            content = path.read_text(errors="replace")[:4000]
        except OSError:
            continue

        if not content.startswith("---"):
            continue

        end = content.find("---", 3)
        if end < 0:
            continue

        fm = content[3:end]
        slug_m = re.search(r"^slug:\s*(.+)$", fm, re.M)
        title_m = re.search(r"^title:\s*(.+)$", fm, re.M)

        if not (slug_m and title_m):
            continue

        slug = _strip_outer_quotes(slug_m.group(1).strip())
        title = _strip_outer_quotes(title_m.group(1).strip())
        desc = _extract_description(content[end + 3 :])

        articles.append({"slug": slug, "title": title, "desc": desc})

    return articles


def _extract_description(body: str) -> str:
    """Extract the first meaningful sentence from article body."""
    body = body.strip()
    # Remove template tags, HTML comments, markdown headers
    body = re.sub(r"\{\{[^}]*\}\}", "", body)
    body = re.sub(r"<!--.*?-->", "", body, flags=re.S)
    body = re.sub(r"^#{1,6}\s+.*$", "", body, flags=re.M)
    body = body.strip()

    for p in re.split(r"\n\s*\n", body):
        p = p.strip()
        if len(p) < 20:
            continue
        if p.startswith(("-", "|", ">", "```", "![")):
            continue

        # Clean markdown formatting
        p = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", p)  # links
        p = re.sub(r"`([^`]*)`", r"\1", p)  # inline code
        p = re.sub(r"\*{1,2}([^*]*)\*{1,2}", r"\1", p)  # bold/italic
        p = re.sub(r"<[^>]+>", "", p)  # HTML tags
        p = re.sub(r"\s+", " ", p).strip()

        # First sentence
        m = re.match(r"^(.+?\.)\s", p)
        if m:
            p = m.group(1)

        if len(p) > 200:
            p = p[:200].rsplit(" ", 1)[0] + "..."

        return p

    return ""


# ──────────────────────────────────────────────
# Title cleaning
# ──────────────────────────────────────────────


def clean_title(title: str) -> str:
    """Clean title, converting HTML element names to backtick code."""
    title = _strip_outer_quotes(title.strip())
    title = re.sub(r"<(/?\w[\w-]*)(/?)>", r"`<\1\2>`", title)
    title = title.replace("|", "\\|")
    title = title.replace("``", "`")
    return title


# ──────────────────────────────────────────────
# Section definitions (loaded from JSON)
# ──────────────────────────────────────────────


def load_sections(json_path: Path) -> OrderedDict:
    """Load section definitions from a JSON file.

    Each entry: {"prefix", "label", "description", "subsections"?}
    Subsections is an object mapping prefix → label.
    """
    sections: OrderedDict = OrderedDict()

    with open(json_path, encoding="utf-8") as f:
        data = json.load(f)

    for item in data:
        prefix = item["prefix"]
        entry: dict = {
            "label": item["label"],
            "desc": item["description"],
        }
        if "subsections" in item:
            entry["subsections"] = OrderedDict(item["subsections"])
        sections[prefix] = entry

    return sections


# ──────────────────────────────────────────────
# README generation
# ──────────────────────────────────────────────


def slug_sort_key(a: dict) -> str:
    return a["slug"].lower()


def format_link(a: dict) -> str:
    """Format a single article as a markdown list item with description."""
    title = clean_title(a["title"])
    desc = a.get("desc", "")
    url = f"{MDN_BASE_URL}/{a['slug']}"
    if desc:
        return f"- [{title}]({url}) - {desc}"
    return f"- [{title}]({url})"


def generate_readme(articles: list[dict], sections: OrderedDict, commit: str = "") -> str:
    """Generate the full README.md content."""
    # Categorize articles into sections
    categorized: dict[str, list[dict]] = defaultdict(list)

    for a in articles:
        slug = a["slug"]
        placed = False
        for prefix in sections:
            if slug == prefix or slug.startswith(prefix + "/"):
                categorized[prefix].append(a)
                placed = True
                break
        if not placed and slug != "Web":
            categorized["_other"].append(a)

    lines: list[str] = []

    # Header
    total = len(articles)
    lines.append("# MDN Web Docs: Complete Index")
    lines.append("")
    lines.append(
        f"A complete index of all **{total:,}** articles on "
        "[MDN Web Docs](https://developer.mozilla.org), organized by technology. "
        "Every article includes a brief description extracted from its content."
    )
    lines.append("")
    commit_info = ""
    if commit:
        short = commit[:7]
        commit_info = (
            f" at commit [`{short}`](https://github.com/mdn/content/commit/{commit})"
        )
    lines.append(
        "> All links point to [developer.mozilla.org](https://developer.mozilla.org/en-US/). "
        "This index was generated from the `files/en-us/` directory of "
        f"[mdn/content](https://github.com/mdn/content){commit_info}."
    )
    lines.append("")

    # Table of contents
    lines.append("## Contents")
    lines.append("")
    for prefix, info in sections.items():
        count = len(categorized[prefix])
        label = info["label"]
        anchor = label.lower()
        anchor = re.sub(r"[^a-z0-9\s-]", "", anchor)
        anchor = re.sub(r"\s+", "-", anchor).strip("-")
        lines.append(f"- [{label}](#{anchor}) ({count:,})")
    lines.append("")

    # Each section
    for prefix, info in sections.items():
        section_articles = sorted(categorized[prefix], key=slug_sort_key)
        count = len(section_articles)
        label = info["label"]
        desc = info["desc"]
        subsections = info.get("subsections")

        lines.append(f"## {label}")
        lines.append("")
        lines.append(f"*{count:,} articles*")
        lines.append("")
        lines.append(desc)
        lines.append("")

        if subsections:
            _write_subsectioned(lines, section_articles, prefix, subsections)
        elif prefix == "Glossary":
            _write_glossary(lines, section_articles)
        elif count > 200:
            _write_auto_grouped(lines, section_articles, prefix)
        else:
            _write_flat_grouped(lines, section_articles, prefix)

    return "\n".join(lines)


def _write_subsectioned(
    lines: list[str],
    section_articles: list[dict],
    prefix: str,
    subsections: OrderedDict,
) -> None:
    """Write a section with predefined subsections."""
    sub_buckets: dict[str, list[dict]] = OrderedDict()
    for sub_prefix in subsections:
        sub_buckets[sub_prefix] = []
    sub_buckets["__other__"] = []
    root_articles = []

    for a in section_articles:
        slug = a["slug"]
        if slug == prefix:
            root_articles.append(a)
            continue

        placed = False
        for sub_prefix in subsections:
            if slug == sub_prefix or slug.startswith(sub_prefix + "/"):
                sub_buckets[sub_prefix].append(a)
                placed = True
                break
        if not placed:
            sub_buckets["__other__"].append(a)

    for a in root_articles:
        lines.append(format_link(a))
    if root_articles:
        lines.append("")

    for sub_prefix, sub_articles in sub_buckets.items():
        if not sub_articles:
            continue

        landing = None
        children = []
        for a in sub_articles:
            if a["slug"] == sub_prefix:
                landing = a
            else:
                children.append(a)

        if landing:
            title = clean_title(landing["title"])
            lines.append(f"### [{title}]({MDN_BASE_URL}/{landing['slug']})")
            if landing.get("desc"):
                lines.append("")
                lines.append(landing["desc"])
        elif sub_prefix == "__other__":
            lines.append("### Other")
        else:
            lines.append(f"### {subsections.get(sub_prefix, sub_prefix.split('/')[-1])}")
        lines.append("")

        if len(children) > 100:
            _write_deep_grouped(lines, children, sub_prefix)
        else:
            for a in children:
                lines.append(format_link(a))
            lines.append("")


def _write_deep_grouped(
    lines: list[str], children: list[dict], sub_prefix: str
) -> None:
    """Further group children by next path level using #### headers."""
    depth = len(sub_prefix.split("/"))
    sub_groups: dict[str, list[dict]] = defaultdict(list)

    for a in children:
        parts = a["slug"].split("/")
        if len(parts) > depth + 1:
            group_key = "/".join(parts[: depth + 1])
        else:
            group_key = "__flat__"
        sub_groups[group_key].append(a)

    if "__flat__" in sub_groups:
        for a in sorted(sub_groups["__flat__"], key=slug_sort_key):
            lines.append(format_link(a))
        lines.append("")
        del sub_groups["__flat__"]

    for gk in sorted(sub_groups.keys(), key=str.lower):
        g_articles = sorted(sub_groups[gk], key=slug_sort_key)
        g_landing = None
        g_children = []
        for a in g_articles:
            if a["slug"] == gk:
                g_landing = a
            else:
                g_children.append(a)

        if g_landing:
            title = clean_title(g_landing["title"])
            lines.append(f"#### [{title}]({MDN_BASE_URL}/{g_landing['slug']})")
            if g_landing.get("desc"):
                lines.append("")
                lines.append(g_landing["desc"])
            lines.append("")
        else:
            header_name = gk.split("/")[-1].replace("_", " ")
            lines.append(f"#### {header_name}")
            lines.append("")

        for a in g_children:
            lines.append(format_link(a))
        lines.append("")


def _write_glossary(lines: list[str], section_articles: list[dict]) -> None:
    """Write glossary grouped alphabetically."""
    # Separate landing page
    landing = None
    terms = []
    for a in section_articles:
        if a["slug"] == "Glossary":
            landing = a
        else:
            terms.append(a)

    if landing:
        lines.append(format_link(landing))
        lines.append("")

    alpha_groups: dict[str, list[dict]] = defaultdict(list)
    for a in terms:
        parts = a["slug"].split("/")
        letter = parts[-1][0].upper() if len(parts) > 1 and parts[-1] else "?"
        alpha_groups[letter].append(a)

    for letter in sorted(alpha_groups.keys()):
        lines.append(f"### {letter}")
        lines.append("")
        for a in sorted(alpha_groups[letter], key=slug_sort_key):
            lines.append(format_link(a))
        lines.append("")


def _write_auto_grouped(
    lines: list[str], section_articles: list[dict], prefix: str
) -> None:
    """Auto-group large sections by next path level."""
    prefix_depth = len(prefix.split("/"))
    sub_groups: dict[str, list[dict]] = defaultdict(list)

    for a in section_articles:
        parts = a["slug"].split("/")
        if prefix == "Web/API":
            group_key = "/".join(parts[:3]) if len(parts) >= 3 else a["slug"]
        elif len(parts) > prefix_depth + 1:
            group_key = "/".join(parts[: prefix_depth + 1])
        else:
            group_key = "__root__"
        sub_groups[group_key].append(a)

    if "__root__" in sub_groups:
        for a in sorted(sub_groups["__root__"], key=slug_sort_key):
            lines.append(format_link(a))
        lines.append("")
        del sub_groups["__root__"]

    for gk in sorted(sub_groups.keys(), key=str.lower):
        g_articles = sorted(sub_groups[gk], key=slug_sort_key)
        g_landing = None
        g_children = []
        for a in g_articles:
            if a["slug"] == gk:
                g_landing = a
            else:
                g_children.append(a)

        if g_landing:
            title = clean_title(g_landing["title"])
            lines.append(f"### [{title}]({MDN_BASE_URL}/{g_landing['slug']})")
            if g_landing.get("desc"):
                lines.append("")
                lines.append(g_landing["desc"])
            lines.append("")
        else:
            header_name = gk.split("/")[-1].replace("_", " ")
            lines.append(f"### {header_name}")
            lines.append("")

        for a in g_children:
            lines.append(format_link(a))
        lines.append("")


def _write_flat_grouped(
    lines: list[str], section_articles: list[dict], prefix: str
) -> None:
    """Group smaller sections by next path level."""
    prefix_depth = len(prefix.split("/"))
    sub_groups: dict[str, list[dict]] = defaultdict(list)

    for a in section_articles:
        parts = a["slug"].split("/")
        if len(parts) > prefix_depth + 1:
            group_key = "/".join(parts[: prefix_depth + 1])
        else:
            group_key = "__root__"
        sub_groups[group_key].append(a)

    if "__root__" in sub_groups:
        for a in sorted(sub_groups["__root__"], key=slug_sort_key):
            lines.append(format_link(a))
        lines.append("")
        del sub_groups["__root__"]

    for gk in sorted(sub_groups.keys(), key=str.lower):
        g_articles = sorted(sub_groups[gk], key=slug_sort_key)
        g_landing = None
        g_children = []
        for a in g_articles:
            if a["slug"] == gk:
                g_landing = a
            else:
                g_children.append(a)

        if g_landing:
            title = clean_title(g_landing["title"])
            lines.append(f"### [{title}]({MDN_BASE_URL}/{g_landing['slug']})")
            if g_landing.get("desc"):
                lines.append("")
                lines.append(g_landing["desc"])
            lines.append("")
        else:
            header_name = gk.split("/")[-1].replace("_", " ")
            lines.append(f"### {header_name}")
            lines.append("")

        for a in g_children:
            lines.append(format_link(a))
        lines.append("")


# ──────────────────────────────────────────────
# CLI
# ──────────────────────────────────────────────


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate a complete MDN Web Docs index from a local mdn/content repo."
    )
    parser.add_argument(
        "content_dir",
        type=Path,
        help="Path to the mdn/content repository root",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path("README.md"),
        help="Output file path (default: README.md)",
    )
    parser.add_argument(
        "-s",
        "--sections",
        type=Path,
        default=Path(__file__).parent / "sections.json",
        help="Path to sections.json (default: src/sections.json)",
    )
    parser.add_argument(
        "--commit",
        default="",
        help="Commit hash of the mdn/content repo (shown in README header)",
    )
    args = parser.parse_args()

    if not args.content_dir.is_dir():
        print(f"Error: {args.content_dir} is not a directory", file=sys.stderr)
        sys.exit(1)

    # Auto-detect commit if not provided
    commit = args.commit
    if not commit:
        git_head = args.content_dir / ".git" / "HEAD"
        if git_head.is_file():
            ref = git_head.read_text().strip()
            if ref.startswith("ref: "):
                ref_path = args.content_dir / ".git" / ref[5:]
                if ref_path.is_file():
                    commit = ref_path.read_text().strip()
            else:
                commit = ref

    sections = load_sections(args.sections)
    print(f"Loaded {len(sections)} sections from {args.sections}")

    print(f"Scanning {args.content_dir} ...")
    articles = extract_articles(args.content_dir)
    print(f"Found {len(articles):,} articles")

    print("Generating index ...")
    readme = generate_readme(articles, sections, commit)

    args.output.write_text(readme)
    line_count = readme.count("\n") + 1
    link_count = sum(
        1
        for l in readme.split("\n")
        if l.startswith("- [") or l.startswith("### [") or l.startswith("#### [")
    )
    print(f"Written {args.output}: {line_count:,} lines, {link_count:,} links")


if __name__ == "__main__":
    main()
