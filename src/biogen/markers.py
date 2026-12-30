"""Matrizes de marcadores: mapeamento, leitura, controle de qualidade e importação.

Sprint 15, etapa 1; spec docs/specs/marker-panel.md; INV-78, INV-79, INV-82; ADR-0029. Sem rede.
O mapeamento declara, para um arquivo de genótipo registrado, as colunas do marcador, a
referência (nome e versão), a ploidia, o alelo contado e os códigos de faltante, cada um com
trecho literal da documentação registrada. A dose de cada célula é inteira, de 0 até a ploidia,
e é convertida para dose do alelo alternativo.

O controle de qualidade usa os limites pré-registrados (antes de qualquer matriz real ser lida),
na ordem fixa: faltantes por marcador, faltantes por clone, frequência do alelo menor. Toda a
conta é inteira (sem ponto flutuante), para que o limite exato (20%, 0,05) dê sempre o mesmo
resultado. A matriz canônica (marcadores por referência, cromossomo e posição; clones pela chave)
tem hash próprio e não depende da ordem do arquivo. Texto da matriz é dado, nunca instrução.
"""

import hashlib
import json
import random
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from biogen import jats
from biogen.baseline_gate import Link, Panel
from biogen.cultivar import CultivarClass, classify
from biogen.dataset_import import (
    DELIMITERS,
    looks_like_code,
    registered_file,
    split_cells,
    table_lines,
)
from biogen.datasets import DatasetError, doi_of, read_verified, slug
from biogen.inventory import HUMAN_REVIEWER, Inventory

QC_VERSION = "1"
MAX_MISSING_NUM, MAX_MISSING_DEN = 1, 5  # faltantes ≤ 20% (decisão 4)
MIN_MAF_NUM, MIN_MAF_DEN = 1, 20  # frequência do alelo menor ≥ 0,05 (decisão 4)
MIN_PLOIDY, MAX_PLOIDY = 2, 20
MAX_MARKERS = 200_000
MAX_SAMPLES = 5_000
SAMPLE_SIZE = 20
MAX_SHORT = 200
MIN_EXCERPT = 10
FIELDS = frozenset(
    {"dataset", "file", "delimiter", "doc_file", "columns", "reference", "ploidy",
     "counted_allele", "missing", "samples"}
)  # fmt: skip
COLUMNS = ("marker", "chrom", "position", "ref", "alt")
COUNTED = frozenset({"alt", "ref"})
TABLE_FIELDS = frozenset({"source", "file", "sample_column", "clone_column", "delimiter"})
_ALLELE = re.compile(r"[ACGT]{1,50}")
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")


def protocol() -> dict[str, Any]:
    """Limites do controle de qualidade pré-registrados (spec, decisão 4)."""
    return {
        "qc_version": QC_VERSION,
        "max_missing_per_marker": "1/5",
        "max_missing_per_clone": "1/5",
        "min_minor_allele_frequency": "1/20",
        "order": ["faltantes por marcador", "faltantes por clone", "frequência do alelo menor"],
    }


@dataclass(frozen=True, slots=True)
class SampleTable:
    file: str
    sample_column: str
    clone_column: str
    delimiter: str


@dataclass(frozen=True, slots=True)
class MarkerMapping:
    dataset: str
    file: str
    delimiter: str
    doc_file: str
    columns: dict[str, str]
    reference: str
    reference_version: str
    ploidy: int
    counted: str
    missing: frozenset[str]
    samples: SampleTable | None  # None = nomes das colunas de amostra
    excerpts: dict[str, str]


@dataclass(frozen=True, slots=True)
class Marker:
    marker: str
    chrom: str
    position: int
    ref: str
    alt: str
    doses: tuple[int | None, ...]  # dose do alelo alternativo, na ordem canônica dos clones

    @property
    def key(self) -> tuple[str, int, str, str]:
        return (self.chrom, self.position, self.ref, self.alt)


