"""Parser tolerante dos arquivos `TELEMETRIA*.md` e consolidação por projeto e modelo."""

import re
import unicodedata
from collections.abc import Iterable, Iterator
from fnmatch import fnmatch
from pathlib import Path

from app.schemas import CamelModel
from app.services.scanner import is_inside

MAX_FILE_BYTES = 2_000_000
UNKNOWN_MODEL = "desconhecido"

# A ordem importa: a coluna combinada "Modelo / Effort" é testada antes das separadas.
_COLUMN_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (field, re.compile(pattern))
    for field, pattern in (
        ("model_effort", r"\b(modelo?|model)\b.*\b(effort|esforco)\b"),
        ("phase", r"^(fase|etapa|phase)\b"),
        ("model", r"\b(modelo|model)\b"),
        ("effort", r"\b(effort|esforco)\b"),
        ("turns", r"\b(turnos?|turns?)\b"),
        ("tokens", r"\btokens?\b"),
        ("cost", r"\b(custo|cost|usd)\b"),
        ("duration", r"\b(tempo|duracao|duration)\b"),
        ("commit", r"\b(commit|hash)\b"),
    )
)
_SEPARATOR_CELL = re.compile(r"^:?-+:?$")
_TOTAL_ROW = re.compile(r"^(sub-?total|total|totais|acumulado)\b")
_EMPTY_VALUES = frozenset({"", "-", "–", "—", "n/a", "n/d"})


class TelemetryEntry(CamelModel):
    repo: str
    file: str
    phase: str | None = None
    model: str | None = None
    effort: str | None = None
    turns: int | None = None
    tokens_raw: str | None = None
    cost_usd: float | None = None
    duration_raw: str | None = None
    commit: str | None = None


class ProjectTotals(CamelModel):
    repo: str
    cost_usd: float
    turns: int
    entries: int


class ModelTotals(CamelModel):
    model: str
    cost_usd: float
    turns: int
    entries: int


class TelemetrySummary(CamelModel):
    total_cost_usd: float
    total_turns: int
    total_entries: int
    repos_with_telemetry: int
    by_project: list[ProjectTotals]
    by_model: list[ModelTotals]
    entries: list[TelemetryEntry]


def _clean(cell: str) -> str:
    """Remove a marcação Markdown de uma célula."""
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", cell)
    text = re.sub(r"\*\*|__|~~|`", "", text).replace("\\|", "|")
    return text.strip().strip("*_").strip()


def _normalize(cell: str) -> str:
    decomposed = unicodedata.normalize("NFKD", _clean(cell))
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower().strip()


def _value(cell: str) -> str | None:
    text = _clean(cell)
    return None if text.lower() in _EMPTY_VALUES else text


def parse_cost(text: str) -> float | None:
    """Lê valores como `$0.7534`, `US$ 1,20`, `**~$0.45**` ou `1.234,56`."""
    cleaned = _clean(text)
    if "R$" in cleaned:  # valor em reais não pode ser somado como dólar
        return None
    match = re.search(r"\d(?:[\d.,]*\d)?|[.,]\d+", cleaned)
    if not match:
        return None
    number = match[0]
    if "." in number and "," in number:
        decimal = "." if number.rfind(".") > number.rfind(",") else ","
        number = number.replace("," if decimal == "." else ".", "").replace(decimal, ".")
    elif number.count(".") > 1 or number.count(",") > 1:
        number = number.replace(".", "").replace(",", "")
    else:  # um único separador em valor monetário é decimal
        number = number.replace(",", ".")
    return float(number)


def parse_int(text: str) -> int | None:
    """Lê inteiros com separador de milhar (`1.200`, `1,200`)."""
    match = re.search(r"\d{1,3}(?:[.,]\d{3})+(?!\d)|\d+", _clean(text))
    return int(re.sub(r"[.,]", "", match[0])) if match else None


def _split_row(line: str) -> list[str]:
    text = line.strip().removeprefix("|")
    if text.endswith("|") and not text.endswith("\\|"):
        text = text[:-1]
    return [cell.strip() for cell in re.split(r"(?<!\\)\|", text)]


def _is_separator(line: str) -> bool:
    cells = _split_row(line)
    return "|" in line and all(_SEPARATOR_CELL.match(cell) for cell in cells)


def _iter_tables(content: str) -> Iterator[tuple[list[str], list[list[str]]]]:
    """Gera `(cabeçalho, linhas)` de cada tabela fora de blocos de código."""
    lines: list[str] = []
    fence: str | None = None
    for line in content.splitlines():
        marker = line.lstrip()[:3]
        if marker in ("```", "~~~") and fence in (None, marker):
            fence = None if fence else marker
            lines.append("")
        else:
            lines.append("" if fence else line)

    index = 0
    while index + 1 < len(lines):
        if "|" not in lines[index] or not _is_separator(lines[index + 1]):
            index += 1
            continue
        header = _split_row(lines[index])
        index += 2
        rows: list[list[str]] = []
        while index < len(lines) and "|" in lines[index]:
            if not _is_separator(lines[index]):
                rows.append(_split_row(lines[index]))
            index += 1
        yield header, rows


