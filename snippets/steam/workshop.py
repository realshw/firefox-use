"""Search a game's Steam Workshop, read items and metadata, subscribe, and wait for downloads."""

import os
from urllib.parse import quote_plus, urlencode

exec(open("snippets/common/navigate.py").read())
exec(open("snippets/common/fetch.py").read())
exec(open("snippets/common/download.py").read())

STEAM_WORKSHOP_BROWSE = "https://steamcommunity.com/workshop/browse/"
STEAM_APPID_GARRYSMOD = 4000
STEAM_FILE_DETAILS_URL = "https://api.steampowered.com/ISteamRemoteStorage/GetPublishedFileDetails/v1/"

_STEAM_CARD_JS = r"""
const clean = s => (s || '').replace(/\s+/g, ' ').trim();
const cards = new Map();
document.querySelectorAll('a[href*="sharedfiles/filedetails/?id="]').forEach(a => {
  const card = a.closest('[class*="Panel"]') && a.parentElement.parentElement;
  if (!card || cards.has(a.href)) return;
  const img = a.querySelector('img');
  // innerText must be split before clean(); collapsing whitespace first glues title and author into one line.
  const txt = card.innerText.split('\n').map(clean).filter(Boolean);
  cards.set(a.href, {title: clean(img && img.alt) || txt[0] || '', url: a.href,
                     author: (txt.find(t => t.startsWith('By ')) || '').slice(3),
                     thumb: img ? img.src : null});
});
return [...cards.values()].filter(c => c.title);
"""

_STEAM_CARD_READY_JS = "document.querySelectorAll('a[href*=\"sharedfiles/filedetails/?id=\"]').length > 0"
# A zero-result browse page has no cards; its count text ("0 entries matching ..." or "no items matching")
# ends the wait instead of letting it burn the timeout.
_STEAM_BROWSE_READY_JS = (
    "(%s) || /\\b0\\s+entries\\s+matching|\\bno items matching/i.test(document.body.innerText || '')" %
    _STEAM_CARD_READY_JS)

_STEAM_TOTAL_JS = r"""
// "N entries matching ..." is the only place the count is stated, and it has no element of its own; read
// it off the page text.
const m = document.body.innerText.match(/([\d,]+)\s+entr(?:y|ies)\s+matching/);
return m ? m[1] : '';
"""

_STEAM_DETAIL_JS = r"""
const clean = s => (s || '').replace(/[\u00a0\s]+/g, ' ').trim();
// The stat table flattens into innerText as labels then values; some keep their value on the same line,
// while File Size / Posted / Updated sit on three lines above their three values. Read the sizes as one
// group, never by asking each label for the next line.
const txt = document.body.innerText.replace(/\u00a0/g, ' ');
const one = re => { const m = txt.match(re); return m ? clean(m[1]) : ''; };
const sizes = txt.match(/File Size\nPosted\nUpdated\n([^\n]+)\n([^\n]+)\n([^\n]+)/);
return {
  title: clean((document.querySelector('.workshopItemTitle') || {}).innerText || document.title),
  content_type: one(/Content Type:\s*([^\n]+)/),
  addon_type: one(/Addon Type:\s*([^\n]+)/),
  tags: one(/Addon Tags:\s*([^\n]+)/),
  size: sizes ? clean(sizes[1]) : '', posted: sizes ? clean(sizes[2]) : '',
  updated: sizes ? clean(sizes[3]) : '',
  ratings: one(/([\d,]+) ratings/),
  visitors: one(/([\d,]+)\s+Unique Visitors/), subscribers: one(/([\d,]+)\s+Current Subscribers/),
  favorites: one(/([\d,]+)\s+Current Favorites/), collections: one(/See all ([\d,]+) collections/),
  // friendBlockContent carries the online status under the name; the name is the first raw line, not a cleaned one.
  author: (((document.querySelector('.friendBlockContent') || {}).innerText || '').split('\n')[0] || '').trim(),
  url: location.href
};
"""


def steam_workshop_url(appid, query, page=1, sort="textsearch", section="readytouseitems"):
    """Build a browse url: appid, query text, page (1-based) and the sort and section Steam itself uses."""
    url = (STEAM_WORKSHOP_BROWSE + "?appid=%d&searchtext=%s&browsesort=%s&section=%s" %
           (appid, quote_plus(query), sort, section))
    if page > 1:
        url += "&p=%d" % page
    return url


def steam_goto_workshop(driver, appid, query, page=1, sort="textsearch", section="readytouseitems", timeout=30):
    """Load one Workshop browse page and wait for the item cards; return the "N entries matching" count.

    Polls on the image-based card JS rather than on body text.
    """
    # The cards mount after the shell; reading straight after goto() hands back 0 cards on an otherwise
    # loaded page.
    url = steam_workshop_url(appid, query, page, sort, section)
    goto(driver, url, timeout)
    if not wait_js(driver, _STEAM_BROWSE_READY_JS, timeout):
        print("WORKSHOP: no cards on %s" % url)
    total = driver.execute_script("return (function(){%s})();" % _STEAM_TOTAL_JS) or "?"
    print("WORKSHOP: %s | %s | entries matching %s | %s" % (driver.title, query, total, driver.current_url))
    return total


