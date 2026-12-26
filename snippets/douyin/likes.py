"""List and download the videos and 图文 notes in the open Douyin profile's 喜欢 tab."""

import os
import shutil
import time

from selenium.webdriver.common.keys import Keys

exec(open("snippets/common/download.py").read())
exec(open("snippets/common/navigate.py").read())
exec(open("snippets/douyin/video.py").read())

_DOUYIN_GRID_JS = r"""
const sc = document.querySelector('.route-scroll-container');
const seen = new Set(), items = [];
document.querySelectorAll('li a[href]').forEach(a => {
  const href = a.getAttribute('href') || '';
  let type = null;
  if (href.indexOf('/video/') >= 0) type = 'video';
  else if (href.indexOf('/note/') >= 0) type = 'note';
  if (!type) return;
  const parts = href.split('/');
  const k = parts.indexOf(type);
  const id = k >= 0 ? parts[k + 1].split('?')[0] : null;
  if (!id || seen.has(id)) return;
  seen.add(id);
  const text = (a.closest('li').innerText || '').replace(/\s+/g, ' ').trim();
  items.push({type: type, id: id, text: text.slice(0, 120)});
});
return {
  items: items,
  at_bottom: !!sc && sc.scrollTop + sc.clientHeight >= sc.scrollHeight - 5,
  no_more: !!sc && sc.innerText.indexOf('暂时没有更多了') >= 0
};
"""

_DOUYIN_SCROLL_JS = r"""
const sc = document.querySelector('.route-scroll-container');
if (!sc) return false;
sc.scrollTop = sc.scrollHeight;
sc.dispatchEvent(new Event('scroll', {bubbles: true}));
window.dispatchEvent(new Event('scroll'));
return true;
"""

# Douyin plays most videos through a blob: MediaSource, so the <video> src is not downloadable. The player
# fetches the signed CDN url first; recording those requests gives the same mp4 url the browser plays,
# including its __vid=<aweme_id> query parameter.
_DOUYIN_CAPTURE_JS = r"""
if (!window.__douyinCapture) {
  window.__douyinCapture = true;
  window.__douyinVideoUrls = window.__douyinVideoUrls || {};
  const save = url => {
    if (!url) return;
    const m = String(url).match(/[?&]__vid=(\d+)/);
    if (m) window.__douyinVideoUrls[m[1]] = String(url);
  };
  const origFetch = window.fetch;
  window.fetch = function(input, init) {
    try { save(typeof input === 'string' ? input : (input && input.url)); } catch (e) {}
    return origFetch.apply(this, arguments);
  };
  const origOpen = XMLHttpRequest.prototype.open;
  XMLHttpRequest.prototype.open = function(method, url) {
    try { save(url); } catch (e) {}
    return origOpen.apply(this, arguments);
  };
}
return true;
"""

_DOUYIN_VIDEO_URL_JS = r"""
const id = arguments[0];
const urls = window.__douyinVideoUrls || {};
if (urls[id]) return urls[id];
for (const v of document.querySelectorAll('video')) {
  const s = v.currentSrc || v.src || '';
  if (s.indexOf('http') === 0 && s.indexOf('__vid=' + id) >= 0) return s;
}
for (const e of performance.getEntriesByType('resource')) {
  if (e.name.indexOf('http') === 0 && e.name.indexOf('__vid=' + id) >= 0) return e.name;
}
return null;
"""

_DOUYIN_CLICK_CARD_JS = r"""
const id = arguments[0];
const a = [...document.querySelectorAll('li a[href]')].find(a => {
  const href = a.getAttribute('href') || '';
  return href.indexOf('/video/' + id) >= 0 || href.indexOf('/note/' + id) >= 0;
});
if (!a) return false;
const li = a.closest('li') || a;
li.scrollIntoView({block: 'center'});
a.click();
return true;
"""

