"""Read Arch Linux news and package repository pages."""

exec(open("snippets/common/page_sections.py").read())
exec(open("snippets/common/navigate.py").read())


def archlinux_read_news(driver, limit=8, timeout=30):
    """Print and return [{date, title, author, url}] for the newest news entries."""
    # /news is a plain table linking to /news/<slug>/.
    goto(driver, "https://archlinux.org/news/")
    wait_js(driver, '!!document.querySelector(\'a[href^="/news/"]\')', timeout)
    rows = driver.execute_script("""
    return [...document.querySelectorAll('table tbody tr')].map(r => {
      const tds = [...r.querySelectorAll('td')];
      const a = r.querySelector('a[href^="/news/"]');
      return {date: tds[0] ? tds[0].innerText.trim() : '',
              title: a ? a.innerText.trim() : '',
              url: a ? 'https://archlinux.org' + a.getAttribute('href') : '',
              author: tds[2] ? tds[2].innerText.trim() : ''};
    }).filter(r => r.url);
    """)
    for r in rows[:limit]:
        print(r['date'], "|", r['title'][:88], "|", r['author'])
    print("NEWS", len(rows))
    return rows


def archlinux_read_news_item(driver, url_or_slug, limit=5000):
    """Open one news item (full url or bare slug) and print its article text."""
    # Item pages are div.article-content inside div.news-article, not an <article>; narrow to one of them or
    # the nav/footer makes a body dump useless.
    url = url_or_slug if url_or_slug.startswith("http") else \
        "https://archlinux.org/news/" + url_or_slug.strip("/") + "/"
    goto(driver, url)
    wait_js(driver, "!!document.querySelector('.article-content, .news-article')", 30)
    text = driver.execute_script(
        "const e = document.querySelector('.article-content') || document.querySelector('.news-article');"
        "return e ? e.innerText.trim() : ''")
    print("NEWS_ITEM:", driver.title.replace("\n", " ")[:80])
    print(text[:limit] or "NO_ARTICLE")
    return text


def archlinux_search(driver, query, limit=10, timeout=30):
    """Print and return [{repo, arch, name, version, desc, updated, url}]."""
    # The handle the rest of the file takes; every other call here starts from a row this returns.
    goto(driver, "https://archlinux.org/packages/?q=" + query.replace(" ", "+"))
    wait_js(
        driver, '!!document.querySelector(\'a[href*="/x86_64/"], a[href*="/any/"]\')'
        ' || document.body.innerText.indexOf(\'No matching packages found\') >= 0', timeout)
    rows = driver.execute_script("""
    return [...document.querySelectorAll('#pkglist-results tbody tr, table.results tbody tr')].map(r => {
      const tds = [...r.querySelectorAll('td')].map(td => td.innerText.trim());
      const a = r.querySelector('a[href*="/packages/"]');
      return {arch: tds[0] || '', repo: tds[1] || '', name: tds[2] || '', version: tds[3] || '',
              desc: tds[4] || '', updated: tds[5] || '', url: a ? 'https://archlinux.org' + a.getAttribute('href') : ''};
    }).filter(r => r.url);
    """)
    for r in rows[:limit]:
        print("%-9s %-8s %-28s %-12s %s" % (r['repo'], r['arch'], r['name'], r['version'], r['desc'][:60]))
    print("PACKAGES", len(rows))
    return rows


def archlinux_read_info(driver, url_or_name, repo='extra', arch='x86_64', timeout=30, quiet=False):
    r"""Open a package page (full url, or name + repo/arch) and return its fields as a dict.

    Raises RuntimeError on a 404 page instead of reading its heading as a package name.
    """
    # The detail page is a key/value definition list; name and version come from the h2, not its lines. A
    # missing package lands on a 404 page whose h2 starts "404 - Page Not Found"; it has no Architecture
    # line.
    url = url_or_name if url_or_name.startswith("http") else \
        "https://archlinux.org/packages/%s/%s/%s/" % (repo, arch, url_or_name)
    goto(driver, url)
    wait_js(
        driver, "document.body.innerText.indexOf('Architecture:') > 0"
        " || /Page Not Found/i.test(document.body.innerText || '')", timeout)
    text = driver.execute_script("return document.body.innerText")
    title = driver.execute_script("const h = document.querySelector('h2'); return h ? h.innerText.trim() : ''")
    if "Architecture:" not in text:
        raise RuntimeError("archlinux_read_info: no package page at %s (%s)" % (url, title or "not found"))
    d = {'url': url}
    if " " in title:
        d['name'], _, d['version'] = title.partition(" ")
    for line in text.splitlines():
        if "\t" not in line:
            continue
        k, v = line.split("\t", 1)
        key = k.strip().rstrip(":").lower().replace(" ", "_").replace("(", "").replace(")", "")
        if v.strip():
            d[key] = v.strip()
    if not quiet:
        print(
            "%s %s | %s | %s" %
            (d.get('name', url_or_name), d.get('version', '?'), d.get('repository', ''), d.get('description', '')[:70]))
        print("sizes:", d.get('package_size', '?'), "/", d.get('installed_size', '?'), "| built",
              d.get('build_date', '?'), "| by", d.get('maintainers', '?'))
    return d


def archlinux_read_depends(driver, url_or_name, repo='extra', arch='x86_64', limit=60):
    """Print the package's dependencies."""
    # They sit under an h3 beginning "Dependencies"; section(driver, 'Dependencies') matches it by prefix. A
    # missing package raises from archlinux_read_info() instead of reporting a 404 page as an empty
    # dependency list.
    d = archlinux_read_info(driver, url_or_name, repo, arch, quiet=True)
    print("DEPS for", d.get('name', url_or_name), d.get('version', ''))
    body = section(driver, 'Dependencies', limit=6000, show=False)
    deps = [l.strip() for l in body.splitlines()
            if l.strip() and not l.strip().startswith('Show More')]  # the section's own expander
    for x in deps[:limit]:
        print("-", x)
    print("DEPENDS", len(deps))
    return deps
