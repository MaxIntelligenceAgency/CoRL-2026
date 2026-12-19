"""Build offline talk files from existing cues and explicitly attributed lead intervals."""
import csv
import re
import sys
from pathlib import Path
from html import escape as esc
from urllib.parse import quote

from fetch import ROOT
from inventory import WORKSHOPS, STYLE, NOTES, link, read, recordings, write_csv
from normalize import seconds, stamp
from program import LEADS
from sections import indexed

TOPICS = {
    'Manipulation': r'manipulat\w*|grasp\w*|dexter\w*|bimanual|gripper\w*',
    'Touch and contact': r'tactile|haptic\w*|contact\w*|force sensing',
    'Locomotion': r'locomotion|loco.manipulation|walking|legged|quadruped\w*|gait',
    'Robot design': r'embodiment\w*|morpholog\w*|robot design|hardware|actuators?',
    'Simulation and transfer': r'simulat\w*|sim.to.real|sim2real|digital twins?|transfer',
    'Driving and navigation': r'driving|navigation|autonomous vehicles?|mapping|localization',
    'Imitation and demos': r'imitation|demonstrations?|teleoperation|human video\w*',
    'Reinforcement learning': r'reinforcement|rl|rewards?|critic|value function',
    'Foundation models': r'vlas?|vlms?|llms?|foundation models?|vision.language|pretraining',
    'World models': r'world models?|dynamics models?|video prediction',
    'Planning and control': r'planning|controllers?|optimal control|trajectory|mpc|optimization',
    'Humanoids': r'humanoids?|whole.body',
    'Safety and evaluation': r'safety|robustness|uncertainty|benchmarks?|evaluation|failure\w*',
    'Agents': r'agents?|agentic|tool use',
    'Vision and geometry': r'visual|images?|depth|geometry|point cloud\w*|3d|4d',
    'Surgical robotics': r'surg\w*|clinical|hospital\w*',
}
ADJUST = {'M002':(3096,None),'M004':(3512,None),'M025':(23564,None),'M026':(None,23935),'M034':(26194,None),'M080':(None,24926),'M085':(1966,None),'M086':(2148,None)}
COMMENT = {'M002':'Chair lineup removed. Presenter starts at 51:36.640.',
           'M004':'Slides restarted. Presenter introduction at 58:32.640.',
           'M025':'Chair lineup removed. Presenter starts at 6:32:44.798.',
           'M026':'Ends after thanks, before next speaker at 6:39:11.',
           'M021':'Spoken framing at 5:15:10 differs from published title.',
           'M034':'Includes first words at 7:16:34.718. Also day1-burgard.',
           'M037':'Organization listed. Individual presenter unresolved.',
           'M080':'Ends after applause, before break notice. Also day2-shape.',
           'M085':'Chair introduction omitted. First presenter cue at 32:46.480.',
           'M086':'Chair reports an unnamed absence at 35:39. Next introduction at 35:48.'}


def tags(title,body):
    weights = []
    for name,pattern in TOPICS.items():
        rule = re.compile(r'\b(?:'+pattern+r')\b',re.I)
        score = 15*len(rule.findall(title))+min(12,len(rule.findall(body)))
        if score>=2:
            weights.append((-score,name))
    return ', '.join(n for _,n in sorted(weights)[:4]) or 'Unclassified'


def segments(root,records):
    for lead in read(root,'Main leads'):
        row = lead.copy()
        code = row['id']
        row['speaker'] = row['speaker'].strip(' ·') or 'Unresolved'
        row['lead_range'] = stamp(row['start'])+' – '+stamp(row['end'])
        if code in ADJUST:
            a,b = ADJUST[code]
            row.update(start=a or row['start'],end=b or row['end'])
        row['note'] = COMMENT.get(code,'')
        yield row
    mapping = read(ROOT,'segments')
    for key,r in records.items():
        if not r['text'] or (key.startswith('day') and '-' not in key):
            continue
        group = key.split('-')[0]
        schedule = mapping.get(key,['0 '+r['title']])
        for i,line in enumerate(schedule):
            start,desc = line.split(' ',1)
            end = seconds(schedule[i+1].split()[0]) if i+1<len(schedule) else r['duration']
            title,_,speaker = desc.partition(' | ')
            code = key.upper()+'-'+str(i+1).zfill(2)
            yield dict(id=code,key=key,session=group,title=title,speaker=speaker.split(' | ')[0].removeprefix('Presented by').strip(),
                       start=seconds(start),end=end,source=WORKSHOPS[group][1] if group in WORKSHOPS else r['url'],
                       title_check='episode chapter' if key=='ws23' else 'editorial label / schedule or upload',
                       lead='',lead_title='',lead_range='',paper='',note=NOTES[group])