# The note modal is a vertical swiper preloaded with neighbouring feed items; only the vertical slide at
# the viewport top has [data-e2e=feed-active-video] for the open note. Inside it, each image is its own
# horizontal .dySwiperSlide.PJCBkr5M; reading those gives every image in the note in order.
_DOUYIN_NOTE_JS = r"""
const slide = [...document.querySelectorAll('div.dySwiperSlide.yb1Ra4GP')].find(el => {
  const r = el.getBoundingClientRect();
  return Math.abs(r.top) < 8 && r.width > innerWidth * 0.9;
});
if (!slide) return null;
const holder = slide.querySelector('[data-e2e="feed-active-video"]');
if (!holder) return null;
const vid = holder.getAttribute('data-e2e-vid');
const inner = [...slide.querySelectorAll('div.dySwiperSlide.PJCBkr5M')];
const imgs = [], seen = new Set();
let loaded = 0;
for (const s of inner) {
  const im = [...s.querySelectorAll('img')].find(i => (i.currentSrc || i.src || '').indexOf('aweme-images-v2') >= 0);
  if (!im) continue;
  const src = im.currentSrc || im.src || '';
  if (!src) continue;
  loaded++;
  const path = src.split('?')[0];
  if (seen.has(path)) continue;
  seen.add(path);
  imgs.push({url: src, width: im.naturalWidth, height: im.naturalHeight});
}
const info = holder.querySelector('.video-info-detail');
const text = ((info ? info.innerText : slide.innerText) || '').replace(/\s+/g, ' ').trim();
return {vid: vid, images: imgs, slide_count: inner.length, loaded_count: loaded, text: text.slice(0, 300)};
"""


def _douyin_close_modal(driver):
    if 'modal_id=' not in (driver.current_url or ''):
        return
    driver.find_element('tag name', 'body').send_keys(Keys.ESCAPE)
    wait_value(lambda: 'modal_id=' not in (driver.current_url or ''), timeout=5)


def _douyin_grid_state(driver):
    return driver.execute_script(_DOUYIN_GRID_JS) or {'items': [], 'at_bottom': False, 'no_more': False}


def _douyin_liked_items(driver, load_all=True, timeout=60, max_scrolls=80):
    _douyin_close_modal(driver)
    if 'showTab=like' not in (driver.current_url or ''):
        clicked = driver.execute_script("""
const tab = [...document.querySelectorAll('.semi-tabs-tab')].find(el => (el.innerText || '').trim().startsWith('喜欢'));
if (!tab) return false;
tab.click();
return true;
""")
        if not clicked:
            raise RuntimeError('douyin: no 喜欢 tab on the open profile page')
        wait_js(driver, "location.search.indexOf('showTab=like') >= 0", timeout=10)
    state = _douyin_grid_state(driver)
    if not load_all:
        return state['items']
    deadline = time.time() + timeout
    stable = 0
    for _ in range(max_scrolls):
        if time.time() >= deadline:
            break
        before = len(state['items'])
        driver.execute_script(_DOUYIN_SCROLL_JS)
        state = _douyin_grid_state(driver)
        if len(state['items']) > before:
            stable = 0
            continue
        if state['at_bottom'] and state['no_more']:
            stable += 1
        else:
            stable = 0
        if stable >= 3:
            break
        time.sleep(0.6)
    return state['items']


def douyin_liked_items(driver, load_all=True, timeout=60):
    """[{type, id, text}] for the cards in the open Douyin profile's 喜欢 tab, videos and 图文 notes alike.

    load_all scrolls until the grid says 暂时没有更多了 three checks in a row. Leaves the session on the tab
    it started on and closes any open modal.
    """
    # The page footer also links /video/ urls, so only anchors inside <li> count as cards.
    orig = driver.current_window_handle
    try:
        _douyin_switch(driver)
        return _douyin_liked_items(driver, load_all=load_all, timeout=timeout)
    finally:
        switch_to(driver, orig)