def steam_read_workshop_items(driver):
    """The cards on the current browse page as [{title, url, author, extra, thumb}]."""
    # Cards are found by their filedetails link because every layout class is a hash; the title is the
    # cover image's alt, not a heading selector.
    return driver.execute_script("return (function(){%s})();" % _STEAM_CARD_JS) or []


def steam_read_item(driver, url=None, timeout=30):
    """Load one item page (or read the open one) and return its stats dict, or None if it has no title.

    The stat block is scraped out of innerText keyed by Steam's own labels.
    """
    # The markup has no stable ids, and the numbers carry thousands separators as text.
    if url:
        goto(driver, url, timeout)
        wait_js(
            driver, "(document.querySelector('.workshopItemTitle')||{}).innerText && "
            "document.body.innerText.indexOf('Subscribers') > 0", timeout)
    info = driver.execute_script("return (function(){%s})();" % _STEAM_DETAIL_JS)
    if not info or not info.get("title"):
        print("ITEM: no title on %s" % driver.current_url)
        return None
    return info


def steam_read_description(driver, url=None, timeout=30):
    """The item's DESCRIPTION block as text, blank when the page has none.

    Read from .workshopItemDescription rather than innerText so author line breaks survive.
    """
    # The surrounding chrome (comments, required items) would otherwise swamp the description.
    if url:
        goto(driver, url, timeout)
    return driver.execute_script("return (function(){const e=document.querySelector('.workshopItemDescription');"
                                 "return e ? e.innerText : '';})()") or ""


def steam_print_items(rows, n=20):
    """Print title, author and url for the first n cards."""
    for i, r in enumerate(rows[:n], 1):
        print("%d. %s  [by %s]  %s" % (i, r["title"], r["author"], r["url"]))
    print("SHOWN: %d of %d" % (min(n, len(rows)), len(rows)))


def steam_read_workshop_details(driver, items, timeout=60):
    """Workshop item metadata dicts from Steam's API for one item id or an iterable of ids.

    The endpoint only accepts POST with a form-encoded body; the tab must be on a Steam community page.
    """
    # Responds 405 to GET; IPublishedFileService/GetDetails and GetUGCFileDetails need a key or answer CORS
    # errors. file_url is often empty for subscription-only items; hcontent_file is the UGC id, and an
    # unknown item comes back with result 0.
    if isinstance(items, (str, int)):
        items = [items]
    ids = [str(item).strip() for item in items]
    if not ids:
        return []
    body = urlencode([("itemcount", str(len(ids)))] + [("publishedfileids[%d]" % i, item_id)
                                                       for i, item_id in enumerate(ids)])
    data = fetch_json(driver,
                      STEAM_FILE_DETAILS_URL,
                      timeout=timeout,
                      opts={
                          "method": "POST",
                          "headers": {
                              "Content-Type": "application/x-www-form-urlencoded"
                          },
                          "body": body,
                      })
    rows = (data.get("response") or {}).get("publishedfiledetails")
    if not isinstance(rows, list):
        raise RuntimeError("steam_read_workshop_details: unexpected response %r" % (data, ))
    print("WORKSHOP: %d details" % len(rows))
    return rows


def steam_download_workshop_item(driver, item, directory=None, timeout=120, min_size=1):
    """Download a Workshop item's payload through Firefox when its metadata carries file_url; return its path.

    Raises RuntimeError when file_url is empty.
    """
    # Older Workshop uploads include a file_url in GetPublishedFileDetails; subscription-only items leave
    # it empty, and the Steam client has to download those (steam_subscribe_item then
    # steam_wait_workshop_item). The tab must already be on a Steam community page for the API POST;
    # GetUGCFileDetails needs a key.
    item_id = str(item).strip()
    rows = steam_read_workshop_details(driver, item_id, timeout=min(timeout, 60))
    row = next((r for r in rows if str(r.get('publishedfileid')) == item_id), rows[0] if rows else {})
    file_url = row.get("file_url") or ""
    if not file_url:
        raise RuntimeError("steam: item %s has no file_url; subscribe it and wait for the Steam client" % item_id)
    return download_url(driver, file_url, directory=directory, timeout=timeout, min_size=min_size)


STEAM_ROOT_DEFAULT = "/var/games/Steam"


def steam_workshop_item_dir(appid, item_id, root=STEAM_ROOT_DEFAULT):
    """The item's finished content directory under steamapps/workshop/content, or None when absent."""
    path = os.path.join(root, "steamapps", "workshop", "content", str(appid), str(item_id))
    return path if os.path.isdir(path) else None


