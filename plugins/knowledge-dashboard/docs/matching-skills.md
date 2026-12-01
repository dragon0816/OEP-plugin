# Matching Skills

Each product line has one matching Skill: `payload/matching-skills/<product-line>/SKILL.md`. Adding a product line means adding a folder; the plugin code does not change. Check a new folder with:

```powershell
python -B plugins/knowledge-dashboard/tools/kd.py validate-skills
```

## Frontmatter (machine-readable)

```yaml
---
name: scope-like                 # equals the folder name
description: Matching rules for the fictional oscilloscope-like line.
productLine: scope-like          # equals the folder name and the product cards' productLine
version: "1.0.0"
productTypes: [instrument, option, solution]   # optional; default all four types
parameters:
  - requirement: bandwidth       # parameter name from payload/parameters.json
    spec: analog_bandwidth       # the product card's spec field; default = requirement
    unit: MHz                    # both sides are converted to this unit
    rule: ">="                   # >=, <=, range-contains, includes, equals (quote >= and <=)
    margin: 1.25                 # headroom factor for a full match (1 to 10, default 1)
    partialFloor: 1.0            # optional, above 0 and at most 1 (default 1)
judgment:
  model: optional                # optional or off
  maxCases: 24                   # cases per compile sent to the model for this line
---
```

The frontmatter is a YAML subset: indentation, `- ` lists, `[a, b]` lists, quoted or plain values, numbers, `true`/`false`/`null`, `|` and `>` text blocks and `#` comments. Flow mappings (`{...}`) and tabs are rejected.

## Rules per parameter

| Rule | Full | Partial | None |
| --- | --- | --- | --- |
| `>=` | spec ≥ margin × required minimum | spec ≥ partialFloor × required minimum | below that |
| `<=` | spec ≤ required maximum ÷ margin | spec ≤ required maximum ÷ partialFloor | above that |
| `range-contains` | spec range covers the required range widened by (margin − 1) | covers the range (shrunk by partialFloor), or covers at least 50 % of it | covers less than 50 % |
| `includes` | spec lists every required item (case-insensitive) | some items | none |
| `equals` | same value (numbers after unit conversion) | – | different |

A parameter is **missing** when the product has no value for it or a unit cannot be converted.

## Verdict per requirement × product

1. Only products of the Skill's product line and listed types are compared. A product with none of the compared specs is skipped.
2. Any parameter **none** → none. Every parameter **full** → full. Otherwise partial.
3. Requirement parameters the Skill does not map (for example a voltage range for a scope-like instrument) cap the verdict at partial: another product line is needed. These show as "needs another product line" in the basis.
4. Cases with a partial or missing parameter go to the model when the host grants the model broker and `judgment.model` is `optional`. The model reads the Skill body and may answer full, partial or none with a reason. It can never upgrade a case that needs another product line to full, and it never sees deterministic cases.
5. Every computed result is a proposal. Full matches and judged partial matches are proposed to OEP review; reviewed mapping cards win in later compiles until the product card changes.

## Body (guidance for the model)

Write the guidance the model needs when the numbers alone do not settle a case: which shortfalls are acceptable, which are safety limits, what to do with missing data, how options relate to base products. Keep it under about 3,500 characters; the host limits a prompt to 4,000 characters.
