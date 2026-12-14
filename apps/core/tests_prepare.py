"""Preparo ocasional de um xlsx de classificação para CSV."""

import csv
import io
import tempfile
from contextlib import redirect_stderr
from pathlib import Path

from django.test import SimpleTestCase
from openpyxl import Workbook

from scripts.prepare import PrepareError, _ColumnMap, main, prepare_xlsx

_HEADER = [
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
    "OUTRA",
]


def _workbook(path: Path, rows: list[list[object]]) -> None:
    book = Workbook()
    sheet = book.active
    sheet.append(_HEADER)
    for row in rows:
        sheet.append(row)
    book.save(path)
    book.close()


class PrepareModeTests(SimpleTestCase):
    def test_mode1_builds_the_code_and_keeps_four_columns(self):
        with tempfile.TemporaryDirectory() as directory:
            directory_path = Path(directory)
            source = directory_path / "ementario.xlsx"
            _workbook(
                source,
                [
                    [1.0, 1.0, 1.0, 3.0, 0.0, 0.0, 1.0, "d", "Outra rubrica", None],
                    [1, 1, 1, 2, 5, 0, 0, "M", "Imposto sobre Veículos", "Registra o IPVA"],
                ],
            )
            destination = prepare_xlsx(source, "1", directory_path / "saida")
            rows = list(csv.reader(destination.open(encoding="utf-8", newline="")))
        self.assertEqual(destination.name, "ementario.csv")
        self.assertEqual(
            rows,
            [
                ["receita_cod", "receita_nome", "matriz", "receita_descricao"],
                ["1112050000", "Imposto sobre Veículos", "true", "Registra o IPVA"],
                ["1113000001", "Outra rubrica", "false", ""],
            ],
        )

    def test_mode1_refuses_a_missing_column_and_a_foreign_level(self):
        with tempfile.TemporaryDirectory() as directory:
            directory_path = Path(directory)
            source = directory_path / "ementario.xlsx"
            book = Workbook()
            sheet = book.active
            sheet.append(["CD_CATEGORIA"])
            book.save(source)
            book.close()
            with self.assertRaises(PrepareError) as missing:
                prepare_xlsx(source, "1", directory_path)
            self.assertIn("CD_SUBCATEGORIA", str(missing.exception))
            self.assertEqual(list(directory_path.glob("*.csv")), [])

            _workbook(source, [[1, 1, 1, 2, 5, 0, 0, "X", "Nome", "Texto"]])
            with self.assertRaises(PrepareError) as level:
                prepare_xlsx(source, "1", directory_path)
            self.assertIn("aceita apenas M ou D", str(level.exception))
            self.assertEqual(list(directory_path.glob("*.csv")), [])

    def test_mode2_builds_the_thirteen_digit_code(self):
        header = [
            "CD_SUBITEM",
            "CD_CATEGORIA",
            "CD_ORIGEM",
            "CD_ESPECIE",
            "CD_RUBRICA",
            "CD_ALINEA",
            "CD_SUBALINEA",
            "CD_TIPO_RECEITA",
            "CD_ITEM",
            "NIVEL_CLAS_RECEITA",
            "DS_CLAS_RECEITA",
            "DS_INTERPRETACAO_RECEITA",
            "DS_BASE_LEGAL",
            "DS_DESTIN_LEGAL",
            "DS_INF_ADICIONAL",
        ]
        larger = [7, 2, 1, 1, 2, 5, 0, 1, 3, "M", "Maior", "Desc", "Lei", "Fundo", "Nota"]
        smaller = [7, 1, 1, 1, 2, 5, 0, 1, 3, "d", "Menor", "", "Lei 2", "Fundo 2", None]
        with tempfile.TemporaryDirectory() as directory:
            directory_path = Path(directory)
            source = directory_path / "ementario.xlsx"
            book = Workbook()
            sheet = book.active
            sheet.append(header)
            sheet.append(larger)
            sheet.append(smaller)
            book.save(source)
            book.close()
            destination = prepare_xlsx(source, "2", directory_path / "saida")
            rows = list(csv.reader(destination.open(encoding="utf-8", newline="")))
            book_missing = Workbook()
            only = book_missing.active
            only.append([name for name in header if name != "DS_BASE_LEGAL"])
            missing_path = directory_path / "incompleto.xlsx"
            book_missing.save(missing_path)
            book_missing.close()
            with self.assertRaises(PrepareError) as missing:
                prepare_xlsx(missing_path, "2", directory_path)
        self.assertEqual(
            rows[0],
            [
                "receita_cod",
                "matriz",
                "receita_nome",
                "receita_descricao",
                "base_legal_tecnica_referencia",
                "destinacao_legal",
                "informacoes_gerenciais",
            ],
        )
        self.assertEqual(rows[1][0], "1112050103007")
        self.assertEqual(rows[1][1], "false")
        self.assertEqual(rows[1][2], "Menor")
        self.assertEqual(rows[1][6], "")
        self.assertEqual(rows[2][0], "2112050103007")
        self.assertEqual(rows[2][3], "Desc")
        self.assertIn("DS_BASE_LEGAL", str(missing.exception))

    def test_mode3_merges_orphan_description_rows(self):
        with tempfile.TemporaryDirectory() as directory:
            directory_path = Path(directory)
            source = directory_path / "ementario.xlsx"
            book = Workbook()
            sheet = book.active
            sheet.append(["receita_cod", "receita_nome", "receita_descricao"])
            sheet.append(["1112.04.00", "Imposto sobre a Renda", "Tem como fato gerador:"])
            sheet.append([None, None, "a) de renda;"])
            sheet.append(["", "", "b) de proventos."])
            sheet.append(["1100.00.00", "Receita Tributária", "Registra a receita tributária."])
            sheet.append(["end", None, None])
            book.save(source)
            book.close()
            destination = prepare_xlsx(source, "3", directory_path / "saida")
            rows = list(csv.reader(destination.open(encoding="utf-8", newline="")))
        self.assertEqual(destination.name, "ementario.csv")
        self.assertEqual(
            rows,
            [
                ["receita_cod", "receita_nome", "matriz", "receita_descricao"],
                ["1100.00.00", "Receita Tributária", "true", "Registra a receita tributária."],
                [
                    "1112.04.00",
                    "Imposto sobre a Renda",
                    "true",
                    "Tem como fato gerador: a) de renda; b) de proventos.",
                ],
            ],
        )

    def test_mode3_refuses_orphan_without_owner_and_name_without_code(self):
        with tempfile.TemporaryDirectory() as directory:
            directory_path = Path(directory)
            source = directory_path / "ementario.xlsx"
            book = Workbook()
            sheet = book.active
            sheet.append(["receita_cod", "receita_nome", "receita_descricao"])
            sheet.append([None, None, "texto órfão"])
            book.save(source)
            book.close()
            with self.assertRaises(PrepareError) as orphan:
                prepare_xlsx(source, "3", directory_path)
            self.assertIn("órfã sem item anterior", str(orphan.exception))
            self.assertEqual(list(directory_path.glob("*.csv")), [])

            book = Workbook()
            sheet = book.active
            sheet.append(["receita_cod", "receita_nome", "receita_descricao"])
            sheet.append(["1000.00.00", "Correntes", "Texto"])
            sheet.append([None, "Nome solto", "continuação"])
            book.save(source)
            book.close()
            with self.assertRaises(PrepareError) as named:
                prepare_xlsx(source, "3", directory_path)
            self.assertIn("nome sem código", str(named.exception))
            self.assertEqual(list(directory_path.glob("*.csv")), [])

    def test_mode4_remaps_columns_in_flag_order_and_defaults_matriz(self):
        with tempfile.TemporaryDirectory() as directory:
            directory_path = Path(directory)
            source = directory_path / "ementario.xlsx"
            book = Workbook()
            sheet = book.active
            sheet.append(
                [
                    "Especificação",
                    "Código",
                    "Descrição",
                    "Suporte Documental",
                    "Destinação",
                    "Amparo Legal",
                    "Status",
                ]
            )
            sheet.append(
                [
                    "Receita Tributária",
                    "1100.00.00",
                    "Registra a receita tributária.",
                    "Lei A",
                    "Destinação A",
                    "Nota A",
                    "Ativo",
                ]
            )
            sheet.append(
                [
                    "Receitas Correntes",
                    "1000.00.00",
                    "Registra as receitas correntes.",
                    "Lei B",
                    "Destinação B",
                    "Nota B",
                    "Inativo",
                ]
            )
            book.save(source)
            book.close()
            destination = prepare_xlsx(
                source,
                "4",
                directory_path / "saida",
                column_maps=[
                    _ColumnMap("Código", "receita_cod"),
                    _ColumnMap("Especificação", "receita_nome"),
                    _ColumnMap("Descrição", "receita_descricao"),
                    _ColumnMap("Suporte Documental", "base_legal_tecnica_referencia"),
                    _ColumnMap("Destinação", "destinacao_legal"),
                    _ColumnMap("Amparo Legal", "informacoes_gerenciais"),
                    _ColumnMap("Status", "status"),
                ],
            )
            rows = list(csv.reader(destination.open(encoding="utf-8", newline="")))
            raw = destination.read_bytes()
        self.assertEqual(destination.name, "ementario.csv")
        self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))
        self.assertEqual(
            rows[0],
            [
                "receita_cod",
                "receita_nome",
                "matriz",
                "receita_descricao",
                "base_legal_tecnica_referencia",
                "destinacao_legal",
                "informacoes_gerenciais",
                "status",
            ],
        )
        self.assertEqual(rows[1][0], "1000.00.00")
        self.assertEqual(rows[1][1], "Receitas Correntes")
        self.assertEqual(rows[1][2], "true")
        self.assertEqual(rows[1][5], "Destinação B")
        self.assertEqual(rows[1][7], "Inativo")
        self.assertEqual(rows[2][0], "1100.00.00")
        self.assertEqual(rows[2][2], "true")

    def test_mode4_matriz_flag_keeps_flag_order_and_converts_values(self):
        with tempfile.TemporaryDirectory() as directory:
            directory_path = Path(directory)
            source = directory_path / "ementario.xlsx"
            book = Workbook()
            sheet = book.active
            sheet.append(["Código", "Nome", "Nivel", "Desc"])
            sheet.append(["1100", "Tributária", "D", "Texto"])
            sheet.append(["1000", "Correntes", "M", "Texto 2"])
            book.save(source)
            book.close()
            destination = prepare_xlsx(
                source,
                "4",
                directory_path / "saida",
                column_maps=[
                    _ColumnMap("Código", "receita_cod"),
                    _ColumnMap("Nome", "receita_nome"),
                    _ColumnMap("Desc", "receita_descricao"),
                    _ColumnMap("Nivel", "matriz"),
                ],
            )
            rows = list(csv.reader(destination.open(encoding="utf-8", newline="")))
        self.assertEqual(
            rows[0],
            ["receita_cod", "receita_nome", "receita_descricao", "matriz"],
        )
        self.assertEqual(rows[1], ["1000", "Correntes", "Texto 2", "true"])
        self.assertEqual(rows[2], ["1100", "Tributária", "Texto", "false"])

    def test_mode4_refuses_a_missing_source_column(self):
        with tempfile.TemporaryDirectory() as directory:
            directory_path = Path(directory)
            source = directory_path / "ementario.xlsx"
            book = Workbook()
            sheet = book.active
            sheet.append(["Código", "Nome"])
            sheet.append(["1000", "Correntes"])
            book.save(source)
            book.close()
            with self.assertRaises(PrepareError) as missing:
                prepare_xlsx(
                    source,
                    "4",
                    directory_path,
                    column_maps=[
                        _ColumnMap("Código", "receita_cod"),
                        _ColumnMap("Nome", "receita_nome"),
                        _ColumnMap("Descrição", "receita_descricao"),
                    ],
                )
            self.assertIn("Descrição", str(missing.exception))
            self.assertEqual(list(directory_path.glob("*.csv")), [])

    def test_command_mode4_requires_code_and_name(self):
        stderr = io.StringIO()
        with redirect_stderr(stderr):
            code = main(
                [
                    "prepare.py",
                    "arquivo.xlsx",
                    "--mode",
                    "4",
                    "--code",
                    "Código:receita_cod",
                ]
            )
        self.assertEqual(code, 2)
        self.assertIn("exige --code e --name", stderr.getvalue())

    def test_command_mode4_rejects_law_ref_and_accepts_legal_flags(self):
        stderr = io.StringIO()
        with redirect_stderr(stderr):
            unknown = main(
                [
                    "prepare.py",
                    "arquivo.xlsx",
                    "--mode",
                    "4",
                    "--code",
                    "Código:receita_cod",
                    "--name",
                    "Nome:receita_nome",
                    "--law-ref",
                    "Lei:base_legal_tecnica_referencia",
                ]
            )
        self.assertEqual(unknown, 2)
        self.assertIn("Opção desconhecida '--law-ref'", stderr.getvalue())
        with tempfile.TemporaryDirectory() as directory:
            directory_path = Path(directory)
            source = directory_path / "ementario.xlsx"
            book = Workbook()
            sheet = book.active
            sheet.append(["Código", "Nome", "Lei", "Vinculo"])
            sheet.append(["1000", "Correntes", "Lei A", "Dest A"])
            book.save(source)
            book.close()
            destination = prepare_xlsx(
                source,
                "4",
                directory_path / "saida",
                column_maps=[
                    _ColumnMap("Código", "receita_cod"),
                    _ColumnMap("Nome", "receita_nome"),
                    _ColumnMap("Lei", "base_legal_tecnica_referencia"),
                    _ColumnMap("Vinculo", "destinacao_legal"),
                ],
            )
            rows = list(csv.reader(destination.open(encoding="utf-8", newline="")))
        self.assertEqual(
            rows[0],
            [
                "receita_cod",
                "receita_nome",
                "matriz",
                "base_legal_tecnica_referencia",
                "destinacao_legal",
            ],
        )
        self.assertEqual(rows[1], ["1000", "Correntes", "true", "Lei A", "Dest A"])
        from scripts.prepare import _parse_args

        path, mode, maps = _parse_args(
            [
                "prepare.py",
                "arquivo.xlsx",
                "--mode",
                "4",
                "--code",
                "Código:receita_cod",
                "--name",
                "Nome:receita_nome",
                "--legal-ref",
                "Lei:base_legal_tecnica_referencia",
                "--legal-binding",
                "Vinculo:destinacao_legal",
            ]
        )
        self.assertEqual(mode, "4")
        self.assertEqual(
            [(item.source, item.target) for item in maps],
            [
                ("Código", "receita_cod"),
                ("Nome", "receita_nome"),
                ("Lei", "base_legal_tecnica_referencia"),
                ("Vinculo", "destinacao_legal"),
            ],
        )
        self.assertEqual(path, Path("arquivo.xlsx"))

    def test_command_rejects_an_unknown_mode(self):
        stderr = io.StringIO()
        with redirect_stderr(stderr):
            code = main(["prepare.py", "arquivo.xlsx", "--mode", "5"])
        self.assertEqual(code, 1)
        self.assertIn("ainda não está definido", stderr.getvalue())

    def test_command_requires_a_mode(self):
        stderr = io.StringIO()
        with redirect_stderr(stderr):
            code = main(["prepare.py", "arquivo.xlsx"])
        self.assertEqual(code, 2)
        self.assertIn("--mode", stderr.getvalue())
