#!/usr/bin/env python3
"""Prepara um xlsx ocasional e grava um CSV em ``_dev/.archive``.

Modos:

1. Junta as partes do código (10 dígitos), lê nome e descrição, converte
   ``NIVEL_CLAS_RECEITA`` ``M``/``D`` em ``matriz`` ``true``/``false``.
2. Junta as partes do código (13 dígitos), lê nome, descrição, base legal,
   destinação e informações gerenciais; ``M``/``D`` viram ``matriz``.
3. Lê ``receita_cod``, ``receita_nome`` e ``receita_descricao`` já montados,
   cola linhas órfãs (sem código) na descrição do item anterior e preenche
   ``matriz`` com ``true``.
4. Remapeia colunas do xlsx pelos mapas ``ORIGEM:destino`` das flags
   (``--code`` e ``--name`` obrigatórios; demais opcionais). Sem ``--matriz``,
   a coluna ``matriz`` entra com ``true`` logo após ``receita_nome``. Não
   trata órfãs. A ordem das colunas no CSV segue a ordem das flags.

Em todos os modos as linhas saem em ordem crescente de ``receita_cod``, em
UTF-8 (sem BOM), em ``_dev/.archive/<stem>.csv``.

Uso:
    python scripts/prepare.py <arquivo.xlsx> --mode 1
    poetry run task prepare -- <arquivo.xlsx> --mode 2
    poetry run task prepare -- <arquivo.xlsx> --mode 3
    poetry run task prepare -- <arquivo.xlsx> --mode 4 --code Código:receita_cod --name Nome:receita_nome
"""

from __future__ import annotations

import csv
import sys
from dataclasses import dataclass
from pathlib import Path

_USAGE = """\
Uso: python scripts/prepare.py <arquivo.xlsx> --mode <número> [flags do modo 4]

Modos:
  1  Monta receita_cod (10 dígitos) a partir de CD_CATEGORIA…CD_ITEM;
     grava receita_cod, receita_nome, matriz (M/D) e receita_descricao.
  2  Monta receita_cod (13 dígitos) a partir de CD_CATEGORIA…CD_SUBITEM;
     grava também base_legal_tecnica_referencia, destinacao_legal e
     informacoes_gerenciais.
  3  Lê receita_cod, receita_nome e receita_descricao; cola órfãs na
     descrição do item anterior; matriz=true em toda linha.
  4  Remapeia colunas com flags ORIGEM:destino. Obrigatórios: --code e
     --name. Opcionais: --desc, --legal-ref, --legal-binding, --adm-info,
     --status, --matriz. Sem --matriz, matriz=true após receita_nome.
     Ordem do CSV = ordem das flags. Recusa se a coluna de origem não existir.

Exemplos:
  python scripts/prepare.py planilha.xlsx --mode 1
  poetry run task prepare -- planilha.xlsx --mode 4 --code Código:receita_cod --name 'Especificação:receita_nome'
"""
_TEXT_SOURCES = {
    "receita_nome": "DS_CLAS_RECEITA",
    "receita_descricao": "DS_INTERPRETACAO_RECEITA",
    "base_legal_tecnica_referencia": "DS_BASE_LEGAL",
    "destinacao_legal": "DS_DESTIN_LEGAL",
    "informacoes_gerenciais": "DS_INF_ADICIONAL",
}
_MODE3_REQUIRED = ("receita_cod", "receita_nome", "receita_descricao")
_MODE3_OUTPUT = ("receita_cod", "receita_nome", "matriz", "receita_descricao")
_MODE4_FLAGS = {
    "--code": "receita_cod",
    "--name": "receita_nome",
    "--desc": "receita_descricao",
    "--legal-ref": "base_legal_tecnica_referencia",
    "--legal-binding": "destinacao_legal",
    "--adm-info": "informacoes_gerenciais",
    "--status": "status",
    "--matriz": "matriz",
}


@dataclass(frozen=True)
class _Mode:
    required: tuple[str, ...]
    code_parts: tuple[tuple[str, int | None], ...]
    output: tuple[str, ...]


@dataclass(frozen=True)
class _ColumnMap:
    source: str
    target: str


