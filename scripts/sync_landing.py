"""Rebuild frontend/src/content.js from the public landing page in the career wiki.

Usage (from the app folder):
    python scripts/sync_landing.py                      # uses ../../my_knowledge/career/public/landing-page.md
    python scripts/sync_landing.py path/to/landing-page.md
    python scripts/sync_landing.py --check              # report differences, write nothing

The wiki page is plain Markdown with fixed "## " headings (Name, Headline, Intro, What I do,
Contact, Footer links). Anything under other headings, such as "Notes", is ignored. The headshot
and logo paths stay here in the app; only words and links come from the wiki.
"""

import json
import re
import sys
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
DEFAULT_SOURCE = APP.parent.parent / "my_knowledge" / "career" / "public" / "landing-page.md"
TARGET = APP / "frontend" / "src" / "content.js"

PHOTO = {"src": "/headshot.png"}
LOGO = {"src": "/fusion-cell-logo.jpg", "alt": "The Fusion Cell"}

# Refuse to publish anything that looks like a secret. This repo is public.
SECRET_PATTERNS = [
    r"sk-[A-Za-z0-9_-]{16,}",          # OpenAI / OpenRouter style keys
    r"gh[pousr]_[A-Za-z0-9]{20,}",     # GitHub tokens
    r"AKIA[0-9A-Z]{16}",               # AWS access keys
    r"-----BEGIN [A-Z ]*PRIVATE KEY",
]

SKILL = re.compile(r"^- \*\*(.+?)\*\*\s*[:\-–—]\s*(.+)$")
LINK = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")


def sections(text: str) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    current = None
    for line in text.splitlines():
        if line.startswith("## "):
            current = line[3:].strip().lower()
            out[current] = []
        elif current is not None:
            out[current].append(line.rstrip())
    return out


def paragraph(lines: list[str]) -> str:
    return " ".join(l.strip() for l in lines if l.strip())


def need(found: dict, key: str) -> list[str]:
    if key not in found or not paragraph(found[key]):
        sys.exit(f"Missing or empty section '## {key.title()}' in the wiki page.")
    return found[key]


def link(line: str, where: str) -> dict:
    m = LINK.search(line)
    if not m:
        sys.exit(f"Expected a [label](https://...) link under '## {where}', got: {line!r}")
    label, href = m.groups()
    if not href.startswith("https://"):
        sys.exit(f"Links must start with https:// (under '## {where}'): {href}")
    return {"label": label, "href": href}


def build(source: Path) -> str:
    text = source.read_text(encoding="utf-8")
    for pattern in SECRET_PATTERNS:
        if re.search(pattern, text):
            sys.exit("Stopped: the wiki page contains something that looks like a key or token. "
                     "Remove it before publishing.")

    found = sections(text)
    name = paragraph(need(found, "name"))
    skills = []
    for line in need(found, "what i do"):
        if not line.strip():
            continue
        m = SKILL.match(line.strip())
        if not m:
            sys.exit(f"Each 'What I do' line must look like '- **Title**: note', got: {line!r}")
        skills.append({"title": m.group(1).strip(), "note": m.group(2).strip()})
    contact_lines = [l for l in need(found, "contact") if l.strip()]
    footer_lines = [l for l in found.get("footer links", []) if l.strip()]

    content = {
        "name": name,
        "headline": paragraph(need(found, "headline")),
        "photo": {**PHOTO, "alt": name},
        "logo": LOGO,
        "intro": paragraph(need(found, "intro")),
        "skills": skills,
        "contact": link(contact_lines[0], "Contact"),
        "footer": {"copyright": name, "links": [link(l, "Footer links") for l in footer_lines]},
    }

    def js(value) -> str:
        return json.dumps(value, ensure_ascii=False)

    def obj(d: dict) -> str:
        return "{ " + ", ".join(f"{k}: {js(v)}" for k, v in d.items()) + " }"

    rows = [
        "// Generated from my_knowledge/career/public/landing-page.md by scripts/sync_landing.py.",
        "// Edit the wiki page and re-run the script instead of editing this file by hand.",
        "// This repository is public: resume-level facts only, never salary, applications or current-client details.",
        "export const content = {",
        f"  name: {js(content['name'])},",
        f"  headline: {js(content['headline'])},",
        f"  photo: {obj(content['photo'])},",
        f"  logo: {obj(content['logo'])},",
        "  intro:",
        f"    {js(content['intro'])},",
        "  skills: [",
        *[f"    {obj(s)}," for s in content["skills"]],
        "  ],",
        f"  contact: {obj(content['contact'])},",
        "  footer: {",
        f"    copyright: {js(content['footer']['copyright'])},",
        "    links: [",
        *[f"      {obj(l)}," for l in content["footer"]["links"]],
        "    ],",
        "  },",
        "};",
        "",
    ]
    return "\n".join(rows)


def main() -> None:
    args = [a for a in sys.argv[1:] if a != "--check"]
    check = "--check" in sys.argv[1:]
    source = Path(args[0]).resolve() if args else DEFAULT_SOURCE
    if not source.exists():
        sys.exit(f"Wiki page not found: {source}")

    new = build(source)
    old = TARGET.read_text(encoding="utf-8") if TARGET.exists() else ""
    if new == old:
        print("content.js already matches the wiki page. Nothing to do.")
        return
    if check:
        print("content.js differs from the wiki page. Run without --check to update it.")
        sys.exit(1)
    TARGET.write_text(new, encoding="utf-8", newline="\n")
    print(f"Updated {TARGET.relative_to(APP)} from {source}")


if __name__ == "__main__":
    main()
