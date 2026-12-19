"""Reconcile cue leads with CoRL sessions. Never use alphabetical order as stage order."""
import difflib
import html
import json
import re
import subprocess
import sys
from pathlib import Path
from bs4 import BeautifulSoup
from normalize import seconds, stamp
from fetch import STREAMS

BASE = 'https://www.corl.org/program'
LEADS = 'https://www.renatosalas.com/work-corl2026.html'
PAGES = {k:BASE+'/'+k for k in ('early-career-keynotes','keynotes','diamond-sponsor-talks','special-panel')}
PAGES.update(papers=BASE+'/accepted-papers',salas=LEADS,program=BASE,workshops=BASE+'/workshops')


def sources(root):
    logs = root/'Logs'
    logs.mkdir(exist_ok=True)
    for key,url in PAGES.items():
        file = logs/(key+'.html')
        if not file.exists():
            file.write_bytes(subprocess.check_output(['curl','-fsSL',url]))
        raw = file.read_text()
        yield key,BeautifulSoup(raw if key=='salas' else html.unescape(raw),'html.parser')


def simple(s):
    return re.sub(r'[^a-z0-9]','',s.lower().replace('π','pi'))


def match(title, options):
    return max((difflib.SequenceMatcher(None,simple(title),simple(t)).ratio(),t) for t in options)


def main(root):
    pages = dict(sources(root))
    ids = {v[1]:k for k,v in STREAMS.items()}
    papers = {s['data-sess']:{p.text:p['href'] for p in s.select('li.paper > a[href*=openreview]')}
              for s in pages['papers'].select('section.session[data-sess]')}
    sponsors = iter(pages['diamond-sponsor-talks'].select('article.talkcard'))
    leads = pages['salas'].select('article.corl-card')
    rows = []
    used = set()
    for i,article in enumerate(leads,1):
        session = article.parent['data-session']
        title = article.select_one('.corl-title').get_text(' ',strip=True)
        speaker = article.select_one('.corl-presenters').get_text(' ',strip=True)
        link = article.select_one('.corl-player a[href*="youtu.be"]')['href']
        vid = link.split('youtu.be/')[-1].split('?')[0]
        assert vid in str(pages['program'])
        a,b = map(seconds,article.select_one('.corl-stamp').text.split('–'))
        src, confidence, reference = BASE,'session only',''
        candidate = title
        if session in papers:
            score,t = match(title,papers[session])
            src = PAGES['papers']+'#sess-'+session.lower()
            if score >= .78:
                title, confidence, reference = t,'official paper',papers[session][t]
                assert reference not in used
                used.add(reference)
            else:
                print('title review',i,score,title,t)
        elif session.startswith('SP'):
            sponsor = next(sponsors)
            src = PAGES['diamond-sponsor-talks']
            org = sponsor.select_one('.sponsor').text
            speaker = ', '.join(s.text for s in sponsor.select('.speaker strong'))+' · '+org
            if sponsor.select_one('.talk'):
                title = sponsor.select_one('.talk').text
                confidence = 'official sponsor title'
            else:
                title, confidence = org+' · Sponsor talk','official sponsor'
        elif session.startswith(('K','ECK')):
            key = 'keynotes' if session.startswith('K') else 'early-career-keynotes'
            src = PAGES[key]
            opts = re.findall('Title: (.*?) Abstract:', ' '.join(pages[key].stripped_strings))
            score,t = match(title,opts)
            assert score>.8
            title,confidence = t,'official keynote'
        else:
            title = {'WELCOME':'Welcome and opening remarks','PANEL':'Panel discussion',
                     'FIRESIDE':'Fireside chat with Fei-Fei Li and Lisa Su'}.get(session,
                     'Closing interlude' if i==114 else 'Awards and farewell')
            src = PAGES.get({'FIRESIDE':'keynotes','PANEL':'special-panel'}.get(session),BASE)
        rows.append(dict(key=ids[vid],session=session,title=title,speaker=speaker,source=src,
                         id=f'M{i:03}',start=a,end=b,lead=LEADS+'#talk='+article['id'],
                         lead_title=candidate,title_check=confidence,paper=reference))
    if len(rows)!=115:
        raise ValueError('The third-party list changed. Review it before reusing the boundaries.')
    for s,items in papers.items():
        for t,u in items.items():
            if u not in used:
                print('unmatched',s,t,u)
    (root/'Main leads.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n')


if __name__=='__main__':
    main(Path(sys.argv[1]))
