/** vet402 HTTP client for Codex: thin wrapper around the bundled guard-core. */
import {
  check,
  clearCache,
  configureClient as configureCore,
  find,
  resetClientForTests,
  type FindSellersResult,
  type Vet402Record,
} from "./vendor/guard-core/index.js"
import { apiBase, apiKey } from "./config.ts"

export const VERSION = "0.1.2"

let configured = false

export function configureClient(options: { api?: string; timeoutS?: number } = {}): void {
  // Codex gives each plugin hook its own data directory. guard-core stores BLOCK answers only.
  const dataDir = process.env.PLUGIN_DATA
  configureCore({
    api: options.api ?? apiBase(),
    apiKey: apiKey(),
    timeoutMs: (options.timeoutS ?? 6) * 1000,
    userAgent: `vet402-codex/${VERSION}`,
    cacheDir: dataDir ? `${dataDir}/block-cache` : undefined,
  })
  configured = true
}

export function resetClientConfig(): void {
  resetClientForTests()
  configured = false
}

export function clearLookupCache(): void {
  clearCache()
}

export async function lookup(url: string, method = "GET"): Promise<Vet402Record> {
  if (!configured) configureClient()
  return check(url, method)
}

export async function findSellers(query: string): Promise<FindSellersResult> {
  if (!configured) configureClient()
  return find(query)
}
