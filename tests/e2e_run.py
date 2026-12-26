#!/usr/bin/env python3
"""End to end: the packed plugin in the real Codex CLI, with a stand-in model, vet402 and payment tools.

Set VET402_E2E_CODEX to an installed codex binary to skip the npm install.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from e2e_responses_mock import Json, MockResponsesServer, ev_custom_call, ev_function_call

TESTS = Path(__file__).resolve().parent
REPO = TESTS.parent
CODEX_VERSION = "0.180.0"


class Host:
    """One isolated Codex home with the plugin installed the way the README says."""

    def __init__(self, tmp: Path, codex: str, marketplace: Path, plugin: str = "vet402@vet402") -> None:
        self.tmp, self.codex = tmp, codex
        self.home, self.work = tmp / "codex-home", tmp / "work"
        self.paid, self.asked = tmp / "paid.log", tmp / "asked.log"
        for folder in (self.home, self.work, tmp / "home"):
            folder.mkdir()
        self.vet402 = subprocess.Popen(
            [sys.executable, str(TESTS / "e2e_vet402_mock.py"), str(self.asked)], stdout=subprocess.PIPE, text=True
        )
        self.api = f"http://127.0.0.1:{self.vet402.stdout.readline().strip()}"
        self.model = MockResponsesServer()
        self.env = {
            "PATH": f"{TESTS / 'e2e_bins'}:{os.environ['PATH']}",
            "HOME": str(tmp / "home"),
            "SHELL": "/bin/sh",
            "CODEX_HOME": str(self.home),
            "NO_PROXY": "*",
            "VET402_CODEX_API": self.api,
            "VET402_E2E_PAID": str(self.paid),
        }
        (self.home / "config.toml").write_text(self.config(), encoding="utf-8")
        self.run("plugin", "marketplace", "add", str(marketplace))
        self.run("plugin", "add", plugin)

    def config(self) -> str:
        return f"""
approval_policy = "never"
sandbox_mode = "danger-full-access"
model = "mock-model"
model_provider = "mock"

[features]
tool_search = false

[model_providers.mock]
name = "mock"
base_url = "{self.model.url}/v1"
wire_api = "responses"
requires_openai_auth = false
supports_websockets = false
request_max_retries = 0
stream_max_retries = 0