def clip(lines,a,b):
    return [(t,s) for t,s in lines if a<=t<b]


def build(root):
    media = recordings(root)
    gaps = list(csv.DictReader((root/'Gaps.csv').read_text().splitlines()))
    lines = {}
    for key,r in media.items():
        if r['text']:
            lines[key] = [(seconds(l[1:13]),l[15:]) for l in (root/r['text']).read_text().splitlines() if l]
    rows,articles,outlines = [],[],[]
    for row in segments(root,media):
        k,code,a,b = [row[n] for n in ('key','id','start','end')]
        rec = media[k]
        if not 0<=a<b<=rec['duration']+.1:
            raise ValueError((code,a,b,rec['duration']))
        cues = clip(lines[k],a,b)
        first,last = (stamp(cues[0][0]),stamp(cues[-1][0])) if cues else ('','')
        body = '\n'.join(f'[{stamp(t)}] {s}' for t,s in cues)
        topic = tags(row['title'],' '.join(s for _,s in cues))
        if code in ('M001','M114','M115') or row['title'].startswith(('Setup','Break','Awards','Welcome','Spotlight instructions')):
            topic = 'Conference proceedings' if code!='M114' else 'Music and robotics'
        flags = []
        if not cues:
            flags.append('No cue starts')
        elif cues[0][0]-a>12 or b-cues[-1][0]>15:
            flags.append('Check boundary')
        for g in gaps:
            if g['file']==Path(rec['raw']).name and min(b,seconds(g['to']))-max(a,seconds(g['from']))>=10:
                flags.append('Gap '+g['from'][:8]+'–'+g['to'][:8])
        if k=='ws27':
            flags.append('Turn starts only. Video unavailable.')
        opening = ' '.join(s for t,s in cues if t<a+60)
        terms = set(re.findall('[a-z]{5,}',row['title'].lower()))-{'using','about','toward','through','their','learning','robot','robots','robotic','robotics','models','model','based','world','general','towards','generalist'}
        match = sorted(terms.intersection(re.findall('[a-z]{5,}',opening.lower())))
        if row['lead'] and not match:
            flags.append('Check title against recording')
        url = rec['url']+('&t='+str(int(a))+'s' if 'youtube.com/' in rec['url'] else '')
        filename = re.sub(r'[^\w .-]+',' ',row['title']).strip()[:95].strip()
        path = Path('Talks')/k/(code+' - '+filename+'.txt')
        (root/path).parent.mkdir(parents=True,exist_ok=True)
        preview = next((str(p.relative_to(root)) for p in (root/'Previews').glob(code+'-*.jpg')),'')
        if preview and not a<=int(Path(preview).stem.split('-')[-1])<b:
            flags.append('Preview precedes adjusted start')
        review = ' · '.join(flags) or 'Approximate'
        row.update(tags=topic,video=url,local=rec['media'],track=rec['raw'],kind=rec['kind'],
                   transcript=str(path),cue_count=len(cues),first=first,last_start=last,
                   opening_terms=', '.join(match),review=review,preview=preview,
                   first_text=cues[0][1][:160] if cues else '',last_text=cues[-1][1][:160] if cues else '')
        report = indexed(root,row,cues)
        outline = ''
        row.update(section_file='',section_count=0)
        if report:
            name = f'Sections/{code}/Sections.html'
            count = len(report['sections'])
            row.update(section_file=name,section_count=count)
            outlines.append(link(name,code+' · semantic sections'))
            items = ''.join(f'<li><a href="{name}#{s["id"]}">{s["start"]} · {esc(s["heading"])}</a>'
                            f'<br>{esc(s["interpretation"])}</li>' for s in report['sections'])
            outline = (f'<p><b>{link(name,f"Read {count} semantic sections with evidence")}</b></p>'
                       f'<details><summary>Outline · {esc(report["attribution"])}</summary><ol>{items}</ol></details>')
        rows.append(row)
        span = stamp(a)+' – '+stamp(b)
        label = f'{code} · {k} · {row["session"]} · {span}'
        provenance = ('Timing and presenter leads from Renato Salas (AI-assisted, verify) · '+row['lead']
                      if row['lead'] else 'Editorial segmentation from workshop program, upload or speaker cues')
        header = [label,row['title'],row['speaker'],topic,provenance,row['source'],row['paper'],url,
                  rec['media'],rec['kind']+' · '+rec['raw'],review+' · estimated boundaries',row['note']]
        text = '\n'.join(s for s in header if s)+'\n\n'+body+'\n'
        if not (root/path).exists() or (root/path).read_text()!=text:
            (root/path).write_text(text)
        links = [link(str(path),'Transcript'),link(url,'Source'),link(row['source'],'Program'),
                 link(rec['raw'],'Original track'),link(rec['text'],'Full text'),link(row['paper'],'Paper'),
                 link(row['lead'],'Timing lead'),link(preview,'Boundary frame')]
        if rec['media']:
            links.insert(0,f'<a href="{quote(rec["media"])}#t={a},{b}">Play locally</a>')
        article = 'Figures/'+code+'/Article.html'
        if (root/article).exists():
            links.insert(0,link(article,'中文图文 · Illustrated article'))
        articles.append(f'<article id="{code}" data-group="{k}"><small>{esc(label)}</small>'
                        f'<h2>{esc(row["title"])}</h2>{esc(row["speaker"])}<br>'
                        f'<strong>Search tags · {esc(topic)}</strong><br>'+ ' · '.join(l for l in links if l)+outline
                        +f'<p><small>{esc(row["title_check"])} · {esc(rec["kind"])} · {review}<br>'
                        +esc(row['note'])+(' Original timing lead · '+row['lead_range'] if row['lead'] else '')+'</small></p>'
                        +f'<details><summary>{len(cues)} cues · {first} – {last} (starts)</summary>'
                        +f'<pre>{esc(body)}</pre></details></article>')
    write_csv(root,'Talk index',rows)
    opts = ''.join(f'<option>{k}</option>' for k in sorted(lines))
    guides = '<p>'+' · '.join(outlines)+'</p>' if outlines else ''
    page = """<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>CoRL 2026 · Talk finder</title>"""+STYLE+"""
<h1>CoRL 2026 · Talk finder</h1>
<a href="Inventory.html">Recording coverage</a> · <a href="Talk%20index.csv">Boundary evidence</a> ·
<a href="Figures/M080/Article.html">M080 中文图文</a>"""+guides+"""
<p>M001–M115 start from <a href='"""+LEADS+"""'>Renato Salas’s AI-assisted index</a>.
Official titles and cue evidence are linked. Names and timings remain provisional.
Workshop rows include partial sessions, breaks, panel chapters and overlapping uploads.
Search tags use keywords and event labels. Only linked outlines contain editorial section analysis. Preview frames may show holding screens.</p>
<p>One scheduled S6 paper, <a href="https://openreview.net/forum?id=CSYA6oHdlE">Scalable Deep Unfolding of Conic Optimizers</a>,
has no matched presentation. The <a href="https://youtu.be/bYUBR0OcK_c?t=2139">chair reports an absence</a> without naming the paper.</p>
<nav><input type=search placeholder="Search titles, speakers, topics or captions" aria-label="Search">
<select aria-label="Recording"><option value="">All sources</option>"""+opts+"""</select> <output>"""+str(len(rows))+"""</output></nav>"""
    page += '\n'.join(articles)+r"""
<script>
const q=document.querySelector('input'), group=document.querySelector('select');
const rows=Array.from(document.querySelectorAll('article'),e=>[e,e.textContent.toLowerCase()]);
function filter(){
  const terms=q.value.trim().toLowerCase().split(/\s+/);
  let count=0;
  for(const [el,text] of rows){
    el.hidden=!!((group.value && group.value!==el.dataset.group)||terms.some(s=>!text.includes(s)));
    if(!el.hidden) count++;
  }
  document.querySelector('output').textContent=count;
}
q.oninput=group.onchange=filter;
</script></html>"""
    (root/'Index.html').write_text(page)
    print(len(rows),'segments,',sum(not r['cue_count'] for r in rows),'empty')


if __name__=='__main__':
    build(Path(sys.argv[1]))
