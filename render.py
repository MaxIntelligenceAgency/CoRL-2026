"""Single-file article export. Embeds approved JPEGs with no network dependencies."""
from base64 import b64encode
from html import escape as esc
import re
from normalize import stamp


def render(folder,info,keep,approved,cues):
    source = info['source']
    def jump(t):
        return f'<a href="{source}?t={int(t)}">{stamp(t)}</a>'
    links = ' · '.join(f'<a href="{esc(u)}">{esc(label)}</a>'
                       for item in keep.get('links',[])
                       for label,u in re.findall(r'\[([^]]+)\]\((https://[^)]+)\)',item))
    parts = [f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(keep['title'])}</title>
<style>
body{{margin:0;background:#fbfbf8;color:#192825;font:17px/1.7 system-ui,sans-serif}}
main{{max-width:840px;padding:5vw 6vw;margin:auto}}
header{{border-top:4px solid #19463d;padding-top:16px}}
h1{{line-height:1.25;font-size:clamp(28px,5vw,45px);letter-spacing:-.04em;margin:20px 0}}
h2{{font-size:22px;margin:36px 0 12px}}
a,small{{color:#116b5c;text-underline-offset:4px}}
figure{{margin:32px 0 48px;break-inside:avoid}}
img{{display:block;width:100%;height:auto;border:1px solid #ddd}}
figcaption{{margin:10px 0;font-size:16px;font-weight:600}}
aside{{font:16px/1.5 Georgia,serif;border-left:2px solid #c1cec6;padding-left:14px;color:#41504d}}
section p{{display:grid;grid-template-columns:125px 1fr;gap:8px;margin:8px 0;font-size:16px}}
section a,figcaption a{{font:13px/1.9 monospace}}
@media(max-width:560px){{section p{{display:block}} section a{{display:block}}}}
</style><main><header><small>CoRL 2026 &nbsp; / &nbsp; {esc(info['talk'])}</small>
<h1>{esc(keep['title'])}</h1>
{links}<br>原视频 &nbsp; {jump(info['start'])} – {jump(info['end'])} · <a href="#captions">查看英文字幕</a></header>
<h2>中文摘要与选图</h2><p>{esc(keep['summary'])}</p>
<small>图片取自报告录像。图注为中文编辑说明，图下英文摘自相邻的 YouTube 自动字幕，可能含识别错误。</small>"""]
    for r in approved:
        data=b64encode((folder/r['image']).read_bytes()).decode()
        label=esc(r['label'])
        parts.append(f'<figure><img alt="{label}" src="data:image/jpeg;base64,{data}">'
                     f'<figcaption>{jump(r["time"])} &nbsp; {label}</figcaption>'
                     f'<aside lang="en">{esc(r["context"])}</aside></figure>')
    parts.append(f'<h2 id="captions">原视频英文自动字幕</h2><small>保留原词，合并滚动字幕中重复显示的行。点击时间可回到原视频。<br>{esc(info["caption"])}</small><section lang="en">')
    parts.extend(f'<p>{jump(a)}<span>{esc(s)}</span></p>' for a,b,s in cues if info['start']<=a<info['end'])
    (folder/'Article.html').write_text('\n'.join(parts)+'</section></main></html>')
