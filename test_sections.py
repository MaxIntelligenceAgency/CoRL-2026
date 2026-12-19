"""Unit and local archive tests for the assisted section workflow."""
from base64 import b64decode
from html import unescape
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest
from urllib.parse import parse_qs, unquote, urlsplit

from bs4 import BeautifulSoup
import cv2

from normalize import seconds
from sections import dump, export, folder, parse_lines, partition, prepare, source

ARCHIVE = os.getenv('CORL_ARCHIVE')


def sample(first=1, **changes):
    return dict(first=first, role='Question', heading='A < B?', interpretation='An open question.',
                evidence=[[first,first]], flags=[]) | changes


class Sections(unittest.TestCase):
    def setUp(self):
        self.cues = parse_lines('[00:00:00.500] A\n[00:00:01.500] B\n[00:00:02.000] C')

    def test_one_assignment(self):
        rows = partition(self.cues,None,[sample(evidence=[[1,2]]),sample(3)])
        self.assertEqual(rows[0]['evidence'][0]['text'],'A B')
        self.assertEqual(rows[0]['until'],rows[1]['start'])
        self.assertIsNone(rows[-1]['until'])

    def test_invalid_source(self):
        for text in ('','[00:00:00] unknown','[00:61:00.123] A','[00:00:01.000] A\n[00:00:00.000] B'):
            with self.assertRaises(ValueError):
                parse_lines(text)
        with self.assertRaises(ValueError):
            folder(Path.cwd(),'../outside')

    def test_invalid_starts_and_ends(self):
        for starts in ([],[0],[2],[1,1],[1,3,2],[1,4],[True]):
            with self.assertRaises(ValueError):
                partition(self.cues,None,[sample(n) for n in starts])
        with self.assertRaises(ValueError):
            partition(self.cues,'00:00:02.000',[sample()])

    def test_invalid_evidence_and_flags(self):
        for part in (sample(evidence=[]),sample(evidence=[[1,3]]),sample(evidence=[[2,1]]),
                     sample(evidence=[[1,2],[2,2]]),sample(evidence=['invented']),
                     sample(quote='invented'),sample(role=' '),sample(interpretation=''),
                     sample(flags=[dict(cue=3,note='outside section')])):
            with self.assertRaises(ValueError):
                partition(self.cues,None,[part,sample(3)])

    def test_duplicate_starts_and_gaps(self):
        cues = parse_lines('[00:00:00.000] 一\n[00:00:00.000] 二\n[00:00:31.000] 三')
        with self.assertRaises(ValueError):
            partition(cues,None,[sample(),sample(2)])
        rows = partition(cues,None,[sample(),sample(3)])
        self.assertEqual(rows[0]['flags'][0]['cue'],2)


def raw_last_lines(path):
    # Independent of normalize.vtt. For this pilot the new words are on the last displayed line.
    return {block[:12]:unescape(re.sub(r'<[^>]*>','',block.splitlines()[-1])).strip()
            for block in path.read_text().split('\n\n') if re.match(r'\d\d:\d\d:\d\d\.\d{3} -->',block)}


