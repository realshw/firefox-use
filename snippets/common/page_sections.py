"""Read page text, headings and paragraphs, find text lines, and pull a long document section by section."""

import re

exec(open("snippets/common/output.py").read())


def page_text(driver, out_path=None):
    """innerText of the current page, optionally cached to out_path."""
    t = driver.execute_script("return document.body.innerText")
    if out_path:
        save_text(t, out_path)
    return t


def main_text(driver, out_path=None, selector="main"):
    """innerText of the main content container, falling back to body, optionally cached to out_path.

    selector changes the preferred container.
    """
    # Documentation sites wrap navigation and sidebars in body, so page_text() returns menu chrome around
    # the article; reading <main> first gives the useful text.
    t = driver.execute_script(
        "const e = document.querySelector(arguments[0]) || document.body;"
        " return e ? e.innerText : '';", selector)
    if out_path:
        save_text(t, out_path)
    return t


def paragraphs(driver, selector="article p, main p", min_chars=60, limit=None):
    """Visible text of matching paragraphs in document order, trimmed and filtered by min_chars.

    `limit` caps the returned list after filtering.
    """
    # The default selector suits article pages; a site whose body sits elsewhere may need its own container.
    found = []
    for p in driver.find_elements("css selector", selector):
        try:
            text = p.text.strip()
        except Exception:
            continue
        if len(text) >= min_chars:
            found.append(text)
            if limit is not None and len(found) >= limit:
                break
    return found


def headings(driver, tags=("h1", "h2", "h3", "h4")):
    """Every heading on the page as [(tag, text)] in document order."""
    # Headings are walked as *elements*, never by text offset.
    js = ("return [...document.querySelectorAll('" + ",".join(tags) + "')]"
          ".map(h => [h.tagName, h.innerText.trim()]).filter(x => x[1])")
    return driver.execute_script(js)


def outline(driver, tags=("h2", "h3")):
    """Print the heading skeleton; a cheap way to decide what to pull before pulling it."""
    hs = headings(driver, tags)
    for tag, text in hs:
        print(tag.lower(), text)
    print("HEADINGS", len(hs))
    return hs


_SECTION_JS = """
const name = arguments[0].trim().toLowerCase();
const hs = [...document.querySelectorAll('h1,h2,h3,h4')];
const t = h => h.innerText.trim();
const target = hs.find(h => t(h) === arguments[0].trim())
            || hs.find(h => t(h).toLowerCase() === name)
            || hs.find(h => t(h).toLowerCase().includes(name));
if (!target) return null;
const isH = e => /^H[1-4]$/.test(e.tagName);
const isEdit = e => /mw-editsection/.test(typeof e.className === 'string' ? e.className : '');
let start = target;   // climb out of a heading-only wrapper (MediaWiki's div.mw-heading)
while (start.parentElement && start.parentElement !== document.body) {
  const p = start.parentElement;
  if ([...p.children].every(c => c === start || isEdit(c))) start = p; else break;
}
const lvl = parseInt(target.tagName[1], 10);
let out = [], cur = start.nextElementSibling;
while (cur) {
  const h = isH(cur) ? cur : cur.querySelector('h1,h2,h3,h4');
  if (h && parseInt(h.tagName[1], 10) <= lvl) break;   // next same-or-higher heading
  out.push(cur.innerText.trim());
  cur = cur.nextElementSibling;
}
return out.join('\\n').trim();
"""


def section(driver, name, limit=2000, show=True):
    """Text of one section by heading text; falls back to page text slicing.

    Prints the section unless show=False; returns '' when no heading matches.
    """
    # The walk climbs out of heading-only wrappers; a section includes its subsections.
    body = driver.execute_script(_SECTION_JS, name)
    if body is None:
        t = page_text(driver)
        i = t.rfind("\n" + name + "\n")
        if i < 0:
            print("NO_SECTION:", name)
            return ''
        body = t[i:i + limit].strip()
    if show:
        print("## " + name)
        print(body[:limit])
    return body


def _term_regex(terms, flags=0):
    terms = [str(term) for term in terms]
    if not terms:
        return re.compile("(?!)", flags)
    return re.compile("|".join(re.escape(term) for term in terms), flags)


def sections_find(driver, term, context=200, limit=12, pattern=None, text=None):
    """Print snippets around each hit of term; return the total hit count.

    term is one literal or an iterable; pattern replaces term as a regex; text replaces the page read.
    """
    t = page_text(driver) if text is None else text
    if pattern is not None:
        rx = re.compile(pattern) if isinstance(pattern, str) else pattern
    elif isinstance(term, str):
        rx = re.compile(re.escape(term))
    else:
        rx = _term_regex(term)
    hits = [m.start() for m in rx.finditer(t)]
    for h in hits[:limit]:
        print(">>", t[max(0, h - context):h + context].replace("\n", " "))
    return len(hits)


def count(driver, *terms):
    """How many times each term occurs on the page; a crude but handy emphasis gauge."""
    t = page_text(driver).lower()
    for term in terms:
        print("%-14s x%d" % (term, t.count(term.lower())))


def lines_find(driver, pattern, text=None, limit=30, width=300):
    """Print and return page lines matching pattern, whitespace collapsed per line.

    pattern may be a regex string, compiled pattern, or an iterable of literal terms (case-insensitive).
    text replaces the page read; at most `limit` print, all matching lines return.
    """
    t = page_text(driver) if text is None else text
    if isinstance(pattern, str):
        rx = re.compile(pattern, re.I)
    elif isinstance(pattern, (list, tuple, set, frozenset)):
        rx = _term_regex(pattern, re.I)
    else:
        rx = pattern
    hits = []
    for raw in t.splitlines():
        line = re.sub(r"\s+", " ", raw).strip()
        if line and rx.search(line):
            hits.append(line)
            if len(hits) <= limit:
                print("-", line[:width])
    print("LINES", len(hits))
    return hits