@dataclass(frozen=True, slots=True)
class Clone:
    key: str
    cultivar: str
    sample: str
    missing: float


@dataclass(frozen=True, slots=True)
class Prepared:
    mapping: MarkerMapping
    mapping_sha256: str
    manifest_sha256: str
    file_sha256: str
    markers: list[Marker]
    clones: list[Clone]
    counts: dict[str, int]
    dropped: dict[str, str]
    dropped_clones: dict[str, str]
    quarantined: dict[str, int]
    canonical: bytes
    matrix_sha256: str
    seed: int
    sample: dict[str, list[dict[str, Any]]]
    sample_sha256: str


def _canonical_json(obj: object) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


# --- mapeamento ---


def _text(value: object, where: str, problems: list[str], *, limit: int = MAX_SHORT) -> str:
    if not isinstance(value, str):
        problems.append(f"{where}: tipo inválido")
        return ""
    if not value.strip():
        problems.append(f"{where}: texto vazio")
    elif len(value) > limit:
        problems.append(f"{where}: texto longo demais")
    return value


def _excerpt(value: object, where: str, problems: list[str]) -> str:
    before = len(problems)
    text = _text(value, f"{where}.excerpt", problems, limit=2000)
    if len(problems) == before and len(jats.normalize_space(text)) < MIN_EXCERPT:
        problems.append(f"{where}.excerpt: trecho curto demais")
    return text


def _name(value: object, where: str, problems: list[str]) -> str:
    if not isinstance(value, str) or not _NAME.fullmatch(value):
        problems.append(f"{where}: nome inválido")
        return ""
    return value


def _declared(
    raw: object, where: str, keys: tuple[str, ...], problems: list[str]
) -> dict[str, Any]:
    if not isinstance(raw, dict) or set(raw) != set(keys):
        problems.append(f"{where}: exige {', '.join(keys[:-1])} e {keys[-1]}")
        return {}
    return raw


def _token_in(value: str, text: str) -> bool:
    """`value` como token inteiro: "2.1" não casa com "2.10", nem "R57" com "R570"."""
    pattern = rf"(?<![0-9A-Za-z.]){re.escape(value.strip())}(?![0-9A-Za-z]|\.[0-9A-Za-z])"
    return re.search(pattern, text, re.IGNORECASE) is not None


def _reference(raw: object, problems: list[str]) -> tuple[str, str, str]:
    ref = _declared(raw, "reference", ("name", "version", "excerpt"), problems)
    if not ref:
        return "", "", ""
    before = len(problems)
    name = _text(ref["name"], "reference.name", problems)
    version = _text(ref["version"], "reference.version", problems)
    excerpt = _excerpt(ref["excerpt"], "reference", problems)
    if len(problems) == before:
        if not _token_in(name, excerpt):
            problems.append(f"reference: o trecho não traz o nome {name}")
        if not _token_in(version, excerpt):
            problems.append(f"reference: o trecho não traz a versão {version}")
    return name, version, excerpt


def _ploidy(raw: object, problems: list[str]) -> tuple[int, str]:
    pl = _declared(raw, "ploidy", ("value", "excerpt"), problems)
    if not pl:
        return 0, ""
    value, excerpt = pl["value"], _excerpt(pl["excerpt"], "ploidy", problems)
    if isinstance(value, bool) or not isinstance(value, int):
        problems.append("ploidy: tipo inválido")
        return 0, excerpt
    if not MIN_PLOIDY <= value <= MAX_PLOIDY:
        problems.append(f"ploidy: fora do intervalo ({MIN_PLOIDY} a {MAX_PLOIDY})")
    elif not re.search(rf"(?<!\d){value}(?!\d)", excerpt):
        problems.append(f"ploidy: o trecho não traz o valor {value}")
    return value, excerpt


