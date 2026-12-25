"""Deterministic publication-date extraction for knowledge-base metadata."""
import re
from datetime import date


def _norm(y, m, d):
    try:
        return date(int(y), int(m), int(d)).isoformat()
    except ValueError:
        return None


_URL_T = re.compile(r"/t(20\d{2})(\d{2})(\d{2})_")
_URL_YMD_DASH = re.compile(r"/(20\d{2})-(\d{1,2})/(\d{1,2})/")
_URL_DIR_YMD = re.compile(r"/(20\d{2})(\d{2})(\d{2})/")
_MARKER = re.compile(
    r"(?:发布日期|发布时间|更新时间|更新日期|时间)\s*[：:：]*\s*"
    r"(20\d{2})\s*[-年/.]\s*(\d{1,2})\s*[-月/.]\s*(\d{1,2})"
)
_LEADING_DATE = re.compile(r"(?<!\d)(20\d{2})\s*[-/.年]\s*(\d{1,2})\s*[-/.月]\s*(\d{1,2})")


def date_from_url(url):
    if not url:
        return None
    for pat in (_URL_T, _URL_YMD_DASH, _URL_DIR_YMD):
        m = pat.search(url)
        if m:
            iso = _norm(*m.groups())
            if iso:
                return iso
    return None


def date_from_marker(text):
    if not text:
        return None
    m = _MARKER.search(text)
    if m:
        return _norm(*m.groups())
    return None


def date_from_leading_text(text, limit=500):
    if not text:
        return None
    m = _LEADING_DATE.search(text[:limit])
    if m:
        return _norm(*m.groups())
    return None


def _normalize_meta_date(value):
    if not value:
        return None
    m = re.search(r"(20\d{2})\D{1,3}(\d{1,2})\D{1,3}(\d{1,2})", str(value))
    return _norm(*m.groups()) if m else None


def infer_published(url="", text="", meta_date=None):
    """Return (YYYY-MM-DD or '', origin) using explicit evidence only.

    Priority: fetched metadata date > text “发布日期/发布时间” > URL date path >
    numeric date in the first 500 chars. If none is trustworthy -> unknown.
    """
    d = _normalize_meta_date(meta_date)
    if d:
        return d, "meta_date"
    d = date_from_marker(text)
    if d:
        return d, "text_marker"
    d = date_from_url(url)
    if d:
        return d, "url"
    d = date_from_leading_text(text)
    if d:
        return d, "leading_text"
    return "", "unknown"