def steam_wait_workshop_item(appid, item_id, root=STEAM_ROOT_DEFAULT, timeout=120, tick=1.0, stable_ticks=2):
    """Wait until the item's content files are present and stop changing, then return that directory.

    Returns None after timeout.
    """
    # Steam downloads into steamapps/workshop/downloads/<appid>/<item_id>/ and only later moves the
    # finished files to content/<appid>/<item_id>/; files still under downloads are not committed yet. The
    # caller reports a stalled download instead of mistaking it for a zero-byte success.
    content = os.path.join(root, "steamapps", "workshop", "content", str(appid), str(item_id))
    downloads = os.path.join(root, "steamapps", "workshop", "downloads", str(appid), str(item_id))

    def read():
        if not os.path.isdir(content):
            return None
        if os.path.isdir(downloads) and os.listdir(downloads):
            return None
        files = []
        for dirpath, _, names in os.walk(content):
            for name in names:
                p = os.path.join(dirpath, name)
                try:
                    files.append((os.path.relpath(p, content), os.path.getsize(p)))
                except OSError:
                    pass
        return tuple(sorted(files)) if files else None

    files, settled = wait_value(read, timeout=timeout, tick=tick, stable_ticks=stable_ticks)
    if not settled:
        print("WORKSHOP: item %s/%s not ready after %.0fs" % (appid, item_id, timeout))
        return None
    print("WORKSHOP: item %s/%s ready (%d files, %d bytes): %s" %
          (appid, item_id, len(files), sum(s for _, s in files), content))
    return content


STEAM_WORKSHOP_ITEM = "https://steamcommunity.com/sharedfiles/filedetails/?id=%s"

_STEAM_ITEM_STATE_JS = r"""
const clean = s => (s || '').replace(/\s+/g, ' ').trim();
const btn = document.querySelector('#SubscribeItemBtn');
const modal = [...document.querySelectorAll('.newmodal')]
  .find(e => /Additional Required Items/i.test(e.innerText || ''));
return {
  button: btn ? clean(btn.innerText) : '',
  subscribed: btn ? /\b(unsubscribe|subscribed)\b/i.test(clean(btn.innerText)) : null,
  modal: modal ? {
    title: clean((modal.querySelector('.title_text') || {}).innerText || ''),
    buttons: [...modal.querySelectorAll('.btn_green_steamui,.btn_blue_steamui,.btn_grey_steamui')]
      .map(e => clean(e.innerText))
  } : null
};
"""

_STEAM_SUBSCRIBE_SETTLED_JS = (
    "!!document.querySelector('.newmodal') || "
    "/\\b(unsubscribe|subscribed)\\b/i.test((document.querySelector('#SubscribeItemBtn')||{}).innerText||'')")


def steam_workshop_item_url(item):
    """The Workshop item page url for an item id (or an already complete url)."""
    item = str(item).strip()
    return item if item.startswith("http") else STEAM_WORKSHOP_ITEM % item


def steam_item_state(driver):
    """Read the subscribe button and any required-items modal on the current Workshop item page.

    subscribed is None when there is no #SubscribeItemBtn; modal is None unless the dialog is showing.
    """
    return driver.execute_script("return (function(){%s})();" % _STEAM_ITEM_STATE_JS) or {}


def _steam_click_modal_button(driver, label):
    return driver.execute_script(
        """
const want = arguments[0].toLowerCase();
const buttons = [...document.querySelectorAll(
  '.newmodal .btn_green_steamui, .newmodal .btn_blue_steamui, .newmodal .btn_grey_steamui')];
const b = buttons.find(e => (e.innerText || '').replace(/\\s+/g, ' ').trim().toLowerCase() === want);
if (!b) return false;
b.click();
return true;
""", label)


def steam_subscribe_item(driver, item, dry_run=True, all_required=False, timeout=30):
    """Subscribe an item and return the resulting state dict; dry_run only reports what would be clicked.

    Handles the "Additional Required Items" dialog; all_required=True chooses Subscribe to All.
    Already-subscribed items do nothing.
    """
    url = steam_workshop_item_url(item)
    goto(driver, url, timeout)
    wait_js(driver, "!!(document.querySelector('#SubscribeItemBtn') || {}).innerText", timeout)
    state = steam_item_state(driver)
    if state.get("subscribed"):
        print("WORKSHOP: already subscribed:", state.get("button"), url)
        return state
    if not state.get("button"):
        print("WORKSHOP: no subscribe button on", url)
        return state
    if dry_run:
        print("WORKSHOP: DRY RUN would click %r on %s" % (state.get("button"), url))
        return state
    driver.find_element("id", "SubscribeItemBtn").click()
    wait_js(driver, _STEAM_SUBSCRIBE_SETTLED_JS, timeout)
    state = steam_item_state(driver)
    if state.get("modal"):
        label = "Subscribe to All" if all_required else "Subscribe to Just This Item"
        if _steam_click_modal_button(driver, label):
            print("WORKSHOP: answered required-items modal with %r" % label)
        else:
            print("WORKSHOP: required-items modal has no %r button: %s" % (label, state["modal"].get("buttons")))
            return state
        wait_js(
            driver,
            "/\\b(unsubscribe|subscribed)\\b/i.test((document.querySelector('#SubscribeItemBtn')||{}).innerText||'')",
            timeout)
        state = steam_item_state(driver)
    print("WORKSHOP: subscribed=%s button=%r url=%s" % (state.get("subscribed"), state.get("button"), url))
    return state
