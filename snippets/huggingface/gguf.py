"""List a Hugging Face repo's files, pick a GGUF as llama.cpp's -hf does, and read its header off the hub."""

import base64
import json
import re
import struct

exec(open("snippets/common/session.py").read())

# Both hubs serve the same /api layout; only the origin differs.
HUGGINGFACE_HUBS = {
    'huggingface': 'https://huggingface.co',
    'mirror': 'https://hf-mirror.com',
}

HUGGINGFACE_FETCH_JS = """
// Same-origin fetch; the tab must already be on the hub being asked, or CORS turns the reply into 'ERR:'.
// The status rides along with the body; a 401 must not pass for an empty file list.
var url = arguments[0], cb = arguments[arguments.length - 1];
fetch(url, {credentials: 'include', headers: {'Accept': 'application/json'}})
  .then(r => r.text().then(t => cb(JSON.stringify({status: r.status, body: t}))))
  .catch(e => cb('ERR:' + e));
"""

# The sidecar kinds a -hf plan fills in, and the substring each is spotted by
HUGGINGFACE_SIDECAR_KEYWORDS = ('mmproj', 'mtp-', 'dflash-', 'eagle3-', 'dspark-')

_GGUF_SPLIT_RE = re.compile(r'^(.+)-([0-9]{5})-of-([0-9]{5})$', re.I)
_GGUF_TAG_RE = re.compile(r'[-.]([A-Z0-9_]+)$', re.I)


def hf_hub_url(hub='huggingface'):
    """The base url of a hub: 'huggingface', 'mirror', or any url passed through untouched.

    No trailing slash.
    """
    return HUGGINGFACE_HUBS.get(hub, hub).rstrip('/')


def hf_api_get(driver, path, hub='huggingface', timeout=60):
    """GET <hub><path> as JSON from a tab already loaded on that hub; return the parsed body.

    Raises RuntimeError on a non-200 or a fetch that never ran.
    """
    # The tab must be on the same origin: goto(hub) first, or the fetch reports NetworkError. A blocked
    # request cannot be mistaken for an empty result.
    url = hf_hub_url(hub) + path
    with script_timeout(driver, timeout):
        res = driver.execute_async_script(HUGGINGFACE_FETCH_JS, url)
    if not isinstance(res, str) or not res.startswith('{'):
        raise RuntimeError('%s: %s' % (path, res))
    reply = json.loads(res)
    if reply['status'] != 200:
        raise RuntimeError('%s: HTTP %s: %s' % (path, reply['status'], reply['body'][:300]))
    return json.loads(reply['body'])


def hf_repo_files(driver, repo, revision='main', hub='huggingface', kind='models'):
    """Every file path in a repo at a revision; the call llama.cpp's -hf makes."""
    # /api/models/<repo>/tree/<rev>?recursive=true returns both directories and files, and only 'file'
    # entries carry a path worth downloading. The tree endpoint pages its answer, and llama.cpp does not
    # follow the Link header either; a very large repo comes back truncated here too.
    tree = hf_api_get(driver, '/api/%s/%s/tree/%s?recursive=true' % (kind, repo, revision), hub=hub)
    return [item['path'] for item in tree if item.get('type') == 'file']


def gguf_split_info(path):
    """{'prefix', 'tag', 'index', 'count'} for a .gguf path, or None.

    '-00001-of-00002' collapses into prefix, index and count; the tag is the last [-._0-9A-Z] run before
    '.gguf', upper-cased.
    """
    # Every decision llama.cpp makes about a file starts from this: which shards belong together, how many
    # bits a quant has, whether ':F16' matches. 'model-Q4_K_M.gguf' -> Q4_K_M, bare 'model.gguf' -> ''.
    if not path.lower().endswith('.gguf'):
        return None
    prefix = path[:-5]
    index, count = 1, 1
    m = _GGUF_SPLIT_RE.match(prefix)
    if m:
        prefix, index, count = m.group(1), int(m.group(2)), int(m.group(3))
    tag = ''
    m = _GGUF_TAG_RE.search(prefix)
    if m:
        tag = m.group(1).upper()
    return {'prefix': prefix, 'tag': tag, 'index': index, 'count': count}


def _gguf_quant_bits(tag):
    m = re.search(r'[0-9]', tag or '')
    if not m:
        return 0
    return int(re.match(r'[0-9]+', tag[m.start():]).group(0))


