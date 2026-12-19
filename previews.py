"""Generate a frame for each main-stream lead for visual review."""
import json
import sys
from pathlib import Path

import cv2
import numpy as np


def preview(root):
    rows = json.loads((root/'Main leads.json').read_text())
    media = json.loads((root/'Media audit.json').read_text())
    folder = root/'Previews'
    folder.mkdir(exist_ok=True)
    cap = None
    current = None
    tiles = []
    for row in rows:
        key = row['key']
        if current!=key:
            if cap:
                cap.release()
            cap = cv2.VideoCapture(str(root/media[key]['file']))
            current = key
        t = row['start'] + (42 if row['id'] in ('M085','M093','M102','M002') else 14)
        cap.set(cv2.CAP_PROP_POS_MSEC,t*1000)
        ok,im = cap.read()
        if not ok:
            raise RuntimeError(row['id'])
        actual = cap.get(cv2.CAP_PROP_POS_MSEC)/1000
        if abs(t-actual)>1:
            raise ValueError((actual,t))
        frame = cv2.resize(im,(640,360),interpolation=cv2.INTER_AREA)
        cv2.imwrite(str(folder/f"{row['id']}-{round(actual)}.jpg"),frame)
        tile = cv2.resize(frame,(288,162))
        cv2.rectangle(tile,(0,0),(46,17),(0,0,0),-1)
        cv2.putText(tile,row['id'],(2,13),cv2.FONT_HERSHEY_SIMPLEX,.46,(255,255,255))
        tiles.append(tile)
    cap.release()
    for i in range(0,len(tiles),25):
        grid = tiles[i:i+25]
        grid.extend([np.zeros_like(grid[0])]*(-len(grid)%5))
        cv2.imwrite(str(folder/f'review-{1+i//25}.jpg'),np.vstack([np.hstack(grid[j:j+5]) for j in range(0,len(grid),5)]))


if __name__=='__main__':
    preview(Path(sys.argv[1]))
