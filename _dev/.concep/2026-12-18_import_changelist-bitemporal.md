**Created:** `2026-12-18`
**Linked:** `—`
**Status:** `draft`
**Related-epic:** `—`
**Related-branch:** `—`

# Import of one changelist file into the live classifier database

## 1. Context and motivation

The classifier is maintained in a bitemporal database. Each current belief is a row whose record end is the sentinel. Validity time says when that belief is true in the budget world. Record time says when the system held that belief.

A maintainer now arrives with a file that already looks like one table: a CSV or an Excel workbook whose columns match that table. The file may bring a new code, a new validity of an existing code, or a correction of a current validity. Loading that file by replacement would erase history. Loading it with `carregar_classificador` would treat it as a seed, not as a change against what the database already knows.

The earlier conception `_dev/.concep/2026-11-25_import_serie-bitemporal.md` described a vintage applied to a seed file, with dates taken from the invocation. The present need is different in three ways that still have to be confirmed: the destination is the live database, the source file already carries its own dates, and the operator names the changelist rather than only a table model. The two conceptions sit next to each other until that confirmation.

The item seed used below is `docs/assets/seed_item_classificacao.csv`. Every row of that seed is currently open on both clocks. The worked cases therefore state a hypothetical current database that already looks like that seed, and a source file that differs from it.

---

## 2. Vision and purpose

One accepted file, named for one changelist, is checked against the schema of that table and then compared with the current rows of the live database. New keys and non-overlapping validities become new current rows. Overlapping validities whose compared content differs become a recorded change, without rewriting rows that are already closed. Rows the file does not mention stay as they are.

---

## 3. Objectives

- An import that names the source file and, when given, the destination changelist.
- A refusal, with the reason, when the file type, the schema, or the comparison cannot proceed.
- A comparison that looks only at rows whose record end is the sentinel, and that ignores record-start and record-end columns on both sides.
- Insertion of source rows whose key has no concurrent current validity in the destination.
- Recording of a difference when the same key has a concurrent current validity and compared content is not equal.
- No silent deletion of a destination key that the source file omits.

---

## 4. Conceptual scope

### In scope

- One source file of type `.csv` or `.xlsx`.
- One destination changelist among the eight maintenance tables of the classifier.
- Interactive choice of the changelist when it is not named.
- Frictionless validation of the source against the schema of that table, as declared in `datapackage.yaml` and `schemas/`.
- Comparison of current source rows with current destination rows of the same business key.
- Launch of the differences that the comparison finds, into that destination table.

### Out of scope

- Preparing a raw spreadsheet into schema columns. That remains `prepare`, `normalize`, and `transform`.
- Reloading the seeds with `carregar_classificador`.
- Editing a row through the admin screens.
- Rewriting a destination row whose record end is already closed.
- Deleting a destination row because the source file does not mention its key.
- Inventing a code, a parent, or a reference the file does not bring and a declared derivation does not produce.
- Changing the schema, the datapackage, or the admin layout.

---

## 5. High-level requirements

The protocol and its messages are in English.

### Invocation

The source path is required.

```text
poetry run task import <path-to-file>
poetry run task import <path-to-file> --changelist <changelist-name>
```

When `--changelist` is omitted, the protocol lists the changelists that exist and asks which one the file is for. A name that is not one of those changelists refuses the run.

The eight changelists of the home page are the candidate set: series, classifications, hierarchical levels, classification items, variants, versions, legal and technical bases, and the abbreviation list. The exact token accepted by `--changelist` is still open.

### Source file

The source is a `.csv` or a `.xlsx`. Any other extension refuses the run and names the extension that was given.

A workbook is read as one table. Which sheet is that table is still open. The headers are the destination column names of the chosen changelist. A header that is not a destination column, and a required destination column that is absent, refuse the run before comparison.

### Validation

Once the changelist is known, the source is validated against the Frictionless schema of that resource. A failure refuses the run. The message names the origin of the failure: the column, the row when the validator reports it, and the constraint that failed. Comparison does not start on an invalid file.

