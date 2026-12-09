"""Ação «Exportar para .xlsx» na changelist de Itens de classificação (issue #94)."""

import datetime
from io import BytesIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse
from openpyxl import load_workbook

from apps.core.admin_export_xlsx import load_schema
from apps.core.bitemporal_registry import get_resource
from apps.core.models import (
    Classificacao,
    ItemClassificacao,
    NivelHierarquico,
    SerieClassificacao,
    TRANSACTION_TIME_SENTINEL,
)

SENTINEL_DATE = datetime.date(9999, 12, 31)
REGISTRO_INICIO = datetime.datetime(2020, 1, 1, 0, 0, 0, tzinfo=datetime.timezone.utc)

ITEM_CHANGELIST = "admin:core_itemclassificacao_changelist"
OTHER_CHANGELISTS = [
    "admin:core_serieclassificacao_changelist",
    "admin:core_classificacao_changelist",
    "admin:core_nivelhierarquico_changelist",
    "admin:core_versaoclassificacao_changelist",
    "admin:core_varianteclassificacao_changelist",
    "admin:core_baselegaltecnica_changelist",
    "admin:core_aliaslexico_changelist",
]


def _bitemporal(**extra):
    return {
        "data_vigencia_inicio": datetime.date(2020, 1, 1),
        "data_vigencia_fim": SENTINEL_DATE,
        "data_registro_inicio": REGISTRO_INICIO,
        "data_registro_fim": TRANSACTION_TIME_SENTINEL,
        **extra,
    }


def _item(**fields):
    # bulk_create grava sem o full_clean de save(), que exige a máscara completa de níveis.
    (item,) = ItemClassificacao.objects.bulk_create([ItemClassificacao(**fields)])
    return item


class ItemExportXlsxTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        serie = SerieClassificacao.objects.create(
            serie_id="SERIE-TEST", serie_ref=1, serie_nome="Série", **_bitemporal()
        )
        classificacao = Classificacao.objects.create(
            classificacao_id="CLASS-TEST",
            classificacao_ref=1,
            serie_id=serie,
            classificacao_nome="Classificação",
            numero_niveis=2,
            **_bitemporal(),
        )
        nivel = NivelHierarquico.objects.create(
            nivel_id="NIVEL-1",
            nivel_ref=1,
            classificacao_id=classificacao,
            nivel_numero=1,
            nivel_nome="Nível 1",
            numero_digitos=1,
            **_bitemporal(),
        )
        cls.pai = _item(
            item_id="IT-1000000000",
            item_ref=1,
            classificacao_id=classificacao,
            receita_cod="1000000000",
            matriz=True,
            receita_nome="=SOMA(A1:A2)",
            receita_descricao="-",
            nivel_id=nivel,
            **_bitemporal(),
        )
        cls.filho = _item(
            item_id="IT-1100000000",
            item_ref=2,
            classificacao_id=classificacao,
            receita_cod="1100000000",
            matriz=False,
            receita_nome="Impostos",
            receita_descricao="NULL",
            nivel_id=nivel,
            parent_item_id=cls.pai,
            **_bitemporal(data_vigencia_fim=datetime.date(2026, 12, 31)),
        )
        _item(
            item_id="IT-1200000000",
            item_ref=3,
            classificacao_id=classificacao,
            receita_cod="1200000000",
            receita_nome="Não selecionado",
            nivel_id=nivel,
            **_bitemporal(),
        )
        cls.superuser = get_user_model().objects.create_superuser(
            username="admin", password="senha-teste"
        )

    def _export(self, user, pks):
        self.client.force_login(user)
        return self.client.post(
            reverse(ITEM_CHANGELIST) + "?registro_ativo=todos",
            {"action": "export_xlsx", "_selected_action": [str(pk) for pk in pks]},
        )

    def _workbook(self, response):
        self.assertEqual(response.status_code, 200)
        self.assertIn("attachment;", response["Content-Disposition"])
        self.assertIn(".xlsx", response["Content-Disposition"])
        return load_workbook(BytesIO(response.content))

    def _actions(self, url_name):
        self.client.force_login(self.superuser)
        response = self.client.get(reverse(url_name) + "?registro_ativo=todos")
        self.assertEqual(response.status_code, 200)
        return response.context["action_form"].fields["action"].choices

    def test_item_changelist_offers_export_and_not_delete(self):
        names = [name for name, _ in self._actions(ITEM_CHANGELIST)]
        self.assertIn("export_xlsx", names)
        self.assertNotIn("delete_selected", names)

    def test_other_changelists_keep_delete(self):
        for url_name in OTHER_CHANGELISTS:
            with self.subTest(url_name=url_name):
                self.client.force_login(self.superuser)
                response = self.client.get(reverse(url_name), follow=True)
                self.assertEqual(response.status_code, 200)
                names = [n for n, _ in response.context["action_form"].fields["action"].choices]
                self.assertIn("delete_selected", names)
                self.assertNotIn("export_xlsx", names)

    def test_export_has_items_and_metadata_sheets_with_selected_rows(self):
        wb = self._workbook(self._export(self.superuser, [self.pai.pk, self.filho.pk]))
        self.assertEqual(wb.sheetnames, ["itens", "metadados"])
        ws = wb["itens"]
        self.assertEqual(ws.max_row, 3)
        ids = [ws.cell(row=r, column=1).value for r in (2, 3)]
        self.assertEqual(ids, ["IT-1000000000", "IT-1100000000"])

    def test_header_matches_schema_order(self):
        wb = self._workbook(self._export(self.superuser, [self.pai.pk]))
        header = [c.value for c in wb["itens"][1]]
        columns = get_resource("item_classificacao")["export_columns"]
        schema_names = [f["name"] for f in load_schema("item_classificacao")["fields"]]
        self.assertEqual(len(header), 18)
        self.assertEqual(header, columns)
        self.assertEqual(header, schema_names)

    def test_metadata_sheet_matches_schema(self):
        wb = self._workbook(self._export(self.superuser, [self.pai.pk]))
        ws = wb["metadados"]
        self.assertEqual([c.value for c in ws[1]], ["nome", "titulo", "descricao"])
        schema_fields = load_schema("item_classificacao")["fields"]
        self.assertEqual(ws.max_row, len(schema_fields) + 1)
        for row, field in enumerate(schema_fields, start=2):
            self.assertEqual(ws.cell(row=row, column=1).value, field["name"])
            self.assertEqual(ws.cell(row=row, column=2).value, field["title"])
            self.assertEqual(ws.cell(row=row, column=3).value, field["description"].strip())

    def test_native_cells(self):
        wb = self._workbook(self._export(self.superuser, [self.pai.pk, self.filho.pk]))
        ws = wb["itens"]
        header = [c.value for c in ws[1]]
        pai = dict(zip(header, [c.value for c in ws[2]]))
        filho = dict(zip(header, [c.value for c in ws[3]]))

        self.assertEqual(pai["data_vigencia_inicio"], datetime.datetime(2020, 1, 1))
        self.assertTrue(ws.cell(row=2, column=header.index("data_vigencia_inicio") + 1).is_date)
        self.assertEqual(filho["data_vigencia_fim"], datetime.datetime(2026, 12, 31))
        self.assertEqual(pai["data_registro_inicio"], datetime.datetime(2019, 12, 31, 21, 0, 0))
        self.assertIs(pai["matriz"], True)
        self.assertIs(filho["matriz"], False)
        self.assertIs(pai["item_gerado"], False)
        self.assertEqual(pai["item_ref"], 1)
        self.assertEqual(pai["classificacao_id"], "CLASS-TEST")
        self.assertEqual(pai["nivel_id"], "NIVEL-1")
        self.assertEqual(filho["parent_item_id"], "IT-1000000000")
        self.assertIsNone(pai["parent_item_id"])
        self.assertIsNone(pai["base_legal_tecnica_id"])
        self.assertIsNone(pai["receita_descricao"])
        self.assertIsNone(filho["receita_descricao"])
        self.assertIsNone(pai["destinacao_legal"])

    def test_formula_like_text_stays_text(self):
        wb = self._workbook(self._export(self.superuser, [self.pai.pk]))
        ws = wb["itens"]
        header = [c.value for c in ws[1]]
        cell = ws.cell(row=2, column=header.index("receita_nome") + 1)
        self.assertEqual(cell.value, "=SOMA(A1:A2)")
        self.assertEqual(cell.data_type, "s")

    def test_view_only_user_can_export(self):
        user = get_user_model().objects.create_user(
            username="leitor", password="senha-teste", is_staff=True
        )
        user.user_permissions.add(
            Permission.objects.get(codename="view_itemclassificacao")
        )
        wb = self._workbook(self._export(user, [self.filho.pk]))
        self.assertEqual(wb["itens"].max_row, 2)
