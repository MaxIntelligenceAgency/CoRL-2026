"""Download public recordings only."""
import argparse
import json
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STREAMS = json.loads((ROOT / 'streams.json').read_text())


def download(key, output):
    title, vid = STREAMS[key]
    log = output / 'Logs'
    log.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, TMPDIR=str(log), XDG_CACHE_HOME=str(log / 'cache'),
               DENO_DIR=str(log / 'deno'), PYTHONDONTWRITEBYTECODE='1')
    name = f'{title} [{vid}]'
    args = ['yt-dlp', '--ignore-config', '--no-cache-dir', '--no-playlist',
            '--no-mtime', '--no-overwrites', '--abort-on-unavailable-fragments',
            '--newline', '--progress-delta', '30', '-N', '4',
            '--print', 'video:%(title)s | %(duration)s | %(channel)s | %(live_status)s',
            '--no-simulate', '--progress']
    if any((output / (name + ext)).exists() for ext in ('.mp4','.mkv','.webm')):
        return key, 'already present'
    args += ['-f', '137+140/bv[height<=1080][protocol=https][ext=mp4]+ba[ext=m4a]/bv[height<=1080]+ba/b',
             '--merge-output-format', 'mp4']
    if key == 'ws19':
        args += ['--extractor-args','youtube:player_js_variant=tv','--check-formats']
    path = name
    args += ['-o', path + '.%(ext)s', 'https://www.youtube.com/watch?v=' + vid]
    with (log / (vid + '.log')).open('a') as f:
        rc = subprocess.run(args, cwd=output, env=env, stdout=f, stderr=subprocess.STDOUT).returncode
    print(key, 'exit', rc, flush=True)
    return key, rc


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('keys', nargs='*')
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--jobs', type=int, default=2)
    a = p.parse_args()
    out = a.output.expanduser().resolve()
    if out.is_relative_to(ROOT) or not set(a.keys).issubset(STREAMS):
        p.error('Specify a directory outside the repository and keys from streams.json')
    with ThreadPoolExecutor(a.jobs) as pool:
        results = list(pool.map(lambda k: download(k, out), a.keys or STREAMS))
    raise SystemExit(int(any(isinstance(rc, int) and rc for _, rc in results)))
