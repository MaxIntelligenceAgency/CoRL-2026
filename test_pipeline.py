"""Offline regression tests. Set CORL_ARCHIVE for the complete local snapshot."""
import base64
from collections import Counter
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import unittest
from urllib.parse import unquote, urlsplit

from bs4 import BeautifulSoup
import cv2
import numpy as np

from captions import tracks
from extras import PANEL, TENCENT
from figures import context, reason
from index import clip, tags
from inventory import read, recordings, roster
from normalize import compare, panel, seconds, stamp, vtt
from program import PAGES, match
from verify import gaps


class Pipeline(unittest.TestCase):
    def test_time_and_slice(self):
        self.assertEqual(stamp(seconds('8:01:02.345')),'08:01:02.345')
        self.assertEqual(clip([(1,'a'),(2,'b')],1,2),[(1,'a')])

    def test_rolling_only(self):
        text = 'WEBVTT\n\n00:00:01.000 --> 00:00:02.000\none\n\n00:00:02.000 --> 00:00:03.000\none\ntwo &amp; three'
        self.assertEqual(vtt(text)[0][-1][2],'one two & three')
        cues,stats = vtt(text.replace('two','<00:00:02.150>two'))
        self.assertTrue(stats['rolling'])
        self.assertEqual(cues[-1][2],'two & three')

    def test_bad_tracks(self):
        for text in ['','WEBVTT','<html>','WEBVTT\n\nbroken','WEBVTT\n\n00:09 --> 00:07\nbad']:
            with self.assertRaises(ValueError):
                vtt(text)

    def test_sort_and_gaps(self):
        cues,stats = vtt('WEBVTT\n\n01:00 --> 01:10\nb\n\n00:03 --> 01:00\na')
        self.assertEqual(stats['inversions'],1)
        self.assertEqual(list(gaps(cues,100)),[(13,60),(70,100)])
        self.assertEqual(list(gaps([[0,10,'a'],[1,2,'b'],[39,40,'c']],40)),[])

    def test_accessibility(self):
        rows = panel('page title\nSearch transcript\n32:1332 minutes, 13 secondsHello\n1:00:011 hour, 1 second  world')
        self.assertEqual(rows,[(1933,'Hello'),(3601,'world')])
        check = compare(rows,[(1933.6,1934,'Hello'),(3601.2,3602,'>> world')])
        self.assertTrue(check['same_without_speaker_markers'])
        with self.assertRaises(ValueError):
            panel('32:1332 minutes, 14 secondsOops')

    def test_track_filter(self):
        fmt = lambda suffix: [dict(ext='vtt',url='https://example.org/v?'+suffix)]
        data = {'automatic_captions':{'en':fmt(''),'en-orig':fmt('lang=en'),'fr':fmt('tlang=fr')},
                'subtitles':{'en':fmt('lang=en'),'live_chat':fmt('')}}
        self.assertEqual([(s,l) for s,l,_ in tracks(data)],[('subtitles','en'),('automatic_captions','en-orig')])

    def test_stability(self):
        x = np.indices((96,144)).sum(axis=0).astype('uint8')%2*200
        blank = np.zeros_like(x)
        self.assertEqual(reason([blank]*3,[],[]),'blank or blurred')
        self.assertEqual(reason([x]*3,[x],[]),'holding screen')
        self.assertEqual(reason([x,x,blank],[],[]),'motion or transition')
        self.assertEqual(reason([x]*3,[],[x+2]),'near duplicate')
        self.assertEqual(reason([x]*3,[],[]),'review')
        self.assertFalse(context([(1,300,'held')],80))

    def test_label_evidence(self):
        self.assertIn('Touch and contact',tags('Tactile grasp',''))
        self.assertEqual(tags('',''),'Unclassified')
        self.assertEqual(match('π0.7',['pi0.7','x'])[0],1)


ARCHIVE = os.getenv('CORL_ARCHIVE')


