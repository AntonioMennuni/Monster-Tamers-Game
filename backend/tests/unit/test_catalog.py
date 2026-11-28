"""Parser del Catalogo e rappresentazioni dei mostri: file temporanei e nessun DB."""
import copy
from pathlib import Path
import re
from xml.etree import ElementTree

import pytest


def catalog_lines():
    """Fixture testuale indipendente: 22 comuni, 12 rari e 6 epici, tutti distinti."""
    return [f"Mostro {i} | {rarity} | 95 | 170 | 70 | 260 sec"
            for i, rarity in enumerate(["Comune"] * 22 + ["Raro"] * 12 + ["Epico"] * 6)]


def write_catalog(tmp_path, lines, encoding="utf-8"):
    """Scrive soltanto nella cartella temporanea gestita da pytest."""
    path = tmp_path / "monsters.txt"
    path.write_text("\n".join(lines), encoding=encoding)
    return path


@pytest.mark.parametrize("name, expected", [("Braciacoda", "braciacoda"), ("  Mostro  Blu!  ", "mostro-blu"), ("Città d'Acqua", "citta-d-acqua"), ("A___B", "a-b"), ("", "da39a3ee5e6b")])
def test_make_id_normalizes_names_and_has_an_empty_fallback(services, name, expected):
    """Controlla minuscole, separatori, accenti e il caso del nome vuoto."""
    assert services["us10"].catalog.make_id(name) == expected


def test_make_id_handles_names_without_ascii_characters(services):
    """L'hash evita un ID vuoto quando la traslitterazione non produce lettere ASCII."""
    make_id = services["us10"].catalog.make_id
    first = make_id("🔥")
    assert re.fullmatch(r"[a-f0-9]{12}", first)
    assert first == make_id("🔥")
    assert first != make_id("🌊")


@pytest.mark.parametrize("rarity", ["comune", "raro", "epico"])
def test_svg_is_valid_xml_and_preserves_escaped_names(services, rarity):
    """Il nome deve rimanere testo sia nell'etichetta sia nell'immagine XML."""
    name = 'Acqua & Fuoco <Blu> "speciale"'
    svg = services["us10"].catalog.image_svg("test-monster", name, rarity)
    # XML prodotto dalla funzione locale con questa fixture; nessun documento esterno.
    root = ElementTree.fromstring(svg)  # nosec B314
    assert root.tag == "{http://www.w3.org/2000/svg}svg"
    assert root.attrib["aria-label"] == name
    assert root.find("{http://www.w3.org/2000/svg}text").text == name
    assert svg == services["us10"].catalog.image_svg("test-monster", name, rarity)


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig"])
def test_parser_reads_numbers_units_whitespace_and_bom(services, tmp_path, encoding):
    """Intestazioni e note vengono saltate; le 40 righe valide diventano schede numeriche."""
    lines = ["Nome | Rarità | Forza | Salute | Velocità | Resistenza", "Una nota libera"] + catalog_lines()
    lines[2] = "  Mostro   Speciale  | cOmUnE | 95 | 170 | 70 | 260 SEC"
    result = services["us10"].catalog.parse_catalog(write_catalog(tmp_path, lines, encoding))
    assert len(result) == 40
    assert result[0]["name"] == "Mostro Speciale"
    assert result[0]["id"] == "mostro-speciale"
    assert result[0]["rarity"] == "comune"
    assert {key:result[0][key] for key in ("forza", "salute", "velocita", "resistenza")} == {"forza":95, "salute":170, "velocita":70, "resistenza":260}
    # Anche questo SVG proviene dal parser locale e dai dati controllati del test.
    assert ElementTree.fromstring(result[0]["image_svg"]).attrib["aria-label"] == "Mostro Speciale"  # nosec B314


