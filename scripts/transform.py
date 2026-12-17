#!/usr/bin/env python3
"""Forma um CSV de item no schema, no mesmo arquivo.

Preenche item_id, nivel_id e parent_item_id a partir da máscara aberta de
classificacao_id. Com ``--classificacao``, toda essa coluna recebe o valor
informado. Com ``--matriz``, toda a coluna ``matriz`` recebe ``true`` ou
``false`` em caixa baixa. ``--title`` e ``--text`` aplicam a normalização
antes da formação, na mesma conclusão. ``--gerado`` preenche ``item_gerado``.
``--valid-init`` e ``--valid-end`` preenchem a vigência. ``--system-init`` e
``--system-end`` preenchem o registro. ``--complete-zeros`` remove pontos do
código e completa zeros à direita até a máscara. ``--status`` exige a coluna
``status`` e ``--valid-init``: linhas com o valor informado ficam com início
de vigência vazio e fim no dia anterior a ``--valid-init``; as demais seguem
as flags; a coluna ``status`` some no arquivo. Pai ausente deixa
``parent_item_id`` vazio, grava o restante e registra a linha em
``.log/<arquivo>``. Não preenche item_ref.

Uso:
    python scripts/transform.py <arquivo.csv> [opções]
    poetry run task transform -- <arquivo.csv> [opções]
    (sem argumentos: imprime o helper com opções e exemplos)
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

_USAGE = """\
Uso: python scripts/transform.py <arquivo.csv> [opções]

Forma o CSV de item no schema, no mesmo arquivo. Preenche item_id, nivel_id e
parent_item_id a partir da máscara aberta de classificacao_id. Não preenche
item_ref. Pai ausente deixa parent_item_id vazio, grava o restante e registra
a linha em .log/<arquivo>.

Opções:
  --classificacao <valor>
      Preenche toda a coluna classificacao_id com esse valor; a máscara dessa
      classificação deriva nível e pai.
  --matriz true|false
      Preenche toda a coluna matriz (caixa baixa).
  --title <coluna>
      Normaliza a coluna em caixa de título (usa a lista de abreviações).
  --text <coluna>
      Troca aspas duplas (retas ou curvas) por aspas simples na coluna.
  --gerado true|false
      Preenche item_gerado.
  --valid-init <data>
      Preenche data_vigencia_inicio (AAAA-MM-DD).
  --valid-end <data|sentinel>
      Preenche data_vigencia_fim em todas as linhas. Sem a flag, célula vazia
      nessa coluna vira 9999-12-31; use 'sentinel' para forçar o sentinela.
  --system-init <data>
      Preenche data_registro_inicio (AAAA-MM-DD).
  --system-end
      Preenche data_registro_fim com o sentinela 9999-12-31.
  --complete-zeros
      Remove pontos de receita_cod e completa zeros à direita até a largura
      da máscara; sem a flag, código curto ou com pontos recusa.
  --status <valor>
      Exige a coluna status e --valid-init. Linhas com esse valor ficam com
      início de vigência vazio e fim no dia anterior a --valid-init; as
      demais seguem as flags de vigência. A coluna status some no arquivo.

Exemplos:
  python scripts/transform.py receita_uniao_2020.csv \\
    --classificacao CLASS-RECEITA-UNIAO-2001
  poetry run task transform -- receita_uniao_2020.csv \\
    --title receita_nome \\
    --text receita_descricao \\
    --classificacao CLASS-RECEITA-MG-2018 \\
    --matriz true \\
    --gerado false \\
    --valid-init 2018-01-01 \\
    --valid-end sentinel \\
    --system-init 2018-01-01 \\
    --system-end \\
    --complete-zeros \\
    --status E
