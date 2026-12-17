"""Rebuild frontend/src/content.js from the public landing page in the career wiki.

Usage (from the app folder):
    python scripts/sync_landing.py                      # uses ../../my_knowledge/career/public/landing-page.md
    python scripts/sync_landing.py path/to/landing-page.md
    python scripts/sync_landing.py --check              # report differences, write nothing

The wiki page is plain Markdown with fixed headings:
    ## Name, ## Headline, ## Intro, ## What I do          (required)
    ## Services, ## Approach (### Steps, ### Timeline),
    ## Engage (one ### per offer), ## Payments, ## Contact, ## Footer links
Sections can carry "Title:" and "Blurb:" lines. List items look like "- **Title**: text" or
"- [label](https://...)". Offers use "- Price:", "- Length:", "- Summary:", "- Includes:" (items
separated by ";"), "- Button:" and optionally "- Featured: yes", "- Checkout: yes" and
"- Link: https://..." (the offer's own booking page; otherwise the Contact booking link). Anything
under other headings, such as "## Notes", is ignored. The headshot and logo paths stay here in the
app; only words and links come from the wiki.

"## Payments" holds the on/off switch ("Status: on" or "Status: off"; missing means off). The
script also writes backend/app/offers.json: the switch plus the amount for every checkout offer,
taken from its "- Price:" line. The backend charges only what that file says, never a number
sent by the browser. The Stripe key itself lives only in backend/.env.
"""

import json
import re
import sys
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
DEFAULT_SOURCE = APP.parent.parent / "my_knowledge" / "career" / "public" / "landing-page.md"
TARGET = APP / "frontend" / "src" / "content.js"
PRICES = APP / "backend" / "app" / "offers.json"
KNOWLEDGE = APP / "backend" / "app" / "knowledge.json"   # passages the assistant can search (RAG)
DOLLARS = re.compile(r"^\$(\d{1,3}(?:,\d{3})*|\d+)(?:\.(\d{2}))?$")

PHOTO = {"src": "/headshot.png"}
LOGO = {"src": "/fusion-cell-logo.jpg", "alt": "The Fusion Cell"}

# Refuse to publish anything that looks like a secret. This repo is public.
SECRET_PATTERNS = [
    r"sk-[A-Za-z0-9_-]{16,}",          # OpenAI / OpenRouter style keys
    r"(sk|rk|pk)_(live|test)_[A-Za-z0-9]{10,}",  # Stripe keys
    r"whsec_[A-Za-z0-9]{10,}",         # Stripe webhook secrets
    r"gh[pousr]_[A-Za-z0-9]{20,}",     # GitHub tokens
    r"AKIA[0-9A-Z]{16}",               # AWS access keys
    r"-----BEGIN [A-Z ]*PRIVATE KEY",
]

ITEM = re.compile(r"^- \*\*(.+?)\*\*\s*:\s*(.+)$")
FIELD = re.compile(r"^-?\s*([A-Za-z ]+):\s*(.*)$")
LINK = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")


def fail(message: str) -> None:
    sys.exit(f"Stopped: {message}")


def split(text: str, marker: str) -> dict[str, list[str]]:
    """Split lines into {heading (lowercased): lines} at headings starting with `marker`."""
    out: dict[str, list[str]] = {}
    current = None
    for line in text.splitlines() if isinstance(text, str) else text:
        if line.startswith(marker + " "):
            current = line[len(marker) + 1:].strip()
            out[current.lower()] = [f"__title__{current}"]
        elif current is not None:
            out[current.lower()].append(line.rstrip())
    return out


def body(lines: list[str]) -> list[str]:
    return [l.strip() for l in lines if l.strip() and not l.startswith("__title__")]


def paragraph(lines: list[str]) -> str:
    return " ".join(body(lines))


def need(found: dict, key: str) -> list[str]:
    if key not in found or not body(found[key]):
        fail(f"missing or empty section '## {key.title()}' in the wiki page.")
    return found[key]


