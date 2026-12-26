import {
  ApprovalLedger,
  decide,
  extractFromTool,
  extractPayments,
  unreadableUrlRecord,
  type ToolUrlMap,
  type Vet402Record,
} from "./vendor/guard-core/index.js"
import { lookup } from "./client.ts"
import { allowedSellers, extraGuardTools } from "./config.ts"

/** Codex reports its `exec_command` tool to hooks as `Bash`, with `{ command }` as input. */
export const SHELL_TOOL = "Bash"

/** Payment MCP tools, as Codex names them (`mcp__<server>__<tool>`). See SOURCES.md. */
export const DEFAULT_GUARD_TOOLS = ["mcp__*__x402_pay", "mcp__*__x402_pay_tool", "mcp__*__pay_fetch"]

const URL_TOOL_MAP: ToolUrlMap = {
  "*": ["url", "uri", "endpoint", "href", "target", "resource", "link"],
}

export type CodexHookInput = { tool_name?: string; tool_input?: unknown }
export type HookDecision = { kind: "pass" } | { kind: "block"; message: string }

type Payment = { url: string | null; method: string }

const HOW_TO_ALLOW =
  "Codex hooks cannot ask for approval, so the payment was not made. To allow a seller, the user adds its " +
  "method and URL to VET402_CODEX_ALLOW in $CODEX_HOME/.env and restarts Codex."
const TOO_LATE =
  "vet402 did not answer in time to rule out a BLOCK, so VET402_CODEX_ALLOW does not count for this payment. " +
  "The payment was not made. Try again in a few seconds."
const WRITE_THE_URL = "vet402 can only check a seller whose full URL is written in the call itself."

function matches(toolName: string, pattern: string): boolean {
  const escaped = pattern.replace(/[.+?^${}()|[\]\\]/g, "\\$&").replace(/\*/g, ".*")
  return new RegExp(`^${escaped}$`, "i").test(toolName)
}

/** vet402 may still have a BLOCK for this seller: it did not answer before the timeout. */
const isLate = (record: Vet402Record): boolean =>
  record.status === "unavailable" && /before the timeout/.test(record.why ?? "")

/** Two tools whose names differ only in signs (`pay.fetch`, `pay_fetch`) get a hash from Codex: `pay_fetch_619d2e3a7f5e`. */
export function isGuarded(toolName: string): boolean {
  const names = [toolName, toolName.replace(/_[0-9a-f]{12}$/, "")]
  return [...DEFAULT_GUARD_TOOLS, ...extraGuardTools()].some((pattern) => names.some((name) => matches(name, pattern)))
}

/** The payments one tool call would make. Throws when a shell command cannot be read. */
function paymentsOf(toolName: string, args: Record<string, unknown>): Payment[] {
  if (toolName === SHELL_TOOL) {
    if (typeof args.command !== "string") throw new Error("no command")
    return extractPayments(args.command).map(({ url, method }) => ({ url, method }))
  }
  if (!isGuarded(toolName)) return []
  return [extractFromTool(toolName, args, URL_TOOL_MAP) ?? { url: null, method: "GET" }]
}

/** Core gate used by the PreToolUse hook and the unit tests. */
export async function evaluateBeforeTool(toolName: string, input: unknown): Promise<HookDecision> {
  const args =
    typeof input === "object" && input !== null && !Array.isArray(input)
      ? (input as Record<string, unknown>)
      : {}
  let payments: Payment[]
  try {
    payments = paymentsOf(toolName, args)
  } catch {
    return { kind: "block", message: "vet402 could not read this shell command, so it was stopped." }
  }

  const sellers = new Map(payments.map((payment) => [`${payment.method} ${payment.url}`, payment]))
  const records: Vet402Record[] = await Promise.all(
    [...sellers.values()].map(({ url, method }) =>
      url === null ? unreadableUrlRecord(method) : lookup(url, method),
    ),
  )

  const ledger = new ApprovalLedger()
  for (const seller of allowedSellers()) ledger.remember(seller.url, seller.method)
  // BLOCK removes the seller from the ledger, so the user's list never lets a BLOCK through.
  for (const record of records) ledger.syncRecord(record)
  const allowed = (record: Vet402Record): boolean => ledger.isApproved(record.url, record.method)
  const open = records.filter((record) => isLate(record) || !allowed(record))

  const result = decide(open, { canAsk: true, unknownPolicy: "ask" }, open.map((record) => record.method))
  if (result.outcome === "allow") return { kind: "pass" }
  if (result.outcome === "block") return { kind: "block", message: result.message }
  const message = result.message.replaceAll(" Refusing pays nothing.", "")
  const hints = [
    ...(open.some((record) => !record.url) ? [WRITE_THE_URL] : []),
    ...(open.some(isLate) ? [TOO_LATE] : []),
    ...(open.every(allowed) ? [] : [HOW_TO_ALLOW]),
  ]
  return { kind: "block", message: [message, ...hints].join(" ") }
}

export async function runPreToolUse(input: CodexHookInput): Promise<Record<string, unknown>> {
  if (typeof input?.tool_name !== "string") throw new Error("no tool name")
  const decision = await evaluateBeforeTool(input.tool_name, input.tool_input)
  if (decision.kind === "pass") return { continue: true }
  return {
    hookSpecificOutput: {
      hookEventName: "PreToolUse",
      permissionDecision: "deny",
      permissionDecisionReason: decision.message,
    },
  }
}