def gguf_is_model(path):
    """True when a .gguf is a model, not an imatrix calibration dump or an mmproj/mtp-style sidecar."""
    if not path.lower().endswith('.gguf'):
        return False
    name = path.rsplit('/', 1)[-1]
    return 'imatrix' not in name and not any(k in name for k in HUGGINGFACE_SIDECAR_KEYWORDS)


def hf_pick_gguf(files, tag=''):
    """The one GGUF llama.cpp's -hf would load from a repo's file list.

    tag matches as a whole filename token, case-insensitively; with no tag the order is Q4_K_M, Q8_0, then
    the first model. Only the first shard of a split set is returned; '' when no model matches.
    """
    # ':F16' never matches a *BF16* file, and a doomed ':q4' does not silently load a different quant.
    for t in ([tag] if tag else ['Q4_K_M', 'Q8_0']):
        pattern = re.compile(r'(^|[-./])' + re.escape(t) + r'[.-]', re.I)
        for path in files:
            if gguf_is_model(path) and pattern.search(path):
                info = gguf_split_info(path)
                if info['count'] > 1 and info['index'] != 1:
                    continue
                return path
    if tag:
        return ''
    for path in files:
        if gguf_is_model(path):
            info = gguf_split_info(path)
            if info['count'] > 1 and info['index'] != 1:
                continue
            return path
    return ''


def hf_pick_sidecar(files, model, keyword, tag=''):
    """The mmproj/mtp/dflash/eagle3/dspark file that belongs to model.

    Candidates must sit in the model's own directory; ties go to an exact '-TAG.' match, then to the closest
    bit count. Returns '' when nothing matches.
    """
    # A repo that keeps mmproj files for several models never hands the wrong projector to this one.
    best, best_depth, best_diff, best_exact = '', -1, 0, False
    tag_upper = (tag or '').upper()
    model_bits = _gguf_quant_bits(tag_upper or (gguf_split_info(model) or {}).get('tag', ''))
    model_dirs = model.split('/')[:-1]

    for path in files:
        if not path.lower().endswith('.gguf') or keyword not in path:
            continue
        if path.split('/')[:-1] != model_dirs:
            continue
        bits = _gguf_quant_bits((gguf_split_info(path) or {}).get('tag', ''))
        exact = bool(tag_upper) and ('-' + tag_upper + '.') in path.upper()
        depth = len(model_dirs)
        if (best_depth < 0 or depth > best_depth or (depth == best_depth and exact and not best_exact)
                or (depth == best_depth and exact == best_exact and abs(bits - model_bits) < best_diff)):
            best, best_depth, best_diff, best_exact = path, depth, abs(bits - model_bits), exact
    return best


def hf_gguf_plan(files, tag='', primary=''):
    """What -hf repo[:tag] resolves to: {'primary', 'shards', 'mmproj', 'mtp', 'dflash', 'eagle3', 'dspark', 'preset'}.

    A root 'preset.ini' wins and means router mode (primary stays ''); primary= names the file outright and
    ignores tag for the model. Shards keep repo order; missing sidecars stay ''.
    """
    plan = {k: '' for k in ('primary', 'mmproj', 'mtp', 'dflash', 'eagle3', 'dspark', 'preset')}
    plan['shards'] = []
    if 'preset.ini' in files:
        plan['preset'] = 'preset.ini'
        return plan

    primary = primary or hf_pick_gguf(files, tag)
    if not primary:
        return plan
    plan['primary'] = primary

    info = gguf_split_info(primary)
    if info['count'] <= 1:
        plan['shards'] = [primary]
    else:
        plan['shards'] = [
            p for p in files if (gguf_split_info(p) or {}).get('count') == info['count'] and (
                gguf_split_info(p) or {}).get('prefix') == info['prefix']
        ]

    plan['mmproj'] = hf_pick_sidecar(files, primary, 'mmproj')
    for name, keyword in (('mtp', 'mtp-'), ('dflash', 'dflash-'), ('eagle3', 'eagle3-'), ('dspark', 'dspark-')):
        plan[name] = hf_pick_sidecar(files, primary, keyword, tag)
    return plan


_GGUF_SCALAR = {
    0: ("<?", 1),
    1: ("<b", 1),
    2: ("<h", 2),
    3: ("<H", 2),
    4: ("<i", 4),
    5: ("<I", 4),
    6: ("<f", 4),
    7: ("<?", 1),
    10: ("<q", 8),
    11: ("<Q", 8),
    12: ("<d", 8),
    13: ("<?", 1),
    14: ("<i", 4),
    15: ("<q", 8),
}


