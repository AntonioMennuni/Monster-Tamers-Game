# Catalog parser and monster representations: temporary files only, no database.
import copy
from pathlib import Path
import re
from xml.etree import ElementTree

import pytest


def catalog_lines():
    # Independent text fixture with 22 common, 12 rare, and 6 distinct epic monsters.
    return [f"Mostro {i} | {rarity} | 95 | 170 | 70 | 260 sec"
            for i, rarity in enumerate(["Comune"] * 22 + ["Raro"] * 12 + ["Epico"] * 6)]


def write_catalog(tmp_path, lines, encoding="utf-8"):
    # Write only to pytest's managed temporary directory.
    path = tmp_path / "monsters.txt"
    path.write_text("\n".join(lines), encoding=encoding)
    return path


@pytest.mark.parametrize("name, expected", [("Diavolo di Manchester", "diavolo-di-manchester"), ("  Mostro  Blu!  ", "mostro-blu"), ("Città d'Acqua", "citta-d-acqua"), ("A___B", "a-b"), ("", "da39a3ee5e6b")])
def test_make_id_normalizes_names_and_has_an_empty_fallback(services, name, expected):
    # Check lowercase conversion, separators, accents, and empty names.
    assert services["us10"].catalog.make_id(name) == expected


def test_make_id_handles_names_without_ascii_characters(services):
    # The hash prevents an empty ID when transliteration produces no ASCII letters.
    make_id = services["us10"].catalog.make_id
    first = make_id("🔥")
    assert re.fullmatch(r"[a-f0-9]{12}", first)
    assert first == make_id("🔥")
    assert first != make_id("🌊")


@pytest.mark.parametrize("rarity", ["comune", "raro", "epico"])
def test_svg_is_valid_xml_and_preserves_escaped_names(services, rarity):
    # Keep the name as text in both the label and the SVG image.
    name = 'Acqua & Fuoco <Blu> "speciale"'
    svg = services["us10"].catalog.image_svg("test-monster", name, rarity)
    # The SVG is generated locally from this fixture; no external document is parsed.
    root = ElementTree.fromstring(svg)  # nosec B314
    assert root.tag == "{http://www.w3.org/2000/svg}svg"
    assert root.attrib["aria-label"] == name
    assert root.find("{http://www.w3.org/2000/svg}text").text == name
    assert svg == services["us10"].catalog.image_svg("test-monster", name, rarity)


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig"])
def test_parser_reads_numbers_units_whitespace_and_bom(services, tmp_path, encoding):
    # Skip headers and notes; parse the 40 valid rows into numbered monster cards.
    lines = ["Nome | Rarità | Forza | Salute | Velocità | Resistenza", "Una nota libera"] + catalog_lines()
    lines[2] = "  Mostro   Speciale  | cOmUnE | 95 | 170 | 70 | 260 SEC"
    result = services["us10"].catalog.parse_catalog(write_catalog(tmp_path, lines, encoding))
    assert len(result) == 40
    assert result[0]["name"] == "Mostro Speciale"
    assert result[0]["id"] == "mostro-speciale"
    assert result[0]["rarity"] == "comune"
    assert {key:result[0][key] for key in ("forza", "salute", "velocita", "resistenza")} == {"forza":95, "salute":170, "velocita":70, "resistenza":260}
    # This SVG also comes from the local parser and test-controlled catalog data.
    assert ElementTree.fromstring(result[0]["image_svg"]).attrib["aria-label"] == "Mostro Speciale"  # nosec B314


@pytest.mark.parametrize("count", [0, 39, 41])
def test_parser_rejects_wrong_number_of_monsters(services, tmp_path, count):
    # Reject catalogs that are incomplete or too long.
    lines = catalog_lines()[:count]
    if count == 41:
        lines += ["Extra | Comune | 1 | 1 | 1 | 1 sec"]
    with pytest.raises(ValueError, match="Expected 40 monsters"):
        services["us10"].catalog.parse_catalog(write_catalog(tmp_path, lines))


@pytest.mark.parametrize("replacement", ["Comune", "Raro"])
def test_parser_rejects_wrong_rarity_distribution(services, tmp_path, replacement):
    # Forty rows alone are not sufficient; the rarity distribution must be 22/12/6.
    lines = catalog_lines()
    # Replace an epic: the count remains 40, but the required 22/12/6 distribution is broken.
    lines[-1] = lines[-1].replace("Epico", replacement)
    with pytest.raises(ValueError, match="rarity distribution"):
        services["us10"].catalog.parse_catalog(write_catalog(tmp_path, lines))


@pytest.mark.parametrize("first, second", [("Stesso", "Stesso"), ("Mostro Blu", "Mostro-Blu"), ("Città", "Citta")])
def test_parser_rejects_duplicate_or_colliding_ids(services, tmp_path, first, second):
    # Reject identical names and distinct names that produce the same identifier.
    lines = catalog_lines()
    lines[0] = lines[0].replace("Mostro 0", first)
    lines[1] = lines[1].replace("Mostro 1", second)
    with pytest.raises(ValueError, match="unique catalog IDs"):
        services["us10"].catalog.parse_catalog(write_catalog(tmp_path, lines))


@pytest.mark.parametrize("row", ["Rotto | Comune | -1 | 170 | 70 | 260 sec", "Rotto | Comune | x | 170 | 70 | 260 sec", "Rotto | Leggendario | 95 | 170 | 70 | 260 sec", "Rotto | Comune | 95 | 170 | 70 | 260"])
def test_malformed_rows_cannot_complete_a_valid_catalog(services, tmp_path, row):
    # Ignore an unrecognized row; the remaining 39 monsters make loading fail.
    lines = catalog_lines()
    lines[0] = row
    with pytest.raises(ValueError, match="found 39"):
        services["us10"].catalog.parse_catalog(write_catalog(tmp_path, lines))


