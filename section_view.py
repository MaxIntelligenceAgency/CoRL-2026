"""Static local reader for the validated section report. No scripts or network assets."""
from base64 import b64encode
from html import escape as esc
from urllib.parse import quote

from normalize import seconds

STYLE = """
*{box-sizing:border-box}
body{margin:0 auto;padding:2rem 5vw 6rem;color:#183633;background:#fafbf8;max-width:1220px;font:17px/1.56 system-ui,sans-serif}
a{color:#00645b;text-underline-offset:.19em}a:hover{color:#9d4014}
h1,h2{line-height:1.16;letter-spacing:-.032em;text-wrap:balance}
h1{max-width:32ch;font-size:clamp(2rem,4vw,3.15rem);margin:.35em 0}
h2{font-size:1.65rem;margin:.25em 0 .45em}header p{max-width:75ch}
small,.meta,summary{color:#526861;font-size:.9rem}
.eyebrow{color:#895027;font-weight:680;text-transform:uppercase;font-size:.8rem;letter-spacing:.09em}
.grid{display:grid;grid-template-columns:minmax(14rem,1fr) minmax(0,2.6fr);gap:5vw;margin-top:2rem}
nav{align-self:start;position:sticky;top:1em;max-height:92vh;overflow:auto;padding-right:.5em}
nav a{display:block;text-decoration:none;font-size:.93rem;margin:0 0 .9rem}
nav a:hover{text-decoration:underline}nav b{display:block;font-size:.8rem;margin-bottom:.12em}
section{padding:1.35em 0 2em;border-top:1px solid #aac2bb;scroll-margin-top:1rem}
section:target{border-color:#a35422}
.time{font: .85rem ui-monospace,monospace;white-space:nowrap}
blockquote{margin:1rem 0;padding:.75rem 1rem;border-left:3px solid #58847a;background:#edf3ef}
blockquote p{font:1.09rem/1.5 Georgia,serif;margin:.24rem 0 .1rem}
aside{padding:.65rem 1rem;background:#fbf0df;margin:.65rem 0;font-size:.95rem;color:#613b1d}
summary{cursor:pointer;text-decoration:underline}details{margin:.45rem 0}
img{display:block;max-width:100%;margin-top:.55rem}
.cue{display:grid;grid-template-columns:3rem 7.5rem 1fr;gap:.7rem;padding:.5rem;border-top:1px solid #dce3de}
.cue:target{background:#ffedba}footer{overflow-wrap:anywhere;font-size:.9rem}p{margin:.65em 0}
@media(max-width:800px){.grid{display:block}nav{position:static;max-height:none}.cue{display:block}.cue span{display:block}}
@media print{nav{display:none}.grid{display:block}blockquote,aside{break-inside:avoid}}
"""


def file_link(name,label):
    return f'<a href="../../{quote(name)}">{esc(label)}</a>'


def playback(src,at,until=None):
    time = seconds(at)
    links = []
    if src.get('media'):
        fragment = f'#t={time:.3f}'+(f',{seconds(until):.3f}' if until else '')
        links.append(f'<a class="play" href="../../{quote(src["media"])}{fragment}">Play locally</a>')
    if src.get('youtube'):
        links.append(f'<a class="video" href="{esc(src["url"])}&amp;t={int(time)}s">YouTube</a>')
    return ''.join(' · '+a for a in links)


def warning(root,src,flag):
    n = flag['cue']
    parts = [f'<aside><b>Review</b> · <a href="#c{n}">Cue {n}</a> · {esc(flag["note"])}']
    if 'comparison' in flag:
        ref = flag['comparison']
        other,c = ref['source'],ref['cue']
        parts.append('<p class="alternate">Separate upload · '+file_link(other['talk_file'],other['id'])
                     +' · '+c['time']+playback(other,c['time'])+'<br><q>'+esc(c['text'])+'</q></p>')
    if 'visual' in flag:
        v = flag['visual']
        data = b64encode((root/v['file']).read_bytes()).decode()
        parts.append('<details><summary>Check the recorded slide · '+v['time']+'</summary>'
                     +file_link(v['file'],'Frame')+playback(src,v['time'])
                     +f'<img loading="lazy" src="data:image/jpeg;base64,{data}" alt="Evidence for cue {n} at {v["time"]}"></details>')
    return ''.join(parts)+'</aside>'