def _douyin_liked_notes(driver, timeout=60):
    items = _douyin_liked_items(driver, timeout=timeout)
    notes = []
    for item in items:
        if item.get('type') != 'note':
            continue
        nid = item['id']
        _douyin_close_modal(driver)
        if not driver.execute_script(_DOUYIN_CLICK_CARD_JS, nid):
            print('DOUYIN_NOTE: card not found %s' % nid)
            continue
        # Wait until every inner image slide is mounted and has its signed url; accepting the first image
        # would miss the rest of a multi-image note while the carousel is still filling in.
        state, ok = wait_value(lambda: driver.execute_script(_DOUYIN_NOTE_JS),
                               timeout=15,
                               tick=0.3,
                               stable_ticks=2,
                               accept=lambda st: st and st.get('vid') == nid and st.get('images') and st.get(
                                   'loaded_count') == st.get('slide_count'))
        if not ok or not state or state.get('vid') != nid:
            print('DOUYIN_NOTE: no images read for %s' % nid)
            continue
        notes.append({
            'id': nid,
            'text': state.get('text', ''),
            'images': state.get('images') or [],
        })
    _douyin_close_modal(driver)
    return notes


def douyin_liked_notes(driver, timeout=60):
    """[{id, text, images: [{url, width, height}]}] for every 图文 note in the 喜欢 tab.

    Image urls are signed douyinpic.com links that expire. Leaves the session on the tab it started on;
    closes any open modal.
    """
    # Opens each note card and reads the active vertical slide's inner image slides, so all images of a
    # multi-image note come back in display order with their natural size. The modal is a vertical feed of
    # preloaded items and can advance on its own, so the read waits for the slide's data-e2e-vid to match
    # the clicked card id.
    orig = driver.current_window_handle
    try:
        _douyin_switch(driver)
        return _douyin_liked_notes(driver, timeout=timeout)
    finally:
        switch_to(driver, orig)


def douyin_download_liked_notes(driver, output_dir=None, timeout=60, min_size=1, skip_existing=True, dry_run=False):
    """Download all images of every 图文 note in the 喜欢 tab and return one result dict per note.

    Result is {id, caption, images: [{index, file, status, path, error}]}; status is ok, skipped, dry_run,
    or error. dry_run returns the plan without writing files. Leaves the session on the tab it started on.
    """
    # output_dir defaults to ~/Downloads/douyin_likes_notes and is flat: douyin_<post-id>_NN.webp in
    # display order. douyinpic.com images reject CORS fetches from the douyin.com page, so a helper tab
    # navigates to each signed image url and calls download_blob_url from that same-origin page. Existing
    # files are skipped unless skip_existing is False. Raises RuntimeError when no Douyin tab is open.
    orig = driver.current_window_handle
    helper = None
    try:
        _douyin_switch(driver)
        notes = _douyin_liked_notes(driver)
        root = os.path.abspath(os.path.expanduser(output_dir or os.path.join('~', 'Downloads', 'douyin_likes_notes')))
        if dry_run:
            return [{
                'id':
                note['id'],
                'caption':
                note['text'],
                'images': [{
                    'index': i,
                    'file': 'douyin_%s_%02d.webp' % (note['id'], i),
                    'status': 'dry_run',
                    'path': None,
                    'error': None,
                } for i in range(1,
                                 len(note['images']) + 1)],
            } for note in notes]
        os.makedirs(root, exist_ok=True)

        def _dest(note_id, index):
            return os.path.join(root, 'douyin_%s_%02d.webp' % (note_id, index))

        has_pending = any(not (skip_existing and os.path.isfile(_dest(note['id'], i))
                               and os.path.getsize(_dest(note['id'], i)) >= min_size) for note in notes
                          for i in range(1,
                                         len(note['images']) + 1))
        if has_pending:
            driver.switch_to.new_window('tab')
            helper = driver.current_window_handle
        results = []
        for note in notes:
            image_results = []
            for i, image in enumerate(note['images'], 1):
                name = 'douyin_%s_%02d.webp' % (note['id'], i)
                dest = os.path.join(root, name)
                entry = {
                    'index': i,
                    'file': name,
                    'status': None,
                    'path': None,
                    'error': None,
                }
                if skip_existing and os.path.isfile(dest) and os.path.getsize(dest) >= min_size:
                    entry['status'] = 'skipped'
                    entry['path'] = dest
                    image_results.append(entry)
                    continue
                try:
                    driver.switch_to.window(helper)
                    driver.get(image['url'])
                    wait_js(driver, "document.readyState === 'complete'", timeout=timeout)
                    temp_name = 'douyin_note_%s_%02d.webp' % (note['id'], i)
                    temp_path = download_blob_url(driver,
                                                  driver.current_url,
                                                  filename=temp_name,
                                                  timeout=timeout,
                                                  min_size=min_size)
                    shutil.move(temp_path, dest)
                    entry['status'] = 'ok'
                    entry['path'] = dest
                except Exception as exc:
                    entry['status'] = 'error'
                    entry['error'] = str(exc)[:200]
                finally:
                    if helper and helper in driver.window_handles:
                        driver.switch_to.window(helper)
                image_results.append(entry)
            results.append({
                'id': note['id'],
                'caption': note['text'],
                'images': image_results,
            })
        return results
    finally:
        if helper is not None:
            try:
                if helper in driver.window_handles:
                    driver.switch_to.window(helper)
                    driver.close()
            except Exception:
                pass
        switch_to(driver, orig)


