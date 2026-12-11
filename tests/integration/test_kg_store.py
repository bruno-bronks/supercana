"""INV-21 — persistência SQLite com revalidação na leitura; adulteração detectada."""

import sqlite3
from pathlib import Path

import pytest

from biogen.kg import EdgeStatus, GraphError
from biogen.kg_build import build_graph
from biogen.kg_store import load, read_meta, save

ROWS = [
    {"doi": "10.1/a", "pmid": None, "openalex_id": "W1", "title": "Energy cane cellulose ç"},
    {"doi": None, "pmid": "77", "openalex_id": "W2", "title": "Sugarcane lignin"},
]


def built(tmp_path: Path) -> Path:
    g = build_graph(ROWS)
    g.set_status("pub:doi:10.1/a|MENTIONS|trait:cellulose", EdgeStatus.APPROVED, "revisor")
    g.publish("pub:doi:10.1/a|MENTIONS|trait:cellulose")
    path = tmp_path / "sub" / "kg.sqlite"
    save(g, path, {"lexicon_version": "v-test"})
    return path


def test_roundtrip_identity_and_meta(tmp_path: Path) -> None:
    path = built(tmp_path)
    g = build_graph(ROWS)
    g.set_status("pub:doi:10.1/a|MENTIONS|trait:cellulose", EdgeStatus.APPROVED, "revisor")
    g.publish("pub:doi:10.1/a|MENTIONS|trait:cellulose")
    assert load(path).export_json() == g.export_json()
    assert read_meta(path) == {"lexicon_version": "v-test"}


def test_save_replaces_previous_content(tmp_path: Path) -> None:
    path = built(tmp_path)
    save(build_graph(ROWS[1:]), path)
    again = load(path)
    assert sorted(n["id"] for n in again.to_dict()["entities"]) == [
        "pub:pmid:77",
        "species:saccharum_spp",
        "trait:lignin",
    ]
    assert read_meta(path) == {}


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE evidence SET excerpt = 'adulterado' WHERE id LIKE 'ev:pub:doi%'",
        "UPDATE edge SET version = 9",
        "UPDATE edge SET status = 'proposed'",
        "DELETE FROM history WHERE seq = 0",
        "DELETE FROM edge_support",
    ],
)
def test_tampering_detected_on_load(tmp_path: Path, sql: str) -> None:
    path = built(tmp_path)
    conn = sqlite3.connect(path)
    with conn:
        conn.execute(sql)
    conn.close()
    with pytest.raises(GraphError):
        load(path)


def test_foreign_keys_enforced(tmp_path: Path) -> None:
    path = built(tmp_path)
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA foreign_keys = ON")
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO edge_support VALUES ('nao-existe', 'nem-esta')")
    conn.close()


def test_missing_file(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="rode `biogen kg build`"):
        load(tmp_path / "nada.sqlite")