def _counted(raw: object, problems: list[str]) -> tuple[str, str]:
    ca = _declared(raw, "counted_allele", ("value", "excerpt"), problems)
    if not ca:
        return "", ""
    if ca["value"] not in COUNTED:
        problems.append("counted_allele: opção inválida (alt ou ref)")
    return str(ca["value"]), _excerpt(ca["excerpt"], "counted_allele", problems)


def _columns(raw: object, problems: list[str]) -> dict[str, str]:
    if not isinstance(raw, dict):
        problems.append("columns: tipo inválido")
        return {}
    unknown, missing = sorted(raw.keys() - set(COLUMNS)), sorted(set(COLUMNS) - raw.keys())
    if unknown or missing:
        problems += [f"columns: campos desconhecidos: {', '.join(unknown)}"] * bool(unknown)
        problems += [f"columns: campos ausentes: {', '.join(missing)}"] * bool(missing)
        return {}
    cols = {k: _text(raw[k], f"columns.{k}", problems) for k in COLUMNS}
    if len(set(cols.values())) < len(cols):
        problems.append("columns: colunas repetidas")
    return cols


def _missing(raw: object, problems: list[str]) -> frozenset[str]:
    if not isinstance(raw, list) or not raw:
        problems.append("missing: lista vazia")
        return frozenset()
    if not all(isinstance(c, str) and len(c) <= 20 for c in raw):
        problems.append("missing: códigos devem ser texto curto")
        return frozenset()
    if any(c.strip().isdigit() for c in raw):
        problems.append("missing: código numérico confunde com dose")
    return frozenset(c.strip() for c in raw)


def _samples(raw: object, problems: list[str]) -> SampleTable | None:
    if not isinstance(raw, dict) or raw.get("source") not in ("header", "table"):
        problems.append("samples: opção inválida (header ou table)")
        return None
    if raw["source"] == "header":
        if set(raw) != {"source"}:
            problems.append("samples: header não leva outros campos")
        return None
    if set(raw) != TABLE_FIELDS:
        problems.append("samples: tabela exige file, sample_column, clone_column e delimiter")
        return None
    if raw["delimiter"] not in DELIMITERS:
        problems.append("samples.delimiter: opção inválida")
    return SampleTable(
        _name(raw["file"], "samples.file", problems),
        _text(raw["sample_column"], "samples.sample_column", problems),
        _text(raw["clone_column"], "samples.clone_column", problems),
        str(raw["delimiter"]),
    )


def parse_mapping(text: str) -> MarkerMapping:
    """Valida o mapeamento inteiro e relata todos os problemas de uma vez (INV-78)."""
    try:
        row = json.loads(text)
    except json.JSONDecodeError as exc:
        raise DatasetError("mapeamento: JSON inválido") from exc
    if not isinstance(row, dict):
        raise DatasetError("mapeamento: registro não é objeto")
    unknown, missing = sorted(row.keys() - FIELDS), sorted(FIELDS - row.keys())
    if unknown or missing:
        top = [f"campos desconhecidos: {', '.join(unknown)}"] * bool(unknown)
        top += [f"campos ausentes: {', '.join(missing)}"] * bool(missing)
        raise DatasetError("; ".join(top))
    problems: list[str] = []
    try:
        doi_of(row["dataset"] if isinstance(row["dataset"], str) else "")
    except DatasetError as exc:
        problems.append(str(exc))
    file = _name(row["file"], "file", problems)
    doc_file = _name(row["doc_file"], "doc_file", problems)
    if row["delimiter"] not in DELIMITERS:
        problems.append("delimiter: opção inválida")
    columns = _columns(row["columns"], problems)
    reference, version, ref_excerpt = _reference(row["reference"], problems)
    ploidy, ploidy_excerpt = _ploidy(row["ploidy"], problems)
    counted, counted_excerpt = _counted(row["counted_allele"], problems)
    codes = _missing(row["missing"], problems)
    samples = _samples(row["samples"], problems)
    if problems:
        raise DatasetError("; ".join(problems))
    return MarkerMapping(
        dataset=row["dataset"], file=file, delimiter=row["delimiter"], doc_file=doc_file,
        columns=columns, reference=reference, reference_version=version, ploidy=ploidy,
        counted=counted, missing=codes, samples=samples,
        excerpts={"reference": ref_excerpt, "ploidy": ploidy_excerpt,
                  "counted_allele": counted_excerpt},
    )  # fmt: skip


