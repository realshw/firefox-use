"""Read a bilibili video page, pause, resume and restart the video open in a tab, and prove the media clock moved."""

import json

exec(open("snippets/common/navigate.py").read())

BILIBILI_VIDEO_BASE = 'https://www.bilibili.com/video/'
_BILIBILI_VIDEO_URLS = ('/video/', '/bangumi/play/')
_BILIBILI_VIDEO_PAGE_JS = r"""
const txt = s => { const e = document.querySelector(s); return e ? (e.innerText || '').trim() : ''; };
const meta = document.querySelector('meta[name=description]');
return {
  title: (document.title || '').trim(),
  desc: txt('.desc-info-text, .video-desc-container, .basic-desc-info'),
  tags: [...document.querySelectorAll('.tag-link, a[href*="/tag/"]')]
          .map(a => (a.innerText || '').trim()).filter(Boolean),
  meta: meta ? (meta.content || '').trim() : '',
};
"""
_BILIBILI_VIDEO_STATE_JS = r"""
const v = document.querySelector('video');
if (!v) return null;
return {paused: v.paused, t: v.currentTime, d: v.duration, muted: v.muted, vol: v.volume};
"""


def _bilibili_open_video_tab(driver):
    if not tab_with(driver, _BILIBILI_VIDEO_URLS):
        print('NO_VIDEO_TAB')
        return False
    print('TAB:', driver.title[:60])
    return True


def bilibili_read_video_page(driver, bvid=None, timeout=25):
    """{title, url, desc, tags, meta} for the open video page, or navigate to bvid/full url first.

    Returns {} when no video tab exists.
    """
    # The DOM tags and meta description are what a page scrape can add over bilibili_fetch_video_meta's API
    # fields; the description selectors vary by page type and can come back empty while meta still carries
    # the summary. Wait on meta content instead of sleeping after navigation; bvid=None reads whichever
    # /video/ or /bangumi/play/ tab is already open.
    if bvid is not None:
        text = str(bvid).strip()
        url = text if text.startswith('http') else BILIBILI_VIDEO_BASE + text.strip('/')
        goto(driver, url)
    elif not _bilibili_open_video_tab(driver):
        return {}
    if not wait_js(driver, "!!((document.querySelector('meta[name=description]') || {}).content || '').trim()",
                   timeout):
        print('VIDEO_PAGE: meta description not ready at %s' % driver.current_url)
    info = driver.execute_script(_BILIBILI_VIDEO_PAGE_JS) or {}
    info['url'] = driver.current_url
    return info


def bilibili_pause_video(driver):
    """Leave the video paused; prints PAUSED, ALREADY_PAUSED or PAUSE_FAILED.

    Either /video/ or /bangumi/play/ counts.
    """
    # The click has to be a real WebDriver one to count as the user gesture (a JS click may not); paused
    # flips asynchronously, so wait for it rather than re-reading after a fixed delay.
    orig = driver.current_window_handle
    try:
        if not _bilibili_open_video_tab(driver):
            return
        s0 = driver.execute_script(_BILIBILI_VIDEO_STATE_JS)
        if not s0:
            print('NO_VIDEO_EL')
        elif s0['paused']:
            print('ALREADY_PAUSED', json.dumps(s0))
        else:
            driver.find_element('css selector', '.bpx-player-ctrl-play').click()
            wait_js(driver, "document.querySelector('video').paused", 10, tick=0.3)
            s1 = driver.execute_script(_BILIBILI_VIDEO_STATE_JS)
            print('BEFORE:', json.dumps(s0))
            print('AFTER:', json.dumps(s1))
            print('PAUSED' if s1['paused'] else 'PAUSE_FAILED')
    finally:
        # the video tab is the user's; leave the session where it was, or its next navigation replaces
        # the page the user is watching.
        switch_to(driver, orig)


def bilibili_resume_playback(driver):
    """Resume if paused, then verify; prints RESUME_OK or RESUME_FAILED."""
    # Verify on the media clock, not on a duration; reading currentTime within the same media-clock tick
    # returns the starting value, so the click alone proves nothing.
    orig = driver.current_window_handle
    try:
        if not _bilibili_open_video_tab(driver):
            return
        s0 = driver.execute_script(_BILIBILI_VIDEO_STATE_JS)
        if not s0:
            print('NO_VIDEO_EL')
        else:
            if s0['paused']:
                driver.find_element('css selector', '.bpx-player-ctrl-play').click()
            wait_js(driver,
                    "!document.querySelector('video').paused"
                    " && document.querySelector('video').currentTime > %r" % s0['t'],
                    10,
                    tick=0.5)
            s1 = driver.execute_script(_BILIBILI_VIDEO_STATE_JS)
            print('BEFORE:', json.dumps(s0))
            print('AFTER:', json.dumps(s1))
            print('RESUME_OK' if (not s1['paused'] and s1['t'] > s0['t']) else 'RESUME_FAILED')
    finally:
        # the video tab is the user's; leave the session where it was, or its next navigation replaces
        # the page the user is watching.
        switch_to(driver, orig)


BILIBILI_PLAYING_JS = "!document.querySelector('video').paused"
BILIBILI_MOVING_JS = "!document.querySelector('video').paused && document.querySelector('video').currentTime > 1.0"


def bilibili_restart_video(driver):
    """Seek to 00:00 and wait for the clock to move; prints RESTARTED or FAILED."""
    # Bilibili resumes from account history, so force it to 00:00. After a seek the stream re-buffers and
    # paused is already false while currentTime sits at 0; wait for the playing state, never read it once.
    js = """const v = document.querySelector('video');
    if (!v) return null;
    return {paused: v.paused, t: v.currentTime, d: v.duration};"""

    if not driver.execute_script(js):
        raise RuntimeError('no <video> on this tab')
    driver.execute_script("document.querySelector('video').currentTime = 0;")
    if not wait_js(driver, BILIBILI_PLAYING_JS, 5, tick=0.3):
        driver.find_element('css selector', '.bpx-player-ctrl-play').click()

    ok = wait_js(driver, BILIBILI_MOVING_JS, 30, tick=2.0)
    print('RESTARTED' if ok else 'FAILED', json.dumps(driver.execute_script(js)))