Validation covers the source file. Foreign keys that the schema cannot see inside the destination database, and the code-length rule that `item_classificacao` leaves to `custom.codeValidation`, are not decided here.

### What comparison sees

On both sides, a row whose record end is not the sentinel is ignored. Closed history is neither compared nor rewritten.

On the remaining rows, record start and record end are ignored as compared content. Validity start and validity end are not compared content either: they say whether two current rows of the same key are concurrent.

Two current rows are concurrent when their validity intervals share at least one day. The sentinel validity end means the interval is still open.

The business key is not the schema primary key. On `item_classificacao`, the schema primary key is `item_ref`, `data_vigencia_inicio`, and `data_registro_inicio`. The worked cases treat `item_id` as the business key of an item. The business key of each other changelist is still open.

Compared content is every remaining column of that table except the business key, the two validity dates, and the two record dates. For the item table that is `item_ref`, `classificacao_id`, `receita_cod`, `matriz`, `receita_nome`, `receita_descricao`, `base_legal_tecnica_id`, `base_legal_tecnica_referencia`, `destinacao_legal`, `informacoes_gerenciais`, `nivel_id`, `parent_item_id`, and `item_gerado`. Whether `item_ref` is content or part of identity is still open.

A current source row whose business key appears more than once with concurrent validities refuses the run. A destination key that already has two current rows with concurrent validities also refuses that key.

### When the key has no concurrent current validity

The source row is a new launch. The destination receives that row as a current row. This covers a key the destination has never held, and a key whose current validity does not overlap the source validity. The earlier current row of that key stays current on the record clock unless a later decision says that a non-overlapping later validity must close the earlier validity.

Example, using the seed shape of `IT-1000000000000`: the destination holds that item from `2026-01-01` to the sentinel. The source brings the same `item_id` with validity `2027-01-01` to the sentinel and a different name. The validities do not share a day if the earlier validity is first closed. Whether the import closes `2026-12-31` on the earlier validity, or leaves two open validities, is still open. The stated intention of a new validity is the first of those two readings; it is not yet a decided rule.

### When the key has a concurrent validity and the content differs

The destination current row is no longer the current belief. The source row becomes the current belief for the overlapping validity. History of the former belief remains queryable. The three-row shape already used by the level seed is the candidate: close the former current row in record time, keep a current copy of the old content with a shortened validity, and append the source row. Whether the live database uses that same shape is still open.

Example: destination `IT-1100000000000` is current with name `Impostos, Taxas e Contribuições de Melhoria`, validity `2026-01-01` to the sentinel. The source brings the same `item_id`, the same validity, and name `Impostos, taxas e contribuições`. The validities overlap and the name differs, so the difference is recorded.

### When the key has a concurrent validity and the content is equal

Nothing is launched for that key. The destination current row stays as it is.

Example: the source repeats `IT-1000000000000`, `Receitas Correntes`, validity `2026-01-01` to the sentinel, and every other compared column as in the seed. No row is closed and no row is appended.

### When the destination holds a key the source omits

That current row stays current. Absence from the file is not a closure and not a deletion.

Example: the destination holds current `IT-1200000000000`. The source file of items does not contain that `item_id`. The destination row is unchanged.

### Record time of a launch

Record dates are not taken from the comparison. A newly launched row still needs a record start and a record end. Whether those dates are the moment of the import, the values written in the source file, or values given on the invocation is still open. Until that is decided, the conception does not store a launch.

### Tables that are not fully bitemporal

`lista_abreviacoes` has record time and no validity time. `base_legal_tecnica` has validity time and no record time. The comparison rules above assume both clocks. How those two tables enter the same import is still open.

### Quality

- A refused run writes nothing.
- The same file, imported again after a successful launch, finds equal current content and writes nothing further.
- Messages name the changelist, the source path, and the first reason the run stopped.
- The protocol does not change a table other than the named changelist, except when a foreign key of that changelist is missing and the run is refused for that reason.

---

## 6. Macrocomponents

### Changelist choice

Names the destination table, from the flag or from the interactive list. Everything after this point belongs to that one table.

### Source acceptance

