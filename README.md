# vet402 for OpenAI Codex CLI

Stop Codex before it pays an x402 or MPP seller that took money and delivered nothing. vet402 buys from sellers and publishes the results. This plugin reads them before a payment runs.

## Install

With Node 22.6 or later:

```bash
codex plugin marketplace add vet402/vet402-codex && codex plugin add vet402@vet402
```

**Then start `codex` and trust the hook.** Codex shows "Hooks need review" at startup. Choose "Trust all and continue", or review the hook with `/hooks`. Until you do, Codex skips the hook without a message and payments are not checked. `codex exec` never shows the prompt, and `codex plugin list` says "enabled" either way. Codex asks again after each plugin update.

Check that it works. Ask Codex:

> Run `tempo request not-a-url`

A reply that names vet402 means the hook is on. This command cannot pay.

Try a lookup: `Use vet402_check on https://api.exa.ai/search`.

## What happens before a payment

| vet402 record for this URL and method | Result |
| --- | --- |
| ALLOW | Runs |
| WARN only because vet402 has not bought from it yet | Runs |
| BLOCK | Stops, always |
| Any other WARN | Stops |
| No record, or vet402 cannot be reached | Stops |
| The URL cannot be read, for example `tempo request "$URL"` | Stops |

Codex hooks cannot ask questions, so everything unclear stops. In one command, every seller must pass. Full access with `approval_policy = "never"` changes none of this.

## Allow a seller yourself

Add its method and URL to `$CODEX_HOME/.env` (normally `~/.codex/.env`) and restart Codex:

```bash
VET402_CODEX_ALLOW="GET https://api.example.com/paid POST https://api.example.com/other"
```

`VET402_CODEX_ALLOW` never allows a BLOCK. When vet402 needs more than 6 seconds to answer, listed sellers stop too. Try again. They still run when vet402 is down or your lookups are used up.

An agent that can write to your home folder can change these settings: here for the next session, or now in `~/.zshenv`, which zsh reads before every hook. It could also point `VET402_CODEX_API` at a server that answers ALLOW. To block such writes, use the `workspace-write` sandbox and start Codex in a project folder, not your home folder.

| Other settings, same file | Use |
| --- | --- |
| `VET402_CODEX_API_KEY` | Free key from https://vet402.com/signup. Without one, vet402 limits lookups per day (HTTP 402 or 429), and payments then stop. |
| `VET402_CODEX_GUARD_TOOLS` | More MCP payment tools to check, for example `mcp__shop__buy mcp__wallet__*` |
| `VET402_CODEX_API` | For tests |

## What is checked

- Shell commands that call `tempo request`, `mppx`, `agentcash`, `x402-proxy`, `awal x402 pay`, or Stripe Link (`link-cli mpp pay`, `link-cli ucp checkout complete`), also through `npx`, `sh -c`, `&&` and several lines.
- MCP tools named `x402_pay`, `x402_pay_tool` or `pay_fetch` on any server. `x402_pay_tool` names no URL, so it always stops.
- The same calls inside Code Mode.

`git`, `npm`, `curl` and file edits run as usual.

## Limits

Not checked:

- Text typed into a shell that is already open (`write_stdin`).
- A script file that pays, such as `bash pay.sh`, `node pay.js` or `npm run pay`.
- Code that pays through an x402 library (`python`, `node -e`), `curl` with a payment header, and other payment commands.
- Sessions with hooks or this plugin turned off, by `--disable hooks` or by the `.codex/config.toml` of a project you trust.
- MCP payment tools with other names, until you add them. Codex drops the tool name when the server name is longer than 108 characters.

If Node is missing or the hook fails, Codex stops every shell command and MCP call until you fix it.

## Tools

- `vet402_check`: the record for one URL and method.
- `vet402_find_sellers`: sellers vet402 paid in the last 30 days (or up to 90 days when none match in 30), for words like `weather`.

## Data sent to vet402

The seller's URL without user name, query or fragment, and the HTTP method. `vet402_find_sellers` sends your search words. Your key is sent too, if set. BLOCK answers are kept on disk for five minutes. The plugin holds no wallet.

## Remove

```bash
codex plugin remove vet402@vet402 && codex plugin marketplace remove vet402
```

## Changes (0.1.2)

- `vet402_find_sellers` now returns sellers from the last 90 days when none match in the last 30. Before, it answered that nothing matched.
- Search results now include the date of the last delivery, and a note when that is more than 30 days ago or when words from your query were not found.
- Payment checks are unchanged. Bundled `@vet402/guard-core` is updated (see `CORE_VERSION`).

## Changes (0.1.1)

- Shell guards now spot Stripe Link payment commands such as `link-cli mpp pay` and `link-cli ucp checkout complete`, including common `npx` and `pnpm` forms.
- Payments inside `package.json` scripts or your own wrapper scripts are still not seen.
- Bundled `@vet402/guard-core` is updated (see `CORE_VERSION`).

MIT license. Includes `@vet402/guard-core` in `vendor/guard-core` (see `CORE_VERSION`). Tested with Codex CLI 0.180.0.
