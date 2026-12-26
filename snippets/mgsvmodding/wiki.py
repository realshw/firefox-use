"""Read MGSV Modding Wiki articles from the Git-Wiki content container."""

from urllib.parse import quote, urlsplit, urlunsplit

exec(open("snippets/common/navigate.py").read())
exec(open("snippets/common/page_sections.py").read())

MGSVMODDING_WIKI_BASE = "https://mgsvmodding.wiki/"
MGSVMODDING_WIKI_CONTENT = "#git-wiki-content"
MGSVMODDING_WIKI_HOST = "mgsvmodding.wiki"
MGSVMODDING_WIKI_LEGACY_HOSTS = ("mgsvmoddingwiki.github.io", "www.mgsvmodding.wiki")


def mgsvmodding_wiki_url(page):
    """Canonical mgsvmodding.wiki article URL for a page name or full URL.

    Legacy mgsvmoddingwiki.github.io URLs normalize to the canonical host; ampersands and parentheses are
    kept.
    """
    text = str(page).strip()
    if not text:
        raise ValueError("mgsvmodding_wiki_url: empty page")
    if text.startswith(("http://", "https://")):
        parts = urlsplit(text)
        if parts.netloc in MGSVMODDING_WIKI_LEGACY_HOSTS:
            parts = parts._replace(scheme="https", netloc=MGSVMODDING_WIKI_HOST)
        return urlunsplit(parts)
    path = quote(text.replace(" ", "_").strip("/"), safe="/()&_.-")
    return MGSVMODDING_WIKI_BASE + path + "/"


def mgsvmodding_read_page(driver, page, timeout=30):
    """Load a wiki page and return its article text without the Quick Menu or entity-reference sidebar.

    Reads #git-wiki-content instead of page_text. Prints NO_PAGE and returns '' when content never renders.
    """
    # Some pages such as SPCH hang on a subresource until the page-load ceiling; goto() absorbs that
    # timeout and the article is still readable, so this waits on the content node rather than treating the
    # timeout as a load failure.
    url = mgsvmodding_wiki_url(page)
    ready = ("!!document.querySelector('%s')"
             " && (document.querySelector('%s').innerText || '').trim().length > 0" %
             (MGSVMODDING_WIKI_CONTENT, MGSVMODDING_WIKI_CONTENT))
    if not goto(driver, url, timeout=timeout, ready=ready):
        print("NO_PAGE:", url)
        return ""
    text = main_text(driver, selector=MGSVMODDING_WIKI_CONTENT)
    print("MGSVWIKI: %s | %d chars" % ((driver.title or "").replace("\n", " ")[:80], len(text)))
    return text