_MODES = {
    "1": _Mode(
        required=(
            "CD_CATEGORIA",
            "CD_SUBCATEGORIA",
            "CD_FONTE_CLAS",
            "CD_RUBRICA",
            "CD_ALINEA",
            "CD_SUBALINEA",
            "CD_ITEM",
            "NIVEL_CLAS_RECEITA",
            "DS_CLAS_RECEITA",
            "DS_INTERPRETACAO_RECEITA",
        ),
        code_parts=(
            ("CD_CATEGORIA", None),
            ("CD_SUBCATEGORIA", None),
            ("CD_FONTE_CLAS", None),
            ("CD_RUBRICA", None),
            ("CD_ALINEA", 2),
            ("CD_SUBALINEA", 2),
            ("CD_ITEM", 2),
        ),
        output=("receita_cod", "receita_nome", "matriz", "receita_descricao"),
    ),
    "2": _Mode(
        required=(
            "CD_CATEGORIA",
            "CD_ORIGEM",
            "CD_ESPECIE",
            "CD_RUBRICA",
            "CD_ALINEA",
            "CD_SUBALINEA",
            "CD_TIPO_RECEITA",
            "CD_ITEM",
            "CD_SUBITEM",
            "NIVEL_CLAS_RECEITA",
            "DS_CLAS_RECEITA",
            "DS_INTERPRETACAO_RECEITA",
            "DS_BASE_LEGAL",
            "DS_DESTIN_LEGAL",
            "DS_INF_ADICIONAL",
        ),
        code_parts=(
            ("CD_CATEGORIA", None),
            ("CD_ORIGEM", None),
            ("CD_ESPECIE", None),
            ("CD_RUBRICA", None),
            ("CD_ALINEA", 2),
            ("CD_SUBALINEA", None),
            ("CD_TIPO_RECEITA", None),
            ("CD_ITEM", 2),
            ("CD_SUBITEM", 3),
        ),
        output=(
            "receita_cod",
            "matriz",
            "receita_nome",
            "receita_descricao",
            "base_legal_tecnica_referencia",
            "destinacao_legal",
            "informacoes_gerenciais",
        ),
    ),
}


class PrepareError(Exception):
    """O pedido parou. O CSV de destino não foi gravado."""


def default_archive_dir() -> Path:
    return Path(__file__).resolve().parents[1] / "_dev" / ".archive"


def prepare_xlsx(
    path: Path,
    mode: str,
    archive_dir: Path | None = None,
    *,
    column_maps: list[_ColumnMap] | None = None,
) -> Path:
    """Grava o CSV do modo pedido. Devolve o caminho gravado."""
    if mode not in ("3", "4") and mode not in _MODES:
        raise PrepareError(f"O modo '{mode}' ainda não está definido.")
    path = Path(path)
    if path.suffix.lower() != ".xlsx":
        raise PrepareError(f"O arquivo '{path}' não é xlsx.")
    if not path.is_file():
        raise PrepareError(f"O arquivo '{path}' não foi encontrado.")

    from openpyxl import load_workbook

    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        sheet = workbook.worksheets[0]
        grid = [tuple(row) for row in sheet.iter_rows(values_only=True)]
    finally:
        workbook.close()
    if not grid:
        raise PrepareError(f"O arquivo '{path}' não tem cabeçalho.")

    if mode == "3":
        prepared = _prepare_mode3_rows(grid)
        output = list(_MODE3_OUTPUT)
    elif mode == "4":
        if not column_maps:
            raise PrepareError(
                "O modo 4 exige --code e --name no formato ORIGEM:destino."
            )
        prepared, output = _prepare_mode4_rows(grid, column_maps)
    else:
        spec = _MODES[mode]
        prepared = _prepare_code_rows(grid, spec)
        output = list(spec.output)

    code_index = output.index("receita_cod")
    prepared.sort(
        key=lambda row: int(
            "".join(char for char in row[code_index] if char.isdigit()) or "0"
        )
    )
    if mode == "3":
        prepared = [[code, nome, "true", descricao] for code, nome, descricao in prepared]

    destination_dir = default_archive_dir() if archive_dir is None else Path(archive_dir)
    destination_dir.mkdir(parents=True, exist_ok=True)
    destination = destination_dir / f"{path.stem}.csv"
    with destination.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(output)
        writer.writerows(prepared)
    return destination


def _prepare_code_rows(grid: list[tuple[object, ...]], spec: _Mode) -> list[list[str]]:
    header = [_header_name(cell) for cell in grid[0]]
    missing = [name for name in spec.required if name not in header]
    if missing:
        raise PrepareError(f"O arquivo não tem a coluna '{missing[0]}'.")
    indexes = {name: header.index(name) for name in spec.required}
    prepared: list[list[str]] = []
    for line, row in enumerate(grid[1:], start=2):
        if not any(cell is not None and str(cell).strip() for cell in row):
            continue
        values = {name: row[index] if index < len(row) else None for name, index in indexes.items()}
        prepared.append(_prepared_row(spec, values, line))
    return prepared


