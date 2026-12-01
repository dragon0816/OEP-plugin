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

### Today (oep.plugin/v1, contract 1.0.x)

| Need | How |
| --- | --- |
| Start | Page action with `reviewType`, so OEP creates a draft and runs the worker with the selected file. |
| Cards | The owner selects an edition export file; the worker reads it with `sources.read`. |
| Storage | `data.write` to the plugin workspace (`compiled/*.json`, `compiled/state.json`). |
| Model | `models.complete` through the approved gateway, at most 6 calls per compile (host limit 8). |
| Review | `reviews.propose` with mapping cards; every field quotes the export file (the compared card IDs). |
| Deploy | Dry run only. |

### Next (requires OEP host contract ≥ 1.1.0, proposed)

Listed in `host-contract.next.json` and implemented behind `payload/kd_host.py`:

- **Event** `knowledge.edition.activated` with `{knowledgeBaseId, name, type, editionId, kind, createdAt, cardCount}`; the host starts the declared worker with `{"event": {"type", "payload"}}`.
- **RPC** `knowledge.editions.list` → `{editions: [...]}` and `knowledge.cards.list {editionId, limit, cursor?}` → `{cards, nextCursor}`, both under a new operation `knowledge.read`.
- **Credentials** `credentials.use`: the owner grants named credentials; the host injects each as `OEP_CREDENTIAL_<NAME>` (upper case, hyphens as underscores) into the worker environment only.
- **Outbound hosts** declared in the manifest (`api.cloudflare.com`); everything else stays blocked.
- **Review evidence** for event runs: the host must accept an edition (or its cards) as the evidence source for `reviews.propose`. Until then event runs store proposals in `proposals/pending.json` and post `community.knowledge-dashboard.mappings-pending`.
- **Settings**: a way for the owner to edit `config/dashboard.json` (or plugin settings) from OEP.

When the host change lands, adjust the constants and readers in `kd_host.py` if names differ, move the permissions from `host-contract.next.json` into `manifest.json`, raise `oepCompatibility` to the first OEP release with the contract, and update the SDK (`sdk/src/manifest.ts`, the schema, `rpc.ts`) as described in `docs/host-compatibility.md`.

## Limits

- Workspace files are capped at 128 KiB each by the host; larger compiled files are skipped (reported as `tooLarge`) but still deployed.
- A proposal is capped at 24,000 bytes and one per job; extra mappings are reported as `deferred` and proposed by the next compile.
- The dashboard embeds all data in `data.js`. It is meant for hundreds of cards, not tens of thousands.
