// Host limits for oep.plugin/v1 packages. Equal to OEP `apps/adapter/src/plugins/zip.ts` and `package.ts`.
export const archiveLimit = 16 * 1024 * 1024;
export const fileLimit = 8 * 1024 * 1024;
export const manifestLimit = 128 * 1024;
export const expandedLimit = 32 * 1024 * 1024;
export const entryLimit = 258;
export const intakeByteLimit = 8 * 1024 * 1024;

/** Runtime limits the host applies to jobs and broker calls (OEP `runtime.ts`, `events.ts`). */
export const runtimeLimits = {
  jobInputBytes: 32_000,
  transportFrameBytes: 256 * 1024,
  callsPerJob: 512,
  sourceBytes: 8 * 1024 * 1024,
  sourcesPerGrant: 16,
  dataFileBytes: 128 * 1024,
  dataWritesPerJob: 32,
  draftsPerJob: 2,
  modelCallsPerJob: 8,
  modelPromptChars: 4_000,
  modelInputBytes: 24_000,
  modelResponseBytes: 24_000,
  proposalBytes: 24_000,
  reviewSourceBytes: 1024 * 1024,
  eventPayloadBytes: 8 * 1024,
  eventNodes: 256,
  eventDepth: 6,
  concurrentJobs: 3,
} as const;
