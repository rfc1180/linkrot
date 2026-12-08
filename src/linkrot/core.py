"""Markdown link extraction and concurrent local/HTTP link validation."""

from __future__ import annotations

import fnmatch
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlparse
from urllib.request import Request, urlopen

SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", ".tox", "dist", "build"}
IGNORED_HOSTS = {"localhost", "127.0.0.1", "0.0.0.0", "::1", "example.com", "example.org", "example.net"}
IGNORED_SCHEMES = {"mailto", "tel", "javascript", "data"}

_FENCE_RE = re.compile(r"^\s*(```|~~~)")
_INLINE_CODE_RE = re.compile(r"`[^`]*`")
_MD_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
_BARE_URL_RE = re.compile(r"https?://[^\s<>)\"']+")
_TRAILING_PUNCT = ".,;:!?"

Fetcher = Callable[[str, float], Tuple[bool, Optional[int], str]]


@dataclass(frozen=True)
class LinkOccurrence:
    file: str
    line: int
    target: str
    kind: str  # "http" | "local"


@dataclass(frozen=True)
class CheckResult:
    file: str
    line: int
    target: str
    kind: str
    ok: bool
    status: Optional[int]
    detail: str

    def to_dict(self) -> Dict[str, object]:
        return {
            "file": self.file,
            "line": self.line,
            "target": self.target,
            "kind": self.kind,
            "ok": self.ok,
            "status": self.status,
            "detail": self.detail,
        }


@dataclass
class ScanReport:
    files_scanned: int = 0
    total_links: int = 0
    ignored_links: int = 0
    results: List[CheckResult] = field(default_factory=list)

    @property
    def broken(self) -> List[CheckResult]:
        return [r for r in self.results if not r.ok]

    @property
    def ok_count(self) -> int:
        return sum(1 for r in self.results if r.ok)

    def to_dict(self) -> Dict[str, object]:
        return {
            "files_scanned": self.files_scanned,
            "total_links": self.total_links,
            "ok": self.ok_count,
            "broken": len(self.broken),
            "ignored": self.ignored_links,
            "broken_links": [r.to_dict() for r in self.broken],
        }


def collect_markdown_files(paths: Sequence[Path]) -> List[Path]:
    """Recursively collect .md files from the given file or directory paths."""
    found: List[Path] = []
    seen = set()
    for raw in paths:
        path = Path(raw)
        if path.is_file():
            resolved = path.resolve()
            if resolved not in seen:
                seen.add(resolved)
                found.append(path)
        elif path.is_dir():
            for md in sorted(path.rglob("*.md")):
                if any(part in SKIP_DIRS for part in md.parts):
                    continue
                resolved = md.resolve()
                if resolved not in seen:
                    seen.add(resolved)
                    found.append(md)
    return found


def _clean_md_target(raw: str) -> str:
    target = raw.strip()
    if target.startswith("<") and ">" in target:
        target = target[1 : target.index(">")].strip()
    else:
        # Strip optional title: [text](url "title")
        parts = target.split(None, 1)
        target = parts[0] if parts else ""
    return target.strip()


def _should_ignore(target: str, ignore_globs: Sequence[str]) -> bool:
    if not target or target.startswith("#"):
        return True
    if any(fnmatch.fnmatchcase(target, pat) for pat in ignore_globs):
        return True
    parsed = urlparse(target)
    scheme = parsed.scheme.lower()
    if scheme in IGNORED_SCHEMES:
        return True
    if scheme in ("http", "https"):
        host = (parsed.hostname or "").lower()
        if host in IGNORED_HOSTS or host.endswith(".example") or host.endswith(".localhost"):
            return True
    return False


def extract_links(
    text: str,
    file_label: str,
    ignore_globs: Sequence[str] = (),
) -> Tuple[List[LinkOccurrence], int]:
    """Extract Markdown and bare HTTP(S) links, skipping fenced/inline code blocks."""
    occurrences: List[LinkOccurrence] = []
    ignored = 0
    in_fence = False
    fence_marker = ""

    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        fence_match = _FENCE_RE.match(raw_line)
        if fence_match:
            marker = fence_match.group(1)
            if not in_fence:
                in_fence = True
                fence_marker = marker
            elif marker == fence_marker:
                in_fence = False
                fence_marker = ""
            continue
        if in_fence:
            continue

        # Remove inline code spans before scanning for links
        line = _INLINE_CODE_RE.sub("", raw_line)
        claimed_spans: List[Tuple[int, int]] = []

        for match in _MD_LINK_RE.finditer(line):
            claimed_spans.append(match.span())
            target = _clean_md_target(match.group(1))
            if _should_ignore(target, ignore_globs):
                ignored += 1
                continue
            scheme = urlparse(target).scheme.lower()
            kind = "http" if scheme in ("http", "https") else "local"
            occurrences.append(LinkOccurrence(file=file_label, line=line_no, target=target, kind=kind))

        for match in _BARE_URL_RE.finditer(line):
            start, end = match.span()
            if any(s <= start and end <= e for s, e in claimed_spans):
                continue
            target = match.group(0).rstrip(_TRAILING_PUNCT)
            if _should_ignore(target, ignore_globs):
                ignored += 1
                continue
            occurrences.append(LinkOccurrence(file=file_label, line=line_no, target=target, kind="http"))

    return occurrences, ignored


