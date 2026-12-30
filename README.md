![FinchGuard — outbound controls for Claude Code](docs/banner.svg)

[![Offline tests](https://github.com/biv0711/finchguard/actions/workflows/test.yml/badge.svg)](https://github.com/biv0711/finchguard/actions/workflows/test.yml)
[![License MIT](https://img.shields.io/badge/license-MIT-98efb6)](LICENSE)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-253a40)

# Keep the CLI. Choose where it connects.

I wanted to keep using Claude Code and answer a simple question. **Can I block a tracking host and still get a real model response?**

FinchGuard puts a small HTTPS proxy between your terminal session and the network. You can read the [entire implementation](finchguard.py), run the tests offline, and watch the connection counts when Claude exits.

No root access. No certificate installation. No Python packages. No background service after you quit.

```text
    Claude Code  ──▶  127.0.0.1  ──┬──  api.anthropic.com       ALLOW
                                   ├──  s-cdn.anthropic.com     BLOCK
                                   ├──  a-api.anthropic.com     BLOCK
                                   ├──  *.sentry.io             BLOCK
                                   └──  registry.npmjs.org      ALLOW
```

**Scope matters.** FinchGuard filters HTTPS CONNECT requests that use its proxy. It cannot stop direct connections or tell what goes through an allowed encrypted tunnel. [Read the limits](#where-the-boundary-is) before relying on it.

## Try it in a minute

Use macOS or Linux with Python 3.11+ and an authenticated `claude` on your PATH.

```sh
git clone https://github.com/biv0711/finchguard.git
cd finchguard
python3 -m unittest -v
python3 finchguard.py --version
```

The tests use local sockets and a simulated upstream. They don't need an Anthropic account. The version check only tests CLI startup.

### Prove a real request went through

This optional test uses your normal Claude account and may consume quota. Run it from a directory you trust. Your normal CLI settings and hooks still apply.

```sh
FINCHGUARD_STATS=1 python3 finchguard.py -p 'Reply exactly FINCH_OK' \
  --no-session-persistence --strict-mcp-config --tools ''
```

Observed in a macOS smoke test with Claude Code 2.1.354:

```text
FINCH_OK
FinchGuard tunnels: api=2 other=0 blocked=0 failed=0
```

Look for **api greater than zero**. A model reply alone doesn't prove the proxy handled it. Counts vary. Each count represents a tunnel or a connection attempt, not an individual model call. The offline denial test also checks that blocked hosts never reach the dialer.

### Use it from any project

```sh
mkdir -p "$HOME/.local/bin"
install -m 755 finchguard.py "$HOME/.local/bin/finchguard"
# With ~/.local/bin on PATH, run this from your project
finchguard
```

Pass your usual Claude arguments. Set `FINCHGUARD_STATS=1` for a summary on stderr. Running plain `claude` skips this wrapper. To uninstall, remove the copy at `~/.local/bin/finchguard`. No Claude settings file is edited.

## What the rules actually do

| Destination or feature | Default behavior |
| --- | --- |
| Claude API and selected login hosts | Allow exact names in `ALLOW` |
| Other subdomains of anthropic.com, claude.ai and claude.com | Deny, including future subdomains |
| Sift, Sentry, Statsig, Segment and selected Datadog domains | Deny the listed domains and their subdomains |
| Other public HTTPS destinations | Allow so developer tools can reach their services |
| Invalid CONNECT requests, non-443 ports and IP literals sent to the proxy | Reject |
| Claude Code optional traffic and official marketplace auto-install | Request both opt-outs in the child environment |
| WebFetch domain safety check | Leave the user's setting intact |

Review `ALLOW` and `RESTRICT` at the top of [finchguard.py](finchguard.py). Edit your local copy and rerun the tests when a service changes. Reinstall the script if you copied it onto PATH.

## Where the boundary is

- **Only this process tree.** Desktop, browser tabs and other terminals are outside the wrapper. Child tools may inherit the proxy. [Optional macOS hosts rules](docs/macos.md) cover four specific names across apps.
- **No TLS interception.** The proxy reads CONNECT headers and relays opaque bytes. It keeps aggregate counters in memory. Prompts and code still go to the model provider. A shared API endpoint can carry other traffic too.
- **No containment guarantee.** Software can ignore proxy settings, use HTTP, initiate direct sockets or contact an unlisted provider. The proxy trusts the requested hostname. It does not inspect TLS identities or enforce a system firewall.
- **Local access.** A temporary loopback port accepts connections from other local processes during the session. Avoid shared machines if that matters to you.
- **Compatibility.** The launcher refuses existing shell proxies. Check Claude settings for conflicting proxies too. Updates, remote features, hosted MCP tools and private network services may fail. Use your normal trusted update path outside the wrapper. Login refresh and provider-specific setups need separate testing.
- **Verify after upgrades.** If a successful model call shows zero API tunnels, check proxy overrides and the configured provider. Treat coverage as unverified until you understand the route.

## Why I built it

The Claude Desktop device-check disclosure prompted me to inspect outbound connections. [Anthropic says the December test excluded terminal Claude Code](https://support.claude.com/en/articles/19289096-removing-a-fraud-prevention-test-from-claude). A Desktop finding doesn't establish a CLI upload. FinchGuard gives terminal users a way to test a network policy independently.

Read [Claude Code data usage](https://code.claude.com/docs/en/data-usage) and [proxy configuration](https://code.claude.com/docs/en/network-config) for the vendor controls this complements.

## Contribute

Send a failing test with any proposed policy change. Include the CLI version, OS and expected result. Keep tokens, account identifiers, prompts, full URLs and raw caches out of issues. For sensitive reports use [private vulnerability reporting](https://github.com/biv0711/finchguard/security/advisories/new).

Independent project. No affiliation with Anthropic. [MIT licensed](LICENSE).
