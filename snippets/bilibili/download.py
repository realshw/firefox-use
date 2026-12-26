"""List a bilibili video's 选集 parts and download their DASH MP4 streams (1080P by default)."""

import os
import re
import shutil
import subprocess
import uuid

from selenium.common.exceptions import WebDriverException

exec(open("snippets/common/download.py").read())
exec(open("snippets/common/navigate.py").read())
exec(open("snippets/bilibili/api.py").read())

BILIBILI_BV_RE = re.compile(r'BV[0-9A-Za-z]{10}')


def _bilibili_video_bvid(driver, bvid=None):
    if bvid is not None:
        match = BILIBILI_BV_RE.search(str(bvid))
        if not match:
            raise ValueError('bilibili: no BV id in %r' % (bvid, ))
        bv = match.group(0)
        try:
            current = driver.current_url or ''
        except WebDriverException:
            current = ''
        if 'bilibili.com' not in current:
            if not (tab_with(driver, bv) or tab_with(driver, ('/video/', 'bilibili.com'))):
                raise RuntimeError('bilibili: no open bilibili tab')
        return bv
    if not tab_with(driver, ('/video/', '/bangumi/play/')):
        raise RuntimeError('bilibili: no open video tab')
    match = BILIBILI_BV_RE.search(driver.current_url or '')
    if not match:
        raise RuntimeError('bilibili: open video tab has no BV id: %s' % driver.current_url)
    return match.group(0)


def _bilibili_fetch_parts(driver, bvid):
    reply = bilibili_get_api(driver, '/x/web-interface/view', bvid=bvid)
    if reply.get('code') != 0:
        raise RuntimeError('bilibili view: %s %s' % (reply.get('code'), reply.get('message')))
    data = reply.get('data') or {}
    pages = [{
        'page': int(p.get('page') or i),
        'cid': p.get('cid'),
        'part': (p.get('part') or '').strip(),
        'duration': p.get('duration'),
    } for i, p in enumerate(data.get('pages') or [], 1)]
    return {
        'bvid': bvid,
        'aid': data.get('aid'),
        'title': (data.get('title') or '').strip(),
        'pages': pages,
    }


def bilibili_read_video_parts(driver, bvid=None):
    """{bvid, aid, title, pages: [{page, cid, part, duration}]} for a video's 选集 list, in page order.

    bvid accepts a BV id or video url; None reads the open tab. Leaves the session on its original tab.
    """
    # The view API is auth-free but still runs from a loaded bilibili tab, since the fetch needs the
    # same-origin context and cookies; this switches to that tab and restores the caller's tab. Raises
    # RuntimeError when no suitable tab or BV id is found. The list comes from /x/web-interface/view, not
    # the DOM, so all pages are present even when the page's 选集 panel is collapsed or virtualized.
    orig = driver.current_window_handle
    try:
        bv = _bilibili_video_bvid(driver, bvid)
        return _bilibili_fetch_parts(driver, bv)
    finally:
        switch_to(driver, orig)


def _bilibili_stream_urls(item):
    urls = []
    for key in ('baseUrl', 'base_url', 'url'):
        value = item.get(key)
        if value and value not in urls:
            urls.append(value)
    for key in ('backupUrl', 'backup_url'):
        value = item.get(key) or []
        if isinstance(value, str):
            value = [value]
        for url in value:
            if url and url not in urls:
                urls.append(url)
    return urls


