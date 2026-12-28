import unittest, tempfile
from pathlib import Path
from article_video import validate_videos, segments, video_html, MAX
class VideoTests(unittest.TestCase):
    def article(self,v): return {'body':['가😀나다','둘째'], 'videos':v}
    def test_legacy(self):
        v={'after':0,'youtubeId':'jBaqQ4atS7Q','title':'legacy'}
        validate_videos(self.article([v]))
        self.assertIn('youtube-nocookie.com/embed/jBaqQ4atS7Q',video_html(v,'https://test/'))
        self.assertEqual(list(segments('가😀나다',[v])),['가😀나다',v])
    def test_cursor(self):
        v={'provider':'youtube','after':0,'offset':2,'youtubeId':'jBaqQ4atS7Q','ratio':'16:9'}
        validate_videos(self.article([v]))
        self.assertEqual(list(segments('가😀나다',[v])),['가😀',v,'나다'])
    def test_facebook(self):
        v={'after':0,'provider':'facebook','url':'https://www.facebook.com/reel/12345','ratio':'9:16'}
        validate_videos(self.article([v]))
        self.assertIn('facebook.com/plugins/video.php',video_html(v,'https://test/'))
        for u in ['https://facebook.com.evil/reel/12345','javascript:alert(1)','https://www.facebook.com@evil.test/reel/12345']:
            with self.assertRaises(ValueError):validate_videos(self.article([{**v,'url':u}]))
    def test_upload(self):
        v={'after':0,'provider':'upload','path':'assets/videos/test.mp4','size':8,'ratio':'16:9'}
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/v['path'];p.parent.mkdir(parents=True);p.write_bytes(b'\x00\x00\x00\x08ftyp')
            validate_videos(self.article([v]),Path(d))
            self.assertIn('<video controls',video_html(v,'https://test/'))
            for bad in [{**v,'size':MAX+1},{**v,'path':'../test.mp4'},{**v,'size':7}]:
                with self.assertRaises(ValueError):validate_videos(self.article([bad]),Path(d))
        with self.assertRaises(ValueError):validate_videos(self.article([{**v,'size':MAX},{**v,'size':MAX}]))
    def test_invalid_cursor(self):
        with self.assertRaises(ValueError):validate_videos(self.article([{'after':0,'offset':20,'youtubeId':'jBaqQ4atS7Q'}]))
if __name__=='__main__':unittest.main()
