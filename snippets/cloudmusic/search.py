"""Search the cloudmusic web player and play a track from its result cards."""

import json

from selenium.webdriver.common.keys import Keys

exec(open("snippets/cloudmusic/player.py").read())

_CLOUDMUSIC_TOP_SEARCH_JS = r"""
// Two type=search inputs exist: the top one holds the current playlist/track hint and submits catalog queries;
// the lower one is the content search. Pick the top visible input instead of the first in DOM order.
return [...document.querySelectorAll('input[type=search]')].find(e => {
  const r = e.getBoundingClientRect();
  return r.width > 0 && r.height > 0 && r.top < 60;
}) || null;
"""


def cloudmusic_search_tracks(driver, query):
    """Submit query in the player's top search box and wait until result cards or related searches show.

    Leaves vinyl mode first; raises RuntimeError when the top search input or results never appear.
    """
    # Vinyl mode hides the search inputs. The url stays /st/webplayer, so wait for result content naming
    # the query rather than for navigation; the top box is chosen by viewport position because the
    # content-area search box is also type=search and comes first in the DOM on some pages.
    cloudmusic_exit_vinyl_mode(driver)
    inp, ok = wait_value(lambda: driver.execute_script(_CLOUDMUSIC_TOP_SEARCH_JS), timeout=10, tick=0.3)
    if not ok or inp is None:
        raise RuntimeError("top search input not found")
    inp.click()
    inp.send_keys(query)
    inp.send_keys(Keys.ENTER)
    check = ("const q = %s.toLowerCase(); return document.body.innerText.includes('的相关搜索如下') || "
             "[...document.querySelectorAll('[class*=TrackCardWrapper]')].some(c => "
             "(c.innerText || '').toLowerCase().includes(q));" % json.dumps(query))
    if not wait_js(driver, as_expr(check), 15):
        raise RuntimeError("search results for %r never appeared" % (query, ))
    print("SEARCHED:", query)


_CLOUDMUSIC_PLAY_CARD_JS = r"""
const norm = s => (s || '').replace(/\s+/g, ' ').trim();
const want = norm(arguments[0]).toLowerCase();
const cards = [...document.querySelectorAll('[class*=TrackCardWrapper]')].filter(c => {
  const r = c.getBoundingClientRect();
  return r.width > 0 && r.height > 0;
});
const card = cards.find(c => [...c.querySelectorAll('span')].some(s => norm(s.innerText).toLowerCase() === want))
  || cards.find(c => norm(c.innerText).toLowerCase().includes(want));
if (!card) return 'missing';
const btn = card.querySelector('span[aria-label=play]');
if (!btn) return 'no_play';
btn.click();
return 'clicked';
"""


def cloudmusic_play_search_result(driver, title, timeout=15):
    """Play the visible search-result card titled title and return the PLAYING mini-bar state.

    Raises RuntimeError on a missing card, missing play icon, or stalled start.
    """
    # The play control is a span[aria-label=play] inside TrackCardWrapper; a WebDriver click can be
    # intercepted by the cover mask, so it is clicked in JS. The footer may still show the previous track for
    # a moment, so wait for both state PLAYING and the title in the mini bar.
    result = driver.execute_script(_CLOUDMUSIC_PLAY_CARD_JS, title)
    if result != "clicked":
        raise RuntimeError("search result %r: %s" % (title, result))
    want = " ".join(title.split()).lower()
    state, ok = wait_value(lambda: _cloudmusic_player_state(driver),
                           accept=lambda s: s["state"] == "PLAYING" and want in s["title"].lower(),
                           timeout=timeout,
                           tick=0.3)
    if not ok:
        raise RuntimeError("track %r never started playing: %r" % (title, state))
    print("PLAYING:", state)
    return state
