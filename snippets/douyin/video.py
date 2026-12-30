"""Read the Douyin video currently open in the feed and download it through Firefox."""

from urllib.parse import parse_qs, urlsplit

from selenium.common.exceptions import WebDriverException

exec(open("snippets/common/download.py").read())
exec(open("snippets/common/navigate.py").read())

_DOUYIN_VIDEOS_JS = r"""
const vw = innerWidth, vh = innerHeight;
return [...document.querySelectorAll('video')].map((v, i) => {
  const r = v.getBoundingClientRect();
  const style = getComputedStyle(v);
  const w = Math.max(0, Math.min(r.right, vw) - Math.max(r.left, 0));
  const h = Math.max(0, Math.min(r.bottom, vh) - Math.max(r.top, 0));
  const area = (style.display === 'none' || style.visibility === 'hidden') ? 0 : Math.round(w * h);
  return {
    i: i,
    src: v.currentSrc || v.src || '',
    area: area,
    duration: v.duration,
    width: v.videoWidth,
    height: v.videoHeight,
    paused: v.paused
  };
});
"""

_DOUYIN_READY_JS = ("!![...document.querySelectorAll('video')].find(v => "
                    "v.getBoundingClientRect().width > 0 && (v.currentSrc || v.src))")


def _douyin_switch(driver):
    try:
        if 'douyin.com' in (driver.current_url or ''):
            return
    except WebDriverException:
        pass
    handle = tab_with(driver, 'douyin.com')
    if not handle:
        raise RuntimeError('douyin: no open douyin.com tab')
    driver.switch_to.window(handle)


def _douyin_read_video(driver):
    rows = driver.execute_script(_DOUYIN_VIDEOS_JS) or []
    rows = [v for v in rows if v.get('area', 0) > 0]
    if not rows:
        raise RuntimeError('douyin: no visible <video> in the open Douyin tab')
    rows.sort(key=lambda v: v['area'], reverse=True)
    video = next((v for v in rows if str(v.get('src', '')).startswith(('http://', 'https://'))), rows[0])
    url = video['src']
    aweme_ids = parse_qs(urlsplit(url).query).get('__vid') or []
    return {
        'url': url,
        'aweme_id': aweme_ids[0] if aweme_ids else None,
        'duration': video.get('duration'),
        'width': video.get('width'),
        'height': video.get('height'),
        'paused': video.get('paused'),
    }


def douyin_current_video(driver):
    """{url, aweme_id, duration, width, height, paused} for the largest on-screen video in the open Douyin tab.

    Leaves the session on the tab it started on; raises RuntimeError when the Douyin tab has no visible video.
    """
    # Douyin keeps several <video> elements mounted (the open modal, the next card below the fold, hidden
    # mp3 players, blob: MediaSource players); the current one is the on-screen video with the largest
    # viewport overlap, preferring a direct http(s) source. aweme_id comes from the signed url's __vid
    # parameter because the address bar can drop modal_id while the modal stays open.
    orig = driver.current_window_handle
    try:
        _douyin_switch(driver)
        if not wait_js(driver, _DOUYIN_READY_JS, timeout=10):
            raise RuntimeError('douyin: no visible <video> in the open Douyin tab')
        return _douyin_read_video(driver)
    finally:
        switch_to(driver, orig)


def douyin_download_current_video(driver, directory=None, filename=None, timeout=120, min_size=1):
    """Download the open Douyin video through Firefox and return the finished local path.

    Default filename is douyin_<aweme_id>.mp4 (or douyin_video.mp4 without __vid); raises RuntimeError on a
    blob: url. Leaves the session on the tab it started on.
    """
    # The signed CDN url is video/mp4: navigating to it makes Firefox play it inline instead of
    # downloading, and the cross-origin download attribute is ignored, so download_blob_url fetches it
    # inside the Douyin page and clicks a temporary blob link. Firefox writes into its configured download
    # directory, ~/Downloads by default, and `directory` names the folder to watch.
    orig = driver.current_window_handle
    try:
        _douyin_switch(driver)
        if not wait_js(driver, _DOUYIN_READY_JS, timeout=10):
            raise RuntimeError('douyin: no visible <video> in the open Douyin tab')
        info = _douyin_read_video(driver)
        url = info['url']
        if not url.startswith(('http://', 'https://')):
            raise RuntimeError('douyin: visible video uses %s, not a direct http(s) url' % (url.split(':', 1)[0] + ':'))
        name = filename or ('douyin_%s.mp4' % info['aweme_id'] if info['aweme_id'] else 'douyin_video.mp4')
        path = download_blob_url(driver, url, filename=name, directory=directory, timeout=timeout, min_size=min_size)
        print('DOUYIN_VIDEO_DOWNLOAD: %s' % path)
        return path
    finally:
        switch_to(driver, orig)
