"""Keep the session on the right tab, load a url, and wait until the page is ready."""

from urllib.parse import urlsplit

from selenium.common.exceptions import NoSuchWindowException, TimeoutException, WebDriverException

exec(open("snippets/common/wait.py").read())


def _bare(host):
    return host[4:] if host.startswith("www.") else host


def site_tab(driver, url):
    """Leave the session on a tab already on url's host; open a tab when the current one is elsewhere.

    Raises ValueError when url has no host.
    """
    # Every snippet that loads a page hands its url here first; this keeps the page the user is reading on
    # its url. The tab already on that host is reused (a second call costs nothing); anything else gets its
    # own tab.
    host = _bare(urlsplit(url).hostname or "")
    if not host:
        raise ValueError("site_tab: no host in %r" % (url, ))
    try:
        here = _bare(urlsplit(driver.current_url or "").hostname or "")
    except WebDriverException:
        here = ""  # a privileged tab (about:newtab) refuses the query; it is not ours to navigate
    # Hosts are compared whole; a subdomain never folds into its parent, and only a leading "www." folds.
    if host == here:
        return
    try:
        driver.switch_to.new_window("tab")
    except NoSuchWindowException:
        for handle in driver.window_handles:
            try:
                driver.switch_to.window(handle)
                driver.current_url
                driver.switch_to.new_window("tab")
                return
            except WebDriverException:
                continue
        print("TAB: session lost its window; run driver = reattach()")
        raise


def tab_with(driver, markers):
    """Switch to the first tab whose url holds one of `markers`; None when no tab does.

    `markers` is a substring or a tuple. Privileged tabs are skipped; focus stays on the tab where the scan
    stopped.
    """
    if isinstance(markers, str):
        markers = (markers, )
    # Match in window order with the current tab included; an already-open player, video or account tab is
    # adopted this way instead of a second one being opened. Privileged tabs (about:newtab) refuse the url
    # query; skip them so the scan does not stop before the tab behind them. A caller that only wanted the
    # handle puts focus back with switch_to().
    for handle in driver.window_handles:
        try:
            driver.switch_to.window(handle)
            url = driver.current_url or ""
        except WebDriverException:
            continue  # privileged, or discarded since the scan started
        if any(marker in url for marker in markers):
            return handle
    return None


def switch_to(driver, handle):
    """Switch back to `handle`; False when that tab is gone."""
    # Firefox discards an unloaded background tab, handle and all; a remembered handle may no longer be in
    # window_handles. Stay on whatever is left rather than failing after work that already succeeded.
    try:
        if handle in driver.window_handles:
            driver.switch_to.window(handle)
            return True
    except WebDriverException:
        pass
    return False


def goto(driver, url, timeout=25, tick=0.5, ready=None):
    """Move the session to url's host, navigate, then wait until the page is ready.

    Absorbs load timeouts. Returns False for a download trigger or an about:neterror page. `ready` overrides
    the default innerText wait with a JS expression.
    """
    # site_tab() keeps the page the user is reading on its url and navigates only a tab on this host.
    site_tab(driver, url)
    before = driver.current_url
    # driver.get() raises TimeoutException whenever one subresource never settles, but by then the document
    # is usually rendered: news sites leave an ad or analytics request hanging forever while the article is
    # readable. Absorb the timeout instead of re-navigating.
    try:
        driver.get(url)
    except TimeoutException:
        # A url that triggers a file download never replaces the page; a timeout that leaves the old url
        # returns False instead of treating the stale body as the new page.
        now = driver.current_url
        if now == before and now != url:
            print("GOTO: stayed on %s; the url likely triggered a download" % now)
            return False
        print("GOTO: load timed out at the page-load ceiling; reading what rendered")
    except WebDriverException as exc:
        # A reset or DNS failure leaves Firefox on about:neterror and raises instead of returning; keep the
        # loop going so the caller can report the error page and try the next url. Return False immediately
        # rather than waiting out the ready timeout.
        if "Reached error page" not in str(exc) and "about:neterror" not in str(exc):
            raise
        print("GOTO: reached the browser error page; not waiting for page content")
        return False
    # The default wait is on innerText, which needs layout; pass `ready` when a DOM node, not paint, is the
    # signal.
    ok = wait_js(driver, ready or "!!(document.body && document.body.innerText.trim())", timeout, tick)
    if not ok:
        print("GOTO: not ready after %.0fs (%s)" % (timeout, driver.current_url))
    return ok