def test_parser_reports_a_missing_source(services, tmp_path):
    # A missing file must raise FileNotFoundError instead of returning a partial catalog.
    with pytest.raises(FileNotFoundError):
        services["us10"].catalog.parse_catalog(tmp_path / "missing.txt")


def test_current_project_catalog_is_valid(services):
    # The actual file included in the image must satisfy the parser's constraints.
    source = Path(__file__).resolve().parents[3] / "docs/monsters.txt"
    rows = services["us10"].catalog.parse_catalog(source)
    assert len(rows) == len({row["id"] for row in rows}) == 40
    assert {rarity:sum(row["rarity"] == rarity for row in rows) for rarity in ("comune", "raro", "epico")} == {"comune":22, "raro":12, "epico":6}
    monster = next(row for row in rows if row["id"] == "diavolo-di-manchester")
    assert monster["forza"] == 95
    assert monster["resistenza"] == 260


def test_public_record_groups_stats_and_uses_gateway_image_url(services, monkeypatch):
    # Check one row's transformation without reading from MySQL.
    module = services["us10"].app
    monkeypatch.setattr(module, "PUBLIC_GATEWAY_URL", "https://test-gateway:8000")
    row = {"id":"a", "name":"A", "rarity":"comune", "forza":1, "salute":2, "velocita":3, "resistenza":4, "image_svg":"privato"}
    before = copy.deepcopy(row)
    assert module.public_record(row) == {"id":"a", "name":"A", "rarity":"comune", "stats":{"forza":1,"salute":2,"velocita":3,"resistenza":4}, "image_url":"https://test-gateway:8000/api/v1/catalog/monsters/a/image"}
    assert row == before


@pytest.mark.parametrize("monster_id,name,club,rank", [
    ("diavolo-di-manchester", "Diavolo di Manchester", "Manchester United", 24),
    ("leone-bavarese", "Leone Bavarese", "Bayern Monaco", 1),
    ("toro-nerazzurro", "Toro Nerazzurro", "Inter", 5),
])
def test_club_names_match_public_ids(services, monster_id, name, club, rank):
    # Agreed samples: a new display name must not create a new monster.
    source = Path(__file__).resolve().parents[3] / "docs/monsters.txt"
    row = next(row for row in services["us10"].catalog.parse_catalog(source) if row["id"] == monster_id)
    public = services["us10"].app.public_record(row)
    assert public["id"] == monster_id and public["name"] == name
    assert (public["club"], public["club_rank"]) == (club, rank)
    assert public["club_country"] and public["club_monogram"]
    assert "image_svg" not in public


def test_all_club_monsters_have_name_based_ids_rarity_and_values(services):
    # Compare new cards with catalog source rows, not a copy of rules.py.
    source = Path(__file__).resolve().parents[3] / "docs/monsters.txt"
    catalog = services["us10"].catalog
    rows = {row["id"]:row for row in catalog.parse_catalog(source)}
    checked = 0
    for line in source.read_text(encoding="utf-8-sig").splitlines():
        fields = [field.strip() for field in line.split("|")]
        if len(fields) != 6 or fields[1].lower() not in {"comune", "raro", "epico"}:
            continue
        row = rows[re.sub(r"[^a-z0-9]+", "-", fields[0].lower()).strip("-")]
        assert row["rarity"] == fields[1].lower()
        assert [row[key] for key in ("forza", "salute", "velocita", "resistenza")] == [int(re.search(r"\d+", value).group()) for value in fields[2:]]
        checked += 1
    assert checked == 40


def test_all_portraits_exist_and_unknown_paths_are_rejected(services):
    # Every ID has a real JPEG; arbitrary paths must not expose other files.
    art = services["us10"].football_art
    assert len(art.CLUB_IDENTITIES) == 40
    assert len({art.portrait_file(monster_id) for monster_id in art.CLUB_IDENTITIES}) == 40
    for monster_id in art.CLUB_IDENTITIES:
        path = art.portrait_file(monster_id)
        data = path.read_bytes()
        assert data.startswith(b"\xff\xd8\xff") and data.endswith(b"\xff\xd9")
    for invalid in ("../app.py", "../../secrets/password", "not-a-monster", "diavolo-di-manchester.jpg"):
        assert art.portrait_file(invalid) is None


@pytest.mark.parametrize("kind", ["jpeg", "svg", "missing"])
def test_image_route_serves_jpeg_falls_back_to_svg_and_keeps_404(services, monkeypatch, kind):
    # The protected route changes the response body format, not URLs, permissions, or errors.
    from unit_support import Cursor, Connection
    module = services["us10"].app
    fallback = '<svg xmlns="http://www.w3.org/2000/svg"/>'
    cursor = Cursor([None if kind == "missing" else (fallback,)])
    connection = Connection(cursor)
    monkeypatch.setattr(module.db, "connect", lambda: connection)
    if kind == "svg":
        monkeypatch.setattr(module, "portrait_file", lambda monster_id: None)
    response = module.app.test_client().get("/monsters/diavolo-di-manchester/image")
    try:
        if kind == "missing":
            assert response.status_code == 404 and response.json["error"] == "monster_not_found"
        elif kind == "svg":
            assert response.status_code == 200 and response.mimetype == "image/svg+xml"
            assert response.get_data(as_text=True) == fallback
        else:
            assert response.status_code == 200 and response.mimetype == "image/jpeg"
            assert response.data == services["us10"].football_art.portrait_file("diavolo-di-manchester").read_bytes()
        assert cursor.closed and connection.closed
    finally:
        response.close()