"""
_VALUE_FLAGS = (
    "--classificacao",
    "--matriz",
    "--title",
    "--text",
    "--gerado",
    "--valid-init",
    "--valid-end",
    "--system-init",
    "--status",
)


@dataclass
class _Request:
    path: Path
    title: str | None = None
    text: str | None = None
    classification: str | None = None
    matriz: str | None = None
    gerado: str | None = None
    valid_init: str | None = None
    valid_end: str | None = None
    system_init: str | None = None
    system_end: bool = False
    complete_zeros: bool = False
    status: str | None = None


def _parse_args(args: list[str]) -> _Request:
    request = _Request(path=Path())
    positionals: list[str] = []
    index = 1
    while index < len(args):
        token = args[index]
        if token == "--system-end":
            if request.system_end:
                raise ValueError("A opção '--system-end' foi informada duas vezes.")
            request.system_end = True
            index += 1
            continue
        if token == "--complete-zeros":
            if request.complete_zeros:
                raise ValueError("A opção '--complete-zeros' foi informada duas vezes.")
            request.complete_zeros = True
            index += 1
            continue
        if token in _VALUE_FLAGS:
            if index + 1 >= len(args) or args[index + 1].startswith("--"):
                raise ValueError(f"A opção '{token}' precisa do valor.")
            _store_flag(request, token, args[index + 1])
            index += 2
            continue
        if token.startswith("--"):
            raise ValueError(f"Opção desconhecida '{token}'.")
        positionals.append(token)
        index += 1
    if len(positionals) != 1:
        raise ValueError(_USAGE)
    request.path = Path(positionals[0])
    return request


def _store_flag(request: _Request, token: str, value: str) -> None:
    field = {
        "--classificacao": "classification",
        "--matriz": "matriz",
        "--title": "title",
        "--text": "text",
        "--gerado": "gerado",
        "--valid-init": "valid_init",
        "--valid-end": "valid_end",
        "--system-init": "system_init",
        "--status": "status",
    }[token]
    if getattr(request, field) is not None:
        raise ValueError(f"A opção '{token}' foi informada duas vezes.")
    setattr(request, field, value)


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv if argv is None else argv)
    try:
        request = _parse_args(args)
    except ValueError as exc:
        message = str(exc)
        print(message, file=sys.stderr)
        if message != _USAGE:
            print(_USAGE, file=sys.stderr)
        return 2

    root = Path(__file__).resolve().parents[1]
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))

    from apps.core.column_title_case import (
        ColumnNormalizeError,
        default_abbreviation_list_path,
        load_abbreviations,
        normalize_file,
    )
    from apps.core.item_transform import ItemTransformError, ParentGap, transform_csv

    path = request.path
    work = path
    temporary: Path | None = None
    try:
        if request.title is not None or request.text is not None:
            handle, name = tempfile.mkstemp(prefix=".transform-", suffix=".csv", dir=path.parent)
            os.close(handle)
            temporary = Path(name)
            shutil.copyfile(path, temporary)
            abbreviations = (
                load_abbreviations(default_abbreviation_list_path()) if request.title else []
            )
            normalize_file(
                temporary,
                abbreviations,
                title_column=request.title,
                text_column=request.text,
                classification=request.classification,
                matriz=request.matriz,
            )
            work = temporary
        gaps = transform_csv(
            work,
            classification=request.classification,
            matriz=request.matriz,
            gerado=request.gerado,
            valid_init=request.valid_init,
            valid_end=request.valid_end,
            system_init=request.system_init,
            system_end=request.system_end,
            complete_zeros=request.complete_zeros,
            status=request.status,
        )
        if temporary is not None:
            os.replace(temporary, path)
            temporary = None
    except (ItemTransformError, ColumnNormalizeError) as exc:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
        print(exc, file=sys.stderr)
        return 1
    log_path = root / ".log" / path.name
    print(f"Arquivo formado em {path}.")
    if gaps:
        _write_parent_log(log_path, gaps)
        print(f"Linhas com pai ausente em .log/{path.name}.", file=sys.stderr)
        return 1
    log_path.unlink(missing_ok=True)
    return 0


def _write_parent_log(path: Path, gaps: list[ParentGap]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    blocks = [
        f"Linha {gap.line}, código '{gap.code}', não encontra o pai '{gap.parent_code}'.\n{gap.source}"
        for gap in gaps
    ]
    path.write_text("\n\n".join(blocks) + "\n", encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
