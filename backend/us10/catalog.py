# Parses the authoritative monster list and prepares stable IDs and image data.
import hashlib
import re
import unicodedata
from html import escape
from pathlib import Path

from football_art import CLUB_IDENTITIES, club_portrait

RARITIES = {"comune", "raro", "epico"}
ROW_PATTERN = re.compile(
    r"^\s*(?P<name>[^|]+?)\s*\|\s*(?P<rarity>Comune|Raro|Epico)\s*\|"
    r"\s*(?P<strength>\d+)\s*\|\s*(?P<health>\d+)\s*\|"
    r"\s*(?P<speed>\d+)\s*\|\s*(?P<resistance>\d+)\s*sec\s*$",
    re.IGNORECASE,
)


def make_id(name):
    # Prefer a readable slug; use a stable digest only when normalization yields nothing.
    normalized = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", normalized.lower()).strip("-")
    return slug or hashlib.sha1(name.encode("utf-8"), usedforsecurity=False).hexdigest()[:12]


def image_svg(monster_id, name, rarity):
    """Use a curated club portrait when available; otherwise return the fallback drawing."""
    # Reuse a curated club portrait when available; otherwise build a deterministic fallback.
    portrait = club_portrait(monster_id, name, rarity)
    if portrait is not None:
        return portrait
    themes = {
        "comune": ("#e4f1d8", "#76a96e", "#315641"),
        "raro": ("#dceefa", "#548ab8", "#274e71"),
        "epico": ("#f5e0e8", "#c55b75", "#703346"),
    }
    background, body, ink = themes[rarity]
    seed = int(hashlib.sha256(monster_id.encode("utf-8")).hexdigest()[:8], 16)
    ear_height = 20 + seed % 22
    belly = "#fff8ed" if seed % 2 else "#f9f4ff"
    safe_name = escape(name)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 240" role="img" aria-label="{safe_name}">
<rect width="320" height="240" rx="24" fill="{background}"/>
<circle cx="257" cy="54" r="26" fill="#ffffff" opacity=".72"/>
<path d="M0 190 Q75 150 150 188 T320 174 V240 H0Z" fill="#ffffff" opacity=".42"/>
<path d="M117 105 Q105 {105-ear_height} 91 76 Q122 75 143 101" fill="{body}" stroke="{ink}" stroke-width="7" stroke-linejoin="round"/>
<path d="M205 105 Q215 {105-ear_height} 232 76 Q202 75 181 101" fill="{body}" stroke="{ink}" stroke-width="7" stroke-linejoin="round"/>
<path d="M92 143 Q92 97 160 97 Q228 97 228 143 Q228 195 160 195 Q92 195 92 143Z" fill="{body}" stroke="{ink}" stroke-width="8"/>
<ellipse cx="160" cy="160" rx="41" ry="25" fill="{belly}" opacity=".88"/>
<ellipse cx="137" cy="140" rx="6" ry="9" fill="{ink}"/><ellipse cx="183" cy="140" rx="6" ry="9" fill="{ink}"/>
<path d="M153 153 Q160 161 167 153" fill="none" stroke="{ink}" stroke-width="5" stroke-linecap="round"/>
<text x="160" y="224" text-anchor="middle" font-family="Arial,sans-serif" font-size="14" font-weight="700" fill="{ink}">{safe_name}</text>
</svg>'''


def parse_catalog(path):
    # Ignore non-matching lines, then validate count, unique IDs, and rarity distribution.
    rows = []
    source = Path(path)
    for line_number, line in enumerate(source.read_text(encoding="utf-8-sig").splitlines(), start=1):
        match = ROW_PATTERN.match(line)
        if not match:
            continue
        row = match.groupdict()
        name = " ".join(row["name"].split())
        rarity = row["rarity"].lower()
        if rarity not in RARITIES:
            raise ValueError(f"Unsupported rarity on line {line_number}: {rarity}")
        monster = {
            "id": make_id(name),
            "name": name,
            "rarity": rarity,
            "forza": int(row["strength"]),
            "salute": int(row["health"]),
            "velocita": int(row["speed"]),
            "resistenza": int(row["resistance"]),
        }
        # Keep IDs based on the original name so display-name changes do not break ownership.
        identity = CLUB_IDENTITIES.get(monster["id"])
        if identity:
            monster["name"] = identity["name"]
        monster["image_svg"] = image_svg(monster["id"], monster["name"], rarity)
        rows.append(monster)

    if len(rows) != 40:
        raise ValueError(f"Expected 40 monsters in {source}, found {len(rows)}")
    if len({row["id"] for row in rows}) != len(rows):
        raise ValueError("Monster names must produce unique catalog IDs")
    counts = {rarity: sum(row["rarity"] == rarity for row in rows) for rarity in RARITIES}
    if counts != {"comune": 22, "raro": 12, "epico": 6}:
        raise ValueError(f"Unexpected monster rarity distribution: {counts}")
    return rows