def render(root,report):
    src,sections,cues = report['source'],report['sections'],report['cues']
    code = esc(src['id'])
    title = esc(src['title'])
    links = []
    if 'key' in src:
        links.append(f'<a href="../../Index.html#{code}">Talk finder</a>')
        links += [file_link(src['talk_file'],'Talk text'),file_link(src['raw'],'Original track'),
                  f'<a href="{esc(src["url"])}">Recording source</a>']
        article = 'Figures/'+src['id']+'/Article.html'
        if (root/article).is_file():
            links.append(file_link(article,'Illustrated article'))
    links += [file_link(src['text'],'Full transcript'),'<a href="Sections.json">Section data</a>']
    kind = {'automatic_captions':'YouTube auto-captions'}.get(src['kind'],src['kind'])
    parts = ['<!doctype html><html lang="en"><meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width,initial-scale=1">',
             f'<title>{code} · {title} · Sections</title><style>{STYLE}</style><header id="top">',
             ' · '.join(links),f'<p class="eyebrow">{code} · {len(sections)} sections · {len(cues)} cues</p>',
             f'<h1>{title}</h1>',esc(src.get('speaker_lead','')),
             f'<p>{esc(report["attribution"])}</p>',
             f'<p class="meta">{esc(kind)} · {esc(src["text"])}<br>'
             'Headings and explanations are editorial. Excerpts join consecutive cue lines with spaces. '
             'Times follow the source clock. Section ends are exclusive. '
             'Select a cue number to read it in context.</p></header><div class="grid"><nav aria-label="Sections">']
    for i,s in enumerate(sections,1):
        parts.append(f'<a href="#{s["id"]}"><b>{i:02} · {s["start"]}</b>{esc(s["heading"])}</a>')
    parts.append('<a href="#cues">All source cues ↓</a></nav><main>')
    for i,s in enumerate(sections,1):
        end = s['until'] or 'end unknown'
        parts.append(f'<section id="{s["id"]}"><div class="eyebrow">{i:02} / {esc(s["role"])}</div>'
                     f'<h2>{esc(s["heading"])}</h2><div class="meta"><span class="time">{s["start"]} – {end}</span>'
                     +playback(src,s['start'],s['until'])+'</div>'
                     +f'<p>{esc(s["interpretation"])}</p>')
        for e in s['evidence']:
            a,b = e['first'],e['last']
            parts.append(f'<blockquote><small><a href="#c{a}">Cues {a}–{b}</a> · {e["start"]}'
                         +playback(src,e['start'])+f'</small><p>{esc(e["text"])}</p></blockquote>')
        parts.extend(warning(root,src,f) for f in s['flags'])
        parts.append('</section>')
    parts.append('</main></div><footer id="cues"><h2>Source cues</h2>'
                 '<p>Times are cue starts. Select the section number to return to its interpretation.</p>')
    for i,s in enumerate(sections,1):
        parts.append(f'<p><a href="#{s["id"]}">↑ {i:02} · {esc(s["heading"])}</a></p>')
        for c in cues[s['first']-1:s['last']]:
            n = c['n']
            parts.append(f'<div class="cue" id="c{n}"><a href="#{s["id"]}">{n}</a>'
                         f'<time class="time">{c["time"]}</time><span>{esc(c["text"])}</span></div>')
    parts.append('<p><a href="#top">↑ Overview</a></p></footer></html>')
    return '\n'.join(parts)+'\n'
