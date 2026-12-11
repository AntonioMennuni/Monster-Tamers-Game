# Stable club identities and SVG portraits; this module handles presentation, not game rules.
import json
import math
from html import escape
from pathlib import Path


# The mapping is stable: renaming a character does not change an ID already owned by a player.
_source = Path(__file__).with_name("club-identities.json")
CLUB_IDENTITIES = json.loads(_source.read_text(encoding="utf-8"))["monsters"]

SKINS = {
    "lion": ("#cc9561", "#edd0a0", "#805738"),
    "dragon": ("#6c9a87", "#c6d9ad", "#40685c"),
    "wolf": ("#7f93a6", "#dce5e9", "#4d6279"),
    "eagle": ("#e4ddd0", "#fff7df", "#a68a66"),
    "bull": ("#6d7581", "#b8bfbe", "#414b5b"),
    "devil": ("#ca7470", "#edb3a1", "#8a4855"),
    "serpent": ("#7ba59a", "#d3e2bb", "#486c68"),
    "golem": ("#879ca3", "#d5e3df", "#526e7a"),
    "zebra": ("#e4e9e4", "#faf7e9", "#627080"),
    "ram": ("#bd9c83", "#efdfc5", "#806556"),
}


def portrait_file(monster_id):
    # Accept catalog IDs only; filesystem paths are never supplied by a client.
    if monster_id not in CLUB_IDENTITIES:
        return None
    path = _source.parent / "portraits" / (CLUB_IDENTITIES[monster_id]["name"] + ".jpg")
    return path if path.is_file() else None


def club_portrait(monster_id, name, rarity):
    # Render a creature with its own anatomy and kit, without fetching remote images.
    identity = CLUB_IDENTITIES.get(monster_id)
    if identity is None:
        return None
    family = identity["creature"]
    skin, light, shade = SKINS[family]
    primary, secondary = identity["colors"]
    rank = identity["rank"]
    tint = {"comune": "#e6efe5", "raro": "#e5edf8", "epico": "#eee7f3"}[rarity]
    safe_name = escape(name, quote=True)
    monogram = escape(identity["monogram"])
    # The card frame belongs to HTML/CSS; this portrait can be reused by any client.
    head = []
    if family == "lion":
        points = []
        for i in range(36):
            angle = math.tau * i / 36
            radius = 85 if i % 2 else 73
            points.append(f"{160 + math.cos(angle)*radius:.1f},{153 + math.sin(angle)*radius:.1f}")
        head.append(f'<polygon points="{" ".join(points)}" fill="{shade}" stroke="#35434e" stroke-width="3"/>')
    elif family in {"bull", "devil", "dragon", "ram"}:
        if family == "ram":
            head.append(f'<path d="M114 126 C57 66 62 176 102 157 C130 145 99 99 89 130 M206 126 C263 66 258 176 218 157 C190 145 221 99 231 130" fill="none" stroke="{shade}" stroke-width="22" stroke-linecap="round"/>')
        else:
            head.append('<path d="M116 121 C80 120 65 86 79 53 C87 83 110 78 131 102 M204 121 C240 120 255 86 241 53 C233 83 210 78 189 102" fill="#e8d4ad" stroke="#59616a" stroke-width="3"/>')
    elif family in {"wolf", "zebra"}:
        head.append(f'<path d="M108 127 L89 61 Q125 64 138 110 M212 127 L231 61 Q195 64 182 110" fill="{skin}" stroke="{shade}" stroke-width="4"/><path d="M103 104 L99 78 L123 110 M217 104 L221 78 L197 110" fill="{light}"/>')
    elif family == "eagle":
        head.append(f'<path d="M115 111 L130 64 L143 86 L166 50 L179 84 L204 72 L204 122" fill="{shade}" stroke="#59616a" stroke-width="3"/>')
    elif family == "serpent":
        head.append(f'<path d="M108 159 L76 119 L105 126 L91 89 L130 111 M212 159 L244 119 L215 126 L229 89 L190 111" fill="{shade}" stroke="#486c68" stroke-width="3"/>')

    if family == "golem":
        head.append(f'<path d="M109 104 L160 84 L211 104 L220 158 L200 204 L160 218 L120 204 L100 158Z" fill="{skin}" stroke="{shade}" stroke-width="4"/><path d="M110 108 L160 124 L210 108 L203 146 L160 158 L117 146Z" fill="{light}"/>')
    else:
        head.append(f'<path d="M105 142 Q100 92 160 93 Q220 92 215 142 L224 169 L210 171 Q205 210 160 216 Q115 210 110 171 L96 169Z" fill="url(#skin)" stroke="{shade}" stroke-width="3"/>')
    if family == "zebra":
        head.append(f'<path d="M153 96 L147 131 L160 144 L173 131 L167 96 M109 135 L133 145 L126 154 L107 151 M211 135 L187 145 L194 154 L213 151" fill="{shade}"/>')
    if family in {"wolf", "lion", "bull", "ram", "zebra"}:
        head.append(f'<path d="M124 169 Q127 151 160 160 Q193 151 196 169 L191 192 Q160 215 129 192Z" fill="{light}"/><path d="M149 169 Q160 164 171 169 L160 180Z" fill="{shade}"/>')
    elif family == "eagle":
        head.append('<path d="M145 155 Q160 147 175 155 L187 174 L160 198 L137 174Z" fill="#e0ac59" stroke="#9f7942" stroke-width="2"/><path d="M145 174 L177 174 L160 198Z" fill="#ba8545"/>')
    else:
        head.append(f'<path d="M135 173 Q160 184 185 173 L178 192 Q160 200 142 192Z" fill="{shade}"/><path d="M140 177 L146 188 L151 180 M169 180 L174 188 L180 177" fill="#fff7e9"/>')
    head.append(f'<path d="M123 137 L146 143 M174 143 L197 137" stroke="{shade}" stroke-width="6" stroke-linecap="round"/><path d="M124 145 Q135 141 147 149 Q135 161 124 153Z M173 149 Q185 141 196 145 L196 153 Q185 161 173 149Z" fill="#fffbed"/><ellipse cx="138" cy="150" rx="4" ry="6" fill="#35434e"/><ellipse cx="182" cy="150" rx="4" ry="6" fill="#35434e"/><circle cx="139" cy="148" r="1.5" fill="white"/><circle cx="183" cy="148" r="1.5" fill="white"/>')
    if family in {"dragon", "devil", "bull", "zebra", "wolf"}:
        head.append(f'<path d="M138 104 L143 82 L154 92 L165 73 L176 96 L188 87 L183 111" fill="{shade}"/>')

    kit = '<rect x="57" y="223" width="206" height="170" fill="' + primary + '"/>'
    pattern = identity["pattern"]
    if pattern == "stripes":
        kit += ''.join(f'<rect x="{x}" y="218" width="19" height="180" fill="{secondary}"/>' for x in range(70, 260, 38))
    elif pattern == "hoops":
        kit += ''.join(f'<rect x="60" y="{y}" width="200" height="17" fill="{secondary}"/>' for y in range(238, 390, 34))
    elif pattern == "half":
        kit += f'<rect x="160" y="220" width="110" height="180" fill="{secondary}"/>'
    elif pattern == "sash":
        kit += f'<path d="M78 218 L126 218 L254 383 L206 383Z" fill="{secondary}"/>'
    else:
        kit += f'<path d="M67 235 L104 228 L101 288 L61 283 M253 235 L216 228 L219 288 L259 283" fill="{secondary}"/>'
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 390" role="img" aria-label="{safe_name}">
<defs>
  <linearGradient id="back" x2="0" y2="1"><stop stop-color="{tint}"/><stop offset="1" stop-color="#faf9f2"/></linearGradient>
  <linearGradient id="skin" x2="1" y2="1"><stop stop-color="{light}"/><stop offset=".38" stop-color="{skin}"/><stop offset="1" stop-color="{shade}"/></linearGradient>
  <clipPath id="shirt"><path d="M115 218 L88 227 L57 274 L91 294 L105 278 L101 365 Q160 385 219 365 L215 278 L229 294 L263 274 L232 227 L205 218Z"/></clipPath>
