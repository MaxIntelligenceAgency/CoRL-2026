"""Validate source tracks and produce evidence for the per-recording inventory."""
import csv
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

from extras import PANEL, panel_audit
from fetch import STREAMS
from normalize import normalize, seconds, stamp, vtt


def probe(p, expected):
    data = json.loads(subprocess.check_output([
        'ffprobe','-v','error','-show_entries','stream=codec_type,duration,codec_name,width,height:format=duration',
        '-of','json',p]))
    duration = float(data['format']['duration'])
    streams = {s['codec_type']:s for s in data['streams']}
    ok = all(t in streams and abs(float(streams[t].get('duration',0))-expected)<5 for t in ('audio','video'))
    for offset in (1,duration/2,duration-3):
        for kind in ('v','a'):
            test = subprocess.run(['ffmpeg','-v','error','-xerror','-ss',str(max(0,offset)),
                                   '-i',p,'-t','0.5','-map','0:'+kind+':0','-f','framemd5','-'],
                                  capture_output=True)
            ok &= test.returncode==0 and any(row.startswith(b'0,') for row in test.stdout.splitlines())
    with p.open('rb') as f:
        digest = hashlib.file_digest(f,'sha256').hexdigest()
    return dict(file=p.name, duration=duration, size=p.stat().st_size, sha256=digest,
                streams=streams, passed=ok and abs(duration-expected)<5)


def gaps(cues, duration, limit=30):
    # A long display duration can hide a stretch with no new words.
    last = 0
    for a,b,_ in cues:
        if a-last>=limit:
            yield last,a
        last = max(last,min(b,a+10))
    if duration-last>=limit:
        yield last,duration


def peak(path,a,b):
    # Exclude the trailing words of the previous cue and onset of the next one.
    proc = subprocess.run(['ffmpeg','-hide_banner','-nostats','-ss',str(a+2),'-i',path,
                           '-t',str(b-a-4),'-vn','-af','volumedetect','-f','null','-'],
                          capture_output=True,text=True)
    m = re.search(r'max_volume: ([-\d.]+) dB',proc.stderr)
    return float(m[1]) if m else None


def tencent(root):
    p = root/'Captions'/'Grounded 4D - Tencent [2O7akLqkbc].raw.txt'
    if not p.exists():
        return
    rows = [r.split('\n',2) for r in p.read_text().strip().split('\n\n')]
    times = [seconds(t) for _,t,_ in rows]
    assert sorted(times)==times and times[-1]<=14409.056
    (root/'Transcripts'/'Grounded 4D - Tencent [2O7akLqkbc].txt').write_text(
        ''.join(f'[{stamp(seconds(t))}] {name} · {s}\n' for name,t,s in rows))
    return dict(source='https://meeting.tencent.com/cw/2O7akLqkbc',turns=len(rows),
                speakers=len({r[0] for r in rows}),first=times[0],last_start=times[-1],
                duration=14409.056,sha256=hashlib.sha256(p.read_bytes()).hexdigest(),
                long_intervals=[(a,b) for a,b in zip(times,times[1:]) if b-a>=120])


def verify(root):
    normalize(root)
    checked = root/'Media audit.json'
    evidence = json.loads(checked.read_text()) if checked.exists() else {}
    tracks, holes = [], []
    for key,(name,vid) in STREAMS.items():
        meta = root/'Metadata'/(key+'.json')
        if not meta.exists():
            evidence.pop(key,None)
            continue
        d = json.loads(meta.read_text())
        assert d['id']==vid
        duration = d['duration']
        media = root/f'{name} [{vid}].mp4'
        if media.exists():
            old = evidence.get(key,{})
            if (old.get('mtime_ns')!=media.stat().st_mtime_ns or old.get('size')!=media.stat().st_size
                    or not old.get('passed') or abs(old['duration']-duration)>=5):
                evidence[key] = dict(probe(media,duration),mtime_ns=media.stat().st_mtime_ns)
                checked.write_text(json.dumps(evidence,indent=2)+'\n')
            print(key,evidence[key]['passed'],flush=True)
        else:
            evidence.pop(key,None)
        files = [(root/'Captions'/t['file'], t['source'], t['lang']) for t in d['tracks']]
        host = root/'Captions'/'Workshop'/(key+'.vtt')
        if host.exists():
            files.append((host,'organizer','en'))
        for path,source,lang in files:
            if not path.exists():
                tracks.append([key,path.name,source,lang,'failed','','','','',''])
                continue
            cues,stats = vtt(path.read_text())
            intervals = list(gaps(cues,duration))
            for a,b in intervals:
                db = peak(media,a,b) if media.exists() and lang.startswith('en') else None
                holes.append([key,path.name,stamp(a),stamp(b),round(b-a,2),db])
            tracks.append([key,path.name,source,lang,'check gaps' if intervals else 'parsed',
                           stats['raw_cues'],stamp(stats['first']),stamp(stats['end']),
                           round(duration-stats['end'],2),len(intervals)])
    checked.write_text(json.dumps(evidence,indent=2)+'\n')
    (root/'Tencent audit.json').write_text(json.dumps(tencent(root),indent=2)+'\n')
    if (root/'Captions'/(PANEL+'.raw.json')).exists():
        panel = panel_audit(root)
        cues,stats = vtt((root/'Captions'/panel['track']).read_text())
        intervals = list(gaps(cues,panel['duration']))
        for a,b in intervals:
            holes.append(['ws23',panel['track'],stamp(a),stamp(b),round(b-a,2),peak(root/panel['file'],a,b)])
        tracks.append(['ws23',panel['track'],'Substack','en','check gaps' if intervals else 'parsed',
                       len(cues),stamp(stats['first']),stamp(stats['end']),
                       round(panel['duration']-stats['end'],2),len(intervals)])
    for title,head,rows in [('Caption coverage','key,file,source,language,status,cues,first,last_end,tail_seconds,gaps',tracks),
                            ('Gaps','key,file,from,to,seconds,peak_dBFS',holes)]:
        with (root/(title+'.csv')).open('w',newline='') as f:
            w = csv.writer(f)
            w.writerow(head.split(','))
            w.writerows(rows)


if __name__ == '__main__':
    verify(Path(sys.argv[1]))