def default_http_fetcher(url: str, timeout: float = 8.0) -> Tuple[bool, Optional[int], str]:
    """Check an HTTP(S) URL with HEAD, falling back to GET on 403/405/501."""
    headers = {"User-Agent": "linkrot/0.1.0 (+https://github.com/rfc1180/linkrot)"}
    for method in ("HEAD", "GET"):
        req = Request(url, headers=headers, method=method)
        try:
            with urlopen(req, timeout=timeout) as resp:
                status = getattr(resp, "status", 200)
                return (200 <= status < 400), status, f"HTTP {status}"
        except HTTPError as exc:
            if method == "HEAD" and exc.code in (403, 405, 501):
                continue
            return False, exc.code, f"HTTP {exc.code}"
        except URLError as exc:
            return False, None, f"URL error: {exc.reason}"
        except OSError as exc:
            return False, None, f"Network error: {exc}"
    return False, None, "Request failed"


def _check_local_target(md_file: Path, target: str) -> Tuple[bool, Optional[int], str]:
    parsed = urlparse(target)
    rel_path = unquote(parsed.path)
    if not rel_path:
        return True, None, "anchor"
    candidate = (md_file.parent / rel_path).resolve()
    if candidate.exists():
        return True, None, "exists"
    return False, None, f"missing file: {rel_path}"


def check_paths(
    paths: Sequence[Path],
    *,
    timeout: float = 8.0,
    workers: int = 8,
    offline: bool = False,
    ignore_globs: Sequence[str] = (),
    fetcher: Optional[Fetcher] = None,
) -> ScanReport:
    """Scan Markdown files under paths and validate all local and HTTP(S) links."""
    md_files = collect_markdown_files(paths)
    report = ScanReport(files_scanned=len(md_files))
    http_fetcher = fetcher or default_http_fetcher

    all_occurrences: List[Tuple[Path, LinkOccurrence]] = []
    for md_file in md_files:
        text = md_file.read_text(encoding="utf-8", errors="replace")
        occ_list, ignored = extract_links(text, str(md_file), ignore_globs=ignore_globs)
        report.ignored_links += ignored
        for occ in occ_list:
            all_occurrences.append((md_file, occ))

    report.total_links = len(all_occurrences)

    unique_urls = sorted({occ.target for _, occ in all_occurrences if occ.kind == "http"})
    url_results: Dict[str, Tuple[bool, Optional[int], str]] = {}

    if not offline and unique_urls:
        max_workers = max(1, min(workers, len(unique_urls)))
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            future_map = {pool.submit(http_fetcher, url, timeout): url for url in unique_urls}
            for future in as_completed(future_map):
                url = future_map[future]
                try:
                    url_results[url] = future.result()
                except Exception as exc:  # pragma: no cover - defensive guard
                    url_results[url] = (False, None, f"Error: {exc}")

    for md_file, occ in all_occurrences:
        if occ.kind == "local":
            ok, status, detail = _check_local_target(md_file, occ.target)
        elif offline:
            report.ignored_links += 1
            continue
        else:
            ok, status, detail = url_results[occ.target]

        report.results.append(
            CheckResult(
                file=occ.file,
                line=occ.line,
                target=occ.target,
                kind=occ.kind,
                ok=ok,
                status=status,
                detail=detail,
            )
        )

    return report


def format_report(report: ScanReport) -> str:
    lines = [
        f"linkrot: scanned {report.files_scanned} file(s), "
        f"{report.ok_count} ok, {len(report.broken)} broken, {report.ignored_links} ignored"
    ]
    if not report.broken:
        lines.append("All checked links are valid.")
        return "\n".join(lines)

    lines.append("")
    lines.append("Broken links:")
    for item in report.broken:
        lines.append(f"  {item.file}:{item.line} [{item.kind}] {item.target} -> {item.detail}")
    return "\n".join(lines)
