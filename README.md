# linkrot

[![CI](https://github.com/rfc1180/linkrot/actions/workflows/ci.yml/badge.svg)](https://github.com/rfc1180/linkrot/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

Fast, concurrent dead-link checker for **Markdown files, READMEs, and docs directories**.

## Why

Broken relative doc links and dead external URLs silently accumulate in READMEs and wikis. `linkrot` recursively scans `.md` files, skips fenced/inline code blocks and placeholder hosts (`localhost`, `example.com`), validates local file references on disk, and checks HTTP/HTTPS URLs concurrently using only Python's standard library.

## Install

```bash
# Try instantly without installing (requires uv)
uvx --from git+https://github.com/rfc1180/linkrot.git linkrot --help

# Or install permanently
pip install git+https://github.com/rfc1180/linkrot.git@v0.1.0
```

Zero runtime dependencies. Requires Python 3.9+.

## Usage

```bash
# Scan README.md and docs/
linkrot README.md docs/

# Fast offline check for broken local relative links only
linkrot docs/ --offline

# Emit JSON report for CI and ignore internal URLs
linkrot . --ignore-url 'https://intranet.corp/*' --json
```

## Options

| Flag | Description |
| --- | --- |
| `paths` | Markdown files or directories to scan (default: `.`) |
| `--timeout SEC` | HTTP timeout per URL in seconds (default: `8.0`) |
| `--workers N` | Concurrent HTTP worker threads (default: `8`) |
| `--offline` | Skip HTTP/HTTPS checks and validate local links only |
| `--ignore-url GLOB` | Ignore URLs/paths matching glob pattern (repeatable) |
| `--json` | Emit machine-readable JSON report |
| `--version` | Print installed version |

## Related

- [httpprobe](https://github.com/rfc1180/httpprobe) — concurrent HTTP/API latency profiler & CI SLA gate
- [certwatch](https://github.com/rfc1180/certwatch) — bulk TLS/SSL certificate & expiry monitor

## License

MIT
