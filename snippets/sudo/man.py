"""Read sudo.ws manual pages and return the contextual text around search terms."""

from urllib.parse import quote

exec(open("snippets/common/navigate.py").read())
exec(open("snippets/common/page_sections.py").read())

SUDO_MAN_BASE = "https://www.sudo.ws/docs/man/"


def sudo_man_url(page="sudoers", version="1.9.17"):
    """Build the sudo.ws manual-page URL for page at version; the trailing slash is required."""
    # Manual pages are versioned at /docs/man/<version>/<name>.man/ (for example sudoers.man and sudo.man).
    return (SUDO_MAN_BASE + quote(str(version).strip("/"), safe=".-") + "/" + quote(str(page).strip("/"), safe=".-") +
            ".man/")


def sudo_read_man(driver, page="sudoers", version="1.9.17", timeout=30):
    """Load a sudo.ws manual page and return its article text; raise RuntimeError when it does not load."""
    # The site puts its navigation beside the article and renders the article under article.gdoc-markdown;
    # page_text() returns the navigation too, while main_text() with that selector returns only the manual.
    url = sudo_man_url(page, version)
    if not goto(driver, url, timeout=timeout):
        raise RuntimeError("sudo_read_man: page did not load at " + driver.current_url)
    text = main_text(driver, selector="article.gdoc-markdown")
    print("SUDO MAN: %s(%s) -> %d chars" % (page, version, len(text)))
    return text


def sudo_man_terms(driver, terms, page="sudoers", version="1.9.17", context=300, timeout=30, text=None):
    """Print and return {term: context} for each literal term found in a sudo manual page.

    Matches whitespace-collapsed text, so phrases broken across lines still match; missing terms are
    omitted. text replaces the page read when given.
    """
    if isinstance(terms, str):
        terms = (terms, )
    if text is None:
        text = sudo_read_man(driver, page, version, timeout)
    collapsed = " ".join(text.split())
    found = {}
    for term in terms:
        i = collapsed.find(term)
        if i < 0:
            print("KW", term, "MISS")
            continue
        snippet = collapsed[max(0, i - context):i + context + len(term)]
        found[term] = snippet
        print("KW", term, "IDX", i)
        print(snippet)
    return found
