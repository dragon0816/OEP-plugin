# Dashboard cards

The plugin reads seven card types from a knowledge edition. Schemas: `payload/schemas/<type>.schema.json`.

## How OEP cards are recognized

OEP stores a card as `{id, type, key, title, version, fields}`. A card is a dashboard card when `type` (or `fields.cardType`) is one of the types below, optionally prefixed with `dashboard.` or `kd.`. Other cards are ignored and counted in the report.

- **ID:** `fields.id`, else the card `key`, else the OEP card ID. Use stable lowercase IDs (`co-voltaris`, `req-sic-dpt`); relations and mappings refer to them.
- **Name:** `fields.name`, else the card title.
- **Text values:** fields that arrive as text from the review store are decoded to the schema's type, so `specs` can be a JSON list in text form and `order` can be `"2"`.
- **Localized text:** `name`, `description` and `note` accept plain text or `{"en": "...", "zh-TW": "..."}`.

## Types

| Type | Required fields | Optional fields |
| --- | --- | --- |
| `architecture-node` | `id`, `name`, `level` | `parent` (absent or null for an application root), `description`, `order`, `date` |
| `company` | `id`, `name` | `aliases`, `website`, `region`, `description`, `date` |
| `relation` | `id`, `company`, `node`, `status` (`inferred`, `confirmed`, `excluded`), `source`, `date` | `note` |
| `technology` | `id`, `name`, `nodes` (architecture node IDs) | `description`, `date` |
| `requirement` | `id`, `technology`, `name`, `parameters`, `source`, `date` | `standard` |
| `product` | `id`, `type` (`instrument`, `option`, `software`, `solution`), `name`, `productLine`, `specs`, `source`, `versionDate` | `baseProducts` (for options) |
| `mapping` | `id`, `requirement`, `product`, `verdict` (`full`, `partial`, `none`), `basis`, `reviewStatus` (`proposed`, `confirmed`, `overridden`, `rejected`), `date` | `reason`, `judgedBy` |

`source` is `{"title": "...", "url": "https://example.invalid/briefs/racks", "locator": "p. 4"}`; only `title` is required. Dates are `YYYY-MM-DD`.

## Parameters and specs

Requirement `parameters` and product `specs` share one shape: `{"parameter", "value" | "min" / "max" | "values", "unit", "condition"}`.

- A requirement uses parameter names from `payload/parameters.json`. `min` is the lowest acceptable value (for `>=` rules), `max` the highest (for `<=` rules), `min` and `max` together a range the product must cover, `values` a list of items it must support.
- A product uses its own spec field names (for example `analog_bandwidth`). The product line's matching Skill maps requirement parameters to these fields.
- Units must belong to the parameter's dimension (`MHz`/`GHz` for bandwidth, `ns`/`ps` for rise time, …). Aliases such as `GSa/s` and `µs` are accepted. Unknown or mismatched units are reported as `unmatched-unit`.

## Validation report

`report.json` lists errors (the edition is not fit for a live deploy) and warnings:

| Code | Level | Meaning |
| --- | --- | --- |
| `schema` | error | A field is missing, has the wrong type or an unknown name. |
| `missing-id`, `duplicate-id` | error | A card has no ID, or two cards of one type share an ID. |
| `missing-reference` | error / warning | A relation, requirement, mapping or node points to an ID that does not exist (warning for technology nodes and base products). |
| `no-root` | error | No architecture node without a parent. |
| `orphan-node` | warning | A node is not under any application root (missing parent or a cycle). |
| `unknown-parameter`, `unmatched-unit` | warning | A parameter is not in the dictionary, or a unit does not fit it. |
| `stale-data` | warning | A relation, requirement or product is older than `staleAfterDays` (365). |
| `stale-mapping` | warning | The product card changed after its mapping was reviewed; the match is recomputed and proposed again. |
| `unknown-product-line` | warning | No matching Skill for a product's `productLine`. |
| `skill` | error | A matching Skill folder is invalid. |

## Edition export file

For the manual path the page reads a file shaped like the samples:

```json
{ "format": "kd.edition-export/v1",
  "edition": { "knowledgeBaseId": "...", "name": "...", "type": "wiki", "editionId": "...", "kind": "publication", "createdAt": "...", "cardCount": 79 },
  "cards": [ { "id": "card-0001", "type": "company", "key": "co-voltaris", "title": "Voltaris Power", "version": "1", "fields": { "name": "Voltaris Power" } } ] }
```