# --- leitura ---


def _clone_of(sample: str, table: dict[str, str] | None) -> tuple[str | None, str]:
    """Amostra → (chave, rótulo); chave None com o motivo no rótulo."""
    if table is not None:
        if sample not in table:
            return None, "amostra sem clone na tabela"
        sample = table[sample]
    cls, key = classify(sample)
    if cls is not CultivarClass.NAMED or key is None or not looks_like_code(sample):
        return None, "amostra: cultivar não identificada"
    return key, sample


def _sample_table(
    t: SampleTable, dataset: str, registered: dict[str, Any], root: Path
) -> dict[str, str]:
    data = read_verified(root, dataset, _registered(registered, t.file, "samples.file"))
    lines = table_lines(data, t.file)
    header = [c.strip() for c in split_cells(lines[0], t.delimiter)]
    for column in (t.sample_column, t.clone_column):
        if column not in header:
            raise DatasetError(f"{t.file}: coluna ausente no cabeçalho: {column}")
    si, ci = header.index(t.sample_column), header.index(t.clone_column)
    out: dict[str, str] = {}
    for line in lines[1:]:
        cells = split_cells(line, t.delimiter)
        if len(cells) == len(header) and cells[si].strip() not in out:
            out[cells[si].strip()] = cells[ci].strip()
    return out


def _registered(registered: dict[str, Any], name: str, field: str) -> Any:
    try:
        return registered_file(registered, name)
    except DatasetError as exc:
        raise DatasetError(f"{field}: {exc}") from None


def _samples_index(
    header: list[str], mp: MarkerMapping, table: dict[str, str] | None, quarantine: Counter[str]
) -> list[tuple[int, str, str, str]]:
    """Colunas de amostra válidas: (índice, chave, rótulo da cultivar, id da amostra)."""
    fixed = set(mp.columns.values())
    candidates = []
    for i, name in enumerate(header):
        if name in fixed:
            continue
        key, label = _clone_of(name, table)
        if key is None:
            quarantine[label] += 1
            continue
        candidates.append((i, key, label, name))
    keys = Counter(key for _, key, _, _ in candidates)
    for _, key, _, _ in candidates:
        if keys[key] > 1:
            quarantine["amostra: clone repetido"] += 1
    return sorted((c for c in candidates if keys[c[1]] == 1), key=lambda c: c[1])


def _dose(cell: str, mp: MarkerMapping, where: str) -> int | None:
    cell = cell.strip()
    if cell in mp.missing:
        return None
    if not cell.isdigit() or int(cell) > mp.ploidy:
        raise DatasetError(f"{where}: dose {cell} fora de 0..{mp.ploidy}")  # INV-78
    dose = int(cell)
    return dose if mp.counted == "alt" else mp.ploidy - dose


def _marker_row(
    cells: list[str], index: dict[str, int], quarantine: Counter[str]
) -> tuple[str, str, int, str, str] | None:
    marker = cells[index["marker"]].strip()
    chrom = cells[index["chrom"]].strip()
    pos, ref, alt = (cells[index[k]].strip() for k in ("position", "ref", "alt"))
    ref, alt = ref.upper(), alt.upper()
    reason = None
    if not marker or len(marker) > MAX_SHORT:
        reason = "identificador inválido"
    elif not chrom or len(chrom) > MAX_SHORT:
        reason = "cromossomo ausente"
    elif not pos.isdigit() or int(pos) < 1:
        reason = "posição inválida"
    elif not _ALLELE.fullmatch(ref) or not _ALLELE.fullmatch(alt) or ref == alt:
        reason = "alelo inválido"
    if reason:
        quarantine[reason] += 1
        return None
    return marker, chrom, int(pos), ref, alt


