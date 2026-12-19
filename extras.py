"""Additional published tracks. Never regenerate the source transcript."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from bs4 import BeautifulSoup
from fetch import STREAMS, ROOT
from normalize import stamp, vtt

PANEL = 'Surgical Autonomy - Closing panel [225221242]'
PAGE = 'https://kiranbuilds.substack.com/p/path-to-surgical-autonomy-tutorial'
HOST = 'https://contact-rich-loco-manipulation.github.io/talks/captions/'
TENCENT = 'Grounded 4D - Tencent [2O7akLqkbc]'


def get(url):
    result = subprocess.run(['curl','-fsSL','--retry','2','--max-time','150',url],capture_output=True)
    if result.returncode:
        raise OSError(f'Public download failed (curl {result.returncode})')
    return result.stdout


def collect(root):
    if root.resolve().is_relative_to(ROOT):
        raise ValueError('Use a separate archive.')
    dest = root/'Captions'
    (dest/'Workshop').mkdir(parents=True,exist_ok=True)
    mp3,raw,track = root/(PANEL+'.mp3'),dest/(PANEL+'.raw.json'),dest/(PANEL+'.en.vtt')
    if any(not p.exists() for p in [mp3,raw,track]):
        soup = BeautifulSoup(get(PAGE),'html.parser')
        post = next(json.loads(s.text)['post'] for s in soup.select('script')
                    if s.text.startswith('{') and '"podcastUpload"' in s.text and 'post' in json.loads(s.text))
        if post['id']!=225221242 or post['podcast_url']!=soup.select_one('audio')['src']:
            raise ValueError('Episode changed')
        t = post['podcastUpload']['transcription']
        url = next(c['url'] for c in t['signed_captions'] if c['original'] and c['language']=='en')
        for path,link in [(track,url),(raw,t['cdn_url']),(mp3,post['podcast_url'])]:
            if not path.exists():
                body = get(link)
                if path==raw:
                    json.loads(body)
                elif path==track:
                    vtt(body.decode())
                elif len(body)!=post['podcastUpload']['primary_file_size']:
                    raise ValueError('Audio length mismatch')
                with path.open('xb') as f:
                    f.write(body)
    for key in STREAMS:
        if key.startswith('ws30-'):
            path = dest/'Workshop'/(key+'.vtt')
            if not path.exists():
                data = get(HOST+key.split('-')[1]+'.vtt')
                vtt(data.decode())
                with path.open('xb') as f:
                    f.write(data)


def panel_audit(root):
    audio = root/(PANEL+'.mp3')
    raw = root/'Captions'/(PANEL+'.raw.json')
    track = root/'Captions'/(PANEL+'.en.vtt')
    items = json.loads(raw.read_text())
    cues,stats = vtt(track.read_text())
    if len(items)!=len(cues) or any(s!=r['text'].strip() or abs(a-r['start'])>.001
                                   or abs(b-r['end'])>.001 for (a,b,s),r in zip(cues,items)):
        raise ValueError('Check VTT against published transcript')
    duration = float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration',
                                               '-of','csv=p=0',audio]))
    subprocess.run(['ffmpeg','-v','error','-xerror','-i',audio,'-map','0:a:0','-f','null','-'],check=True)
    if abs(duration-2197.4727)>.1 or audio.stat().st_size!=26370030 or stats['end']>duration:
        raise ValueError('Check episode media')
    out = root/'Transcripts'/(PANEL+'.speakers.txt')
    out.write_text(''.join(f"[{stamp(r['start'])}] {r.get('speaker','?')} · {r['text'].strip()}\n" for r in items))
    data = dict(source=PAGE,file=audio.name,duration=duration,size=audio.stat().st_size,passed=True,
                sha256=hashlib.sha256(audio.read_bytes()).hexdigest(),track=track.name,
                raw_sha256=hashlib.sha256(raw.read_bytes()).hexdigest(),matched_segments=len(items),
                first=stats['first'],end=stats['end'],scope='closing panel only, audio only')
    (root/'Surgical audit.json').write_text(json.dumps(data,indent=2)+'\n')
    return data


if __name__=='__main__':
    collect(Path(sys.argv[1]))