Accepts `.csv` or `.xlsx`, refuses any other extension, and presents the source as rows with destination headers.

### Schema validation

Checks the accepted source against the Frictionless schema of the chosen resource. A failure stops the import with the origin of the error.

### Current-row comparison

Keeps only rows whose record end is the sentinel, groups them by business key, tests validity overlap, and compares content without the record dates.

### Launch

Writes the new validities and the recorded differences. It does not remove omitted keys.

---

## 7. Evolution stages

### Stage 1 — one fully bitemporal changelist

The item table can be imported from a schema-valid CSV or workbook, with the comparison and the launches above.

### Stage 2 — the other fully bitemporal changelists

Series, classifications, levels, versions, and variants use the same comparison, each with its own business key.

### Stage 3 — tables with one clock

The legal-base table and the abbreviation list receive a comparison that matches the clocks they actually have.

---

## 8. Assumptions and constraints

### Assumptions

- The destination is the live database of the named changelist, not the seed CSV of that table.
- The source file already uses the destination column names. Header aliases are not part of this conception.
- The record sentinel is `9999-12-31 00:00:00`, and the validity sentinel is `9999-12-31`.
- `docs/assets/seed_item_classificacao.csv` is a faithful picture of item columns, not of a database that already holds closed history. The item seed has no closed record today.
- The level seed is the observed picture of a recorded change: a closed former row, a current shortened validity, and a new current row.

### Constraints

- Comparison ignores every row whose record end is not the sentinel.
- Comparison ignores record start and record end.
- A closed destination row is not rewritten.
- An omitted source key does not close the destination key.
- Validation failure stops the import before any launch.
- The protocol text is English.

---

## 9. Success criteria

- A missing source path, an unsupported extension, or an unknown changelist refuses the run and writes nothing.
- Omitting `--changelist` asks for the changelist and then continues only with a known name.
- A source that fails Frictionless validation refuses the run and reports the column, the row when known, and the failed constraint.
- A new `item_id` in a valid item file becomes a current destination row.
- A current item whose validity overlaps the source and whose compared content differs is recorded as a change; the former current belief remains queryable.
- A current item whose overlapping content is equal is left unchanged.
- A current item absent from the source remains current.
- A destination row whose record end is already closed is not compared and not rewritten.
- A second import of the same unchanged file writes nothing.

---

## 10. Open questions

- Is the destination the live database, as this draft assumes, or still a seed file as in the 2026-11-25 conception?
- Which token does `--changelist` accept: the table name, the Django model, the admin changelist, or the home-page label?
- Which sheet of a workbook is the source table?
- What is the business key of each changelist? For items, is it `item_id`, `receita_cod` within a classification, or `item_ref`?
- Is `item_ref` compared content, or must it stay equal for the same business key?
- When a new validity does not overlap the current validity, does the import close the earlier validity on the day before the new start, or may two current validities of the same key coexist?
- When content differs on an overlapping validity, does the database receive the three-row shape of the level seed, or another bitemporal shape?
- Are the validity dates of a launch taken from the source file, or from flags such as `--valid-init`?
- Are the record dates of a launch the import moment, the source file, or invocation flags?
- Does one invalid or conflicting row refuse the whole file, or only that key?
- Does Frictionless validation also check foreign keys against the live database, and the item code length against the classification?
- How do `base_legal_tecnica` and `lista_abreviacoes` compare, given that each lacks one of the two clocks?
- Must the operator confirm the planned launches before the database is written?
- Is a dry run part of the first useful import?

---

## 11. Worked cases

The destination of cases 1 to 12 is the item table. The business key used in the cases is `item_id`. The current destination row, copied from the seed, is:

| item_id          | item_ref | receita_cod   | receita_nome       | data_vigencia_inicio | data_vigencia_fim | data_registro_inicio | data_registro_fim   |
| ---------------- | -------- | ------------- | ------------------ | -------------------- | ----------------- | -------------------- | ------------------- |
| IT-1000000000000 | 1        | 1000000000000 | Receitas Correntes | 2026-01-01           | 9999-12-31        | 2026-01-01 00:00:00  | 9999-12-31 00:00:00 |