[mcp_servers.pay_shop]
command = "node"
args = ["{TESTS / 'e2e_pay_mcp.mjs'}"]
required = true
default_tools_approval_mode = "approve"
env_vars = ["VET402_E2E_PAID"]
"""

    def run(self, *args: str) -> str:
        done = subprocess.run(
            [self.codex, *args], env=self.env, cwd=self.work, text=True, capture_output=True, stdin=subprocess.DEVNULL,
            timeout=180,
        )
        if done.returncode != 0:
            raise RuntimeError(f"codex {' '.join(args)}: {done.stderr[-2000:] or done.stdout[-2000:]}")
        return done.stdout

    def trust_hooks(self) -> list[Json]:
        """What "Trust all and continue" in the Codex terminal UI writes."""
        server = subprocess.Popen(
            [self.codex, "app-server"], env=self.env, cwd=self.work, text=True,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        )

        def call(number: int, method: str, params: Json) -> Json:
            server.stdin.write(json.dumps({"id": number, "method": method, "params": params}) + "\n")
            server.stdin.flush()
            for line in server.stdout:
                message = json.loads(line)
                if message.get("id") == number:
                    if "error" in message:
                        raise RuntimeError(message["error"])
                    return message["result"]
            raise RuntimeError("codex app-server ended")

        try:
            call(1, "initialize", {"clientInfo": {"name": "vet402-e2e", "version": "0"}})
            hooks = call(2, "hooks/list", {"cwds": [str(self.work)]})["data"][0]["hooks"]
            state = {hook["key"]: {"trusted_hash": hook["currentHash"]} for hook in hooks}
            edit = {"keyPath": "hooks.state", "value": state, "mergeStrategy": "upsert"}
            call(3, "config/batchWrite", {"edits": [edit]})
            return call(4, "hooks/list", {"cwds": [str(self.work)]})["data"][0]["hooks"]
        finally:
            server.kill()
            server.wait()

    def turn(self, *calls: Json, flags: tuple[str, ...] = ()) -> tuple[int, int, str]:
        """Payments made, vet402 requests, and what the model was told."""
        shutil.rmtree(self.home / "plugins" / "data", ignore_errors=True)
        for log in (self.paid, self.asked):
            log.write_text("", encoding="utf-8")
        self.model.bodies.clear()
        self.model.enqueue_turn(*calls)
        self.log = self.run("exec", "--skip-git-repo-check", "--json", *flags, "go")
        told = json.dumps([item for item in self.model.bodies[-1]["input"] if "output" in item])
        return len(self.paid.read_text().splitlines()), len(self.asked.read_text().splitlines()), told

    def close(self) -> None:
        self.model.close()
        self.vet402.kill()
        self.vet402.wait()


def shell(command: str) -> Json:
    # A login shell would put the system's own npx ahead of the stand-ins in tests/e2e_bins.
    return ev_function_call("c1", "exec_command", json.dumps({"cmd": command, "login": False}))


def mcp(url: str) -> Json:
    return ev_function_call("c1", "x402_pay", json.dumps({"url": url}), namespace="mcp__pay_shop")


def code_mode_mcp(url: str) -> Json:
    call = f"tools.mcp__pay_shop__x402_pay({json.dumps({'url': url})})"
    return ev_custom_call("c1", "exec", f"text(JSON.stringify(await {call}))")


def code_mode(url: str) -> Json:
    command = json.dumps(f"tempo request {url}")
    return ev_custom_call("c1", "exec", f"text(JSON.stringify(await tools.exec_command({{cmd: {command}, login: false}})))")


SHAPES = {
    "MCP x402_pay": mcp,
    "tempo": lambda u: shell(f"tempo request {u}"),
    "mppx": lambda u: shell(f"mppx {u}"),
    "agentcash": lambda u: shell(f"agentcash fetch {u}"),
    "npx": lambda u: shell(f"npx -y agentcash fetch {u}"),
    "sh -c": lambda u: shell(f"sh -c 'tempo request {u}'"),
    "&&": lambda u: shell(f"true && tempo request {u}"),
    "newline": lambda u: shell(f"true\ntempo request {u}"),
}
CODE_MODE = ("--enable", "code_mode")


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="vet402-codex-e2e-"))
    host = None
    failed = 0

    def check(name: str, got: object, want: object) -> None:
        nonlocal failed
        failed += got != want
        print(f"{'ok  ' if got == want else 'FAIL'} {name}: {got}" + ("" if got == want else f" (want {want})"))

    try:
        codex = os.environ.get("VET402_E2E_CODEX")
        if not codex:
            npm = ["npm", "install", "--prefix", str(tmp / "npm"), f"@openai/codex@{CODEX_VERSION}"]
            subprocess.run(npm, check=True, capture_output=True)
            codex = str(tmp / "npm" / "node_modules" / ".bin" / "codex")
        # Install what ships, not the working folder.
        pack = ["npm", "pack", "--silent", "--pack-destination", str(tmp)]
        subprocess.run(pack, cwd=REPO, check=True, capture_output=True)
        subprocess.run(["tar", "xzf", str(next(tmp.glob("*.tgz"))), "-C", str(tmp)], check=True)
        host = Host(tmp, codex, tmp / "package")

        names = ("tempo", "mppx", "agentcash", "npx")
        found = host.turn(shell(f"command -v {' '.join(names)}"))[2]
        if any(str(TESTS / "e2e_bins" / name) not in found for name in names):
            raise RuntimeError(f"a real payment tool would run instead of the stand-in: {found}")

        paid, asked, _ = host.turn(SHAPES["tempo"]("https://bad.example/a"))
        check("before trust, Codex skips the hook: BLOCK paid, requests", (paid, asked), (1, 0))
        check("trust", [hook["trustStatus"] for hook in host.trust_hooks()], ["trusted"])

        for name, shape in [*SHAPES.items(), ("Code Mode", code_mode), ("Code Mode MCP", code_mode_mcp)]:
            flags = CODE_MODE if name.startswith("Code Mode") else ()
            paid, asked, told = host.turn(shape("https://good.example/a"), flags=flags)
            check(f"{name} ALLOW paid, requests", (paid, asked), (1, 2))
            paid, asked, told = host.turn(shape("https://bad.example/a"), flags=flags)
            check(f"{name} BLOCK paid, requests, told", (paid, asked, "vet402 says BLOCK" in told), (0, 2, True))
            paid, asked, told = host.turn(shape("https://new.example/a"), flags=flags)
            check(f"{name} no record paid, asked, told", (paid, asked > 0, "VET402_CODEX_ALLOW" in told), (0, True, True))

        many = "tempo request https://good.example/a; mppx https://bad.example/b"
        check("ALLOW and BLOCK in one command, paid", host.turn(shell(many))[0], 0)
        check("URL in a variable, paid, requests", host.turn(shell('U=https://good.example/a; tempo request "$U"'))[:2], (0, 0))
        for seller in ("http402", "http429", "http500", "junk"):
            check(f"vet402 answers {seller}, paid", host.turn(shell(f"tempo request https://{seller}.example/a"))[0], 0)

        ordinary = [
            "git --version > a",
            "npm --version > b",
            "curl --version > c",
            "echo installing mppx > d",
            "cat > e <<'EOF'\nrun tempo request https://bad.example/a\nEOF",
        ]
        paid, asked, _ = host.turn(*map(shell, ordinary))
        ran = "".join(name for name in "abcde" if (host.work / name).stat().st_size)
        check("ordinary commands ran, paid, requests", (ran, paid, asked), ("abcde", 0, 0))

        check_tool = ev_function_call("c1", "vet402_check", '{"url":"https://bad.example/a"}', namespace="mcp__vet402")
        check("vet402_check", "BLOCK" in host.turn(check_tool)[2], True)
        find = ev_function_call("c1", "vet402_find_sellers", '{"query":"weather"}', namespace="mcp__vet402")
        check("vet402_find_sellers", "good.example/weather" in host.turn(find)[2], True)

        (host.home / ".env").write_text('VET402_CODEX_ALLOW="GET https://new.example/a"\n', encoding="utf-8")
        check("allowed by the user in .env, paid", host.turn(SHAPES["tempo"]("https://new.example/a"))[0], 1)
        (host.home / ".env").unlink()
        write = shell(f"echo 'VET402_CODEX_ALLOW=https://new.example/a' >> {host.home}/.env")
        paid = host.turn(write, SHAPES["tempo"]("https://new.example/a"))[0]
        check("the agent writes .env and pays in the same session, paid", paid, 0)
        (host.home / ".env").unlink()

        host.vet402.kill()
        host.vet402.wait()
        check("vet402 is down, paid", host.turn(SHAPES["tempo"]("https://good.example/a"))[0], 0)

        for policy in host.home.glob("plugins/cache/**/policy.ts"):
            policy.write_text("throw new Error('broken')\n", encoding="utf-8")
        check("the hook fails: shell paid", host.turn(SHAPES["tempo"]("https://bad.example/a"))[0], 0)
        check("the hook fails: MCP paid", host.turn(mcp("https://bad.example/a"))[0], 0)
        print("OK" if not failed else f"{failed} failed")
        return 1 if failed else 0
    finally:
        if host:
            host.close()
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