@unittest.skipUnless(ARCHIVE,'set CORL_ARCHIVE for full archive tests')
class Archive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(ARCHIVE).resolve()
        cls.finder = BeautifulSoup((cls.root/'Index.html').read_text(),'html.parser')
        cls.inv = BeautifulSoup((cls.root/'Inventory.html').read_text(),'html.parser')
        cls.talks = list(csv.DictReader((cls.root/'Talk index.csv').read_text().splitlines()))

    def test_official_roster(self):
        for k in PAGES:
            self.assertTrue((self.root/'Logs'/(k+'.html')).is_file())
        self.assertEqual(set(roster(self.root)),{a['id'] for a in self.inv.select('article')})
        rows = list(csv.DictReader((self.root/'Inventory.csv').read_text().splitlines()))
        self.assertEqual(len(rows),36)
        self.assertEqual(Counter(x['status'] for x in rows[4:]),
                         {'complete':1,'partial':9,'unavailable':1,'not found':21})
        self.assertIn('410',self.inv.select_one('#ws31').text)

    def test_files(self):
        recs = recordings(self.root)
        self.assertEqual({k for k,r in recs.items() if r['status']!='complete'},{'ws27','ws29'})
        self.assertEqual(sum(r['tracks'] for r in recs.values()),90)
        self.assertEqual(sum(r['failed'] for r in recs.values()),1)
        hashes = set()
        for r in recs.values():
            if not r['media']:
                continue
            self.assertTrue(r['text'])
            with (self.root/r['media']).open('rb') as f:
                hashes.add(digest:=hashlib.file_digest(f,'sha256').hexdigest())
                self.assertEqual(digest,r['sha256'])
        self.assertEqual(len(hashes),29)

    def test_all_raw_vtt(self):
        audit = read(self.root,'Caption audit')
        paths = list((self.root/'Captions').rglob('*.vtt'))
        self.assertEqual(len(paths),90)
        for p in paths:
            self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(),audit[p.name]['sha256'])
            self.assertGreater(audit[p.name]['kept'],0)
            self.assertEqual(len((self.root/'Transcripts'/(p.stem+'.txt')).read_text().splitlines()),audit[p.name]['kept'])

    def test_panel_fallback(self):
        p = read(self.root,'Panel comparison')
        self.assertTrue(p['same_without_speaker_markers'])
        self.assertEqual((p['matched_starts'],p['panel_rows'],p['different_seconds']),(596,596,0))
        raw = next((self.root/'Captions').glob('Day 3*Hilton*(raw).txt'))
        self.assertEqual(hashlib.sha256(raw.read_bytes()).hexdigest(),p['raw_sha256'])
        lines = next((self.root/'Transcripts').glob('*.panel-fallback.txt')).read_text().splitlines()
        self.assertTrue(lines[0].startswith('[00:32:13.') and lines[-1].startswith('[01:55:35.'))

    def test_grounded_embedded(self):
        s = (self.root/'Transcripts'/(TENCENT+'.txt')).read_text()
        self.assertEqual(s,self.inv.select_one('#ws27 pre').text)
        self.assertEqual(len(s.splitlines()),528)
        self.assertIn('[03:59:15.',s)
        self.assertRegex(s,r'[\u4e00-\u9fff]')
        self.assertEqual(hashlib.sha256((self.root/'Captions'/(TENCENT+'.raw.txt')).read_bytes()).hexdigest(),
                         read(self.root,'Tencent audit')['sha256'])

    def test_podcast(self):
        audit = read(self.root,'Surgical audit')
        self.assertEqual(audit['matched_segments'],523)
        self.assertAlmostEqual(audit['duration'],2197.47,delta=.1)
        raw = self.root/'Captions'/(PANEL+'.raw.json')
        self.assertEqual(audit['raw_sha256'],hashlib.sha256(raw.read_bytes()).hexdigest())
        self.assertEqual(len(json.loads(raw.read_text())),523)

    def test_talks(self):
        self.assertEqual(len(self.talks),187)
        self.assertEqual(len({r['transcript'] for r in self.talks}),187)
        self.assertEqual(len({r['paper'] for r in self.talks if r['paper']}),92)
        self.assertEqual(sum(bool(r['preview']) for r in self.talks),115)
        articles = {a['id']:a for a in self.finder.select('article')}
        for r in self.talks:
            body = articles[r['id']].pre.text
            self.assertTrue(body)
            self.assertTrue((self.root/r['transcript']).read_text().endswith(body+'\n'))
            cues = [seconds(x[1:13]) for x in body.splitlines()]
            self.assertEqual(len(cues),int(r['cue_count']))
            self.assertTrue(float(r['start'])<=min(cues)<=max(cues)<float(r['end']))
        m = self.talks[1]
        self.assertEqual((m['id'],m['first']),('M002','00:51:36.640'))
        self.assertIn('00:50:30',m['lead_range'])
        self.assertNotIn('line up',articles['M002'].pre.text[:300])
        self.assertEqual(float(self.talks[79]['end']),24926)

    def test_links(self):
        for doc in (self.finder,self.inv):
            for a in doc.select('a[href]'):
                u = urlsplit(a['href'])
                if not u.scheme:
                    p = (self.root/unquote(u.path)).resolve()
                    self.assertTrue(p.is_relative_to(self.root) and p.is_file(),p)

    def test_article(self):
        folder = self.root/'Figures/M080'
        data = read(folder,'selected')
        doc = BeautifulSoup((folder/'Article.html').read_text(),'html.parser')
        self.assertEqual(len(data['figures']),4)
        self.assertEqual(len(doc.select('figure img')),4)
        self.assertIn('中文摘要',doc.text)
        self.assertIn('英文自动字幕',doc.text)
        self.assertTrue(doc.select('section[lang=en] p'))
        paths = re.findall(r'!\[.*?\]\((.*?)\)',(folder/'Article.md').read_text())
        self.assertEqual(paths,[r['image'] for r in data['figures']])
        for row,fig in zip(data['figures'],doc.select('figure')):
            buf = base64.b64decode(fig.img['src'].split(',')[1],validate=True)
            self.assertEqual(buf,(folder/row['image']).read_bytes())
            self.assertEqual(hashlib.sha256(buf).hexdigest(),row['sha256'])
            self.assertTrue(cv2.imdecode(np.frombuffer(buf,np.uint8),1).size)
            self.assertIn('?t='+str(int(row['time'])),fig.a['href'])

    @unittest.skipUnless(shutil.which('node'),'Node unavailable')
    def test_filter(self):
        data = [dict(dataset=dict(group=e['data-group']),textContent=e.text) for e in self.finder.select('article')]
        # Run the generated JavaScript against a minimal in-memory DOM.
        js = """
const rowsMock=JSON.parse(require('fs').readFileSync(0,'utf8'));
const dom={input:{value:''},select:{value:''},output:{}};
const document={querySelector:s=>dom[s],querySelectorAll:s=>rowsMock};
"""+self.finder.script.string+"""
q.value='M080';filter();if(dom.output.textContent!==2) throw Error('M080');
group.value='day2';filter();if(dom.output.textContent!==1) throw Error('day2');
group.value='ws27';q.value='';filter();if(dom.output.textContent!==8) throw Error('ws27');
if(rowsMock.some(x=>x.textContent.includes('Read 8 semantic sections'))){
  group.value='';q.value='freeze networks design inputs';filter();
  if(dom.output.textContent!==1 || rowsMock.find(x=>!x.hidden).dataset.group!=='day2') throw Error('section search');
}
"""
        subprocess.run(['node','-e',js],input=json.dumps(data),text=True,check=True)


if __name__=='__main__':
    unittest.main()
