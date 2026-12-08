# linkrot

Fast, concurrent dead-link checker for **Markdown files, READMEs, and docs directories**.

## Why

Broken relative doc links and dead external URLs silently accumulate in READMEs and wikis. `linkrot` recursively scans `.md` files, skips fenced/inline code blocks and placeholder hosts (`localhost`, `example.com`), validates local file references on disk, and checks HTTP/HTTPS URLs concurrently using only Python's standard library.

## Install

```bash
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

## License

MIT
