"""Say exactly what llama.cpp's -hf one-flag download would fetch for a repo, before fetching it."""

import os

exec(open("snippets/huggingface/gguf.py").read())


def llamacpp_parse_hf_spec(spec):
    """'org/model' or 'org/model:quant' -> (repo, tag)."""
    # llama.cpp splits on every ':' and keeps parts[0] as the repo and the last part as the tag, then
    # demands exactly two path segments; a bare 'model' fails as an invalid repo format. A copied url is not
    # a spec either: 'https://huggingface.co/org/model' splits into 'https' and the rest.
    parts = spec.split(':')
    repo, tag = parts[0], (parts[-1] if len(parts) > 1 else '')
    if len(repo.split('/')) != 2:
        raise ValueError('%s: invalid HF repo format, expected <user>/<model>[:quant]' % spec)
    return repo, tag


def llamacpp_cache_dir():
    """Where -hf lands the weights: the first llama.cpp cache env var set, else ~/.cache/huggingface/hub."""
    # Same <org>--<name>/snapshots/<commit> layout as huggingface_hub; it shares blobs with `hf download`
    # and pip-installed `from_pretrained`, symlinks and all.
    env = os.environ
    if env.get('LLAMA_CACHE'):
        return env['LLAMA_CACHE']
    if env.get('HF_HUB_CACHE'):
        return env['HF_HUB_CACHE']
    if env.get('HUGGINGFACE_HUB_CACHE'):
        return env['HUGGINGFACE_HUB_CACHE']
    if env.get('HF_HOME'):
        return os.path.join(env['HF_HOME'], 'hub')
    if env.get('XDG_CACHE_HOME'):
        return os.path.join(env['XDG_CACHE_HOME'], 'huggingface', 'hub')
    return os.path.join(os.path.expanduser('~'), '.cache', 'huggingface', 'hub')


def llamacpp_cached_files(repo, cache_dir=None):
    """The repo's files already on disk at refs/main; the list --offline resolves against."""
    # Cached repos the API no longer answers for still work, because llama.cpp reads this same snapshot
    # tree; nothing here touches the network.
    repo_path = os.path.join(cache_dir or llamacpp_cache_dir(), 'models--' + repo.replace('/', '--'))
    refs = os.path.join(repo_path, 'refs')
    commit = ''
    if os.path.isdir(refs):
        for name in sorted(os.listdir(refs)):
            try:
                with open(os.path.join(refs, name)) as f:
                    value = f.readline().strip()
            except OSError:
                continue
            if name == 'main':
                commit = value
                break
            commit = commit or value
    snapshot = os.path.join(repo_path, 'snapshots', commit)
    if not commit or not os.path.isdir(snapshot):
        return []
    out = []
    for root, _, names in os.walk(snapshot):
        for name in names:
            out.append(os.path.relpath(os.path.join(root, name), snapshot).replace(os.sep, '/'))
    return sorted(out)


def llamacpp_hf_plan(driver, spec, hub='mirror', hf_file='', revision='main', cache_dir=None):
    """{spec, repo, tag, hub, primary, shards, mmproj, mtp, ..., preset, cached} for a -hf spec.

    Mirrors llama.cpp's plan: hf_file overrides the tag; a root preset.ini means router mode; shards share
    the primary's prefix; cached lists files already on disk for --offline.
    """
    repo, tag = llamacpp_parse_hf_spec(spec)
    files = hf_repo_files(driver, repo, revision=revision, hub=hub)
    if hf_file and hf_file not in files:
        ggufs = [p for p in files if p.lower().endswith('.gguf')]
        raise ValueError("%s: file '%s' not found in repository; available:\n  %s" %
                         (repo, hf_file, '\n  '.join(ggufs)))
    plan = hf_gguf_plan(files, tag, primary=hf_file)
    plan.update({'spec': spec, 'repo': repo, 'tag': tag, 'hub': hub})
    plan['cached'] = [p for p in llamacpp_plan_files(plan) if p in set(llamacpp_cached_files(repo, cache_dir))]
    return plan


def llamacpp_plan_files(plan):
    """Every file a plan would put on disk, primary first and shards expanded; the order downloads run."""
    out = list(plan['shards']) + [plan['preset']]
    out += [plan[k] for k in ('mmproj', 'mtp', 'dflash', 'eagle3', 'dspark')]
    return [p for p in out if p]


def llamacpp_print_hf_plan(plan):
    """Print a plan one line per file, marking the ones the local cache already holds."""
    print('%-40s %s:%s  (hub=%s)' % (plan['spec'], plan['repo'], plan['tag'] or '-', plan['hub']))
    if plan.get('preset'):
        print('  preset.ini  -> llama-server router mode, nothing else is fetched')
        return
    if not plan['primary']:
        print('  no GGUF matched; llama.cpp would log "no GGUF files found in repository"')
        return
    keys = ['primary'] + [k for k in ('mmproj', 'mtp', 'dflash', 'eagle3', 'dspark') if plan[k]]
    for k in keys:
        paths = plan['shards'] if k == 'primary' else [plan[k]]
        for i, p in enumerate(paths):
            label = k if i == 0 else '  (shard)'
            print('  %-9s %-66s %s' % (label, p, 'cached' if p in plan['cached'] else ''))
