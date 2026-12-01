# Permissions and the host RPC surface

`permissions` needs five fields and can add `intakeSources`. OEP checks the owner's page grant, the package digest, the enabled installation and the job for every call. A declaration grants only what the host implements. The owner sees the permissions when installing and again when an update adds one.

| Field | Values | Scope |
| --- | --- | --- |
| `operations` | Unique subset of `data.read`, `data.write`, `worker.run`, `review.submit`, `publish.request`, `progress.emit` | `worker.run` exactly when `workers` is not empty. Review types need `review.submit`. Collections need both data operations. |
| `dataScope` | `none`, `plugin-workspace` | Data operations need `plugin-workspace`. Files live under the plugin ID. |
| `workers` | Every declared Python worker ID, once | |
| `modelBroker` | `none`, `approved-gateway` | A worker can ask the configured OEP Gateway for a bounded completion. |
| `sourceBroker` | `none`, `approved-sources` | Owner-selected files, approved references and links. Source IDs are scoped to the grant and job. |
| `intakeSources` | Subset of `telegram`, `web`, `schedule`, `delegation` | Only for intake rules. |

The typed method list is `sdk/src/rpc.ts` (`HostMethods`, `hostMethods`). Summary:

| Caller | Method | Needs |
| --- | --- | --- |
| Page | `components.list`, `jobs.start`, `jobs.status`, `jobs.cancel` | `jobs.start` needs a listed worker; input ≤ 32,000 bytes; ≤ 16 sources |
| Page | `sources.reference`, `sources.url` | `approved-sources` |
| Page | `publish.request` | `publish.request` and `review.submit`; returns the review status and route, never publishes |
| Page and worker | `sources.list`, `sources.read` | `approved-sources`; a selected source |
| Page and worker | `data.read`, `data.write` | the operation and `plugin-workspace`; relative path, ≤ 128 KiB, ≤ 32 writes per job |
| Page and worker | `drafts.create`, `reviews.status` | `review.submit`; a declared review type or a review this plugin proposed |
| Worker | `progress.emit` | `progress.emit`; integer, not decreasing, ≤ 99 |
| Worker | `models.complete` | `approved-gateway`; prompt ≤ 4,000 characters, input and response ≤ 24,000 bytes, ≤ 8 per job |
| Worker | `reviews.propose` | `review.submit`; an owned draft and a selected source; one per job, ≤ 24,000 bytes |
| Worker | `event.post` | a declared event type; JSON object ≤ 8 KiB |

Errors are fixed codes such as `runtime-forbidden`, `runtime-input`, `runtime-busy`, `event-undeclared`, `event-rate` and `proposal-evidence` (`hostErrors` in `rpc.ts`). A worker sees them as `BrokerError` messages. Unknown methods fail. There is no generic collection API, network access, secret retrieval, database access, automatic publishing or Skill/Workflow dispatch.

Default every broker and the data scope to `none`. Ask only for what a visible action needs, keep secrets out of prompts, payloads and fixtures, and let the owner publish after reviewing the evidence.