def read_matrix(
    data: bytes, mp: MarkerMapping, table: dict[str, str] | None
) -> tuple[list[Marker], list[tuple[str, str, str]], Counter[str]]:
    """Arquivo conferido → (marcadores, clones (chave, cultivar, amostra), quarentena)."""
    lines = table_lines(data, mp.file)
    if len(lines) - 1 > MAX_MARKERS:
        raise DatasetError(f"{mp.file}: mais de {MAX_MARKERS} marcadores")
    header = [c.strip() for c in split_cells(lines[0], mp.delimiter)]
    if len(set(header)) < len(header):
        raise DatasetError(f"{mp.file}: cabeçalho com colunas repetidas")
    for column in mp.columns.values():
        if column not in header:
            raise DatasetError(f"{mp.file}: coluna ausente no cabeçalho: {column}")
    if len(header) - len(COLUMNS) > MAX_SAMPLES:
        raise DatasetError(f"{mp.file}: mais de {MAX_SAMPLES} amostras")
    quarantine: Counter[str] = Counter()
    samples = _samples_index(header, mp, table, quarantine)
    index = {k: header.index(v) for k, v in mp.columns.items()}
    seen: set[tuple[str, int, str, str]] = set()
    markers = []
    for n, line in enumerate(lines[1:], 2):
        if not line.strip():
            continue
        cells = split_cells(line, mp.delimiter)
        if len(cells) != len(header):
            quarantine["colunas diferentes do cabeçalho"] += 1
            continue
        row = _marker_row(cells, index, quarantine)
        if row is None:
            continue
        if row[1:] in seen:
            quarantine["marcador repetido"] += 1
            continue
        seen.add(row[1:])
        doses = tuple(
            _dose(cells[i], mp, f"{mp.file}: linha {n}, coluna {header[i]}") for i, *_ in samples
        )
        markers.append(Marker(*row, doses=doses))
    clones = [(key, label, name) for _, key, label, name in samples]
    return markers, clones, quarantine


# --- controle de qualidade (INV-79) ---


def _too_missing(missing: int, total: int) -> bool:
    return total == 0 or missing * MAX_MISSING_DEN > total * MAX_MISSING_NUM


def _low_maf(doses: list[int], ploidy: int) -> bool:
    total = ploidy * len(doses)
    if total == 0:
        return True
    alt = sum(doses)
    return min(alt, total - alt) * MIN_MAF_DEN < total * MIN_MAF_NUM


def quality_control(
    markers: list[Marker], clones: list[tuple[str, str, str]], ploidy: int
) -> tuple[list[Marker], list[int], dict[str, int], dict[str, str], dict[int, str]]:
    """Limites pré-registrados na ordem fixa. Devolve marcadores e índices de clones mantidos."""
    counts = {"markers_read": len(markers), "clones_read": len(clones)}
    dropped: dict[str, str] = {}
    kept = []
    for m in markers:  # 1. faltantes por marcador
        if _too_missing(sum(d is None for d in m.doses), len(m.doses)):
            dropped[m.marker] = "faltantes"
        else:
            kept.append(m)
    counts["markers_after_missing"] = len(kept)
    dropped_clones: dict[int, str] = {}
    keep_idx = []
    for j in range(len(clones)):  # 2. faltantes por clone, nos marcadores restantes
        if _too_missing(sum(m.doses[j] is None for m in kept), len(kept)):
            dropped_clones[j] = "faltantes"
        else:
            keep_idx.append(j)
    counts["clones_after_missing"] = len(keep_idx)
    final = []
    for m in kept:  # 3. frequência do alelo menor, nos clones restantes
        present = [d for j in keep_idx if (d := m.doses[j]) is not None]
        if _low_maf(present, ploidy):
            dropped[m.marker] = "frequência do alelo menor"
        else:
            final.append(Marker(m.marker, m.chrom, m.position, m.ref, m.alt,
                                tuple(m.doses[j] for j in keep_idx)))  # fmt: skip
    counts["markers_after_maf"] = len(final)
    final.sort(key=lambda m: m.key)
    return final, keep_idx, counts, dropped, dropped_clones


