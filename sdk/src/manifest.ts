// TypeScript types for the oep.plugin/v1 manifest.
// `PluginManifestSource` is what an author writes in manifest.json (no `files`; the packer adds it).
// `PluginManifest` is the normalized form the host parser returns.

export const manifestFormat = 'oep.plugin/v1';
export const pageFormat = 'oep.plugin.page/v1';
export const intakeFormat = 'oep.plugin.intake/v1';

export const locales = ['zh-TW', 'en'] as const;
export const categories = ['knowledge-building', 'workflow-automation', 'channels', 'dashboard', 'tools'] as const;
export const operations = ['data.read', 'data.write', 'worker.run', 'review.submit', 'publish.request', 'progress.emit',
  'knowledge.read', 'credentials.use'] as const;
export const dataScopes = ['none', 'plugin-workspace'] as const;
export const modelBrokers = ['none', 'approved-gateway'] as const;
export const sourceBrokers = ['none', 'approved-sources'] as const;
export const intakeSources = ['telegram', 'web', 'schedule', 'delegation'] as const;
export const intakeKinds = ['url', 'file', 'text'] as const;
export const eventImportance = ['normal', 'important'] as const;
export const handlerKinds = ['owner', 'assistant', 'skill', 'workflow', 'worker'] as const;
export const knowledgeEditionActivated = 'knowledge.edition.activated';
export const componentArrays = ['skills', 'workflows', 'pythonWorkers', 'dataSchemas', 'pages', 'panels', 'reviewTypes', 'collections'] as const;

export type Locale = typeof locales[number];
export type Localized = Record<Locale, string>;
export type Category = typeof categories[number];
export type Operation = typeof operations[number];
export type DataScope = typeof dataScopes[number];
export type ModelBroker = typeof modelBrokers[number];
export type SourceBroker = typeof sourceBrokers[number];
export type IntakeSource = typeof intakeSources[number];
export type IntakeKind = typeof intakeKinds[number];
export type EventImportance = typeof eventImportance[number];

export type EventHandler =
  | { kind: 'owner' }
  | { kind: 'worker'; worker: string }
  | { kind: 'assistant'; assistantId: string }
  | { kind: 'skill'; assistantId: string; skill: string }
  | { kind: 'workflow'; assistantId: string; workflow: string };

export type IntakeSelector =
  | { type: 'telegram'; assistant: string; account?: string }
  | { type: 'delegation'; assistant: string }
  | { type: 'web'; page: string }
  | { type: 'schedule' };

export interface EventDeclaration {
  /** `<plugin id>.<name>` or the host's `knowledge.edition.activated`. */
  type: string;
  description: Localized;
  importance: EventImportance;
  handler: EventHandler;
  /** Exact effect IDs: `files`, `workbook`, `workflow:<sha256>` or `mcp:<sha256>`. Only for assistant, skill and workflow handlers. */
  effects?: string[];
}

export interface Permissions {
  operations: Operation[];
  dataScope: DataScope;
  /** Every declared Python worker ID, once. Non-empty exactly when `worker.run` is requested. */
  workers: string[];
  modelBroker: ModelBroker;
  sourceBroker: SourceBroker;
  intakeSources?: IntakeSource[];
  /** Exact knowledge base IDs or trailing-* prefixes. Omit to allow every active base. */
  knowledgeBases?: string[];
  /** Names provisioned by the owner and injected as OEP_CREDENTIAL_<UPPER_SNAKE_NAME>. */
  credentialNames?: string[];
  /** Exact lowercase HTTPS hostnames for the worker network broker. */
  outboundHosts?: string[];
}

export interface EntryComponent { id: string; version: string; entry: string }
export interface PythonWorker extends EntryComponent {
  dependencies?: { distribution: string; module: string }[];
  /** 1000–600000 ms, default 120000. */
  timeoutMs?: number;
}
export interface ViewComponent extends EntryComponent { titleKey: string; strings: Record<Locale, string> }
export interface ReviewType { id: string; version: string; schema: string }
export interface Collection {
  id: string; version: string; schema: string; uniqueKey: string;
  readScope: 'plugin-workspace'; writeScope: 'plugin-workspace'; requiresReview: boolean;
}
export interface IntakeSetting { key: string; label: Localized; required: boolean; default?: string }
export interface IntakeRuleSource {
  format: typeof intakeFormat;
  id: string;
  description: Localized;
  sources: IntakeSelector[];
  match: {
    kinds: IntakeKind[]; schemes?: string[]; hosts?: string[]; extensions?: string[]; mimeTypes?: string[]; maxBytes?: number;
  };
  handler: { worker: string; pipeline?: 'bi' };
  settings?: IntakeSetting[];
  priority?: number;
  default?: boolean;
}

export interface Components {
  /** Validated only. Import companion Skills through Capabilities → Skill. Leave empty. */
  skills: EntryComponent[];
  /** Validated only. Import companion Workflows through Capabilities → Workflows. Leave empty. */
  workflows: EntryComponent[];
  pythonWorkers: PythonWorker[];
  dataSchemas: EntryComponent[];
  pages: ViewComponent[];
  panels: ViewComponent[];
  reviewTypes: ReviewType[];
  collections: Collection[];
  intake?: IntakeRuleSource[];
}

export interface FileEntry { path: string; size: number; sha256: string }

/** The manifest.json an author writes. The packer adds `files`. */
export interface PluginManifestSource {
  format: typeof manifestFormat;
  id: string;
  version: string;
  name?: Localized;
  publisher: string;
  category?: Category;
  /** SemVer range of OEP releases this package was tested with. */
  oepCompatibility: string;
  events?: EventDeclaration[];
  permissions: Permissions;
  components: Components;
}

/** A packed manifest. */
export interface PackedManifest extends PluginManifestSource { files: FileEntry[] }

/** The normalized manifest returned by the host-parity parser. */
export interface PluginManifest {
  id: string;
  version: string;
  name: Localized;
  category: Category | undefined;
  publisher: string;
  oepCompatibility: string;
  permissions: Permissions;
  components: {
    skills: EntryComponent[];
    workflows: EntryComponent[];
    pythonWorkers: (EntryComponent & { dependencies: { distribution: string; module: string }[]; timeoutMs: number })[];
    dataSchemas: EntryComponent[];
    pages: ViewComponent[];
    panels: ViewComponent[];
    reviewTypes: ReviewType[];
    collections: Collection[];
    intake: (Omit<IntakeRuleSource, 'settings' | 'priority' | 'default'> & {
      settings: { key: string; label: Localized; required: boolean; default: string | undefined }[];
      priority: number; default: boolean;
    })[];
  };
  files: FileEntry[];
  events: EventDeclaration[];
}

/** A page or panel JSON entry (`oep.plugin.page/v1`). */
export interface PageSource {
  format: typeof pageFormat;
  /** Up to 16 message keys. */
  paragraphs: string[];
  /** Pages only. Requires data.read and data.write. */
  settings?: true;
  /** Pages only, up to 8. */
  actions?: { worker: string; labelKey: string; panel?: string; reviewType?: string }[];
}

/** A data schema entry used by `drafts.create` with the knowledge review store. */
export interface KnowledgeSchemaSource {
  /** Up to 100 unique field keys. */
  fields: string[];
}

export interface View {
  id: string;
  title: Localized;
  paragraphs: Localized[];
  settings?: true;
  actions?: { worker: string; label: Localized; panel?: string; reviewType?: string }[];
}
