"""Review stable visual candidates, then export only explicitly selected figures."""
import argparse
import hashlib
import json
import sys
from pathlib import Path
import cv2
import numpy as np

from fetch import STREAMS
from normalize import vtt, stamp


def thumbnail(frame, left):
    crop = frame[:,int(frame.shape[1]*left):]
    return cv2.resize(cv2.cvtColor(crop,cv2.COLOR_BGR2GRAY),(144,96),interpolation=cv2.INTER_AREA)


def diff(a,b):
    return float(np.mean(cv2.absdiff(a,b)))


def reason(frames, logos, retained, stability=3.5, duplicate=5):
    before,im,after = frames
    if im.std()<13 or cv2.Laplacian(im,cv2.CV_64F).var()<35:
        return 'blank or blurred'
    if min((diff(im,r) for r in logos),default=256)<8:
        return 'holding screen'
    if max(diff(before,im),diff(im,after))>stability:
        return 'motion or transition'
    if any(diff(im,r)<duplicate for r in retained):
        return 'near duplicate'
    return 'review'


def context(cues,t):
    matches = [r for r in cues if r[0]-3<=t<min(r[1],r[0]+10)+3]
    return ' '.join(r[2] for r in matches)


def capture(video,start,end,left,logos,step):
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise ValueError('Cannot open '+str(video))
    cap.set(cv2.CAP_PROP_POS_MSEC,max(0,start-.5)*1000)
    target, retained, window, last = start, [], [], -100
    try:
        while cap.grab():
            t = cap.get(cv2.CAP_PROP_POS_MSEC)/1000
            if t>=end:
                break
            if t+.001<target:
                continue
            ok,image = cap.retrieve()
            if not ok:
                raise ValueError(f'Decode failure at {t}')
            target = t+step-.001
            window.append((t,image,thumbnail(image,left)))
            if len(window)<3:
                continue
            t,image,im = window[1]
            why = reason([r[2] for r in window],logos,retained)
            if why=='review' and t-last<2:
                why='rapid change'
            if why=='review':
                retained.append(im)
                last = t
            yield t,why,image
            window.pop(0)
    finally:
        cap.release()


def build(root,key,code,start,end,left,selection,step):
    media = json.loads((root/'Media audit.json').read_text())[key]
    if not media['passed'] or not 0<=start<end<=media['duration']+1:
        raise ValueError('Check the media audit and segment bounds.')
    folder = root/'Figures'/code
    folder.mkdir(parents=True,exist_ok=True)
    name,vid = STREAMS[key]
    source = 'https://youtu.be/'+vid
    caption = root/'Captions'/f'{name} [{vid}].en-orig.vtt'
    cues = vtt(caption.read_text())[0]
    if (root/media['file']).stat().st_mtime_ns != media['mtime_ns']:
        raise ValueError('Re-run verify.py before extracting figures.')
    if hashlib.sha256(caption.read_bytes()).hexdigest()!=json.loads((root/'Caption audit.json').read_text())[caption.name]['sha256']:
        raise ValueError('Re-run verify.py after changing a track.')
    info = dict(talk=code,key=key,source=source,media=media['file'],media_sha256=media['sha256'],
                caption=caption.name,start=start,end=end,crop_left=left,step=step)
    report = folder/'review.json'
    if selection:
        review = json.loads(report.read_text())
        if review['source']!=info:
            raise ValueError('Selection needs the same input as the review.')
        keep = json.loads(selection.read_text())
        if not keep['figures']:
            raise ValueError('No approved visuals')
        approved = []
        article = [f"# {keep['title']}",f"[{name}]({source}?t={int(start)}) · {code} · {stamp(start)} – {stamp(end)}",
                   keep['summary'],*keep.get('links',[]),f"来源字幕 · {caption.name}。中文摘要和选图为编辑整理。"]
        for row in review['samples']:
            if row.get('image') not in keep['figures']:
                continue
            img = row['image']
            if Path(img).name!=img or not (folder/img).is_file():
                raise ValueError('Missing or invalid figure')
            label = keep['figures'][img]
            t = row['time']
            article += [f"![{label}]({img})",f"[{stamp(t)}]({source}?t={int(t)}) · {label}",row['context']]
            approved.append(dict(row,label=label,sha256=hashlib.sha256((folder/img).read_bytes()).hexdigest()))
        if len(approved)!=len(keep['figures']):
            raise ValueError('Unknown selection')
        (folder/'selected.json').write_text(json.dumps(dict(source=info,figures=approved),ensure_ascii=False,indent=2))
        article += ['## 原视频英文自动字幕']+[f'[{stamp(t)}] {s}' for t,b,s in cues if start<=t<end]
        (folder/'Article.md').write_text('\n\n'.join(article)+'\n')
        from render import render
        render(folder,info,keep,approved,cues)
        return
    if (folder/'selected.json').exists():
        raise ValueError('Already reviewed. Use a new code for a new pass.')
    logos = [thumbnail(cv2.imread(str(p)),left) for p in (root/'Previews').glob('M00[24]-*.jpg')]
    samples,tiles = [],[]
    for t,why,image in capture(root/media['file'],start,end,left,logos,step):
        row = dict(time=round(t,3),status=why)
        if why=='review':
            path = folder/f'{code}-{round(t*1000)}.jpg'
            visual = image[:,round(left*image.shape[1]):]
            if not cv2.imwrite(str(path),visual,[cv2.IMWRITE_JPEG_QUALITY,94]):
                raise OSError(path)
            text = context(cues,t)
            row.update(image=path.name,context=text,caption_gap=not text)
            w = 308
            thumb = cv2.resize(visual,(w,round(w*visual.shape[0]/visual.shape[1])),interpolation=cv2.INTER_AREA)
            tile = cv2.copyMakeBorder(thumb,24,0,0,0,cv2.BORDER_CONSTANT)
            cv2.putText(tile,path.stem,(6,17),cv2.FONT_HERSHEY_SIMPLEX,.46,(255,255,255))
            tiles.append(tile)
        samples.append(row)
    if tiles:
        tiles.extend([np.zeros_like(tiles[0])]*(-len(tiles)%4))
        cv2.imwrite(str(folder/'contact.jpg'),np.vstack([np.hstack(tiles[i:i+4]) for i in range(0,len(tiles),4)]))
    report.write_text(json.dumps(dict(source=info,samples=samples,
                          status='review required' if tiles else 'missing visuals'),indent=2,ensure_ascii=False))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('key',choices=STREAMS)
    p.add_argument('code')
    p.add_argument('start',type=float)
    p.add_argument('end',type=float)
    p.add_argument('--left',type=float,default=0)
    p.add_argument('--step',type=float,default=.75)
    p.add_argument('--select',type=Path)
    a=p.parse_args()
    if not a.code.replace('-','').isalnum() or not 0<=a.left<.9 or a.step<=0:
        p.error('Invalid crop, step or code')
    build(a.root,a.key,a.code,a.start,a.end,a.left,a.select,a.step)
