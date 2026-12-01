// The generic host RPC surface of oep.plugin/v1 (OEP `apps/adapter/src/plugins/runtime.ts`).
// Page host calls go to POST /api/plugins/<id>/runtime with {method, params} and the page grant header.
// Worker calls go through `oep_plugin.call(rpc_method, /, **params)` over the worker's scoped JSON-RPC 2.0 channel.
// `bi.*`, `intake.*` and OCR methods are host-internal and not part of this contract.
import type { knowledgeEditionActivated, Operation } from './manifest.ts';

export type Caller = 'page' | 'worker';
export type JobState = 'starting' | 'running' | 'succeeded' | 'failed' | 'cancelled' | 'timed-out';

/** A job update, also sent as Server-Sent Events from GET /api/plugins/<id>/runtime/events/<job id>. */
export interface JobUpdate {
  id: string;
  state: JobState;
  /** 0–100. Workers report 0–99; the host sets 100 on success. */
  percent: number;
  /** A fixed error code when state is `failed`. */
  error?: string;
  /** The JSON value the worker's `run` returned. */
  result?: unknown;
  /** Review ID when a queued `reviews.propose` was staged after success. */
  review?: string;
}

export interface SourceInfo { id: string; name: string; sha256: string; confidential: boolean; size: number; mime?: string }
export interface Draft { id: string; title: string; reviewType: string }
export interface ReviewStatus { status: string; vault?: string; reviewType: string; [key: string]: unknown }

export interface KnowledgeEdition {
  knowledgeBaseId: string;
  name: string;
  type: 'bi' | 'rag';
  /** Opaque ID of the active installation of this edition. */
  editionId: string;
  kind: 'published' | 'local' | 'imported';
  createdAt: string;
  cardCount: number;
}

export interface PluginEventInput<T extends string = string, P = Record<string, unknown>> {
  event: { type: T; payload: P };
}

export type KnowledgeEditionActivatedInput = PluginEventInput<typeof knowledgeEditionActivated, KnowledgeEdition>;

export interface PublishedKnowledgeCard {
  id: string;
  type: string;
  key: string;
  title: string;
  version: string;
  schema: { id: string; version: string };
  fields: Record<string, unknown>;
  fieldStates?: Record<string, unknown>;
  citations: { id: string; sourceId: string; locator: string; sha256: string }[];
  sources: { id: string; ref: string; version: string; sha256?: string }[];
  reviewStatus: 'approved' | 'published';
  dates: { editionCreatedAt: string; createdAt?: string; updatedAt?: string; reviewedAt?: string; date?: string };
}

export type ReviewEvidence =
  | { source: string; editionId?: never; cardIds?: never }
  | { source?: never; editionId: string; cardIds: string[] };

/** Request and response types for each generic method. */
export interface HostMethods {
  'components.list': {
    params: Record<string, never>;
    result: { panels: string[]; reviewTypes: { id: string; version: string; schema: string }[]; collections: unknown[]; workers: string[] };
  };
  'jobs.start': { params: { worker: string; sources?: string[]; input?: unknown }; result: JobUpdate };
  'jobs.status': { params: { id: string }; result: JobUpdate };
  'jobs.cancel': { params: { id: string }; result: JobUpdate };
  'sources.list': { params: Record<string, never>; result: SourceInfo[] };
  'sources.read': { params: { id: string }; result: SourceInfo & { base64: string } };
  'sources.reference': { params: { session: string; source: string; sha256: string }; result: SourceInfo };
  'sources.url': { params: { url: string }; result: SourceInfo };
  'data.read': { params: { path: string }; result: { base64: string } };
  'data.write': { params: { path: string; base64: string }; result: { bytes: number; sha256: string } };
  'progress.emit': { params: { percent: number }; result: null };
  'models.complete': { params: { prompt: string; input?: unknown }; result: { content: string } };
  'drafts.create': { params: { reviewType: string; title: string }; result: Draft };
  'reviews.propose': { params: { draft: string; proposal: KnowledgeProposal } & ReviewEvidence; result: { queued: true } };
  'reviews.status': { params: { id: string }; result: ReviewStatus };
  'publish.request': { params: { id: string }; result: { status: ReviewStatus; route: '#review' } };
  'event.post': { params: { type: string; payload: Record<string, unknown> }; result: { id: string; state: 'pending' | 'skipped' } };
  'knowledge.editions.list': { params: Record<string, never>; result: { editions: KnowledgeEdition[] } };
  'knowledge.cards.list': {
    params: { editionId: string; limit?: number; cursor?: string };
    result: { cards: PublishedKnowledgeCard[]; nextCursor: string | null };
  };
  'network.request': {
    params: {
      url: string;
      method?: 'GET' | 'HEAD' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';
      headers?: Record<string, string>;
      bodyBase64?: string;
    };
    result: { status: number; contentType: string | null; bodyBase64: string };
  };
  'settings.read': { params: Record<string, never>; result: { settings: Record<string, unknown> } };
  'settings.write': { params: { settings: Record<string, unknown> }; result: { settings: Record<string, unknown> } };
}

export type HostMethod = keyof HostMethods;
export type HostParams<M extends HostMethod> = HostMethods[M]['params'];
export type HostResult<M extends HostMethod> = HostMethods[M]['result'];