def _prepare_mode3_rows(grid: list[tuple[object, ...]]) -> list[list[str]]:
    header = [_header_name(cell) for cell in grid[0]]
    missing = [name for name in _MODE3_REQUIRED if name not in header]
    if missing:
        raise PrepareError(f"O arquivo não tem a coluna '{missing[0]}'.")
    indexes = {name: header.index(name) for name in _MODE3_REQUIRED}
    prepared: list[list[str]] = []
    current: list[str] | None = None
    parts: list[str] = []

    def flush() -> None:
        nonlocal current, parts
        if current is None:
            return
        current[2] = _join_description_parts(parts)
        prepared.append(current)
        current = None
        parts = []

    for line, row in enumerate(grid[1:], start=2):
        if not any(cell is not None and str(cell).strip() for cell in row):
            continue
        code = _cell_text(row, indexes["receita_cod"])
        nome = _cell_text(row, indexes["receita_nome"])
        descricao = _cell_text(row, indexes["receita_descricao"])
        if code.casefold() == "end":
            flush()
            continue
        if code:
            flush()
            current = [code, nome, ""]
            parts = [descricao]
            continue
        if nome:
            raise PrepareError(
                f"A linha {line} tem nome sem código. O arquivo não foi alterado."
            )
        if current is None:
            raise PrepareError(
                f"A linha {line} é órfã sem item anterior. O arquivo não foi alterado."
            )
        parts.append(descricao)
    flush()
    return prepared


def _prepare_mode4_rows(
    grid: list[tuple[object, ...]], column_maps: list[_ColumnMap]
) -> tuple[list[list[str]], list[str]]:
    header = [_header_name(cell) for cell in grid[0]]
    output = _mode4_output_columns(column_maps)
    sources_by_target = {item.target: item.source for item in column_maps}
    indexes: dict[str, int] = {}
    for target in output:
        if target == "matriz" and target not in sources_by_target:
            continue
        source = sources_by_target[target]
        if source not in header:
            raise PrepareError(f"O arquivo não tem a coluna '{source}'.")
        indexes[target] = header.index(source)

    prepared: list[list[str]] = []
    for line, row in enumerate(grid[1:], start=2):
        if not any(cell is not None and str(cell).strip() for cell in row):
            continue
        cells: list[str] = []
        for target in output:
            if target == "matriz" and target not in indexes:
                cells.append("true")
                continue
            raw = row[indexes[target]] if indexes[target] < len(row) else None
            if target == "matriz":
                cells.append(_matriz_mode4(raw, line, sources_by_target[target]))
            else:
                cells.append(_text(raw))
        prepared.append(cells)
    return prepared, output


def _mode4_output_columns(column_maps: list[_ColumnMap]) -> list[str]:
    targets = [item.target for item in column_maps]
    if "receita_cod" not in targets or "receita_nome" not in targets:
        raise PrepareError("O modo 4 exige --code e --name no formato ORIGEM:destino.")
    if "matriz" in targets:
        return targets
    name_at = targets.index("receita_nome")
    return targets[: name_at + 1] + ["matriz"] + targets[name_at + 1 :]


def _matriz_mode4(value: object, line: int, column: str) -> str:
    text = _text(value).casefold()
    if text in {"m", "true"}:
        return "true"
    if text in {"d", "false"}:
        return "false"
    raise PrepareError(
        f"A linha {line}, coluna '{column}', tem '{_text(value)}'. "
        "O modo 4 aceita M, D, true ou false em matriz."
    )


def _join_description_parts(parts: list[str]) -> str:
    cleaned = [part.strip() for part in parts if part.strip()]
    return " ".join(cleaned)


def _cell_text(row: tuple[object, ...], index: int) -> str:
    if index >= len(row):
        return ""
    return _text(row[index])


def _header_name(cell: object) -> str:
    if cell is None:
        return ""
    return str(cell).strip()


