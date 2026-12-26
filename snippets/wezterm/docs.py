"""Read WezTerm's Lua configuration, object and key-assignment documentation pages."""

exec(open("snippets/common/navigate.py").read())
exec(open("snippets/common/page_sections.py").read())

WEZTERM_DOC_BASE = "https://wezterm.org/config/lua/"
WEZTERM_DOC_SELECTOR = "article.md-content__inner"


def wezterm_doc_url(path_or_url):
    """Build a wezterm.org Lua reference URL from a relative path, or return a full URL unchanged.

    Config options live under config/<name>, objects under <Object>, and key assignments under
    keyassignment/<Name>; .html is appended if missing.
    """
    if path_or_url.startswith(("http://", "https://")):
        return path_or_url
    path = path_or_url.strip("/")
    if not path.endswith(".html"):
        path += ".html"
    return WEZTERM_DOC_BASE + path


def wezterm_read_doc(driver, path_or_url, timeout=15):
    """Load one WezTerm Lua reference page and return its article text without the site navigation.

    `path_or_url` may be 'config/default_cwd', 'SpawnCommand', 'keyassignment/SpawnTab' or a full URL.
    """
    # MkDocs wraps the full config-options sidebar inside <main class="md-main">, so main_text()'s default
    # "main" selector still returns menu chrome; read article.md-content__inner instead. A hanging
    # subresource often trips the page-load ceiling after the article has rendered, and goto() absorbs that
    # timeout.
    url = wezterm_doc_url(path_or_url)
    goto(driver, url, timeout=timeout, ready="!!document.querySelector('" + WEZTERM_DOC_SELECTOR + "')")
    text = main_text(driver, selector=WEZTERM_DOC_SELECTOR)
    print("WEZTERM:", driver.title.replace("\n", " ")[:80], "|", len(text), "chars")
    return text