def _map_columns(header: list[str]) -> dict[str, int]:
    columns: dict[str, int] = {}
    for position, cell in enumerate(header):
        # "Tokens (in / out / cache)" é identificada só pelo texto fora dos parênteses.
        # Só "Modelo (Effort)" precisa do título completo.
        full = _normalize(cell)
        short = re.sub(r"\(.*?\)", "", full).strip() or full
        for field, pattern in _COLUMN_PATTERNS:
            title = full if field == "model_effort" else short
            if field not in columns and pattern.search(title):
                columns[field] = position
                break
    return columns


def _is_telemetry_table(columns: dict[str, int]) -> bool:
    has_subject = any(name in columns for name in ("phase", "model", "model_effort"))
    has_metric = any(name in columns for name in ("turns", "tokens", "cost"))
    return has_subject and has_metric


def _parse_row(row: list[str], columns: dict[str, int], repo: str, file: str) -> TelemetryEntry:
    def cell(field: str) -> str | None:
        position = columns.get(field)
        return _value(row[position]) if position is not None and position < len(row) else None

    model, effort = cell("model"), cell("effort")
    combined = cell("model_effort")
    if combined:
        match = re.match(r"^(.*?)\s*(?:/\s*(.*)|\((.*)\))?$", combined)
        model = match[1] or None
        effort = match[2] or match[3] or None

    turns, cost = cell("turns"), cell("cost")
    return TelemetryEntry(
        repo=repo,
        file=file,
        phase=cell("phase"),
        model=model,
        effort=effort,
        turns=parse_int(turns) if turns else None,
        tokens_raw=cell("tokens"),
        cost_usd=parse_cost(cost) if cost else None,
        duration_raw=cell("duration"),
        commit=cell("commit"),
    )


def parse_telemetry(content: str, repo: str, file: str) -> list[TelemetryEntry]:
    """Extrai as linhas de telemetria de um documento Markdown."""
    tables = [(_map_columns(header), rows) for header, rows in _iter_tables(content)]
    tables = [(columns, rows) for columns, rows in tables if _is_telemetry_table(columns)]
    # Havendo tabela por fase, tabelas sem fase são resumos e contariam o custo em dobro.
    if any("phase" in columns for columns, _ in tables):
        tables = [(columns, rows) for columns, rows in tables if "phase" in columns]

    entries: list[TelemetryEntry] = []
    for columns, rows in tables:
        for row in rows:
            first = next((text for text in map(_normalize, row) if text), "")
            if not first or _TOTAL_ROW.match(first):
                continue
            entry = _parse_row(row, columns, repo, file)
            values = (entry.model, entry.turns, entry.tokens_raw, entry.cost_usd)
            if any(value is not None for value in values):
                entries.append(entry)
    return entries


def _telemetry_files(repo_path: Path) -> list[Path]:
    try:
        entries = sorted(repo_path.iterdir(), key=lambda entry: entry.name.casefold())
    except OSError:
        return []
    return [
        entry
        for entry in entries
        if fnmatch(entry.name.lower(), "telemetria*.md")
        and entry.is_file()
        and is_inside(entry, repo_path)
    ]


def _repo_entries(repo_path: Path) -> Iterator[TelemetryEntry]:
    for file in _telemetry_files(repo_path):
        try:
            with file.open("rb") as handle:
                content = handle.read(MAX_FILE_BYTES).decode("utf-8-sig", errors="replace")
        except OSError:
            continue
        yield from parse_telemetry(content, repo_path.name, file.name)


def _totals(entries: Iterable[TelemetryEntry]) -> tuple[float, int, int]:
    items = list(entries)
    cost = round(sum(entry.cost_usd or 0.0 for entry in items), 6)
    return cost, sum(entry.turns or 0 for entry in items), len(items)


def consolidate_telemetry(repo_paths: Iterable[Path]) -> TelemetrySummary:
    """Consolida a telemetria de todos os repositórios informados."""
    entries = [entry for path in repo_paths for entry in _repo_entries(path)]

    projects: dict[str, list[TelemetryEntry]] = {}
    models: dict[str, list[TelemetryEntry]] = {}
    for entry in entries:
        projects.setdefault(entry.repo, []).append(entry)
        models.setdefault((entry.model or UNKNOWN_MODEL).casefold(), []).append(entry)

    by_project = []
    for repo, items in projects.items():
        cost, turns, count = _totals(items)
        by_project.append(ProjectTotals(repo=repo, cost_usd=cost, turns=turns, entries=count))
    by_model = []
    for items in models.values():
        cost, turns, count = _totals(items)
        name = items[0].model or UNKNOWN_MODEL
        by_model.append(ModelTotals(model=name, cost_usd=cost, turns=turns, entries=count))

    total_cost, total_turns, total_entries = _totals(entries)
    return TelemetrySummary(
        total_cost_usd=total_cost,
        total_turns=total_turns,
        total_entries=total_entries,
        repos_with_telemetry=len(projects),
        by_project=sorted(by_project, key=lambda t: (-t.cost_usd, t.repo.casefold())),
        by_model=sorted(by_model, key=lambda t: (-t.cost_usd, t.model.casefold())),
        entries=entries,
    )