def link(line: str, where: str) -> dict:
    m = LINK.search(line)
    if not m:
        fail(f"expected a [label](https://...) link under '{where}', got: {line!r}")
    label, href = m.groups()
    # https:// for other sites; a path like /coach for a page on this site (never //host).
    internal = re.fullmatch(r"/[a-z0-9][a-z0-9/_-]*", href) is not None
    if not (href.startswith("https://") or internal):
        fail(f"links must start with https:// or be a site path like /coach (under '{where}'): {href}")
    return {"label": label, "href": href}


def items(lines: list[str], where: str) -> list[dict]:
    out = []
    for line in body(lines):
        if line.startswith("###") or line.lower().startswith(("title:", "blurb:")):
            continue
        m = ITEM.match(line)
        if not m:
            fail(f"each line under '{where}' must look like '- **Title**: text', got: {line!r}")
        out.append({"title": m.group(1).strip(), "text": m.group(2).strip()})
    return out


def head(lines: list[str]) -> dict:
    """Read the optional Title: and Blurb: lines at the top of a section."""
    out = {}
    for line in body(lines):
        if line.startswith("###"):
            break
        low = line.lower()
        if low.startswith("title:"):
            out["title"] = line.split(":", 1)[1].strip()
        elif low.startswith("blurb:"):
            out["blurb"] = line.split(":", 1)[1].strip()
    return out


def offer(name: str, lines: list[str]) -> dict:
    fields = {}
    for line in body(lines):
        m = FIELD.match(line)
        if m:
            fields[m.group(1).strip().lower()] = m.group(2).strip()
    for key in ("price", "summary", "button"):
        if not fields.get(key):
            fail(f"offer '{name}' under '## Engage' needs a '- {key.title()}:' line.")
    out = {
        "id": re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-"),
        "name": name,
        "price": fields["price"],
        "length": fields.get("length", ""),
        "summary": fields["summary"],
        "includes": [p.strip() for p in fields.get("includes", "").split(";") if p.strip()],
        "button": fields["button"],
        "featured": fields.get("featured", "").lower() in ("yes", "true"),
        "checkout": fields.get("checkout", "").lower() in ("yes", "true"),
    }
    # Optional booking link for this offer; without one, its button uses the Contact booking link.
    if fields.get("link"):
        m = LINK.search(fields["link"])
        url = m.group(2) if m else fields["link"].strip()
        if not url.startswith("https://"):
            fail(f"offer '{name}': '- Link:' must be an https:// address, not {url!r}.")
        out["link"] = url
    if out["checkout"]:
        m = DOLLARS.match(out["price"])
        if not m:
            fail(f"offer '{name}' is marked '- Checkout: yes', so its price must be a dollar "
                 f"figure like $300, not {out['price']!r}.")
        out["amount_cents"] = int(m.group(1).replace(",", "")) * 100 + int(m.group(2) or 0)
        if out["amount_cents"] < 50:
            fail(f"offer '{name}': Stripe's minimum charge is $0.50.")
    return out


