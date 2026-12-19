"""Reconcile the official roster against local source and audit records."""
import csv
import json
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import quote
from html import escape as esc

from extras import PAGE, PANEL, TENCENT, HOST
from fetch import ROOT, STREAMS
from normalize import stamp
from program import BASE, sources

WORKSHOPS = json.loads((ROOT/'workshops.json').read_text())
NOTES = json.loads((ROOT/'coverage.json').read_text())
TENCENT_URL = 'https://meeting.tencent.com/crm/2O7akLqkbc'
MORE = {'ws04':'https://www.youtube.com/@DoRobotsNeedWorldModels/videos',
        'ws07':'https://behavior.stanford.edu/challenge/',
        'ws18':WORKSHOPS['ws18'][1], 'ws19':'https://www.bilibili.com/video/BV1EVsu6QE5n/',
        'ws20':'https://umi-arena.airoa.io/', 'ws27':'https://meeting.tencent.com/cw/2O7akLqkbc',
        'ws30':'https://contact-rich-loco-manipulation.github.io/talks/',
        'ws31':'https://robofinemani2026.github.io/program.html'}
DAYS = ('day1','day2','day3a','day3b')


def read(root,name):
    return json.loads((root/(name+'.json')).read_text())


def write_csv(root,name,rows):
    with (root/(name+'.csv')).open('w',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def roster(root):
    pages = dict(sources(root))
    def norm(u):
        return u.split('://')[1].rstrip('/').lower()
    ids = {norm(v[1]):k for k,v in WORKSHOPS.items()}
    ids['aanwar-nv.github.io/v2d-tutorial.github.io'] = 'ws18'
    rows = {}
    for k in DAYS:
        if STREAMS[k][1] not in str(pages['program']):
            raise ValueError(k+' missing from official schedule')
        rows[k] = (STREAMS[k][0],BASE,'Main conference')
    for tr in pages['workshops'].select('tr.ws'):
        link = tr.select_one('.wtitle a')
        key = ids[norm(link['href'])]
        when = tr.find_previous('h3').get_text(' ',strip=True)
        room = ' '.join(t.get_text(' ',strip=True) for t in tr.select('td')[1:])
        if key in rows:
            raise ValueError('Duplicate workshop')
        rows[key] = (link.get_text(' ',strip=True),link['href'],when+' · '+room)
    if len(rows)!=36 or set(rows)!=set(WORKSHOPS)|set(DAYS):
        raise ValueError('Reconcile the official roster again')
    return rows


def recordings(root):
    audit = read(root,'Media audit')
    audit['ws23'] = read(root,'Surgical audit')
    tc = read(root,'Tencent audit')
    coverage = list(csv.DictReader((root/'Caption coverage.csv').read_text().splitlines()))
    result = {}
    for k in [*STREAMS,'ws23','ws27']:
        if k=='ws27':
            result[k] = dict(key=k,url=TENCENT_URL,title='Grounded 4D · Tencent',status='unavailable',
                             media='',duration=tc['duration'],sha256='',tracks=0,failed=0,
                             raw='Captions/'+TENCENT+'.raw.txt',text='Transcripts/'+TENCENT+'.txt',
                             kind='Tencent AI speaker turns',first=stamp(tc['first']),end=stamp(tc['last_start']),
                             gaps='see Tencent audit',additional='')
            continue
        panel = k=='ws23'
        meta = {} if panel else read(root,'Metadata/'+k)
        url = PAGE if panel else 'https://www.youtube.com/watch?v='+STREAMS[k][1]
        m = audit.get(k,{})
        good = m.get('passed') and (root/m['file']).is_file() and (root/m['file']).stat().st_size==m['size'] and (panel or (root/m['file']).stat().st_mtime_ns==m['mtime_ns'])
        tracks = [t for t in coverage if t['key']==k]
        found = [t for t in tracks if t['status']!='failed']
        english = [t for t in found if t['language'].startswith('en')]
        best = min(english,key=lambda t:['organizer','subtitles','Substack','automatic_captions'].index(t['source']),default={})
        raw = ('Captions/'+('Workshop/' if best.get('source')=='organizer' else '')+best['file']) if best else ''
        text = 'Transcripts/'+Path(raw).stem+'.txt' if raw else ''
        extra = ''
        if panel:
            text = 'Transcripts/'+PANEL+'.speakers.txt'
            extra = 'Captions/'+PANEL+'.raw.json'
        if k.startswith('ws30-'):
            extra = HOST+k.split('-')[1]+'.vtt'
        result[k] = dict(key=k,url=url,title=PANEL if panel else meta['title'],
                         status='complete' if good else 'partial' if m else 'unavailable',
                         media=m.get('file',''),duration=m.get('duration',0),sha256=m.get('sha256',''),
                         tracks=len(found),failed=len(tracks)-len(found),raw=raw,text=text,
                         kind=best.get('source','unavailable'),first=best.get('first',''),end=best.get('last_end',''),
                         gaps=best.get('gaps',''),additional=extra)
    return result


def link(path,label):
    if not path:
        return ''
    href = path if path.startswith(('https://','http://')) else quote(path)
    return f'<a href="{esc(href)}">{esc(label)}</a>'


STYLE = """<style>
body{margin:4vw auto;padding:0 5vw 5vw;max-width:1140px;color:#193530;background:#fafbf7;font:16px/1.52 system-ui}
a{color:#006357;text-underline-offset:3px}h1,h2{letter-spacing:-.035em;line-height:1.2}h1{font-size:2.2em}
h2{margin:0 0 8px;font-size:1.28em}p{max-width:90ch}small{color:#485e5a}
article{border-top:1px solid #b9cbc6;padding:22px 0;overflow-wrap:anywhere}
input,select{padding:10px;font:inherit;border:1px solid #849b92;border-radius:6px;max-width:95%}
input{width:55%}nav{position:sticky;top:0;background:#fafbf7;padding:12px 0;box-shadow:0 2px #19463d}
strong{color:#814017}li{margin:9px 0}summary{cursor:pointer}pre{white-space:pre-wrap}
</style>"""


def inventory(root):
    records = recordings(root)
    events = []
    for key,(title,url,slot) in roster(root).items():
        entries = [r for k,r in records.items() if k.split('-')[0]==key]
        local = [r for r in entries if r['status']=='complete']
        status = 'not found'
        if entries:
            status = 'partial' if local else 'unavailable'
            if key in (*DAYS,'ws19') and records[key]['status']=='complete':
                status = 'complete'
        notes = NOTES.get(key,'Organizer site checked. No clear public workshop replay identified.')
        if status=='not found':
            notes = 'Limited search. '+notes
        events.append(dict(key=key,title=title,status=status,session=slot,source=url,
                           program=BASE if key in DAYS else BASE+'/workshops',other=MORE.get(key,''),
                           local_files=len(local),vtt_files=sum(r['tracks'] for r in entries),
                           recordings=' '.join(r['url'] for r in entries),notes=notes))
    write_csv(root,'Inventory',events)
    write_csv(root,'Recordings',list(records.values()))
    counts = Counter(e['status'] for e in events[4:])
    print(counts)
    page = ["""<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>CoRL 2026 · Coverage</title>""",STYLE,
            '<h1>CoRL 2026 · Coverage</h1><a href="Index.html">Search transcript segments</a> · '
            +link(BASE,'Official program')+' · '+link(BASE+'/workshops','32 workshops')+' · '
            +link('Caption coverage.csv','All VTT checks')+' · '+link('Gaps.csv','Gap times and audio peaks'),
            '<p>Workshop coverage · '+' · '.join(f'{n} {s}' for s,n in counts.items())+'</p>',
            """<p>Complete means the full listed day stream or the identified workshop recording was saved.
Partial means selected talks, excerpts, audio only or an incomplete session.
Unavailable means a known recording could not be saved. Not found means a limited public search only.
Every workshop was checked against its organizer page. Selected searches also used uploaders, related pages
and YouTube. Unlisted, login-only and later uploads can be missed.</p>
<p>Individual file status refers to the upload. A complete file can have missing speech or captions.
Intervals reflect the preferred existing track, with gaps of at least 30 seconds flagged for review.
Tencent shows first and last starts. No new speech recognition. Distinct files may overlap.</p>"""]
    for e in events:
        key = e['key']
        page.append(f'<article id="{key}"><small>{key} · {esc(e["session"])}</small>'
                    f'<h2>{esc(e["title"])}</h2><strong>{e["status"].upper()}</strong> · '
                    +link(e['source'],'Program' if key in DAYS else 'Organizer')+' '+link(e['other'],'Additional source')
                    +'<p>'+esc(e['notes'])+'</p><ul>')
        for k,r in records.items():
            if k.split('-')[0]!=key:
                continue
            line = link(r['url'],r['title'])+' · '+r['status']
            if r['duration']:
                line += ' · '+stamp(r['duration'])[:-4]
            for field,label in [('media','Play local'),('text','Transcript'),('raw','Original'),('additional','Additional track')]:
                if r[field]:
                    line += ' · '+link(r[field],label)
            if r['raw']:
                line += f'<br><small>{r["kind"]} · {r["first"]} – {r["end"]} · gaps {r["gaps"]} · VTTs {r["tracks"]} · failed {r["failed"]}</small>'
            if k=='ws27':
                line += ('<details><summary>Read Grounded 4D transcript here · no separate file access</summary>'
                         '<p>Chrome may deny links into Documents. Use this embedded copy or Finder Quick Look. '
                         'The player needs sign-in to save video.</p><pre>'
                         +esc((root/r['text']).read_text())+'</pre></details>')
            page.append('<li>'+line+'</li>')
        page.append('</ul></article>')
    (root/'Inventory.html').write_text('\n'.join(page)+'</html>')


if __name__=='__main__':
    inventory(Path(sys.argv[1]))
