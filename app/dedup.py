from __future__ import annotations

import os
import re
from difflib import SequenceMatcher
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse


TRACKING_PARAM_PREFIXES = ("utm_", "mc_", "fbclid", "gclid", "trk", "ref", "si", "share_id", "rcm", "lipi", "licu")

DEFAULT_EXCLUDED_DOMAINS = {"netris.io"}
DEFAULT_EXCLUDED_AUTHORS = {
    "netris",
    "netris.io",
    "netris inc",
    "netris inc.",
    "netris_io",
    "netrisio",
    "u/netris",
    "r/netris",
    "@netris",
    "@netris_io",
}

OFFICIAL_LINKEDIN_COMPANY_RE = re.compile(
    r"(^|/)linkedin\.com/company/netris(/|$|\?)|(^|/)linkedin\.com/posts/netris_",
    re.IGNORECASE,
)
OFFICIAL_REDDIT_SUB_RE = re.compile(r"reddit\.com/r/netris(/|$)", re.IGNORECASE)

STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "into", "over", "about",
    "announces", "announced", "launches", "launched", "new", "via", "inc", "llc",
    "ltd", "corp", "news", "press", "release", "prnewswire", "businesswire",
}


def _load_env_set(var_name: str, default: set[str]) -> set[str]:
    raw = os.environ.get(var_name, "").strip()
    if not raw:
        return set(default)
    return {item.strip().lower() for item in raw.split(",") if item.strip()}


def canonicalise_url(raw_url: str) -> str:
    """Normalise a URL so tracking parameters and minor host variations do not create duplicates."""
    url = raw_url.strip()
    if not url:
        return ""
    parsed = urlparse(url)
    scheme = (parsed.scheme or "https").lower()
    netloc = parsed.netloc.lower()

    if netloc.startswith("m.reddit.com") or netloc.startswith("old.reddit.com") or netloc == "reddit.com":
        netloc = "www.reddit.com"
    elif netloc == "m.linkedin.com" or netloc == "linkedin.com":
        netloc = "www.linkedin.com"

    # Strip default ports
    if netloc.endswith(":80") and scheme == "http":
        netloc = netloc[:-3]
    elif netloc.endswith(":443") and scheme == "https":
        netloc = netloc[:-4]

    path = re.sub(r"/{2,}", "/", parsed.path or "/")
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")

    # Keep only meaningful query params
    clean_params = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if not any(k.lower().startswith(prefix) for prefix in TRACKING_PARAM_PREFIXES)
    ]
    clean_params.sort()
    query = urlencode(clean_params)

    return urlunparse((scheme, netloc, path, "", query, ""))


def extract_domain(raw_url: str) -> str:
    host = urlparse(raw_url.strip()).netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    return host


def is_official_self_post(url: str, author: str | None, outlet: str | None) -> bool:
    """Reject official first-party posts authored or hosted by the monitored organisation itself."""
    excluded_domains = _load_env_set("EXCLUDED_DOMAINS", DEFAULT_EXCLUDED_DOMAINS)
    excluded_authors = _load_env_set("EXCLUDED_AUTHORS", DEFAULT_EXCLUDED_AUTHORS)

    domain = extract_domain(url)
    for dom in excluded_domains:
        if domain == dom or domain.endswith(f".{dom}"):
            return True

    if OFFICIAL_LINKEDIN_COMPANY_RE.search(url):
        return True

    if OFFICIAL_REDDIT_SUB_RE.search(url):
        return True

    if author:
        norm_author = re.sub(r"\s+", " ", author.strip().lower())
        if norm_author in excluded_authors:
            return True

    if outlet:
        norm_outlet = re.sub(r"\s+", " ", outlet.strip().lower())
        if norm_outlet in excluded_authors:
            return True

    return False


def normalise_title(title: str) -> str:
    text = title.lower()
    # Strip trailing " - Outlet Name" or " | Outlet Name" suffixes common in syndicated news
    text = re.split(r"\s+[\|\-–—]\s+(?=[a-z0-9\s\.]{2,40}$)", text)[0]
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def title_tokens(title: str) -> set[str]:
    norm = normalise_title(title)
    return {tok for tok in norm.split() if len(tok) > 2 and tok not in STOPWORDS}


def titles_represent_same_story(title_a: str, title_b: str) -> bool:
    """Return True when two headlines clearly describe the same syndicated article or press release."""
    norm_a = normalise_title(title_a)
    norm_b = normalise_title(title_b)
    if not norm_a or not norm_b:
        return False
    if norm_a == norm_b:
        return True

    seq_ratio = SequenceMatcher(None, norm_a, norm_b).ratio()
    if seq_ratio >= 0.80:
        return True

    tok_a = title_tokens(title_a)
    tok_b = title_tokens(title_b)
    if len(tok_a) >= 4 and len(tok_b) >= 4:
        overlap = len(tok_a & tok_b)
        jaccard = overlap / len(tok_a | tok_b)
        min_coverage = overlap / min(len(tok_a), len(tok_b))
        if jaccard >= 0.62 or (min_coverage >= 0.80 and overlap >= 4):
            return True

    return False


def make_story_slug(title: str) -> str:
    norm = normalise_title(title)
    tokens = [tok for tok in norm.split() if tok not in STOPWORDS][:8]
    return "-".join(tokens) if tokens else "story"
