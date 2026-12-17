import unittest, zipfile, tempfile, json, subprocess, sys
from unittest.mock import patch
from pathlib import Path
from PIL import Image
import upload

class UploadTest(unittest.TestCase):
    def setUp(self):
        work=tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.base=Path(work.name)
        for path,size in [('c.jpg',(400,300)),('v.jpg',(270,480)),('i.png',(200,200))]:
            Image.new('RGB',size).save(self.base/path)
        self.plan={'title':'测试','cover':'c.jpg','icon':'i.png','zip':'app.zip','slug':'sample'}
    def pack(self,entry):
        with zipfile.ZipFile(self.base/'app.zip','w') as z:
            z.writestr(entry,'ok')
    def test_example_dry_run(self):
        script = Path(upload.__file__).resolve()
        example = script.parents[1] / 'publish.example.json'
        plan = self.base / 'publish.json'
        plan.write_bytes(example.read_bytes())
        config = json.loads(plan.read_text(encoding='utf-8-sig'))
        for channel, entry, cover in [('bilibili', 'index.html', 'c.jpg'), ('douyin', 'game.js', 'v.jpg')]:
            with self.subTest(channel=channel):
                work = config[channel]
                archive = self.base / work['zip']
                archive.parent.mkdir(exist_ok=True)
                with zipfile.ZipFile(archive, 'w') as z:
                    z.writestr(entry, 'ok')
                (self.base / work['cover']).write_bytes((self.base / cover).read_bytes())
                if channel == 'bilibili':
                    (self.base / work['icon']).write_bytes((self.base / 'i.png').read_bytes())
                run = subprocess.run([sys.executable, '-X', 'utf8', str(script), str(plan), channel],
                                     cwd=script.parent, capture_output=True, encoding='utf-8', timeout=30)
                self.assertEqual(run.returncode, 0, run.stderr)
                self.assertIn('仅本地校验，未上传', run.stdout)
                if channel == 'douyin':
                    self.assertIn('#' + work['topics'][0], run.stdout)
    def test_topics(self):
        self.assertIn('尚未准备',upload.topic_line({}))
        self.assertEqual(upload.topic_line({'topics':['#塔罗牌','塔罗牌','＃灵感卡牌']}),'发布页待核对话题  #塔罗牌 #灵感卡牌')
        with self.assertRaises(ValueError):
            upload.topic_line({'topics':'#原神'})
    def test_explicit_submit(self):
        for platform,send,mode in [('douyin',True,'public'),('bilibili',False,'public'),('bilibili',True,None)]:
            with self.assertRaises(ValueError):
                upload.prepare(self.plan,platform,self.base,send,True,mode)
        self.pack('index.html')
        with patch('upload.cli',return_value={'id':'123'}) as cli,patch('upload.resolve_cli',return_value='toy'),patch('upload.Path.home',return_value=self.base):
            upload.prepare(self.plan,'bilibili',self.base,True,True,'public')
            self.assertIn('--yes',cli.call_args.args[0])
            self.assertIn('public',cli.call_args.args[0])
    def test_invalid(self):
        self.pack('index.html')
        with self.assertRaises(KeyError):
            upload.prepare(self.plan,'douyin',self.base)
        with zipfile.ZipFile(self.base/'app.zip','a') as z:
            z.writestr('../outside','bad')
        with self.assertRaises(ValueError):
            upload.prepare(self.plan,'bilibili',self.base)
    def test_workflows(self):
        for p in ['bilibili','douyin']:
            self.pack('index.html' if p=='bilibili' else 'game.js')
            if p=='douyin':
                self.plan.update(cover='v.jpg',id='123')
            with patch('upload.cli',return_value={'id':'123'}) as cli,patch('upload.shutil.which',side_effect=lambda c:c),patch('upload.Path.home',return_value=self.base):
                upload.prepare(self.plan,p,self.base)
                cli.assert_not_called()
                upload.prepare(self.plan,p,self.base,True)
                cmd=cli.call_args.args[0]
                self.assertIn('create' if p=='bilibili' else '--task',cmd)
                self.assertNotIn('--yes',cmd)
                self.assertNotIn('publish',cmd)
                with self.assertRaises(FileExistsError):
                    upload.prepare(self.plan,p,self.base,True)
if __name__=='__main__':unittest.main()