def douyin_download_liked_videos(driver,
                                 directory=None,
                                 limit=None,
                                 timeout=120,
                                 min_size=1,
                                 skip_existing=True,
                                 dry_run=False):
    """Download each video in the 喜欢 tab through Firefox and return one result dict per video item.

    Each result is {id, text, status, path, error}; status is ok, skipped, dry_run, or error. 图文 notes are
    skipped. dry_run lists video items without opening cards. Leaves the session on the tab it started on.
    """
    # Douyin serves most videos through a blob: MediaSource player and assigns a fresh signed CDN url per
    # playback, so the snippet opens each card, captures the __vid-tagged url the player fetches,
    # downloads it with download_blob_url, then closes the modal. `directory` is the download folder to
    # watch, ~/Downloads by default because Firefox must be configured to save there; filenames are
    # douyin_<aweme_id>.mp4. Existing files are skipped unless skip_existing is False. Raises RuntimeError
    # when no Douyin tab is open.
    orig = driver.current_window_handle
    try:
        _douyin_switch(driver)
        items = _douyin_liked_items(driver)
        videos = [item for item in items if item.get('type') == 'video']
        if limit is not None:
            videos = videos[:limit]
        download_dir = _download_dir(directory)
        driver.execute_script(_DOUYIN_CAPTURE_JS)
        results = []
        for item in videos:
            vid = item['id']
            filename = 'douyin_%s.mp4' % vid
            dest = os.path.join(download_dir, filename)
            result = {'id': vid, 'text': item.get('text', ''), 'status': None, 'path': None, 'error': None}
            if skip_existing and os.path.isfile(dest) and os.path.getsize(dest) >= min_size:
                result['status'] = 'skipped'
                result['path'] = dest
                results.append(result)
                continue
            if dry_run:
                result['status'] = 'dry_run'
                results.append(result)
                continue
            url = driver.execute_script(_DOUYIN_VIDEO_URL_JS, vid)
            if not url:
                _douyin_close_modal(driver)
                if not driver.execute_script(_DOUYIN_CLICK_CARD_JS, vid):
                    result['status'] = 'error'
                    result['error'] = 'card not found'
                    results.append(result)
                    continue
                url, ok = wait_value(lambda: driver.execute_script(_DOUYIN_VIDEO_URL_JS, vid), timeout=20, tick=0.3)
                if not ok:
                    result['status'] = 'error'
                    result['error'] = 'no downloadable video url captured'
                    results.append(result)
                    _douyin_close_modal(driver)
                    continue
            try:
                path = download_blob_url(driver,
                                         url,
                                         filename=filename,
                                         directory=directory,
                                         timeout=timeout,
                                         min_size=min_size)
                result['status'] = 'ok'
                result['path'] = path
            except Exception as exc:
                result['status'] = 'error'
                result['error'] = str(exc)[:200]
            finally:
                _douyin_close_modal(driver)
            results.append(result)
        return results
    finally:
        switch_to(driver, orig)
