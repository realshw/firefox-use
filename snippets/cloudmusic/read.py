"""Read cloudmusic's recommendation cards and virtualized song list."""

import json
from selenium.webdriver.common.by import By

exec(open("snippets/common/wait.py").read())

# The first card's own text is the handle on a re-render; the recommendation list keeps its container and
# swaps the cards under it, so counting children says nothing.
_CLOUDMUSIC_FIRST_CARD_JS = ("(function(){const e = document.querySelector('[class*=CardWrapper], [class*=cmd-card]');"
                             "return e ? (e.innerText || '').replace(/\\s+/g, ' ').trim().slice(0, 80) : '';})()")


def _cloudmusic_find_first_card(driver):
    return driver.execute_script("return %s;" % _CLOUDMUSIC_FIRST_CARD_JS)


def _cloudmusic_count_grid_slides(driver, before, timeout=2.5):
    return wait_js(driver, "%s !== %s" % (_CLOUDMUSIC_FIRST_CARD_JS, json.dumps(before)), timeout, tick=0.2)


_CLOUDMUSIC_CARDS_JS = r"""
const out = [];
for (const e of document.querySelectorAll('[class*=CardWrapper], [class*=cmd-card]')) {
  const r = e.getBoundingClientRect();
  if (r.width < 150 || r.left < 240) continue;
  const t = (e.innerText || '').replace(/\s+/g, ' ').trim().replace(/^[\d.]+万?\s+/, '');  // drop the play-count badge
  if (!t || /^[\d.]+万?$/.test(t)) continue;  // bare play-count badge with no title
  out.push(t.slice(0, 80));
}
return out;
"""


def cloudmusic_read_rec_cards(driver):
    """Print every card on the recommendation home, deduped, then restore the scroll position."""
    # The grid is lazily scrolled; playlists, per-genre 每日推荐 and 私人漫游 look alike and cards nest.
    # Collect by text, dedupe, and keep only cards right of the sidebar. The document does not grow: scroll
    # [class*=AppScrollContainer] by most of a viewport and restore scrollTop.
    orig = driver.execute_script(
        "const c = document.querySelector('[class*=AppScrollContainer]'); return c ? c.scrollTop : 0;")
    seen = []
    top = None
    for _ in range(15):
        for line in driver.execute_script(_CLOUDMUSIC_CARDS_JS):
            if line not in seen:
                seen.append(line)
        before = _cloudmusic_find_first_card(driver)
        s = driver.execute_script(
            "const c = document.querySelector('[class*=AppScrollContainer]'); if (!c) return null;"
            "c.scrollTop += c.clientHeight * 0.8;"
            "return [c.scrollTop, c.scrollHeight, c.clientHeight];")
        if s is None:
            break  # no scroll container; every card is already mounted
        if s[0] == top:
            break  # scrollTop did not move: shorter than the viewport
        top = s[0]
        _cloudmusic_count_grid_slides(driver, before)
        if s[0] + s[2] >= s[1] - 2:
            break
    driver.execute_script(
        "const c = document.querySelector('[class*=AppScrollContainer]'); if (c) c.scrollTop = arguments[0];", orig)
    cards = [c for c in seen if not any(c != o and c in o for o in seen)]  # nested cards repeat the same title
    print(f"CARDS: {len(cards)}")
    for c in cards:
        print(" ", c)


_CLOUDMUSIC_FIRST_NUM_JS = ("(function(){const s = document.querySelector('div.tr div.td-num span');"
                            "return s ? (s.textContent || '').trim() : '';})()")


def _cloudmusic_read_first_num(driver):
    return driver.execute_script("return %s;" % _CLOUDMUSIC_FIRST_NUM_JS)


def _cloudmusic_count_window_slides(driver, before, timeout=2.5):
    return wait_js(driver, "%s !== %s" % (_CLOUDMUSIC_FIRST_NUM_JS, json.dumps(before)), timeout, tick=0.2)


def _cloudmusic_collect_rows(driver, rows):
    for r in driver.find_elements(By.CSS_SELECTOR, "div.tr"):
        num_els = r.find_elements(By.CSS_SELECTOR, "div.td-num span")
        title_els = r.find_elements(By.CSS_SELECTOR, "h4.title")
        if not num_els or not title_els:
            continue  # header row / non-song row
        num = (num_els[0].get_attribute("textContent") or "").strip()
        if not num.isdigit():
            continue
        album = r.find_elements(By.CSS_SELECTOR, "div.td-album")
        dur = r.find_elements(By.CSS_SELECTOR, "div.td-duration")
        artists = r.find_elements(By.CSS_SELECTOR, "h5.artists")
        rows[int(num)] = {
            "num": int(num),
            "title": title_els[0].text,
            "artists": artists[0].text if artists else "",
            "album": album[0].text if album else "",
            "duration": dur[0].text if dur else "",
            "playing": bool(r.find_elements(By.CSS_SELECTOR, "div.td-num div.play.playing")),
        }


def _cloudmusic_scroll_by(driver, frac):
    return driver.execute_script(
        "const c = document.querySelector('[class*=AppScrollContainer]'); if (!c) return null;"
        "c.scrollTop = c.scrollTop + c.clientHeight * arguments[0];"
        "return [c.scrollTop, c.scrollHeight, c.clientHeight];", frac)


def _cloudmusic_scroll_to(driver, top):
    return driver.execute_script(
        "const c = document.querySelector('[class*=AppScrollContainer]'); if (!c) return null;"
        "c.scrollTop = arguments[0];"
        "return [c.scrollTop, c.scrollHeight, c.clientHeight];", top)


def cloudmusic_read_songlist(driver):
    """Print every song row of the open list (▶ marks the one playing), then restore the scroll position."""
    # The list is virtualized: only a window of rows is mounted, and the page itself does not scroll. Yank
    # [class*=AppScrollContainer] to the top and step down most of a viewport collecting div.tr rows. The
    # playing row hides its number, but div.td-num div.play.playing marks it; the '#' header is skipped.
    # Virtualized means the DOM is ready when the number under the first mounted row changes, not after a
    # sleep.
    rows = {}

    container = driver.execute_script(
        "const c = document.querySelector('[class*=AppScrollContainer]'); return c ? [c.scrollTop, c.scrollHeight, c.clientHeight] : null;"
    )
    if container and container[0] > 0:
        before = _cloudmusic_read_first_num(driver)
        _cloudmusic_scroll_to(driver, 0)
        _cloudmusic_count_window_slides(driver, before)
    _cloudmusic_collect_rows(driver, rows)
    top = None
    for _ in range(60):
        before = _cloudmusic_read_first_num(driver)
        s = _cloudmusic_scroll_by(driver, 0.75)
        if s is None:
            break  # no scroll container; every row is already in the DOM
        if s[0] == top:
            break  # scrollTop did not move: the list is shorter than the viewport
        top = s[0]
        _cloudmusic_count_window_slides(driver, before)
        _cloudmusic_collect_rows(driver, rows)
        if s[0] + s[2] >= s[1] - 2:
            break
    _cloudmusic_collect_rows(driver, rows)
    if container:
        driver.execute_script(
            "const c = document.querySelector('[class*=AppScrollContainer]'); c.scrollTop = arguments[0];",
            container[0])
    rows = [rows[k] for k in sorted(rows)]
    print(f"SONGLIST: {len(rows)} songs")
    for r in rows:
        mark = "▶" if r["playing"] else " "
        print(f"{mark} {r['num']:02d}. {r['title']} — {r['artists']}  [{r['duration']}]")
