"""Call DeepSeek's Search and Fetch tool APIs from a tab loaded on api-docs.deepseek.com."""

import json
import os
from urllib.parse import urlsplit

exec(open("snippets/common/fetch.py").read())

DEEPSEEK_API_BASE = "https://api.deepseek.com"
DEEPSEEK_DOCS_URL = "https://api-docs.deepseek.com/guides/search/"
_DEEPSEEK_SEARCH_PATH = "/v1/tools/search"
_DEEPSEEK_FETCH_PATH = "/v1/tools/fetch"


def _deepseek_api_key(api_key=None):
    key = api_key or os.environ.get("DEEPSEEK_API_KEY")
    if not key:
        raise ValueError("deepseek: pass api_key or set DEEPSEEK_API_KEY")
    return key


def _deepseek_api_post(driver, path, payload, api_key=None, timeout=60):
    key = _deepseek_api_key(api_key)
    headers = {"Authorization": "Bearer " + key, "Content-Type": "application/json"}
    text = fetch_text(driver,
                      DEEPSEEK_API_BASE + path,
                      timeout=timeout,
                      opts={
                          "method": "POST",
                          "headers": headers,
                          "body": json.dumps(payload)
                      })
    return json.loads(text)


def deepseek_search_api(driver,
                        query,
                        api_key=None,
                        count=10,
                        need_content=False,
                        ori_question=None,
                        localization=None,
                        timeout=60):
    """Search the live web through /v1/tools/search and return the response dict with a results list.

    Load api-docs.deepseek.com first (CORS). count is 1..50 (default 10); need_content leaves content empty
    when false; ori_question and localization are optional.
    """
    if not isinstance(query, str) or not query.strip() or len(query) > 10000:
        raise ValueError("deepseek_search_api: query must be 1..10000 non-whitespace chars")
    if not isinstance(count, int) or isinstance(count, bool) or not 1 <= count <= 50:
        raise ValueError("deepseek_search_api: count must be an integer from 1 to 50")
    # Query operators (site:, -site:, lang:, after:, before:, quoted phrases and -term exclusions) pass
    # through as written. Billing is per successful request, not per result.
    payload = {"query": query, "count": count, "need_content": bool(need_content)}
    if ori_question is not None:
        payload["ori_question"] = ori_question
    if localization:
        payload["localization"] = localization
    data = _deepseek_api_post(driver, _DEEPSEEK_SEARCH_PATH, payload, api_key=api_key, timeout=timeout)
    print("DEEPSEEK SEARCH: %d results" % len(data.get("results") or []))
    return data


def deepseek_fetch_api(driver, url, api_key=None, timeout=60):
    """Fetch one page as Markdown through /v1/tools/fetch and return {'title', 'content'}.

    url must be HTTP(S) with a host, at most 8192 characters, and no credentials.
    """
    if not isinstance(url, str) or not url or len(url) > 8192:
        raise ValueError("deepseek_fetch_api: url must be 1..8192 characters")
    parts = urlsplit(url)
    if (parts.scheme not in ("http", "https") or not parts.hostname or parts.username is not None
            or parts.password is not None):
        raise ValueError("deepseek_fetch_api: url must be an HTTP(S) URL with a host and no credentials")
    # HTTP 404 means the page had no extractable Markdown and 403 means the fetch security policy refused
    # it. Fetch is limited to 25 QPS per account and also to a per-domain QPS limit, and is billed per
    # successful request.
    data = _deepseek_api_post(driver, _DEEPSEEK_FETCH_PATH, {"url": url}, api_key=api_key, timeout=timeout)
    print("DEEPSEEK FETCH: %s | %d chars" % (data.get("title") or "(untitled)", len(data.get("content") or "")))
    return data
