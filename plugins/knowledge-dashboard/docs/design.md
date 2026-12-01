# Design and host contract

## Data flow

```
edition cards ──► kd_cards (schema check, decode) ──► kd_matching precheck (matching Skills + parameter dictionary)
                                                     └► optional model judgment (host models.complete)
              ──► kd_compile ──► tree / companies / products / gaps / changes / meta / report (+ state for the next diff)
              ──► kd_site (static site)  ──► kd_deploy (dry run, or live Cloudflare Pages)
              ──► kd_review (mapping proposals ──► OEP draft and review)
```

`kd_pipeline.build` runs the whole chain without the host, so the worker and `tools/kd.py` produce the same files.

## Compiled files

| File | Content |
| --- | --- |
| `tree.json` | Levels, roots, every node with children, companies (excluded hidden, counted), technologies, requirements, mapped products, gaps and subtree counts; all technologies and requirements with their nodes, ranked mappings, best verdict and gap flag. |
| `companies.json` | Companies with relations, levels, likely requirements (their nodes and lower levels), a suggested product set (best mapping per requirement, grouped by product) and uncovered requirements. |
| `products.json` | Products, product lines with their Skill, every visible mapping (reviewed or computed, with the parameter comparison) and rejected pairs. Unreviewed "none" results are left out. |
| `gaps.json` | Requirements without a full match, with up to three partial candidates. |
| `changes.json` | Differences from the previous compile: companies, requirements, relation status, products, mappings and gaps. |
| `meta.json` | Edition, data date (latest card date), compile time, counts, levels, product lines, Skills, parameter dictionary labels, model statistics, validation totals. |
| `report.json` | Validation errors and warnings (see [cards](cards.md#validation-report)). |

## Mapping precedence

1. A mapping card with `reviewStatus` confirmed or overridden decides the verdict, unless the product's `versionDate` is newer than the mapping's `date` (stale).
2. A rejected, non-stale mapping hides the pair.
3. Otherwise the computed result is shown as "auto precheck" or "model judgment, unreviewed".
4. Full matches and judged partial matches without a current review are proposed for review. A proposed card with the same verdict is not proposed again.

## Host contract

The plugin uses contract 1.1.0 in OEP 1.0.37 and later 1.x releases.

| Need | Manual file | Edition activation |
| --- | --- | --- |
| Start | Page action with `reviewType`, selected file and draft title. | OEP dispatches `knowledge.edition.activated` to the declared worker as `{event: {type, payload}}`. |
| Cards | `sources.read` reads the selected export. | `knowledge.cards.list` pages through the active edition under `knowledge.read`. |
| Review | `reviews.propose` cites the selected `source`. | The worker creates a draft and submits `reviews.propose` with `editionId`, the compared `cardIds` and quotes from those cards. |

Both paths save compiled data with `data.write` and can use `models.complete` via the approved gateway. The declarative settings page saves `settings.json` in the plugin workspace. Deployment defaults to a dry run. Live deployment uses `network.request` to `api.cloudflare.com` with named credentials injected by OEP.

## Limits

- Workspace files are capped at 128 KiB each by the host; larger compiled files are skipped (reported as `tooLarge`) but still deployed.
- Each job can submit one proposal with up to 24 cards and 24,000 bytes. Edition evidence can cite up to 48 cards and occupy up to 1 MiB. Mappings beyond the limit are reported as `deferred`.
- The dashboard embeds all data in `data.js`. It is meant for hundreds of cards, not tens of thousands.
