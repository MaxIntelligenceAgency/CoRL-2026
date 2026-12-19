"""Preserve only source-language automatic tracks and published subtitles."""
import argparse
import json
import re
import subprocess
import time
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from fetch import ROOT, STREAMS


def tracks(info):
    for source in ('subtitles', 'automatic_captions'):
        for lang, formats in (info.get(source) or {}).items():
            if lang == 'live_chat' or not re.fullmatch(r'[\w.-]+', lang):
                continue
            for fmt in formats:
                if fmt['ext'] != 'vtt':
                    continue
                query = parse_qs(urlsplit(fmt['url']).query)
                if 'tlang' in query:
                    continue
                if source == 'automatic_captions' and lang + '-orig' in info[source]:
                    continue
                yield source, lang, fmt['url']
                break


def collect(key, out):
    title, vid = STREAMS[key]
    meta = out / 'Metadata' / (key + '.json')
    url = 'https://www.youtube.com/watch?v=' + vid
    result = subprocess.run(['yt-dlp', '--ignore-config', '--no-cache-dir', '--no-playlist',
                             '--no-warnings', '--ignore-no-formats-error', '-J', url],
                            capture_output=True, text=True)
    if result.returncode:
        print(key, 'metadata error', result.stderr.strip(), flush=True)
        return False
    info = json.loads(result.stdout)
    data = {k: info.get(k) for k in ['id', 'title', 'channel', 'webpage_url', 'duration',
                                      'chapters', 'upload_date', 'live_status', 'description']}
    data['tracks'] = []
    for source, lang, link in tracks(info):
        suffix = lang if lang.endswith('-orig') else source + '.' + lang
        path = out / 'Captions' / f'{title} [{vid}].{suffix}.vtt'
        data['tracks'].append(dict(source=source, lang=lang, file=path.name))
        if not path.exists():
            res = subprocess.run(['curl', '-fsSL', '--max-time', '45', link], capture_output=True)
            if res.returncode or not res.stdout.startswith(b'WEBVTT') or b'-->' not in res.stdout:
                data['tracks'][-1]['error'] = res.stderr.decode()[:120] or 'empty response'
                continue
            path.write_bytes(res.stdout)
    if not meta.exists() or data['tracks']:
        meta.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n')
    print(key, data['duration'], data['live_status'], data['tracks'], flush=True)
    return bool(data['tracks']) and all('error' not in t for t in data['tracks'])


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('keys', nargs='*')
    args = p.parse_args()
    out = args.output.resolve()
    if out.is_relative_to(ROOT) or not set(args.keys).issubset(STREAMS):
        p.error('Choose an archive outside the checkout and keys from streams.json')
    for d in ('Captions', 'Metadata'):
        (out / d).mkdir(parents=True, exist_ok=True)
    incomplete = []
    for key in args.keys or STREAMS:
        if not collect(key, out):
            incomplete.append(key)
        time.sleep(1)
    print('Check:', incomplete)
    raise SystemExit(int(bool(incomplete)))
