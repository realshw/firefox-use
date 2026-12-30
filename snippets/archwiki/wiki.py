"""Search the ArchWiki; read an article's text, command blocks and notice boxes."""

from urllib.parse import quote

exec(open("snippets/common/page_sections.py").read())
exec(open("snippets/common/navigate.py").read())


def archwiki_open_page(driver, title, timeout=30):
    """Load an article by title (spaces or underscores); return the page text."""
    # Titles are /title/With_Underscores (spaces normalize). Read .mw-parser-output through
    # common/page_sections.py.
    goto(driver, "https://wiki.archlinux.org/title/" + quote(title.strip().replace(" ", "_"), safe="_()/:.-"))
    wait_js(driver, "!!document.querySelector('.mw-parser-output')", timeout)
    print("ARCHWIKI:", driver.title.replace("\n", " ")[:80])
    return page_text(driver)


def archwiki_read_code_blocks(driver, limit=30, pattern=None, show=True):
    """Commands from the article's <pre> blocks; pattern filters with a JS regex string."""
    # These <pre> blocks hold the real commands the wiki adds over plain page text.
    blocks = driver.execute_script(
        "return [...document.querySelectorAll('.mw-parser-output pre')].map(e => e.innerText.trim())")
    if pattern:
        blocks = [
            b for b in blocks if driver.execute_script("return new RegExp(arguments[0]).test(arguments[1])", pattern, b)
        ]
    if show:
        for b in blocks[:limit]:
            print("```")
            print(b)
            print("```")
    print("CODE_BLOCKS", len(blocks))
    return blocks


def archwiki_read_notes(driver, kind=None, show=True):
    """Warning, note and tip boxes (kind filters on the template class, e.g. 'warning')."""
    # These templates are the other thing the wiki adds over plain page text.
    sel = '[class*="archwiki-template-box"]'
    boxes = driver.execute_script("""
    return [...document.querySelectorAll('%s')].map(e => ({cls: (typeof e.className === 'string' ? e.className : ''),
                                                          text: e.innerText.trim()}));
    """ % sel)
    if kind:
        boxes = [b for b in boxes if kind.lower() in b['cls'].lower()]
    if show:
        for b in boxes:
            print("[box]", b['text'][:400].replace("\n", " "))
    print("BOXES", len(boxes))
    return boxes


def archwiki_search(driver, query, limit=10, timeout=30):
    """Print and return [{title, url, snippet}] for an ArchWiki full-text search."""
    # index.php?search=<q>&fulltext=1: fulltext=1 is required, or the result is the "go to title" page. Pair
    # .mw-search-result-heading with the .searchresult div by index. The top hit is often a #REDIRECT stub
    # and matching is loose; do not dedupe, since the redirect is frequently the canonical name.
    goto(driver, "https://wiki.archlinux.org/index.php?search=" + quote(query) + "&fulltext=1")
    wait_js(driver, "!!document.querySelector('.mw-search-result-heading, .mw-search-nonefound')", timeout)
    rows = driver.execute_script("""
    const heads = [...document.querySelectorAll('.mw-search-result-heading')];
    const snips = [...document.querySelectorAll('.searchresult')];
    return heads.map((h, i) => {
      const a = h.querySelector('a');
      return {title: h.innerText.trim(),
              url: a ? 'https://wiki.archlinux.org' + a.getAttribute('href') : '',
              snippet: snips[i] ? snips[i].innerText.trim().slice(0, 200) : ''};
    });
    """)
    for r in rows[:limit]:
        print("-", r['title'], "|", r['snippet'][:110].replace("\n", " "), "|", r['url'])
    print("RESULTS", len(rows))
    return rows