</defs>
<rect width="320" height="390" rx="24" fill="url(#back)"/>
<circle cx="160" cy="155" r="112" fill="white" opacity=".55"/>
<circle cx="160" cy="155" r="101" fill="none" stroke="{primary}" stroke-width="1.5" opacity=".12"/>
<path d="M20 286 Q160 241 300 286 M0 340 Q160 294 320 340 M160 267 V390" fill="none" stroke="{shade}" opacity=".09" stroke-width="2"/>
<ellipse cx="160" cy="368" rx="95" ry="12" fill="#263b4b" opacity=".09"/>
<path d="M86 266 Q64 295 81 321 L110 315 L109 275 M234 266 Q256 295 239 321 L210 315 L211 275" fill="{skin}" stroke="{shade}" stroke-width="3"/>
<path d="M137 196 L183 196 L190 237 Q160 255 130 237Z" fill="{shade}"/>
<g clip-path="url(#shirt)">{kit}<path d="M86 233 L108 275 L103 363 M234 233 L212 275 L217 363" fill="none" stroke="#152537" stroke-width="9" opacity=".12"/></g>
<path d="M115 218 L88 227 L57 274 L91 294 L105 278 L101 365 Q160 385 219 365 L215 278 L229 294 L263 274 L232 227 L205 218" fill="none" stroke="#344555" stroke-width="3"/>
<path d="M131 221 L160 241 L189 221" fill="none" stroke="{secondary}" stroke-width="9"/>
<path d="M137 220 L160 235 L183 220" fill="none" stroke="#fff9ed" stroke-width="3"/>
<path d="M179 250 L204 250 L202 268 L191 275 L181 268Z" fill="#fff9ed" stroke="{primary}" stroke-width="1.5"/>
<text x="191" y="263" text-anchor="middle" font-family="Arial,sans-serif" font-weight="bold" font-size="7" fill="#344555">{monogram}</text>
<text x="158" y="325" text-anchor="middle" font-family="Arial,sans-serif" font-weight="900" font-size="57" fill="#fff9ed" stroke="#23384d" stroke-width="1.4">{9 + rank % 3}</text>
<g>{''.join(head)}</g>
<circle cx="256" cy="338" r="27" fill="#fff9ed" stroke="#465866" stroke-width="2.5"/>
<path d="M256 325 L268 334 L263 348 L248 348 L244 334Z M256 311 L256 325 M283 334 L268 334 M273 359 L263 348 M239 359 L248 348 M230 332 L244 334" fill="#465866" stroke="#465866" stroke-width="2.5" stroke-linecap="round"/>
<circle cx="52" cy="121" r="3" fill="{primary}" opacity=".25"/><path d="M264 83 V97 M257 90 H271 M56 218 V228 M51 223 H61" stroke="{primary}" stroke-width="2" opacity=".35" stroke-linecap="round"/>
</svg>'''
