# Payment tools checked by default

| Package | Tool as Codex names it | URL argument | Read in |
| --- | --- | --- | --- |
| `@cryptoapis-io/mcp-x402-pay` 0.6.1 | `mcp__<server>__x402_pay` | `url` | package/dist/tools/x402-pay/schema.js:14 |
| `@cryptoapis-io/mcp-x402-pay` 0.6.1 | `mcp__<server>__x402_pay_tool` | none: it starts another MCP server | package/dist/tools/x402-pay-tool/index.js |
| `agent402-mcp` 0.23.10 | `mcp__<server>__pay_fetch` (`pay.fetch`) | `url` | package/index.d.ts |
| Codex CLI 0.180.0 | `Bash` (the `exec_command` tool) | read from `command` | codex-rs/core/src/tools/handlers/unified_exec/exec_command.rs:415 |

`x402_discover` from the first package only lists sellers, so it is not checked.

# Codex behavior this plugin relies on

| Behavior | Read in |
| --- | --- |
| Hooks see `exec_command` as `Bash` with `{ "command": ... }` | codex-rs/core/src/tools/hook_names.rs |
| No hook runs for `write_stdin` | codex-rs/core/src/tools/handlers/unified_exec/write_stdin.rs:150 |
| Hooks get the environment Codex started with | codex-rs/hooks/src/engine/command_runner.rs |
| `$CODEX_HOME/.env` is read once at startup | codex-rs/arg0/src/lib.rs:318 |
| `onFailure: "block"` stops the call when the hook fails | codex-rs/hooks/src/events/common.rs:75 |

# vet402 API

`GET /api/v1/resolve`, `GET /api/v1/resources/<id>/decision`, `GET /api/v1/find`