def canonical_matrix(markers: list[Marker], clones: list[Clone]) -> bytes:
    head = "\t".join([*COLUMNS, *(c.key for c in clones)])
    rows = [
        "\t".join([m.marker, m.chrom, str(m.position), m.ref, m.alt,
                   *("NA" if d is None else str(d) for d in m.doses)])
        for m in markers
    ]  # fmt: skip
    return ("\n".join([head, *rows]) + "\n").encode("utf-8")


# --- preparação e importação ---


def _check_documentation(mp: MarkerMapping, doc: str) -> None:
    problems = [
        f"{name}: trecho ausente da documentação"
        for name, excerpt in mp.excerpts.items()
        if not jats.contains(doc, excerpt)
    ]
    if problems:
        raise DatasetError("; ".join(problems))


def _sample(p_markers: list[Marker], p_clones: list[Clone], seed: int) -> dict[str, list[Any]]:
    rng = random.Random(seed)  # noqa: S311  # nosec B311 - sorteio reprodutível, não segredo
    mi = sorted(rng.sample(range(len(p_markers)), min(SAMPLE_SIZE, len(p_markers))))
    ci = sorted(rng.sample(range(len(p_clones)), min(SAMPLE_SIZE, len(p_clones))))
    return {
        "markers": [
            {"marker": m.marker, "chrom": m.chrom, "position": m.position, "ref": m.ref,
             "alt": m.alt, "missing": sum(d is None for d in m.doses)}
            for m in (p_markers[i] for i in mi)
        ],
        "clones": [
            {"sample": c.sample, "cultivar": c.cultivar, "key": c.key, "missing": c.missing}
            for c in (p_clones[i] for i in ci)
        ],
    }  # fmt: skip


def prepare(mapping_text: str, inv: Inventory, root: Path) -> Prepared:
    """Valida o mapeamento, lê a matriz registrada e aplica o QC; não grava nada."""
    mp = parse_mapping(mapping_text)
    registered = next((d for d in inv.datasets() if d["id"] == mp.dataset), None)
    if registered is None:
        raise DatasetError(f"{mp.dataset}: conjunto não registrado")
    geno = _registered(registered, mp.file, "file")
    doc = _registered(registered, mp.doc_file, "doc_file")
    if geno.role != "genotype":
        raise DatasetError(f"file: {mp.file} não é arquivo de genótipo")
    data = read_verified(root, mp.dataset, geno)
    try:
        doc_text = read_verified(root, mp.dataset, doc).decode("utf-8").removeprefix("\ufeff")
    except UnicodeDecodeError as exc:
        raise DatasetError(f"{mp.doc_file}: não é UTF-8") from exc
    _check_documentation(mp, doc_text)
    table = None if mp.samples is None else _sample_table(mp.samples, mp.dataset, registered, root)
    markers, raw_clones, quarantine = read_matrix(data, mp, table)
    final, keep_idx, counts, dropped, dropped_idx = quality_control(markers, raw_clones, mp.ploidy)
    clones = [
        Clone(key, label, sample, round(sum(m.doses[n] is None for m in final) / len(final), 6)
              if final else 1.0)
        for n, (key, label, sample) in enumerate(raw_clones[j] for j in keep_idx)
    ]  # fmt: skip
    canonical = canonical_matrix(final, clones)
    matrix_sha = hashlib.sha256(canonical).hexdigest()
    mapping_sha = hashlib.sha256(mapping_text.encode("utf-8")).hexdigest()
    seed = int(mapping_sha[:16], 16)
    sample = _sample(final, clones, seed)
    shown = {"mapping": mapping_sha, "matrix": matrix_sha, "counts": counts, "sample": sample}
    return Prepared(
        mapping=mp,
        mapping_sha256=mapping_sha,
        manifest_sha256=str(registered["manifest_sha256"]),
        file_sha256=geno.sha256,
        markers=final,
        clones=clones,
        counts=counts,
        dropped=dropped,
        dropped_clones={raw_clones[j][0]: why for j, why in dropped_idx.items()},
        quarantined=dict(sorted(quarantine.items())),
        canonical=canonical,
        matrix_sha256=matrix_sha,
        seed=seed,
        sample=sample,
        sample_sha256=hashlib.sha256(_canonical_json(shown).encode("utf-8")).hexdigest(),
    )