def _bilibili_read_dash_streams(driver, bvid, cid, quality=80):
    target_qn = int(quality)
    reply = bilibili_get_api(driver, '/x/player/playurl', bvid=bvid, cid=cid, qn=target_qn, fnval=16, fourk=1)
    if reply.get('code') != 0:
        raise RuntimeError('bilibili playurl: %s %s' % (reply.get('code'), reply.get('message')))
    data = reply.get('data') or {}
    dash = data.get('dash') or {}
    videos = [v for v in dash.get('video') or [] if _bilibili_stream_urls(v)]
    audios = [a for a in dash.get('audio') or [] if _bilibili_stream_urls(a)]
    if not videos:
        raise RuntimeError('bilibili playurl: no DASH video streams for %s' % bvid)
    eligible = [v for v in videos if 0 < int(v.get('id') or 0) <= target_qn]
    if not eligible:
        found = sorted({int(v.get('id') or 0) for v in videos})
        raise RuntimeError('bilibili playurl: no video stream at or below qn=%d for %s (found %s)' %
                           (target_qn, bvid, found))
    best_qn = max(int(v.get('id') or 0) for v in eligible)
    same_qn = [v for v in eligible if int(v.get('id') or 0) == best_qn]
    codec_rank = {7: 0, 12: 1, 13: 2}  # AVC first for broad player support, then HEVC and AV1
    video = min(same_qn, key=lambda v: (codec_rank.get(int(v.get('codecid') or 0), 9), -int(v.get('bandwidth') or 0)))
    audio = max(audios, key=lambda a: (int(a.get('id') or 0), int(a.get('bandwidth') or 0))) if audios else None
    return {
        'video': _bilibili_stream_urls(video),
        'audio': _bilibili_stream_urls(audio) if audio else None,
    }


def _bilibili_download_stream(driver, urls, filename, directory, timeout):
    errors = []
    for url in urls:
        try:
            return download_blob_url(driver, url, filename=filename, directory=directory, timeout=timeout, min_size=1)
        except Exception as exc:
            errors.append(str(exc)[:160])
    raise RuntimeError('bilibili: all %d stream urls failed: %s' % (len(urls), '; '.join(errors)))


def _bilibili_unique_dest(directory, filename):
    base, ext = os.path.splitext(filename)
    dest = os.path.join(directory, filename)
    n = 1
    while os.path.exists(dest):
        dest = os.path.join(directory, '%s(%d)%s' % (base, n, ext))
        n += 1
    return dest


def _bilibili_cleanup_temp(directory, prefix, paths):
    seen = set(paths)
    try:
        for name in os.listdir(directory):
            if name.startswith(prefix):
                seen.add(os.path.join(directory, name))
    except OSError:
        pass
    for path in seen:
        try:
            if os.path.isfile(path):
                os.unlink(path)
        except OSError:
            pass


def _bilibili_merge_av(video_path, audio_path, out_path, timeout):
    ffmpeg = shutil.which('ffmpeg')
    if not ffmpeg:
        raise RuntimeError('bilibili: ffmpeg not found in PATH; install ffmpeg to merge DASH video and audio')
    cmd = [ffmpeg, '-y', '-nostdin', '-hide_banner', '-loglevel', 'error', '-i', video_path]
    if audio_path:
        cmd += ['-i', audio_path]
    cmd += ['-map', '0:v:0']
    if audio_path:
        cmd += ['-map', '1:a:0']
    cmd += ['-c', 'copy', '-f', 'mp4', out_path]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=max(60.0, float(timeout)))
    except subprocess.TimeoutExpired:
        raise RuntimeError('bilibili: ffmpeg merge timed out after %ss' % timeout)
    if proc.returncode != 0:
        detail = ' '.join((proc.stderr or proc.stdout or '').split())[-240:]
        raise RuntimeError('bilibili: ffmpeg merge failed (%d): %s' % (proc.returncode, detail))


def _bilibili_select_parts(parts, pages, limit):
    if pages is None:
        selected = list(parts)
    else:
        if isinstance(pages, (int, str)) or not hasattr(pages, '__iter__'):
            pages = [pages]
        by_page = {part['page']: part for part in parts}
        selected = []
        for raw in pages:
            try:
                number = int(raw)
            except (TypeError, ValueError):
                raise ValueError('bilibili: bad page number %r' % (raw, ))
            if number not in by_page:
                raise ValueError('bilibili: no page %d in video (%d parts)' % (number, len(parts)))
            selected.append(by_page[number])
    if limit is not None:
        selected = selected[:max(0, int(limit))]
    return selected


