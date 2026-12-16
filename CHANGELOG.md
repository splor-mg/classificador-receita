# Changelog

All notable changes to this project are documented in this file.
The format is [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Version numbers follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Changed

- `prepare --mode 4` uses a single `--change-name` flag with one or more `ORIGEM:destino` pairs (must include `receita_cod` and `receita_nome`); CSV column order follows pair order; values are copied as text with no `matriz` default or M/D conversion. The old `--code`/`--name`/`--desc`/`--legal-ref`/`--legal-binding`/`--adm-info`/`--status`/`--matriz` flags are removed

### Added

- Title normalization overwrites the named column, and `--compare` keeps that column while writing the reading beside it. A running-text column can be normalized in place, with double quotes replaced by single quotes. A semicolon-separated file is written with commas, and a field that contains a comma is quoted
- `--classificacao` sets every `classificacao_id` cell to the given value. On transform, that value also selects the mask for the level and the parent
- `--matriz` sets every `matriz` cell to `true` or `false` in lowercase
- A row whose parent is absent stays in the formed file with an empty `parent_item_id`, and that row is recorded in `.log/<file>`
- `--gerado`, `--valid-init`, `--valid-end`, `--system-init`, and `--system-end` fill the generated flag, the validity dates, and the record dates. An empty validity end becomes `9999-12-31`. The formed file keeps `data_registro_inicio` and `data_registro_fim`
- Normalize reads a Windows-1252 file and writes UTF-8. A path with no other argument does that check and also rewrites a semicolon-separated file with commas
- Normalize sorts rows by `receita_cod` ascending when that column is present, including on a path-only run
- A repeated revenue code stays in the formed file. The parent id is the item id of the first row with that code
- `prepare --mode 1` reads an occasional classification workbook and writes `receita_cod`, `receita_nome`, `matriz`, and `receita_descricao` as UTF-8 CSV in `_dev/.archive`, with rows ordered by `receita_cod`
- `prepare --mode 2` builds the 13-digit code and also writes the legal base, the legal destination, and the managerial notes
- `prepare --mode 3` collapses orphan description rows into the previous item's `receita_descricao` and writes `receita_cod`, `receita_nome`, `matriz` as `true`, and `receita_descricao` as UTF-8 CSV in `_dev/.archive`
- `prepare --mode 4` remaps workbook columns through `--change-name` `ORIGEM:destino` pairs (must include `receita_cod` and `receita_nome`), keeps pair order in the CSV, and writes UTF-8 CSV in `_dev/.archive`
- `--complete-zeros` strips dots from `receita_cod` and right-pads with zeros to the mask width; without the flag, a shorter code still refuses and the message points to that option
- `--status` accepts a temporary `status` column (requires `--valid-init`): matching rows get an empty validity start and end on the day before `--valid-init`; other rows keep the validity flags; the column is dropped from the formed file. The run refuses when the flag and the column do not go together
- The home page is public and shares one header with every future page. A visitor sees Sign in, and a staff user sees the management area and links to each maintenance list
- `/gestao/` opens the Django admin, passing through the admin login when no one is signed in, and the admin shows the classifier name in its header
- Clicking any of the eight home navigation cards reveals its justified conceptual description below the cards (one at a time, hidden on initial load) with an "Ir para tabela" link to the corresponding changelist (or `/gestao/` for non-staff users)

### Fixed

- Title case keeps a connective-shaped abbreviation, such as `DA`, in the casing from the abbreviation list when that token sits between dashes, and still lowercases the same word elsewhere
- The fixed connective list includes `que`, so title case writes it in lowercase and name compaction drops it
- Text normalization keeps a semicolon inside the last column and still replaces the double quotes there, reading each physical line when a quoted row would otherwise lose the column
- The text column is written between one pair of quotes around that column, while spaces beside a replaced quote stay where they were

## [0.2.0-rc.3] - 2026-11-26

### Added

- An item CSV can be shaped to the schema in place, with the item id, level, and parent taken from the open mask of its classification

### Fixed

- The Vigência search on the series, classification, level, and item lists keeps the chosen year and applies that window, so codes outside it and inactive records stay out of the result

## [0.2.0-rc.1] - 2026-11-17

### Added

- One meaning of "valid for this window", shared by an inquiry and by the series, classification, level, and item lists
- A Vigência search on those four lists that shows the assumed validity, version, and record day before the filter runs
- A refusal when the day does not exist or when a validity date and a registered version are combined, and a notice when a period is reordered earlier-to-later

