"""
Exportação .xlsx dos registros selecionados numa changelist do admin.

As colunas vêm de ``export_columns`` do recurso em ``bitemporal_registry`` e os
metadados (nome, título, descrição) de ``schemas/<recurso>.yaml``. As linhas são
lidas pelo ORM, então a exportação funciona em PostgreSQL e SQLite.
"""
from datetime import date, datetime
from io import BytesIO
from pathlib import Path

import yaml
from django.conf import settings
from django.contrib import admin
from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Font

from apps.core.bitemporal_registry import get_resource, get_resource_for_model

XLSX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
DATE_FORMAT = "yyyy-mm-dd"
DATETIME_FORMAT = "yyyy-mm-dd hh:mm:ss"
METADATA_SHEET_TITLE = "metadados"
METADATA_HEADER = ["nome", "titulo", "descricao"]
EXTRA_MISSING_TOKENS = ("NULL",)


def load_schema(recurso: str) -> dict:
    path = Path(settings.BASE_DIR) / "schemas" / f"{recurso}.yaml"
    with path.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def _missing_tokens(schema: dict) -> set[str]:
    tokens = {str(t).strip() for t in schema.get("missingValues", [""])}
    tokens.update(EXTRA_MISSING_TOKENS)
    tokens.add("")
    return tokens


def _registry_field(res: dict, column: str) -> dict | None:
    for fmeta in res["fields"]:
        if fmeta["name"] == column or fmeta.get("export_as") == column:
            return fmeta
    return None


def _cell_value(obj, column: str, fmeta: dict | None, missing: set[str]):
    attr = fmeta["name"] if fmeta else column
    value = getattr(obj, attr, None)

    if fmeta and fmeta.get("type") == "fk":
        value = getattr(value, fmeta["fk_semantic_attr"], None) if value is not None else None

    if value is None:
        return None
    if isinstance(value, str):
        return None if value.strip() in missing else value
    if isinstance(value, datetime):
        if timezone.is_aware(value):
            value = timezone.localtime(value)
        return value.replace(tzinfo=None, microsecond=0)
    return value


def _write_text(cell, value: str) -> None:
    # Texto iniciado por "=" seria gravado como fórmula pelo openpyxl.
    cell.value = value
    cell.data_type = "s"


def build_xlsx(recurso: str, queryset, data_sheet_title: str) -> bytes:
    res = get_resource(recurso)
    schema = load_schema(recurso)
    columns = res["export_columns"]
    missing = _missing_tokens(schema)
    fmetas = {col: _registry_field(res, col) for col in columns}
    fk_names = [m["name"] for m in res["fields"] if m.get("type") == "fk"]
    rows = queryset.select_related(*fk_names).order_by(*res.get("order_by", ["pk"]))

    wb = Workbook()
    ws = wb.active
    ws.title = data_sheet_title
    bold = Font(bold=True)
    ws.append(columns)
    for cell in ws[1]:
        cell.font = bold

    for row_idx, obj in enumerate(rows, start=2):
        for col_idx, col in enumerate(columns, start=1):
            value = _cell_value(obj, col, fmetas[col], missing)
            cell = ws.cell(row=row_idx, column=col_idx)
            if value is None:
                continue
            if isinstance(value, str):
                _write_text(cell, value)
            elif isinstance(value, datetime):
                cell.value = value
                cell.number_format = DATETIME_FORMAT
            elif isinstance(value, date):
                cell.value = value
                cell.number_format = DATE_FORMAT
            else:
                cell.value = value
    ws.freeze_panes = "A2"

    meta_ws = wb.create_sheet(METADATA_SHEET_TITLE)
    meta_ws.append(METADATA_HEADER)
    for cell in meta_ws[1]:
        cell.font = bold
    schema_fields = {f["name"]: f for f in schema.get("fields", [])}
    for row_idx, col in enumerate(columns, start=2):
        sfield = schema_fields.get(col, {})
        values = [col, sfield.get("title") or "", (sfield.get("description") or "").strip()]
        for col_idx, text in enumerate(values, start=1):
            if text:
                _write_text(meta_ws.cell(row=row_idx, column=col_idx), text)

    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


class ExportXlsxAdminMixin:
    """Ação de changelist que exporta os registros selecionados para .xlsx."""

    xlsx_data_sheet_title = "dados"

    @admin.action(description="Exportar para .xlsx", permissions=["view"])
    def export_xlsx(self, request, queryset):
        recurso = get_resource_for_model(self.model)
        content = build_xlsx(recurso, queryset, self.xlsx_data_sheet_title)
        stamp = timezone.localtime().strftime("%Y%m%d_%H%M%S")
        response = HttpResponse(content, content_type=XLSX_CONTENT_TYPE)
        response["Content-Disposition"] = f'attachment; filename="{recurso}_{stamp}.xlsx"'
        return response