def _store(p: Prepared, out_root: Path) -> Path:
    """Grava a matriz canônica pelo hash; se já existe com o mesmo conteúdo, reaproveita."""
    folder = out_root / slug(doi_of(p.mapping.dataset))
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{p.matrix_sha256}.tsv"
    if path.is_symlink():
        raise DatasetError(f"{path.name}: link simbólico recusado")
    if path.exists():
        if hashlib.sha256(path.read_bytes()).hexdigest() != p.matrix_sha256:
            raise DatasetError(f"{path.name}: arquivo existente difere; não sobrescrevo")
        return path
    tmp = folder / f".{path.name}.tmp"
    tmp.write_bytes(p.canonical)
    try:
        tmp.rename(path)
    except FileExistsError:  # pragma: no cover - corrida com outro processo
        tmp.unlink()
    return path


def _matrix_markers(path: Path, sha: str) -> frozenset[tuple[str, int, str, str]] | None:
    """Marcadores da matriz canônica; None se ausente, link simbólico ou com outro hash."""
    if path.is_symlink() or not path.is_file():
        return None
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != sha:
        return None
    out = set()
    for line in data.decode("utf-8").splitlines()[1:]:
        _, chrom, pos, ref, alt = line.split("\t", 5)[:5]
        out.add((chrom, int(pos), ref, alt))
    return frozenset(out)


def gate_inputs(inv: Inventory, out_root: Path) -> tuple[list[Panel], list[Link]]:
    """Painéis importados e vínculos por evidência, na forma que o gate v5 recebe (INV-80)."""
    panels = []
    for row in inv.marker_panels():
        sha = str(row["matrix_sha256"])
        path = out_root / slug(doi_of(str(row["dataset"]))) / f"{sha}.tsv"
        clones = frozenset(str(c["cultivar_key"]) for c in inv.marker_clones(int(row["id"])))
        ref = (str(row["reference"]), str(row["reference_version"]))
        panels.append(Panel(sha, str(row["dataset"]), *ref, clones, _matrix_markers(path, sha)))
    links = [(str(x["source"]), str(x["cultivar_key"]), str(x["matrix_sha256"]))
             for x in inv.identity_links()]  # fmt: skip
    return panels, links


def import_panel(
    inv: Inventory, p: Prepared, out_root: Path, reviewer: str = HUMAN_REVIEWER
) -> tuple[int, bool]:
    """Grava a matriz canônica e o painel (INV-82); devolve (id do painel, se era novo)."""
    if reviewer != HUMAN_REVIEWER:
        raise DatasetError("reviewer: exige revisor humano")
    if not p.markers or not p.clones:
        raise DatasetError("nenhum marcador passou no controle de qualidade; nada a importar")
    _store(p, out_root)
    panel = {
        "dataset": p.mapping.dataset,
        "file": p.mapping.file,
        "reference": p.mapping.reference,
        "reference_version": p.mapping.reference_version,
        "ploidy": p.mapping.ploidy,
        "markers": len(p.markers),
        "clones": len(p.clones),
        "matrix_sha256": p.matrix_sha256,
        "mapping_sha256": p.mapping_sha256,
        "qc_version": QC_VERSION,
    }
    clones = [(c.key, c.sample, c.missing) for c in p.clones]
    return inv.add_marker_panel(panel, clones)
