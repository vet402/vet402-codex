import { bareUrl } from "./vendor/guard-core/index.js"

/**
 * Settings come from the environment Codex was started with (the shell or $CODEX_HOME/.env).
 * Codex reads both once at startup. The hook itself runs in the user's shell, and zsh reads ~/.zshenv
 * first, so a command that can write to the home folder can still change them (see the README).
 */
const read = (name: string): string => (process.env[name] ?? "").trim()

export const apiBase = (): string => read("VET402_CODEX_API") || "https://vet402.com"
export const apiKey = (): string | undefined => read("VET402_CODEX_API_KEY") || undefined
export const extraGuardTools = (): string[] =>
  read("VET402_CODEX_GUARD_TOOLS").split(/[\s,]+/).filter(Boolean)

/** `GET https://a.example/x POST https://b.example/y`. A URL without a method means GET. */
export function allowedSellers(): Array<{ url: string; method: string }> {
  const rows: Array<{ url: string; method: string }> = []
  let method = "GET"
  for (const token of read("VET402_CODEX_ALLOW").split(/\s+/)) {
    if (/^[A-Za-z]{1,10}$/.test(token)) {
      method = token.toUpperCase()
      continue
    }
    if (/^https?:\/\//i.test(token) && URL.canParse(token)) rows.push({ url: bareUrl(token), method })
    method = "GET"
  }
  return rows
}