@unittest.skipUnless(ARCHIVE,'set CORL_ARCHIVE for local source checks')
class Pilot(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(ARCHIVE).resolve()
        cls.base = cls.root/'Sections/M080'
        cls.data = export(cls.root,'M080',check=True)
        cls.src = cls.data['source']
        cls.sections = cls.data['sections']
        cls.cues = cls.data['cues']
        cls.doc = BeautifulSoup((cls.base/'Sections.html').read_text(),'html.parser')
        cls.raw = raw_last_lines(cls.root/cls.src['raw'])

    def test_raw_boundaries_and_coverage(self):
        expected = ['06:52:26.400','06:52:58.638','06:53:14.478','06:53:40.798',
                    '06:54:01.280','06:54:29.760','06:54:45.040','06:55:04.958']
        self.assertEqual([s['start'] for s in self.sections],expected)
        self.assertEqual([s['until'] for s in self.sections],expected[1:]+['06:55:26.000'])
        self.assertEqual(len(self.cues),77)
        self.assertIn('applause',self.raw['06:52:17.670'])
        self.assertIn('finishes our session',self.raw['06:55:26.320'])
        self.assertEqual(self.cues[-1]['time'],'06:55:24.346')
        coverage = []
        for s in self.sections:
            chunk = self.cues[s['first']-1:s['last']]
            self.assertEqual(s['start'],chunk[0]['time'])
            for c in chunk:
                self.assertTrue(s['start']<=c['time']<s['until'])
                self.assertEqual(c['text'],self.raw[c['time']])
                self.assertEqual(c['text'],self.doc.select_one(f"#c{c['n']} span").text)
                coverage.append(c['n'])
        self.assertEqual(coverage,list(range(1,78)))

    def test_quotes_and_disagreements(self):
        self.assertEqual(len(self.doc.select('blockquote')),12)
        self.assertEqual(len(self.doc.select('aside')),10)
        for s in self.sections:
            node = self.doc.find(id=s['id'])
            self.assertEqual(node.h2.text,s['heading'])
            for e,b in zip(s['evidence'],node.select('blockquote'),strict=True):
                raw = ' '.join(self.raw[c['time']] for c in self.cues[e['first']-1:e['last']])
                self.assertEqual(raw,e['text'])
                self.assertEqual(raw,b.p.text)
                self.assertEqual(b.a['href'],'#c'+str(e['first']))
                self.assertIn(e['start'],b.small.text)
        refs = [f['comparison'] for s in self.sections for f in s['flags'] if 'comparison' in f]
        self.assertIn('PBO.',self.raw['06:53:14.478'])
        self.assertEqual([r['cue']['time'] for r in refs],['00:00:54.400','00:01:50.700'])
        for r in refs:
            self.assertEqual(r['source']['youtube'],'WTHMxK5ooPA')
            self.assertEqual(raw_last_lines(self.root/r['source']['raw'])[r['cue']['time']],r['cue']['text'])
        self.assertIn('PPO.',refs[0]['cue']['text'])

    def test_guide_and_index_links(self):
        finder = BeautifulSoup((self.root/'Index.html').read_text(),'html.parser')
        rel = 'Sections/M080/Sections.html'
        self.assertGreaterEqual(len(finder.select(f'a[href="{rel}"]')),2)
        self.assertEqual([a['href'] for a in finder.select('#M080 li a')],
                         [rel+'#'+s['id'] for s in self.sections])
        self.assertFalse(finder.select('#DAY2-SHAPE-01 a[href^="Sections/"]'))
        ids = [t['id'] for t in self.doc.select('[id]')]
        self.assertEqual(len(ids),len(set(ids)))
        for a in self.doc.select('a[href]'):
            url = urlsplit(a['href'])
            if url.scheme:
                self.assertEqual(url.scheme,'https')
                continue
            if not url.path:
                self.assertIn(url.fragment,ids)
                continue
            path = (self.base/unquote(url.path)).resolve()
            self.assertTrue(path.is_relative_to(self.root) and path.is_file(),path)
            if url.fragment and path.suffix=='.html':
                self.assertIsNotNone(finder.find(id=url.fragment))
        for el,s in zip(self.doc.select('main section'),self.sections,strict=True):
            self.assertEqual(el['id'],s['id'])
            self.check_play(el,self.src,s['start'],s['until'])
            for b,e in zip(el.select('blockquote'),s['evidence'],strict=True):
                self.check_play(b,self.src,e['start'])
            for note,f in zip(el.select('aside'),s['flags'],strict=True):
                if 'comparison' in f:
                    r = f['comparison']
                    self.check_play(note,r['source'],r['cue']['time'])
                if 'visual' in f:
                    self.check_play(note,self.src,f['visual']['time'])

    def check_play(self,el,src,start,stop=None):
        url = urlsplit(el.select_one('a.video')['href'])
        self.assertEqual((url.hostname,url.path),('www.youtube.com','/watch'))
        self.assertEqual(parse_qs(url.query),{'v':[src['youtube']],'t':[str(int(seconds(start)))+'s']})
        local = urlsplit(el.select_one('a.play')['href'])
        self.assertEqual((self.base/unquote(local.path)).resolve(),self.root/src['media'])
        self.assertEqual(local.fragment,'t='+','.join(f'{seconds(t):.3f}' for t in (start,stop) if t))

    def test_seek_and_compare_slides(self):
        cap = cv2.VideoCapture(str(self.root/self.src['media']))
        def frame(t):
            self.assertTrue(cap.set(cv2.CAP_PROP_POS_MSEC,seconds(t)*1000))
            ok,im = cap.read()
            self.assertTrue(ok)
            self.assertLess(abs(cap.get(cv2.CAP_PROP_POS_MSEC)/1000-seconds(t)),.1)
            return im
        try:
            visuals = []
            for s in self.sections:
                frame(s['start'])
                visuals.extend(f['visual'] for f in s['flags'] if 'visual' in f)
            frame(self.sections[-1]['until'])
            self.assertEqual(len(visuals),5)
            for img,v in zip(self.doc.select('img'),visuals,strict=True):
                p = self.root/v['file']
                self.assertEqual(b64decode(img['src'].split(',')[1],validate=True),p.read_bytes())
                im = frame(v['time'])
                crop = im[:,round(.32*im.shape[1]):]
                diff = cv2.absdiff(crop,cv2.imread(str(p)))
                self.assertLess(diff.mean(),4,v['time'])
        finally:
            cap.release()

    def test_other_track_formats(self):
        for code in ['WS27-01','WS23-01','WS30-TAO-01','WS04-GEORGIA-01']:
            src,cues = source(self.root,code)
            self.assertEqual(len(cues),src['count'])
            self.assertTrue(cues)

    def test_standalone_roundtrip(self):
        with TemporaryDirectory(dir=self.root/'Logs') as tmp:
            root = Path(tmp)
            path = root/'notes.txt'
            path.write_text('[00:00:03.000] 中文 <script>plain</script>\n[00:00:07.002] Second line')
            raw = path.read_bytes()
            dest = prepare(root,'demo','notes.txt')
            with self.assertRaises(FileExistsError):
                prepare(root,'demo','notes.txt')
            with self.assertRaises(ValueError):
                export(root,'demo')
            draft = dest/'plan.json'
            plan = json.loads(draft.read_text())
            plan.update(attribution='Fixture',sections=[sample(),sample(2)])
            draft.write_text(dump(plan))
            export(root,'demo')
            report = export(root,'demo',check=True)
            self.assertIsNone(report['sections'][-1]['until'])
            page = (dest/'Sections.html').read_text()
            self.assertIn('中文 &lt;script&gt;',page)
            self.assertNotIn('<script>',page)
            self.assertEqual(path.read_bytes(),raw)
            (dest/'Sections.html').write_text('stale')
            with self.assertRaises(ValueError):
                export(root,'demo',check=True)
            path.write_text('[00:00:03.000] Changed')
            with self.assertRaises(ValueError):
                export(root,'demo')