Other compared columns of that seed row are `CLASS-RECEITA-UNIAO-2018`, `matriz` true, description `NULL`, legal base `-`, level `NIVEL-1`, parent `-`, and `item_gerado` false. Unless a case says otherwise, the source row repeats those values.

### Case 1 — the changelist is named

The invocation is `poetry run task import items.csv --changelist item_classificacao`. The run uses the item schema. It does not ask which changelist to use.

### Case 2 — the changelist is omitted

The invocation is `poetry run task import items.csv`. The protocol lists the existing changelists and waits for one name. After a valid choice, the run continues as in case 1.

### Case 3 — the extension is not accepted

The source is `items.xls` or `items.txt`. The run refuses, names the extension, and writes nothing.

### Case 4 — the source is a workbook

The source is `items.xlsx` whose sheet is the item table with the seed headers. Acceptance succeeds if that sheet is the one the protocol reads. Which sheet that is remains open; the case only requires that a workbook can be the source.

### Case 5 — schema validation fails

The source row has `receita_cod` `1000`. The item schema requires eight to thirteen digits. Frictionless refuses the file. The message names `receita_cod` and the failed constraint. No comparison runs.

### Case 6 — a required column is missing

The source has no `receita_nome`. Validation refuses the file. The current destination row stays current.

### Case 7 — the key is new

The source brings `IT-2000000000000`, code `2000000000000`, name `Receitas de Capital`, validity `2026-01-01` to the sentinel. The destination has no current row of that `item_id`. One current row is launched. The seed row of `IT-1000000000000` is unchanged.

### Case 8 — overlapping validity and equal content

The source repeats the destination row of `IT-1000000000000`, including `Receitas Correntes` and validity `2026-01-01` to the sentinel. The validities overlap and the content is equal. Nothing is launched.

### Case 9 — overlapping validity and different content

The source brings `IT-1000000000000` with the same validity and the name `Receitas Correntes da União`. The validities overlap and the name differs. The difference is recorded. The former current name remains queryable as history. The exact rows written stay open, as stated above.

### Case 10 — a closed destination row is ignored

The destination also holds an older row of `IT-1000000000000` whose record end is `2026-06-01 00:00:00`. Comparison does not read that row. Only the current seed-shaped row is compared. The closed row is not rewritten.

### Case 11 — record dates are ignored in the comparison

The source row of `IT-1000000000000` has the same content and the same validity, but `data_registro_inicio` `2026-03-01 00:00:00`. Record dates are not compared content. The case is treated as case 8 if every compared column matches. The record dates that a launch would store remain open.

### Case 12 — the source omits a destination key

The destination also holds current `IT-1100000000000`. The source file contains only `IT-1000000000000`. `IT-1100000000000` stays current.

### Case 13 — two current source rows share a key and overlap

The source has two rows of `IT-1000000000000`, both with record end at the sentinel and both valid from `2026-01-01`. The run refuses that key, or the whole file; which of the two is still open. Nothing is launched for a refused comparison.

### Case 14 — the same file is imported again

After case 7 has launched `IT-2000000000000`, the same source is imported again. The current content is equal. Nothing further is launched.

### Case 15 — a table with one clock

The source is an abbreviation list. Those rows have record dates and no validity dates. The overlap rule of the item cases does not apply as written. The comparison for that changelist remains open.

---

## References

- `docs/assets/seed_item_classificacao.csv` — current item columns and the example keys used above.
- `docs/assets/seed_nivel_hierarquico.csv` — the observed three-row record of a change.
- `docs/assets/seed_lista_abreviacoes.csv` — record time without validity time.
- `docs/assets/seed_base_legal_tecnica.csv` — validity time without record time.
- `datapackage.yaml` and `schemas/` — Frictionless resources and schemas.
- `docs/adr/adr-001_bitemporalidade.md` — the two clocks and the sentinel.
- `_dev/.concep/2026-11-25_import_serie-bitemporal.md` — the earlier vintage-to-seed conception.
- `_dev/.specs/spec_importar.md` — the draft distinction between import and seed load.