@pytest.mark.parametrize("count", [0, 39, 41])
def test_parser_rejects_wrong_number_of_monsters(services, tmp_path, count):
    """Un catalogo incompleto o troppo lungo deve interrompere il caricamento."""
    lines = catalog_lines()[:count]
    if count == 41:
        lines += ["Extra | Comune | 1 | 1 | 1 | 1 sec"]
    with pytest.raises(ValueError, match="Expected 40 monsters"):
        services["us10"].catalog.parse_catalog(write_catalog(tmp_path, lines))


@pytest.mark.parametrize("replacement", ["Comune", "Raro"])
def test_parser_rejects_wrong_rarity_distribution(services, tmp_path, replacement):
    """Quaranta righe non bastano: la distribuzione deve essere 22/12/6."""
    lines = catalog_lines()
    # Sostituiamo un epico: il totale resta 40, ma il rapporto 22/12/6 e sbagliato.
    lines[-1] = lines[-1].replace("Epico", replacement)
    with pytest.raises(ValueError, match="rarity distribution"):
        services["us10"].catalog.parse_catalog(write_catalog(tmp_path, lines))


@pytest.mark.parametrize("first, second", [("Stesso", "Stesso"), ("Mostro Blu", "Mostro-Blu"), ("Città", "Citta")])
def test_parser_rejects_duplicate_or_colliding_ids(services, tmp_path, first, second):
    """Rifiuta nomi uguali o diversi che producono lo stesso identificativo."""
    lines = catalog_lines()
    lines[0] = lines[0].replace("Mostro 0", first)
    lines[1] = lines[1].replace("Mostro 1", second)
    with pytest.raises(ValueError, match="unique catalog IDs"):
        services["us10"].catalog.parse_catalog(write_catalog(tmp_path, lines))


@pytest.mark.parametrize("row", ["Rotto | Comune | -1 | 170 | 70 | 260 sec", "Rotto | Comune | x | 170 | 70 | 260 sec", "Rotto | Leggendario | 95 | 170 | 70 | 260 sec", "Rotto | Comune | 95 | 170 | 70 | 260"])
def test_malformed_rows_cannot_complete_a_valid_catalog(services, tmp_path, row):
    """Una riga non riconosciuta viene ignorata: restano 39 mostri e il caricamento fallisce."""
    lines = catalog_lines()
    lines[0] = row
    with pytest.raises(ValueError, match="found 39"):
        services["us10"].catalog.parse_catalog(write_catalog(tmp_path, lines))


def test_parser_reports_a_missing_source(services, tmp_path):
    """Un file inesistente deve produrre FileNotFoundError, senza un catalogo parziale."""
    with pytest.raises(FileNotFoundError):
        services["us10"].catalog.parse_catalog(tmp_path / "missing.txt")


def test_current_project_catalog_is_valid(services):
    """Il vero file incluso nell'immagine deve rispettare gli stessi vincoli del parser."""
    source = Path(__file__).resolve().parents[3] / "docs/monsters.txt"
    rows = services["us10"].catalog.parse_catalog(source)
    assert len(rows) == len({row["id"] for row in rows}) == 40
    assert {rarity:sum(row["rarity"] == rarity for row in rows) for rarity in ("comune", "raro", "epico")} == {"comune":22, "raro":12, "epico":6}
    braciacoda = next(row for row in rows if row["id"] == "braciacoda")
    assert braciacoda["forza"] == 95
    assert braciacoda["resistenza"] == 260


def test_public_record_groups_stats_and_uses_gateway_image_url(services, monkeypatch):
    """Controlla la trasformazione di una riga, senza leggere MySQL."""
    module = services["us10"].app
    monkeypatch.setattr(module, "PUBLIC_GATEWAY_URL", "https://test-gateway:8000")
    row = {"id":"a", "name":"A", "rarity":"comune", "forza":1, "salute":2, "velocita":3, "resistenza":4, "image_svg":"privato"}
    before = copy.deepcopy(row)
    assert module.public_record(row) == {"id":"a", "name":"A", "rarity":"comune", "stats":{"forza":1,"salute":2,"velocita":3,"resistenza":4}, "image_url":"https://test-gateway:8000/api/v1/catalog/monsters/a/image"}
    assert row == before


