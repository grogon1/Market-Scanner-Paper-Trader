"""URL and title normalization used for dedupe hashes."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

_TRACKING_PREFIXES = ("utm_",)
_TRACKING_KEYS = {"fbclid", "gclid", "mc_cid", "mc_eid", "ref", "ref_src", "igshid"}
_PUNCT_RE = re.compile(r"[^\w\s]+", re.UNICODE)
_WS_RE = re.compile(r"\s+")
_TOPIC_DROP_RE = re.compile(r"[^a-z0-9\-]+")
_TOPIC_DASH_RE = re.compile(r"-{2,}")


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def normalize_url(url: str) -> str:
    raw = (url or "").strip()
    if not raw:
        return ""
    parts = urlsplit(raw)
    scheme = (parts.scheme or "https").lower()
    host = parts.netloc.lower()
    if host.endswith(":80") and scheme == "http":
        host = host[:-3]
    if host.endswith(":443") and scheme == "https":
        host = host[:-4]
    path = parts.path or ""
    if path != "/":
        path = path.rstrip("/")
    query_pairs = []
    for key, value in parse_qsl(parts.query, keep_blank_values=True):
        lowered = key.lower()
        if lowered in _TRACKING_KEYS or lowered.startswith(_TRACKING_PREFIXES):
            continue
        query_pairs.append((key, value))
    query_pairs.sort()
    query = urlencode(query_pairs, doseq=True)
    return urlunsplit((scheme, host, path, query, ""))


def normalize_title(title: str) -> str:
    text = unicodedata.normalize("NFKC", title or "")
    text = text.lower()
    kept = []
    for char in text:
        category = unicodedata.category(char)
        if category in {"So", "Sk", "Cs"}:
            continue
        kept.append(char)
    text = "".join(kept)
    text = _PUNCT_RE.sub(" ", text)
    text = _WS_RE.sub(" ", text).strip()
    return text


def normalize_topic_key(value: str) -> str:
    text = unicodedata.normalize("NFKC", value or "").lower().strip()
    text = text.replace("_", "-").replace(" ", "-")
    text = _TOPIC_DROP_RE.sub("", text)
    text = _TOPIC_DASH_RE.sub("-", text).strip("-")
    return text[:80]


def url_hash(url: str) -> str:
    return sha256_text(normalize_url(url))


def title_hash(title: str) -> str:
    return sha256_text(normalize_title(title))
