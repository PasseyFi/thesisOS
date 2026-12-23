"""Live web search via Tavily, Brave, or a DuckDuckGo fallback."""

from __future__ import annotations

import html
import json
import re
import urllib.parse
import urllib.request

from backend.models import SearchResult
from backend.storage import load_settings, settings_file_exists

_RESULT_LINK = re.compile(
    r'class="result__a"[^>]*href="(?P<href>[^"]+)"[^>]*>(?P<title>.*?)</a>',
    re.IGNORECASE | re.DOTALL,
)
_RESULT_SNIPPET = re.compile(
    r'class="result__snippet"[^>]*>(?P<snippet>.*?)</(?:a|td|div)>',
    re.IGNORECASE | re.DOTALL,
)
_TAG = re.compile(r"<[^>]+>")
_BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def _settings_search() -> tuple[str, str]:
    if not settings_file_exists():
        return "duckduckgo", ""
    settings = load_settings()
    return settings.search_provider, settings.search_api_key.strip()


def _http_json(url: str, *, data: bytes | None = None, headers: dict[str, str] | None = None) -> dict:
    request = urllib.request.Request(url, data=data, headers=headers or {}, method="POST" if data else "GET")
    with urllib.request.urlopen(request, timeout=20) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("Search provider returned a non-object payload")
    return payload


def _http_text(url: str, headers: dict[str, str] | None = None) -> str:
    request = urllib.request.Request(url, headers=headers or {}, method="GET")
    with urllib.request.urlopen(request, timeout=20) as response:
        return response.read().decode("utf-8", errors="replace")


def _clean_html(value: str) -> str:
    return html.unescape(_TAG.sub("", value)).strip()


def _unwrap_ddg_url(href: str) -> str:
    cleaned = href.strip()
    if cleaned.startswith("//"):
        cleaned = "https:" + cleaned
    parsed = urllib.parse.urlparse(cleaned)
    if "duckduckgo.com" in parsed.netloc and parsed.path.startswith("/l/"):
        target = urllib.parse.parse_qs(parsed.query).get("uddg", [""])[0]
        if target:
            return urllib.parse.unquote(target)
    return cleaned


def _absolute_http_url(url: str) -> str:
    cleaned = _unwrap_ddg_url(url.strip())
    if cleaned.startswith("http://") or cleaned.startswith("https://"):
        return cleaned
    return ""


def _relevant(query: str, title: str, snippet: str, url: str) -> bool:
    tokens = [token for token in re.findall(r"[a-z0-9]{3,}", query.lower()) if token not in {"the", "and", "for"}]
    if not tokens:
        return True
    blob = f"{title} {snippet} {url}".lower()
    return any(token in blob for token in tokens[:6])


def _tavily(query: str, max_results: int, api_key: str) -> list[SearchResult]:
    body = json.dumps({"api_key": api_key, "query": query, "max_results": max_results}).encode("utf-8")
    payload = _http_json(
        "https://api.tavily.com/search",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    results: list[SearchResult] = []
    for item in payload.get("results") or []:
        if not isinstance(item, dict):
            continue
        results.append(
            SearchResult(
                title=str(item.get("title") or "Untitled"),
                url=str(item.get("url") or ""),
                snippet=str(item.get("content") or item.get("snippet") or ""),
            )
        )
    return results[:max_results]


def _brave(query: str, max_results: int, api_key: str) -> list[SearchResult]:
    params = urllib.parse.urlencode({"q": query, "count": max_results})
    payload = _http_json(
        f"https://api.search.brave.com/res/v1/web/search?{params}",
        headers={"Accept": "application/json", "X-Subscription-Token": api_key},
    )
    web = payload.get("web") if isinstance(payload.get("web"), dict) else {}
    results: list[SearchResult] = []
    for item in web.get("results") or []:
        if not isinstance(item, dict):
            continue
        results.append(
            SearchResult(
                title=str(item.get("title") or "Untitled"),
                url=str(item.get("url") or ""),
                snippet=str(item.get("description") or item.get("snippet") or ""),
            )
        )
    return results[:max_results]


def _rows_to_results(query: str, rows: object, max_results: int) -> list[SearchResult]:
    results: list[SearchResult] = []
    for item in rows or []:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "Untitled")
        url = _absolute_http_url(str(item.get("href") or item.get("url") or ""))
        snippet = str(item.get("body") or item.get("snippet") or "")
        if not url or not _relevant(query, title, snippet, url):
            continue
        results.append(SearchResult(title=title, url=url, snippet=snippet))
        if len(results) >= max_results:
            break
    return results


def _ddgs_search(query: str, max_results: int) -> list[SearchResult]:
    try:
        from ddgs import DDGS
    except ImportError:
        try:
            from duckduckgo_search import DDGS  # type: ignore[no-redef]
        except ImportError:
            return []

    for backend in ("auto", "duckduckgo", "bing", "brave"):
        try:
            with DDGS() as client:
                rows = client.text(query, max_results=max_results, backend=backend)
            results = _rows_to_results(query, rows, max_results)
            if results:
                return results
        except Exception:  # noqa: BLE001 — try the next backend
            continue
    return []


def _ddg_html(query: str, max_results: int) -> list[SearchResult]:
    params = urllib.parse.urlencode({"q": query})
    try:
        page = _http_text(
            f"https://html.duckduckgo.com/html/?{params}",
            headers={"User-Agent": _BROWSER_UA},
        )
    except Exception:  # noqa: BLE001
        return []
    links = list(_RESULT_LINK.finditer(page))
    snippets = [_clean_html(match.group("snippet")) for match in _RESULT_SNIPPET.finditer(page)]
    results: list[SearchResult] = []
    for index, match in enumerate(links):
        title = _clean_html(match.group("title"))
        url = _absolute_http_url(html.unescape(match.group("href")))
        snippet = snippets[index] if index < len(snippets) else ""
        if not title or not url:
            continue
        if not _relevant(query, title, snippet, url):
            continue
        results.append(SearchResult(title=title, url=url, snippet=snippet))
        if len(results) >= max_results:
            break
    return results


def _duckduckgo(query: str, max_results: int) -> list[SearchResult]:
    results = _ddg_html(query, max_results)
    if results:
        return results
    return _ddgs_search(query, max_results)


def search_web(query: str, max_results: int = 5) -> list[SearchResult]:
    """Search the public web. Paid providers fall back to DuckDuckGo."""
    cleaned = query.strip()
    if not cleaned:
        return []
    limit = max(1, min(max_results, 10))
    provider, api_key = _settings_search()
    try:
        if provider == "tavily" and api_key:
            paid = _tavily(cleaned, limit, api_key)
            if paid:
                return paid
        if provider == "brave" and api_key:
            paid = _brave(cleaned, limit, api_key)
            if paid:
                return paid
    except Exception:  # noqa: BLE001 — paid search must fall back to DuckDuckGo
        pass
    return _duckduckgo(cleaned, limit)
