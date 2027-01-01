"""List open tabs and close unused ones without losing the session's place."""

from selenium.common.exceptions import NoSuchWindowException, WebDriverException


def _active_handle(driver):
    try:
        return driver.current_window_handle
    except NoSuchWindowException:
        # The tab the session was on was discarded; adopt the first surviving tab so later calls recover.
        for handle in driver.window_handles:
            try:
                driver.switch_to.window(handle)
                return handle
            except WebDriverException:
                continue
    return None


def tabs_list(driver):
    """Return [{handle, title, url, current}] for every open tab and restore the original tab.

    Privileged tabs such as about:newtab refuse title or url reads; they stay with empty strings.
    """
    current = _active_handle(driver)
    rows = []
    try:
        for handle in driver.window_handles:
            try:
                driver.switch_to.window(handle)
                rows.append({
                    'handle': handle,
                    'title': driver.title or '',
                    'url': driver.current_url or '',
                    'current': handle == current,
                })
            except WebDriverException:
                rows.append({'handle': handle, 'title': '', 'url': '', 'current': handle == current})
    finally:
        target = current or next((row['handle'] for row in rows), None)
        if target is not None:
            try:
                driver.switch_to.window(target)
            except WebDriverException:
                pass
    return rows


def tabs_close(driver, handles=None, match=None, keep=None, dry_run=True):
    """Close matching tabs and return {'closed': [...], 'would_close': [...], 'skipped': [...], 'remaining': n}.

    handles matches full handles or prefixes; match closes url substrings; keep protects url substrings.
    dry_run defaults True. The last tab is never closed; returns to the original tab when it still exists.
    """
    if isinstance(handles, str):
        handles = (handles, )
    if isinstance(match, str):
        match = (match, )
    if isinstance(keep, str):
        keep = (keep, )
    selectors = list(handles or ())
    if not selectors and not match:
        raise ValueError("tabs_close: give handles or match")
    original = _active_handle(driver)
    result = {'closed': [], 'would_close': [], 'skipped': [], 'remaining': 0}
    for handle in list(driver.window_handles):
        try:
            driver.switch_to.window(handle)
            url = driver.current_url or ''
        except WebDriverException:
            continue
        if selectors and not any(handle == s or handle.startswith(s) for s in selectors):
            continue
        if match and not any(s in url for s in match):
            continue
        if keep and any(s in url for s in keep):
            result['skipped'].append({'handle': handle, 'url': url, 'reason': 'keep'})
            continue
        if len(driver.window_handles) <= 1:
            result['skipped'].append({'handle': handle, 'url': url, 'reason': 'last_tab'})
            continue
        if dry_run:
            result['would_close'].append(handle)
            continue
        try:
            driver.close()
            result['closed'].append(handle)
        except WebDriverException as e:
            result['skipped'].append({'handle': handle, 'url': url, 'reason': str(e)[:120]})
    try:
        remaining = driver.window_handles
        if original in remaining:
            driver.switch_to.window(original)
        elif remaining:
            driver.switch_to.window(remaining[0])
    except WebDriverException:
        remaining = []
    result['remaining'] = len(remaining)
    print("TABS: %s %d | skipped %d | remaining %d" %
          ("would close" if dry_run else "closed", len(result['would_close'] if dry_run else result['closed']),
           len(result['skipped']), result['remaining']))
    return result
