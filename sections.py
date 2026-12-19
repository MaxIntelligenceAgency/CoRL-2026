"""Create and validate local, operator-authored outlines over timestamped cues."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import parse_qs, urlsplit

from normalize import seconds, stamp, vtt

ROOT = Path(__file__).resolve().parent
LINE = re.compile(r'\[(\d{2,}:[0-5]\d:[0-5]\d\.\d{3})\] (.+)')
TEMPLATE = dict(first=1, role='', heading='', interpretation='', evidence=[], flags=[])


def digest(data):
    return hashlib.sha256(data).hexdigest()


def local(root, name):
    path = (root/name).resolve()
    if Path(name).is_absolute() or not path.is_relative_to(root.resolve()) or path.is_relative_to(ROOT):
        raise ValueError(f'Expected an archive-relative path outside the checkout: {name}')
    return path


def folder(root, code):
    if not re.fullmatch('[A-Za-z0-9][A-Za-z0-9_-]*', code):
        raise ValueError('Invalid talk ID')
    return local(root, 'Sections/'+code)


def parse_lines(text):
    cues = []
    for i, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        m = LINE.fullmatch(line)
        if not m or not m[2].strip():
            raise ValueError(f'Invalid timestamped text at line {i}')
        if cues and seconds(m[1]) < seconds(cues[-1]['time']):
            raise ValueError(f'Unsorted timestamp at line {i}')
        cues.append(dict(time=m[1], text=m[2], line=i))
    if not cues:
        raise ValueError('No timestamped cues')
    return cues


def lookup(root, file, field, key):
    with local(root, file).open(newline='', encoding='utf-8') as f:
        matches = [r for r in csv.DictReader(f) if r[field]==key]
    if len(matches)!=1:
        raise ValueError(f'Expected one {key} in {file}')
    return matches[0]


def original(root, recording):
    """Restore normalized lines from the source track, independent of the talk slice."""
    path = local(root, recording['raw'])
    data = path.read_bytes()
    checksum = digest(data)
    if path.suffix=='.vtt':
        audit = json.loads(local(root, 'Caption audit.json').read_text())[path.name]
        if checksum!=audit['sha256']:
            raise ValueError('Raw VTT differs from the archive audit')
        rows = [(stamp(a), s) for a, _, s in vtt(data.decode())[0]]
        if recording['kind']=='Substack':
            items = json.loads(local(root, recording['additional']).read_text())
            if rows!=[(stamp(r['start']), r['text'].strip()) for r in items]:
                raise ValueError('Check speaker JSON against VTT')
            rows = [(stamp(r['start']), r.get('speaker','?')+' · '+r['text'].strip()) for r in items]
    elif recording['kind']=='Tencent AI speaker turns':
        if checksum!=json.loads(local(root,'Tencent audit.json').read_text())['sha256']:
            raise ValueError('Tencent export differs from the archive audit')
        turns = [s.split('\n',2) for s in data.decode().strip().split('\n\n')]
        rows = [(stamp(seconds(t)), speaker+' · '+s) for speaker,t,s in turns]
    else:
        raise ValueError('Use --input with a standalone timestamped transcript')
    return checksum, rows


def source(root, code, standalone=None):
    if standalone:
        path = local(root, standalone)
        if path.suffix!='.txt':
            raise ValueError('Standalone input must be a timestamped .txt file')
        data = path.read_bytes()
        cues = parse_lines(data.decode('utf-8-sig'))
        src = dict(id=code, title=path.stem, standalone=standalone, text=standalone,
                   text_sha256=digest(data), kind='Supplied timed text', end=None)
    else:
        talk = lookup(root,'Talk index.csv','id',code)
        rec = lookup(root,'Recordings.csv','key',talk['key'])
        if talk['track']!=rec['raw'] or talk['local']!=rec['media']:
            raise ValueError('Recording and talk index disagree')
        checksum, rows = original(root, rec)
        data = local(root, rec['text']).read_bytes()
        full = parse_lines(data.decode())
        if [(c['time'],c['text']) for c in full]!=rows:
            raise ValueError('Normalized text differs from the source track')
        a,b = float(talk['start']),float(talk['end'])
        cues = [c for c in full if a<=seconds(c['time'])<b]
        expected = ''.join(f"[{c['time']}] {c['text']}\n" for c in cues)
        body = local(root,talk['transcript']).read_text().partition('\n\n')[2]
        if not cues or body!=expected or len(cues)!=int(talk['cue_count']):
            raise ValueError('Check talk text and bounds against source')
        if rec['media'] and not local(root,rec['media']).is_file():
            raise ValueError('Missing local recording')
        url = urlsplit(rec['url'])
        if url.scheme!='https' or not url.hostname:
            raise ValueError('Expected a public HTTPS source')
        video = parse_qs(url.query).get('v',[''])[0] if url.hostname=='www.youtube.com' else ''
        if video:
            if rec['kind']=='organizer':
                matches = rec['raw']==f"Captions/Workshop/{talk['key']}.vtt"
            else:
                matches = f'[{video}]' in rec['raw']
            if not matches or f'[{video}]' not in rec['media']:
                raise ValueError('Video ID or organizer key differs from the caption track')
        src = dict(id=code, title=talk['title'], key=talk['key'], kind=rec['kind'],
                   speaker_lead=talk['speaker'], start=stamp(a), end=stamp(b), raw=rec['raw'],
                   raw_sha256=checksum, text=rec['text'], text_sha256=digest(data),
                   talk_file=talk['transcript'], url=rec['url'], youtube=video,
                   media=rec['media'], media_sha256=rec['sha256'])
    for n,c in enumerate(cues,1):
        c['n'] = n
    src['count'] = len(cues)
    return src, cues


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2)+'\n'


def prepare(root, code, standalone=None):
    dest = folder(root,code)
    if standalone and (root/'Talk index.csv').exists():
        with (root/'Talk index.csv').open(newline='',encoding='utf-8') as f:
            if any(r['id'].casefold()==code.casefold() for r in csv.DictReader(f)):
                raise ValueError('Use a new standalone ID distinct from the indexed talks')
    src,cues = source(root,code,standalone)
    dest.mkdir(parents=True,exist_ok=False)
    plan = dict(source=src, attribution='', sections=[TEMPLATE])
    (dest/'plan.json').write_text(dump(plan))
    with (dest/'Cues.txt').open('x') as f:
        for c in cues:
            f.write(f"{c['n']:04}  [{c['time']}]  {c['text']}\n")
    return dest


def number(n, low, high):
    if type(n) is not int or not low<=n<=high:
        raise ValueError(f'Expected a cue number in {low}..{high}, got {n!r}')
    return n


def required(s):
    if not isinstance(s,str) or not s.strip():
        raise ValueError('Fill in attribution, roles, headings, interpretation and any flag notes')
    return s.strip()


def partition(cues, end, plans):
    """Use one boundary per transition. Neither times nor quotations are free text."""
    if not isinstance(plans,list) or not plans:
        raise ValueError('Specify at least one section')
    for p in plans:
        if not isinstance(p,dict) or p.keys()!=TEMPLATE.keys():
            raise ValueError('Use only the section fields in the template')
    starts = [number(p['first'],1,len(cues)) for p in plans]
    if starts[0]!=1 or starts!=sorted(set(starts)):
        raise ValueError('Start at cue 1 and use increasing, distinct starts')
    result = []
    for i,(p,first,last) in enumerate(zip(plans,starts,[n-1 for n in starts[1:]]+[len(cues)]),1):
        start = cues[first-1]['time']
        stop = cues[last]['time'] if last<len(cues) else end
        if first>1 and start==cues[first-2]['time']:
            raise ValueError('Keep simultaneous cues in the same section')
        if stop and seconds(stop)<=seconds(cues[last-1]['time']):
            raise ValueError('Section must end after its final cue start')
        if not isinstance(p['evidence'],list) or not p['evidence'] or not isinstance(p['flags'],list):
            raise ValueError('Each section requires evidence ranges and a list of flags')
        excerpts = []
        lower = first
        for pair in p['evidence']:
            if not isinstance(pair,list) or len(pair)!=2:
                raise ValueError('Use inclusive cue pairs for evidence')
            a = number(pair[0],lower,last)
            b = number(pair[1],a,last)
            excerpts.append(dict(first=a,last=b,start=cues[a-1]['time'],last_start=cues[b-1]['time'],
                                 text=' '.join(c['text'] for c in cues[a-1:b])))
            lower = b+1
        flags = []
        for f in p['flags']:
            if not isinstance(f,dict) or not {'cue','note'}<=f.keys()<= {'cue','note','other','frame'}:
                raise ValueError('Each flag needs a cue and a note')
            number(f['cue'],first,last)
            flags.append(dict(f,note=required(f['note'])))
        for n,c in enumerate(cues[first-1:last],first):
            t = cues[n]['time'] if n<len(cues) else stop
            if t and seconds(t)-seconds(c['time'])>=30:
                flags.append(dict(cue=n,note=f'No new cue until {t}. Check the source for a pause or missing text.'))
        result.append(dict(id=f's{i:02}',first=first,last=last,start=start,until=stop,
                           role=required(p['role']),heading=required(p['heading']),
                           interpretation=required(p['interpretation']),evidence=excerpts,flags=flags))
    return result


def references(root,src,sections):
    """Resolve optional related cues and frame references on their own clocks."""
    others = {}
    for s in sections:
        for flag in s['flags']:
            if 'other' in flag:
                other = flag.pop('other')
                if not isinstance(other,list) or len(other)!=2 or not isinstance(other[0],str):
                    raise ValueError('Use [other talk ID, cue number]')
                code,n = other
                if code not in others:
                    others[code] = source(root,code)
                ref,cues = others[code]
                flag['comparison'] = dict(source=ref,cue=cues[number(n,1,len(cues))-1])
            if 'frame' in flag:
                name = required(flag.pop('frame'))
                base = 'Figures/'+src['id']+'/'
                review = json.loads(local(root,base+'review.json').read_text())
                if (review['source']['media_sha256']!=src.get('media_sha256')
                        or Path(name).name!=name or not name.endswith('.jpg')):
                    raise ValueError('Frame recording or filename mismatch')
                samples = [r for r in review['samples'] if r.get('image')==name]
                if len(samples)!=1 or not seconds(s['start'])<=samples[0]['time']<seconds(s['until']):
                    raise ValueError('Frame outside this section or absent from the review')
                flag['visual'] = dict(file=base+name,time=stamp(samples[0]['time']),
                                      sha256=digest(local(root,base+name).read_bytes()))


def resolve(root,code):
    dest = folder(root,code)
    raw = (dest/'plan.json').read_bytes()
    plan = json.loads(raw)
    if set(plan)!={'source','attribution','sections'}:
        raise ValueError('Use the original plan structure')
    src,cues = source(root,code,plan['source'].get('standalone'))
    if plan['source']!=src:
        raise ValueError('Source has changed. Recheck the outline against the current cues.')
    parts = partition(cues,src['end'],plan['sections'])
    references(root,src,parts)
    return dict(source=src,plan_sha256=digest(raw),attribution=required(plan['attribution']),
                sections=parts,cues=cues)


def export(root,code,check=False):
    from section_view import render
    dest = folder(root,code)
    report = resolve(root,code)
    outputs = {'Sections.json':dump(report),'Sections.html':render(root,report)}
    for name,content in outputs.items():
        path = dest/name
        if path.is_symlink():
            raise ValueError('Output must be a regular archive file')
        if check:
            if path.read_text()!=content:
                raise ValueError(f'{name} is stale or edited. Review the plan and rebuild.')
        else:
            path.write_text(content)
    return report


def indexed(root,row,lines):
    """Advertise only a matching, reproducible report on the exact recording."""
    code = row['id']
    dest = folder(root,code)
    if not (dest/'Sections.html').exists():
        return None
    report = export(root,code,check=True)
    src = report['source']
    if (src.get('key')!=row['key'] or src['raw']!=row['track'] or src['title']!=row['title']
            or src['start']!=stamp(row['start']) or src['end']!=stamp(row['end'])
            or [(stamp(t),s) for t,s in lines]!=[(c['time'],c['text']) for c in report['cues']]):
        raise ValueError(f'{code} outline no longer matches the index')
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path,help='Local archive outside the checkout')
    p.add_argument('action',choices=['prepare','build','check'])
    p.add_argument('code',help='Talk ID or a new standalone identifier')
    p.add_argument('--input',help='Archive-relative standalone [HH:MM:SS.mmm] text, prepare only')
    args = p.parse_args()
    if args.input and args.action!='prepare':
        p.error('--input is for preparation only')
    try:
        root = args.root.resolve()
        if args.action=='prepare':
            dest = prepare(root,args.code,args.input)
            print(f'Read {dest}/Cues.txt and edit {dest}/plan.json')
        else:
            report = export(root,args.code,check=args.action=='check')
            print(args.code,len(report['sections']),'sections covering',len(report['cues']),'cues')
    except (KeyError,OSError,ValueError,TypeError) as e:
        p.error(str(e))


if __name__=='__main__':
    main()