def _text(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _prepared_row(spec: _Mode, values: dict[str, object], line: int) -> list[str]:
    cells = {
        "receita_cod": str(_receita_cod(values, line, spec.code_parts)),
        "matriz": _matriz(values["NIVEL_CLAS_RECEITA"], line),
    }
    for column in spec.output:
        source = _TEXT_SOURCES.get(column)
        if source is not None:
            cells[column] = _text(values[source])
    return [cells[column] for column in spec.output]


def _matriz(value: object, line: int) -> str:
    text = _text(value).casefold()
    if text == "m":
        return "true"
    if text == "d":
        return "false"
    raise PrepareError(
        f"A linha {line}, coluna 'NIVEL_CLAS_RECEITA', tem '{_text(value)}'. "
        "O modo aceita apenas M ou D."
    )


def _receita_cod(
    values: dict[str, object], line: int, parts: tuple[tuple[str, int | None], ...]
) -> int:
    digits = [_digits(values[name], line, name, width) for name, width in parts]
    return int("".join(digits))


def _digits(value: object, line: int, column: str, width: int | None) -> str:
    if isinstance(value, bool) or value is None or _text(value) == "":
        raise PrepareError(f"A linha {line}, coluna '{column}', está vazia.")
    if isinstance(value, float):
        if not value.is_integer():
            raise PrepareError(f"A linha {line}, coluna '{column}', não é um inteiro.")
        value = int(value)
    if isinstance(value, int):
        if value < 0:
            raise PrepareError(f"A linha {line}, coluna '{column}', não é um inteiro.")
        text = str(value)
    else:
        text = _text(value)
        if not text.isdigit():
            raise PrepareError(f"A linha {line}, coluna '{column}', não é um inteiro.")
    if width is not None:
        text = text.zfill(width)
    return text


def _parse_column_map(raw: str, flag: str, expected_target: str) -> _ColumnMap:
    if ":" not in raw:
        raise ValueError(
            f"A opção '{flag}' exige o formato ORIGEM:destino, "
            f"por exemplo '{expected_target.split('_')[0]}:{expected_target}'."
        )
    source, target = raw.split(":", 1)
    source = source.strip()
    target = target.strip()
    if source == "" or target == "":
        raise ValueError(f"A opção '{flag}' exige o formato ORIGEM:destino.")
    if target != expected_target:
        raise ValueError(
            f"A opção '{flag}' deve ter destino '{expected_target}', não '{target}'."
        )
    return _ColumnMap(source=source, target=target)


def _parse_args(args: list[str]) -> tuple[Path, str, list[_ColumnMap]]:
    positionals: list[str] = []
    mode: str | None = None
    column_maps: list[_ColumnMap] = []
    seen_flags: set[str] = set()
    index = 1
    while index < len(args):
        token = args[index]
        if token == "--mode":
            if index + 1 >= len(args) or args[index + 1].startswith("--"):
                raise ValueError("A opção '--mode' precisa do valor.")
            if mode is not None:
                raise ValueError("A opção '--mode' foi informada duas vezes.")
            mode = args[index + 1]
            index += 2
            continue
        if token in _MODE4_FLAGS:
            if index + 1 >= len(args) or args[index + 1].startswith("--"):
                raise ValueError(f"A opção '{token}' precisa do valor.")
            if token in seen_flags:
                raise ValueError(f"A opção '{token}' foi informada duas vezes.")
            seen_flags.add(token)
            column_maps.append(
                _parse_column_map(args[index + 1], token, _MODE4_FLAGS[token])
            )
            index += 2
            continue
        if token.startswith("--"):
            raise ValueError(f"Opção desconhecida '{token}'.")
        positionals.append(token)
        index += 1
    if len(positionals) != 1 or mode is None:
        raise ValueError(_USAGE)
    if mode != "4" and column_maps:
        raise ValueError("As flags de mapeamento só são aceitas no modo 4.")
    if mode == "4":
        targets = {item.target for item in column_maps}
        if "receita_cod" not in targets or "receita_nome" not in targets:
            raise ValueError("O modo 4 exige --code e --name no formato ORIGEM:destino.")
    return Path(positionals[0]), mode, column_maps


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv if argv is None else argv)
    try:
        path, mode, column_maps = _parse_args(args)
    except ValueError as exc:
        message = str(exc)
        print(message, file=sys.stderr)
        if message != _USAGE:
            print(_USAGE, file=sys.stderr)
        return 2
    try:
        destination = prepare_xlsx(
            path, mode, column_maps=column_maps if mode == "4" else None
        )
    except PrepareError as exc:
        print(exc, file=sys.stderr)
        return 1
    print(f"Arquivo gravado em {destination}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