def knowledge(content: dict) -> list[dict]:
    """Split the public page into small, self-contained passages for the assistant to search.

    Only what is already published on the site goes in, so the assistant can't reveal anything
    the page doesn't show. Each passage names its section, so answers can cite it.
    """
    name = content["name"]
    out = []

    def add(section: str, title: str, text: str) -> None:
        slug = re.sub(r"[^a-z0-9]+", "-", f"{section} {title}".lower()).strip("-")
        out.append({"id": slug, "section": section, "title": title, "text": text.strip()})

    headline = content["headline"].replace("→", "").split()
    add("About", "Who Andy is", f"{name}: {' → '.join(headline)}. {content['intro']}")
    for s in content["skills"]:
        add("What I do", s["title"], f"{s['title']}: {s['note']}")
    if "services" in content:
        sv = content["services"]
        names = "; ".join(it["title"] for it in sv["items"])
        add("Services", "Overview",
            f"What Andy offers (his consulting and advisory services): {names}. "
            f"{sv.get('title', '')} {sv.get('blurb', '')}")
        for it in sv["items"]:
            add("Services", it["title"], f"Service Andy offers: {it['title']}. {it['text']}")
    if "approach" in content:
        ap = content["approach"]
        add("Approach", "Overview", f"{ap.get('title', '')} {ap.get('blurb', '')}")
        for st in ap["steps"]:
            add("Approach", st["title"], f"Approach step: {st['title']}. {st['text']}")
        if ap["timeline"]:
            add("Approach", "Engagement timeline",
                "Typical engagement timeline: " + " ".join(f"{t['title']}: {t['text']}" for t in ap["timeline"]))
    booking = content["contact"]["links"][0]["href"] if content["contact"]["links"] else ""
    if "engage" in content:
        en = content["engage"]
        offers = "; ".join(f"{o['name']} ({o['price']})" for o in en["offers"])
        add("Work with me", "Overview",
            f"Ways to work with Andy and what they cost: {offers}. {en.get('title', '')} {en.get('blurb', '')}")
        for o in en["offers"]:
            parts = [f"Offer: {o['name']}.", f"Price: {o['price']}."]
            if o["length"]:
                parts.append(f"Length: {o['length']}.")
            parts.append(o["summary"])
            if o["includes"]:
                parts.append("Includes: " + "; ".join(o["includes"]) + ".")
            parts.append(f"Book it here: {o.get('link') or booking}")
            add("Work with me", o["name"], " ".join(parts))
    ct = content["contact"]
    links = "; ".join(f"{l['label']}: {l['href']}" for l in ct["links"])
    add("Contact", "How to get in touch", f"{ct.get('title', '')} {ct.get('blurb', '')} {links}")
    if content["footer"]["links"]:
        add("Contact", "Channels", "Elsewhere: " + "; ".join(f"{l['label']}: {l['href']}" for l in content["footer"]["links"]))
    return out


def writing(source: Path) -> list[dict]:
    """Passages from public/writing.md (Andy's published posts), if that page exists.

    One passage per '### section' of each '## Post title'. Each passage names the post and its
    link, so the assistant can cite it. Only posts that are already public belong on that page.
    """
    if not source.exists():
        return []
    text = source.read_text(encoding="utf-8")
    for pattern in SECRET_PATTERNS:
        if re.search(pattern, text):
            fail(f"{source.name} contains something that looks like a key or token. Remove it before publishing.")
    out = []
    for post_lines in split(text, "##").values():
        title = post_lines[0].removeprefix("__title__").strip()
        if not title or title.lower() == "writing":
            continue
        meta = {k: v.strip() for k, v in (l.split(":", 1) for l in post_lines[1:]
                                         if re.match(r"(URL|Date):", l))}
        url = meta.get("URL", "")
        if not url.startswith("https://"):
            fail(f"'## {title}' in {source.name} needs a 'URL: https://...' line.")
        date = f", published {meta['Date']}" if meta.get("Date") else ""
        for sec_lines in split("\n".join(post_lines[1:]), "###").values():
            sec = sec_lines[0].removeprefix("__title__").strip()
            body_text = paragraph([l for l in sec_lines[1:] if l.strip()])
            if not sec or not body_text:
                continue
            slug = re.sub(r"[^a-z0-9]+", "-", f"writing {title[:40]} {sec}".lower()).strip("-")
            out.append({"id": slug, "section": "Writing", "title": f"{title}: {sec}",
                        "text": f"From Andy's Substack post \"{title}\" ({url}{date}). {sec}. {body_text}"})
    return out