@pytest.mark.parametrize("monster_id,name,club,rank", [
    ("braciacoda", "Diavolo di Manchester", "Manchester United", 24),
    ("leviatano-cremisi", "Leone Bavarese", "Bayern Monaco", 1),
    ("drago-solare", "Toro Nerazzurro", "Inter", 5),
])
def test_club_names_replace_presentation_without_changing_ids(services, monster_id, name, club, rank):
    """Campioni concordati: il nuovo nome non deve creare un nuovo mostro."""
    source = Path(__file__).resolve().parents[3] / "docs/monsters.txt"
    row = next(row for row in services["us10"].catalog.parse_catalog(source) if row["id"] == monster_id)
    public = services["us10"].app.public_record(row)
    assert public["id"] == monster_id and public["name"] == name
    assert (public["club"], public["club_rank"]) == (club, rank)
    assert public["club_country"] and public["club_monogram"]
    assert "image_svg" not in public


def test_all_club_monsters_keep_original_ids_rarity_and_values(services):
    """Confronta le nuove schede con le righe storiche, non con una copia di rules.py."""
    source = Path(__file__).resolve().parents[3] / "docs/monsters.txt"
    catalog = services["us10"].catalog
    rows = {row["id"]:row for row in catalog.parse_catalog(source)}
    checked = 0
    for line in source.read_text(encoding="utf-8-sig").splitlines():
        fields = [field.strip() for field in line.split("|")]
        if len(fields) != 6 or fields[1].lower() not in {"comune", "raro", "epico"}:
            continue
        row = rows[catalog.make_id(fields[0])]
        assert row["rarity"] == fields[1].lower()
        assert [row[key] for key in ("forza", "salute", "velocita", "resistenza")] == [int(re.search(r"\d+", value).group()) for value in fields[2:]]
        checked += 1
    assert checked == 40


def test_all_portraits_exist_and_unknown_paths_are_rejected(services):
    """Ogni ID ha un vero JPEG; un percorso arbitrario non deve leggere altri file."""
    art = services["us10"].football_art
    assert len(art.CLUB_IDENTITIES) == 40
    assert len({art.portrait_file(monster_id) for monster_id in art.CLUB_IDENTITIES}) == 40
    for monster_id in art.CLUB_IDENTITIES:
        path = art.portrait_file(monster_id)
        data = path.read_bytes()
        assert data.startswith(b"\xff\xd8\xff") and data.endswith(b"\xff\xd9")
    for invalid in ("../app.py", "../../secrets/password", "not-a-monster", "braciacoda.jpg"):
        assert art.portrait_file(invalid) is None


@pytest.mark.parametrize("kind", ["jpeg", "svg", "missing"])
def test_image_route_serves_jpeg_falls_back_to_svg_and_keeps_404(services, monkeypatch, kind):
    """La route protetta cambia il formato del corpo, non URL, autorizzazioni o errori."""
    from unit_support import Cursor, Connection
    module = services["us10"].app
    fallback = '<svg xmlns="http://www.w3.org/2000/svg"/>'
    cursor = Cursor([None if kind == "missing" else (fallback,)])
    connection = Connection(cursor)
    monkeypatch.setattr(module.db, "connect", lambda: connection)
    if kind == "svg":
        monkeypatch.setattr(module, "portrait_file", lambda monster_id: None)
    response = module.app.test_client().get("/monsters/braciacoda/image")
    try:
        if kind == "missing":
            assert response.status_code == 404 and response.json["error"] == "monster_not_found"
        elif kind == "svg":
            assert response.status_code == 200 and response.mimetype == "image/svg+xml"
            assert response.get_data(as_text=True) == fallback
        else:
            assert response.status_code == 200 and response.mimetype == "image/jpeg"
            assert response.data == services["us10"].football_art.portrait_file("braciacoda").read_bytes()
        assert cursor.closed and connection.closed
    finally:
        response.close()
