"""Normalize local WebVTT and YouTube panel exports without ASR."""
from pathlib import Path
import difflib
import hashlib
import html
import json
import re
import sys


def seconds(s):
    n = 0
    for part in s.split(':'):
        n = n * 60 + float(part)
    return n


def stamp(t):
    h, mod = divmod(round(t*1000), 3600000)
    m, s = divmod(mod, 60000)
    return f'{h:02}:{m:02}:{s//1000:02}.{s%1000:03}'


def panel(raw):
    rows = []
    lines = raw.split('Search transcript')[-1].strip().splitlines()
    for line in lines:
        if not line.strip():
            continue
        m = re.match(r'^((?:\d+:)?\d{1,2}:\d\d)', line.strip())
        if not m:
            if rows:
                raise ValueError('Unrecognized line after panel started: ' + line[:30])
            continue
        t = int(seconds(m[1]))
        spoken = ', '.join(f'{n} {unit}' + ('s' if n != 1 else '')
                           for n, unit in zip((t//3600, t//60%60, t%60),
                                              ('hour','minute','second')) if n or (unit=='second' and not t))
        payload = line.strip()[m.end():]
        if payload.startswith(spoken):
            payload = payload[len(spoken):]
        elif re.match(r'\d+ (hour|minute|second)', payload):
            raise ValueError('Timestamp mismatch ' + line[:35])
        if rows and t < rows[-1][0]:
            raise ValueError('Unsorted panel')
        rows.append((t, payload.strip()))
    if not rows:
        raise ValueError('Empty panel')
    return rows


def vtt(raw):
    if not raw.lstrip('\ufeff').startswith('WEBVTT'):
        raise ValueError('Expected WebVTT')
    raw = raw.replace('\r\n', '\n')
    rolling = bool(re.search(r'<\d\d:\d\d:\d\d\.\d+>', raw))
    result, prev, count, gaps, high = [], [], 0, [], 0
    inversions = 0
    for block in re.split(r'\n\n+', raw.strip()):
        lines = block.splitlines()
        if not lines or lines[0].startswith(('NOTE','WEBVTT','STYLE','REGION')):
            continue
        i = next((j for j,l in enumerate(lines) if '-->' in l), None)
        if i is None:
            raise ValueError('Malformed cue ' + block[:40])
        a,b = [seconds(part.strip().split()[0]) for part in lines[i].split('-->')]
        if count and a < last:
            inversions += 1
        if b < a:
            raise ValueError('Invalid time order ' + lines[i])
        if a-high >= 30:
            gaps.append([high,a])
        text = [html.unescape(re.sub(r'<[^>]*>', '', s)).strip() for s in lines[i+1:]]
        text = [s for s in text if s]
        skip = 0
        if rolling and a-high < 0.1:
            for n in range(1, min(len(text), len(prev))+1):
                if text[:n] == prev[-n:]:
                    skip = n
        if text[skip:]:
            result.append([a,b,' '.join(text[skip:])])
        prev, last, high, count = text, a, max(high,b), count+1
    if not result:
        raise ValueError('Empty track')
    result.sort(key=lambda r: r[0])
    return result, dict(inversions=inversions, raw_cues=count, kept=len(result), first=result[0][0],
                        end=high, gaps_30s=gaps, rolling=rolling)


def compare(panel_rows, cues):
    def tokens(rows):
        return [(token, t) for t,*_,s in rows for token in s.split()]
    a,b = tokens(panel_rows),tokens(cues)
    x,y = [s for s,t in a],[s for s,t in b]
    ops = [('equal',0,len(x),0,len(y))] if x==y else difflib.SequenceMatcher(None,x,y,autojunk=False).get_opcodes()
    offsets, errors = [], []
    starts = {i for i,(_,t) in enumerate(a) if not i or t!=a[i-1][1]}
    for kind,i,j,k,l in ops:
        if kind=='equal':
            offsets += [round(b[k+p-i][1]-a[p][1],3) for p in sorted(starts) if i<=p<j]
        else:
            errors.append(dict(at=a[min(len(a)-1,i)][1],panel=' '.join(x[i:j]),vtt=' '.join(y[k:l])))
    return dict(same_without_speaker_markers=[s for s in x if s!=">>"]==[s for s in y if s!=">>"], panel_rows=len(panel_rows), panel_words=len(x), vtt_words=len(y), identical=x==y,
                matched_starts=len(offsets), different_seconds=sum(not 0<=t<1 for t in offsets),
                offset_range=[min(offsets),max(offsets)] if offsets else None, differences=errors)


def normalize(root):
    dest = root / 'Transcripts'
    dest.mkdir(exist_ok=True)
    audit = {}
    for file in sorted((root / 'Captions').rglob('*.vtt')):
        cues, stats = vtt(file.read_text())
        stats['sha256'] = hashlib.sha256(file.read_bytes()).hexdigest()
        audit[file.name] = stats
        (dest / (file.stem+'.txt')).write_text(''.join(f'[{stamp(a)}] {s}\n' for a,b,s in cues))
        if '[bYUBR0OcK_c]' in file.name:
            for raw in (root/'Captions').glob('Day 3*Hilton*Morning*(raw).txt'):
                rows = panel(raw.read_text())
                (dest/'Day 3 - Hilton [bYUBR0OcK_c].panel-fallback.txt').write_text(
                    ''.join(f'[{stamp(t)}] {s}\n' for t,s in rows))
                report = compare(rows, cues)
                report['raw_sha256'] = hashlib.sha256(raw.read_bytes()).hexdigest()
                (root/'Panel comparison.json').write_text(json.dumps(report,indent=2)+'\n')
    (root/'Caption audit.json').write_text(json.dumps(audit,indent=2)+'\n')


if __name__ == '__main__':
    normalize(Path(sys.argv[1]))