def build(source: Path) -> tuple[str, str, str]:
    """Return (content.js text, offers.json text, knowledge.json text)."""
    text = source.read_text(encoding="utf-8")
    for pattern in SECRET_PATTERNS:
        if re.search(pattern, text):
            fail("the wiki page contains something that looks like a key or token. "
                 "Remove it before publishing.")

    found = split(text, "##")
    name = paragraph(need(found, "name"))

    skills = [{"title": i["title"], "note": i["text"]} for i in items(need(found, "what i do"), "## What I do")]

    content = {
        "name": name,
        "headline": paragraph(need(found, "headline")),
        "photo": {**PHOTO, "alt": name},
        "logo": LOGO,
        "intro": paragraph(need(found, "intro")),
        "skills": skills,
    }

    if "services" in found:
        content["services"] = {**head(found["services"]), "items": items(found["services"], "## Services")}

    if "approach" in found:
        sub = split(found["approach"][1:], "###")
        content["approach"] = {
            **head(found["approach"]),
            "steps": items(sub.get("steps", []), "### Steps"),
            "timeline": items(sub.get("timeline", []), "### Timeline"),
        }

    if "engage" in found:
        sub = split(found["engage"][1:], "###")
        offers = [offer(lines[0].removeprefix("__title__"), lines) for lines in sub.values()]
        if not offers:
            fail("'## Engage' has no offers. Add one '### Offer name' block per offer.")
        content["engage"] = {**head(found["engage"]), "offers": offers}

    status = ""
    for line in body(found.get("payments", [])):
        if line.lower().startswith("status:"):
            status = line.split(":", 1)[1].strip().lower()
    if status not in ("", "on", "off"):
        fail(f"'## Payments' must say 'Status: on' or 'Status: off', not {status!r}.")
    content["payments"] = {"enabled": status == "on"}

    contact_lines = [l for l in body(need(found, "contact")) if LINK.search(l)]
    if not contact_lines:
        fail("'## Contact' needs at least one [label](https://...) link. The first one is the booking link.")
    content["contact"] = {**head(found["contact"]), "links": [link(l, "## Contact") for l in contact_lines]}

    footer_lines = [l for l in body(found.get("footer links", [])) if LINK.search(l)]
    content["footer"] = {"copyright": name, "links": [link(l, "## Footer links") for l in footer_lines]}

    prices = {
        "_note": "Generated by scripts/sync_landing.py from the career wiki. The backend charges only these amounts.",
        "enabled": content["payments"]["enabled"],
        "currency": "usd",
        "offers": [
            {"id": o["id"], "name": o["name"], "amount_cents": o["amount_cents"]}
            for o in content.get("engage", {}).get("offers", []) if o["checkout"]
        ],
    }

    header = [
        "// Generated from my_knowledge/career/public/landing-page.md by scripts/sync_landing.py.",
        "// Edit the wiki page and re-run the script instead of editing this file by hand.",
        "// This repository is public: resume-level facts only, never salary, applications or current-client details.",
    ]
    page = "\n".join(header) + "\nexport const content = " + json.dumps(content, ensure_ascii=False, indent=2) + ";\n"
    know = {"_note": "Generated by scripts/sync_landing.py from the public landing page and public/writing.md. "
                     "The assistant searches these passages.",
            "passages": knowledge(content) + writing(source.with_name("writing.md"))}
    return (page, json.dumps(prices, ensure_ascii=False, indent=2) + "\n",
            json.dumps(know, ensure_ascii=False, indent=2) + "\n")


def main() -> None:
    args = [a for a in sys.argv[1:] if a != "--check"]
    check = "--check" in sys.argv[1:]
    source = Path(args[0]).resolve() if args else DEFAULT_SOURCE
    if not source.exists():
        fail(f"wiki page not found: {source}")

    page, prices, know = build(source)
    targets = [(TARGET, page), (PRICES, prices), (KNOWLEDGE, know)]
    stale = [(path, new) for path, new in targets
             if (path.read_text(encoding="utf-8") if path.exists() else "") != new]
    if not stale:
        print("content.js, offers.json and knowledge.json already match the wiki page. Nothing to do.")
        return
    if check:
        names = ", ".join(path.name for path, _ in stale)
        print(f"{names} differ from the wiki page. Run without --check to update.")
        sys.exit(1)
    for path, new in stale:
        path.write_text(new, encoding="utf-8", newline="\n")
        print(f"Updated {path.relative_to(APP)} from {source}")
    print(f"Payments switch: {'ON' if json.loads(prices)['enabled'] else 'off'}")


if __name__ == "__main__":
    main()