def hf_range_bytes(driver, path, start=0, length=600000, hub="huggingface", timeout=180):
    """The first `length` bytes of a hub file at byte offset `start`, as bytes.

    The tab must already be on the hub's origin; raises RuntimeError when the fetch fails.
    """
    # Hub blobs answer Range requests with 206; a small range of a GGUF's metadata is all that moves,
    # instead of a multi-GB download just to see general.architecture. The bytes are base64'd inside the
    # page because execute_script cannot hand back an ArrayBuffer; String.fromCharCode is applied in
    # chunks so a large range cannot blow the argument limit. script_timeout keeps the async script and
    # Selenium's HTTP read alive past their defaults on a slow mirror.
    with script_timeout(driver, timeout):
        b64 = driver.execute_async_script(
            """
            const url = arguments[0], start = arguments[1], length = arguments[2],
                  done = arguments[arguments.length - 1];
            fetch(url, {headers: {Range: 'bytes=' + start + '-' + (start + length - 1)}})
              .then(res => res.arrayBuffer().then(ab => {
                const u = new Uint8Array(ab), chunk = 8192;
                let s = '';
                for (let i = 0; i < u.length; i += chunk) {
                  s += String.fromCharCode.apply(null, u.subarray(i, i + chunk));
                }
                done(btoa(s));
              }))
              .catch(e => done('ERR ' + e));
            """,
            "/" + path.lstrip("/"),
            start,
            length,
        )
    if not isinstance(b64, str) or b64.startswith("ERR "):
        raise RuntimeError("range fetch of %s failed: %s" % (path, b64))
    return base64.b64decode(b64)


def _str_at(data, off):
    n, = struct.unpack_from("<Q", data, off)
    off += 8
    return data[off:off + n].decode("utf-8", "replace"), off + n


def _value_at(data, off, kind):
    if kind == 8:
        return _str_at(data, off)
    if kind == 9:
        elem, = struct.unpack_from("<I", data, off)
        count, = struct.unpack_from("<Q", data, off + 4)
        off += 12
        if elem == 8:
            for _ in range(count):
                _, off = _str_at(data, off)
            return "<%d strings>" % count, off
        return "<%d x type %d>" % (count, elem), off + _GGUF_SCALAR[elem][1] * count
    fmt, size = _GGUF_SCALAR[kind]
    value, = struct.unpack_from(fmt, data, off)
    return value, off + size


def gguf_header(driver, repo, path=None, limit=600000, hub="huggingface", kind="models"):
    """GGUF metadata as {'path', 'version', 'tensor_count', 'kv_count', 'kv'}, read from the head of the file.

    path=None takes the file hf_pick_gguf() would load. Stops cleanly on a cut-off buffer and returns keys
    read so far; raises when the magic is not GGUF.
    """
    # general.architecture and the llama.* hyperparameters all sit before the tokenizer, so a big
    # tokenizer array can run past limit; parsing stops cleanly on the cut-off buffer.
    if path is None:
        path = hf_pick_gguf(hf_repo_files(driver, repo, hub=hub, kind=kind))
        if not path:
            raise RuntimeError("no GGUF in %s" % repo)
    data = hf_range_bytes(driver, "%s/resolve/main/%s" % (repo, path), 0, limit, hub=hub)
    if data[:4] != b"GGUF":
        raise RuntimeError("%s is not a GGUF (magic %r)" % (path, data[:4]))
    version, = struct.unpack_from("<I", data, 4)
    tensor_count, kv_count = struct.unpack_from("<QQ", data, 8)
    off = 24
    kv = {}
    for _ in range(kv_count):
        try:
            key, off = _str_at(data, off)
            kt, = struct.unpack_from("<I", data, off)
            off += 4
            kv[key], off = _value_at(data, off, kt)
        except struct.error:
            break
    return {
        "path": path,
        "version": version,
        "tensor_count": tensor_count,
        "kv_count": kv_count,
        "kv": kv,
    }


def gguf_arch(driver, repo, path=None, limit=600000, hub="huggingface", kind="models"):
    """The architecture string llama.cpp reports for a repo's GGUF: `general.architecture`, plus hyperparameters.

    Returns {'path', 'architecture', 'hyper': {suffix: value}}. This field can differ from config.json.
    """
    # hyper is every '<arch>.*' key with the prefix stripped. This is the field every viewer labels a model
    # by.
    head = gguf_header(driver, repo, path, limit, hub=hub, kind=kind)
    arch = head["kv"].get("general.architecture", "")
    prefix = arch + "."
    hyper = {k[len(prefix):]: v for k, v in head["kv"].items() if k.startswith(prefix)}
    return {"path": head["path"], "architecture": arch, "hyper": hyper}
