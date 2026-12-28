import unittest
from article_video import validate_videos, segments, video_html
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
    def test_upload_rejected(self):
        v={'after':0,'provider':'upload','path':'assets/videos/test.mp4','size':8,'ratio':'16:9'}
        with self.assertRaises(ValueError):validate_videos(self.article([v]))
        self.assertEqual(video_html(v,'https://test/'),'')
        with self.assertRaises(ValueError):validate_videos(self.article([{'provider':'youtube','after':0,'youtubeId':'jBaqQ4atS7Q','path':v['path']}]))
    def test_invalid_cursor(self):
        with self.assertRaises(ValueError):validate_videos(self.article([{'after':0,'offset':20,'youtubeId':'jBaqQ4atS7Q'}]))
if __name__=='__main__':unittest.main()
