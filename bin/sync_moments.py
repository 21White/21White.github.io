"""Convert GitHub's paginated issue response into Jekyll feed data."""

import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup


TITLE_PREFIX = "[动态]"
MOMENTS_LABEL = "moments"
LOCAL_TIME = ZoneInfo("Asia/Shanghai")
OUTPUT = Path(__file__).resolve().parents[1] / "_data" / "moments.json"
TRANSLATIONS = OUTPUT.with_name("moments_translations.json")


def heading_in(node, level):
    """GitHub may wrap a heading and its permalink in a markdown-heading div."""
    if node.name == level:
        return node
    if node.name == "div" and "markdown-heading" in node.get("class", []):
        return node.find(level, recursive=False)
    return None


def split_languages(body, title):
    """Read optional '## 中文' / '## English' sections from sanitized HTML."""
    names = {
        "中文": "zh", "简体中文": "zh", "chinese": "zh", "zh": "zh",
        "english": "en", "en": "en",
    }
    sections = {}
    shared = []
    language = None
    for node in body.contents:
        heading = heading_in(node, "h2")
        if heading and heading.get_text(strip=True).lower() in names:
            language = names[heading.get_text(strip=True).lower()]
            sections.setdefault(language, [])
        elif language:
            sections[language].append(str(node))
        else:
            shared.append(str(node))

    translations = {}
    for language, nodes in sections.items():
        content = BeautifulSoup("".join(shared + nodes), "html.parser")
        title_node = next((node for node in content.contents if heading_in(node, "h3")), None)
        heading = heading_in(title_node, "h3") if title_node else None
        translated_title = heading.get_text(strip=True) if heading else title
        if title_node:
            title_node.decompose()
        translations[language] = {"title": translated_title, "body": str(content).strip()}
    return translations


def collect_moments(pages, owner, saved_translations=None):
    moments = []
    for page in pages:
        for issue in page:
            if (
                "pull_request" in issue
                or issue["state"] != "open"
                or (issue.get("user") or {}).get("login", "").lower() != owner.lower()
            ):
                continue
            if not issue["title"].startswith(TITLE_PREFIX) and not any(
                label["name"] == MOMENTS_LABEL for label in issue["labels"]
            ):
                continue

            title = issue["title"].removeprefix(TITLE_PREFIX).strip()
            # GitHub's HTML representation has already sanitized the Markdown.
            body = BeautifulSoup(issue["body_html"] or "", "html.parser")
            attachments = re.findall(
                r"https://github\.com/user-attachments/assets/[0-9a-fA-F-]+",
                issue.get("body") or "",
            )
            photos = []
            for image in body.find_all("img"):
                src = image.get("src", "")
                if urlsplit(src).scheme != "https":
                    continue
                # Use the original attachment URL, not a signed URL that expires.
                src = next(
                    (url for url in attachments if url.rsplit("/", 1)[-1] in urlsplit(src).path),
                    src,
                )
                photos.append({"src": src, "alt": image.get("alt", "")})
                parent = image.parent
                image.decompose()
                if parent.name == "a" and not parent.decode_contents().strip():
                    parent.decompose()
            for paragraph in body.find_all("p"):
                if not paragraph.decode_contents().strip():
                    paragraph.decompose()

            if not title and not photos and not body.get_text(strip=True) and not body.find("video"):
                continue

            translations = split_languages(body, title)
            if not translations:
                translations["zh"] = {"title": title, "body": str(body).strip()}
            saved = (saved_translations or {}).get(str(issue["number"]), {})
            same_title = " ".join(saved.get("source_title", "").split()) == " ".join(title.split())
            if same_title and saved.get("source_text") == body.get_text(strip=True):
                # Never apply an old translation after the Issue's text changes.
                for language in ("en", "zh"):
                    if language in saved:
                        translations.setdefault(language, saved[language])
            fallback = translations.get("zh") or translations["en"]
            for language in ("en", "zh"):
                translations.setdefault(language, fallback)

            created_at = issue["created_at"]
            local_date = datetime.fromisoformat(created_at).astimezone(LOCAL_TIME).date()
            moments.append(
                {
                    "number": issue["number"],
                    "title": title,
                    "body": str(body).strip(),
                    "photos": photos,
                    "translations": translations,
                    "created_at": created_at,
                    "date": local_date.isoformat(),
                }
            )
    return sorted(moments, key=lambda moment: (moment["created_at"], moment["number"]), reverse=True)


if __name__ == "__main__":
    saved_translations = json.loads(TRANSLATIONS.read_text(encoding="utf-8")) if TRANSLATIONS.exists() else {}
    moments = collect_moments(json.load(sys.stdin), os.environ["GITHUB_REPOSITORY_OWNER"], saved_translations)
    OUTPUT.write_text(json.dumps(moments, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Synced {len(moments)} moments")