/** One proposed knowledge card. Each field value needs a verbatim quote from the selected source. */
export interface KnowledgeCard { title: string; fields: Record<string, { value: string; quote: string }> }
/** A single card, or several cards for a draft that has never been published. */
export type KnowledgeProposal = KnowledgeCard | { cards: KnowledgeCard[] };

export interface MethodRule {
  callers: readonly Caller[];
  /** The manifest operation the method needs, if any. */
  operation?: Operation;
  /** Other manifest requirements, in words. */
  requires?: string;
  limits?: string;
}

/** Who can call each method and what the manifest must grant. */
export const hostMethods: Record<HostMethod, MethodRule> = {
  'components.list': { callers: ['page'] },
  'jobs.start': { callers: ['page'], requires: 'a declared worker in permissions.workers; selected source IDs from this page grant',
    limits: 'input ≤ 32,000 bytes of JSON; ≤ 16 sources; ≤ 3 active jobs on the host and one per plugin' },
  'jobs.status': { callers: ['page'] },
  'jobs.cancel': { callers: ['page'] },
  'sources.list': { callers: ['page', 'worker'], requires: 'sourceBroker "approved-sources"' },
  'sources.read': { callers: ['page', 'worker'], requires: 'sourceBroker "approved-sources"; a source selected for this job or grant' },
  'sources.reference': { callers: ['page'], requires: 'sourceBroker "approved-sources"' },
  'sources.url': { callers: ['page'], requires: 'sourceBroker "approved-sources"', limits: 'host-approved link, 8 s timeout' },
  'data.read': { callers: ['page', 'worker'], operation: 'data.read', requires: 'dataScope "plugin-workspace"',
    limits: 'relative path ≤ 200 characters; file ≤ 128 KiB' },
  'data.write': { callers: ['page', 'worker'], operation: 'data.write', requires: 'dataScope "plugin-workspace"',
    limits: 'file ≤ 128 KiB; ≤ 32 writes per job' },
  'progress.emit': { callers: ['worker'], operation: 'progress.emit', limits: 'integer, not lower than the last value, ≤ 99' },
  'models.complete': { callers: ['worker'], requires: 'modelBroker "approved-gateway"',
    limits: 'prompt ≤ 4,000 characters; input ≤ 24,000 bytes; response ≤ 24,000 bytes; ≤ 8 calls per job' },
  'drafts.create': { callers: ['page', 'worker'], operation: 'review.submit', requires: 'a declared review type',
    limits: 'title ≤ 100 characters; ≤ 2 drafts per job' },
  'reviews.propose': { callers: ['worker'], operation: 'review.submit',
    requires: 'a draft this plugin created and either a job source or knowledge.read for active edition evidence',
    limits: 'proposal ≤ 24,000 bytes and 24 proposed cards; one per job; 1–48 unique edition evidence card IDs, ≤ 1 MiB evidence' },
  'reviews.status': { callers: ['page', 'worker'], operation: 'review.submit', requires: 'a review this plugin proposed' },
  'publish.request': { callers: ['page'], operation: 'publish.request', requires: 'review.submit for the status check' },
  'event.post': { callers: ['worker'], requires: 'a custom event type declared in manifest events',
    limits: 'JSON object ≤ 8 KiB, ≤ 256 nodes, depth ≤ 6; default 10 per rolling minute' },
  'knowledge.editions.list': { callers: ['page', 'worker'], operation: 'knowledge.read',
    requires: 'active editions matching permissions.knowledgeBases when declared' },
  'knowledge.cards.list': { callers: ['page', 'worker'], operation: 'knowledge.read',
    requires: 'an active edition matching permissions.knowledgeBases when declared',
    limits: '1–500 cards per page, default 50; 4 MiB per page, or one card up to 16 MiB' },
  'network.request': { callers: ['worker'], requires: 'an exact HTTPS hostname in permissions.outboundHosts',
    limits: '15 s; request body ≤ 8 MiB; response body ≤ 512 KiB; no redirects' },
  'settings.read': { callers: ['page'], operation: 'data.read', requires: 'a page with settings: true' },
  'settings.write': { callers: ['page'], operation: 'data.write', requires: 'a page with settings: true',
    limits: 'JSON object ≤ 128 KiB; recognizable secrets are rejected' },
};

/** Fixed error codes the host returns (HTTP status for page calls; BrokerError message for workers). */
export const hostErrors = {
  'runtime-forbidden': 403,
  'runtime-input': 400,
  'runtime-busy': 409,
  'model-unavailable': 422,
  'proposal-evidence': 422,
  'event-undeclared': 403,
  'event-input': 400,
  'event-rate': 429,
  'invalid-package': 400,
  'digest-mismatch': 400,
  'compatibility-consent': 409,
  'migration-unsupported': 409,
  'integrity-failed': 409,
  'python-dependencies': 422,
} as const;

/** Helpers the host injects into a worker as the `oep_plugin` Python module. */
export const workerHelpers = {
  call: 'call(rpc_method, /, **params) -> result; raises BrokerError(code)',
  progress: 'progress(percent) -> progress.emit',
  read_source: 'read_source(id) -> bytes (sources.read)',
  read_data: 'read_data(path) -> bytes (data.read)',
  write_data: 'write_data(path, data: bytes) -> data.write',
  post_event: 'post_event(event_type, payload: dict) -> event.post',
} as const;