def bilibili_download_video_parts(driver,
                                  bvid=None,
                                  pages=None,
                                  limit=None,
                                  directory=None,
                                  quality=80,
                                  timeout=600,
                                  min_size=1,
                                  skip_existing=True,
                                  dry_run=False):
    """Download selected 选集 parts via Firefox and return one result dict per part.

    Each result is {page, cid, part, duration, file, status, path, error}; status is ok, skipped, dry_run or
    error. DASH streams merge with ffmpeg -c copy; dry_run only lists the plan.
    """
    # `pages`/`limit` select parts (None means all). Files are bilibili_<bvid>_p<page>.mp4 in the Firefox
    # download directory; existing files >= min_size bytes are skipped, else a "(1)" suffix is added.
    # `quality` uses bilibili qn ids (default 80 = 1080P, 64 = 720P) and falls back to the highest stream at
    # or below it. ffmpeg must be on PATH. `bvid=None` reads the open video tab and restores the caller's
    # tab.
    orig = driver.current_window_handle
    try:
        bv = _bilibili_video_bvid(driver, bvid)
        info = _bilibili_fetch_parts(driver, bv)
        selected = _bilibili_select_parts(info['pages'], pages, limit)
        download_dir = _download_dir(directory)
        results = []
        for part in selected:
            page_number = part['page']
            filename = 'bilibili_%s_p%d.mp4' % (bv, page_number)
            dest = os.path.join(download_dir, filename)
            entry = {
                'page': page_number,
                'cid': part['cid'],
                'part': part['part'],
                'duration': part['duration'],
                'file': filename,
                'status': None,
                'path': None,
                'error': None,
            }
            if skip_existing and os.path.isfile(dest) and os.path.getsize(dest) >= min_size:
                entry['status'] = 'skipped'
                entry['path'] = dest
                print('SKIP', filename, '|', part['part'])
                results.append(entry)
                continue
            if dry_run:
                entry['status'] = 'dry_run'
                print('DRY ', filename, '|', part['part'])
                results.append(entry)
                continue
            token = uuid.uuid4().hex[:8]
            prefix = 'bilibili_%s_p%d.%s.' % (bv, page_number, token)
            merged_path = os.path.join(download_dir, prefix + 'merged.mp4')
            temp_paths = []
            try:
                streams = _bilibili_read_dash_streams(driver, bv, part['cid'], quality=quality)
                video_path = _bilibili_download_stream(driver, streams['video'], prefix + 'video.m4s', download_dir,
                                                       timeout)
                temp_paths.append(video_path)
                audio_path = None
                if streams['audio']:
                    audio_path = _bilibili_download_stream(driver, streams['audio'], prefix + 'audio.m4s', download_dir,
                                                           timeout)
                    temp_paths.append(audio_path)
                dest = _bilibili_unique_dest(download_dir, filename)
                _bilibili_merge_av(video_path, audio_path, merged_path, timeout)
                if not os.path.isfile(merged_path) or os.path.getsize(merged_path) < min_size:
                    raise RuntimeError('bilibili: merged file missing or smaller than %d bytes' % min_size)
                os.replace(merged_path, dest)
                entry['status'] = 'ok'
                entry['file'] = os.path.basename(dest)
                entry['path'] = dest
                print('OK  ', entry['file'], '|', part['part'])
            except Exception as exc:
                entry['status'] = 'error'
                entry['error'] = str(exc)[:300]
                print('FAIL', filename, '|', entry['error'])
            finally:
                _bilibili_cleanup_temp(download_dir, prefix, temp_paths)
            results.append(entry)
        ready = sum(1 for row in results if row['status'] in ('ok', 'skipped'))
        print('DONE %d/%d parts ready' % (ready, len(results)))
        return results
    finally:
        switch_to(driver, orig)
