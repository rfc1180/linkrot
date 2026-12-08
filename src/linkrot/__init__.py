"""linkrot: Fast concurrent dead-link checker for Markdown files and docs."""

from .core import CheckResult, LinkOccurrence, ScanReport, check_paths, collect_markdown_files, extract_links

__all__ = [
    "CheckResult",
    "LinkOccurrence",
    "ScanReport",
    "check_paths",
    "collect_markdown_files",
    "extract_links",
]
__version__ = "0.1.0"
