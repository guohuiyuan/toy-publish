"""Create a plan, validate a local bundle or upload a single explicitly selected work."""
import argparse, datetime, hashlib, json, os, pathlib, shutil, stat, subprocess, sys, zipfile
from pathlib import Path
import xiaohongshu as xhs

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def inspect_zip(file, channel):
    if channel == 'xiaohongshu' and file.stat().st_size > xhs.MAX_ZIP:
        raise ValueError('小红书小工具代码包不能超过 10 MiB，请分包')
    if not 0 < file.stat().st_size < 50_000_000:
        raise ValueError('超出本项目 50 MB 预算')
    with zipfile.ZipFile(file) as z:
        names = set()
        total = 0
        for item in z.infolist():
            name = item.filename
            parts = pathlib.PurePosixPath(name).parts
            if not parts or '..' in parts or '\\' in name or ':' in name or name.startswith('/') or stat.S_ISLNK(item.external_attr >> 16):
                raise ValueError('不安全的归档路径')
            if name.casefold() in names or item.flag_bits & 1:
                raise ValueError('重复或加密的条目')
            if any(p.startswith('.') or p.lower() in ('node_modules','chrome-profile','config.local.json','publish.json') for p in parts):
                raise ValueError('请清除私有文件 '+name)
            names.add(name.casefold())
            total += item.file_size
        if total > 256*1024**2 or len(names)>10000:
            raise ValueError('超出解压预算')
        if channel == 'xiaohongshu':
            xhs.inspect(z, total)
        elif channel == 'bilibili':
            if not 0 < z.getinfo('index.html').file_size <= 1_000_000:
                raise ValueError('index.html 为空或超过 1 MB')
            import re
            if re.search(rb'''(?:src|href)\s*=\s*["']/''',z.read('index.html'),re.I):
                raise ValueError('请将入口中的根路径改为相对路径')
        elif not z.getinfo('game.js').file_size:
            raise ValueError('需使用抖音 CLI 转换的 game.js 包')
        if z.testzip():
            raise ValueError('CRC 错误')

def image(path, shape):
    from PIL import Image
    with Image.open(path) as im:
        im.verify()
        w,h=im.size
        if im.format not in ('JPEG','PNG'):
            raise ValueError('封面或图标格式不支持')
    x,y=shape
    if w*y!=h*x:
        raise ValueError(f'{path.name} 应为 {x}:{y}')
    if x==1 and (w>1024 or path.stat().st_size>512000):
        raise ValueError('图标超限')
    if x==9 and path.stat().st_size>10000000:
        raise ValueError('竖版封面超限')

def resolve_cli(name):
    path=shutil.which(name)
    if path:
        return path
    local=Path(__file__).resolve().parents[2]/'toy-publish-tools'/(name+'.exe')
    hashes={'toy':'93558346DF968F01E2888FD286BED78A5495349F435FF0BD44BCD30042A62847',
            'douyin-interact-bridge-cli':'D169A173DCCA14909415778564D0FAC2987D74ACA5ED3B25CD8AA33914CB61B2'}
    if local.is_file() and digest(local).upper()==hashes.get(name):
        return str(local)
    raise ValueError('未找到可信的官方 CLI '+name)

def cli(args,root):
    result=subprocess.run(args,cwd=root,stdin=subprocess.DEVNULL,capture_output=True,timeout=720)
    try:
        data=json.loads(result.stdout)
    except ValueError:
        raise RuntimeError('CLI 未返回 JSON，检查平台记录后再处理')
    if isinstance(data.get('error'),dict) and data['error'].get('code')=='CAPABILITY_DISABLED':
        raise RuntimeError('该 redminitool 未开放管理能力，请使用小工具管理 CLI，详见 README')
    if result.returncode or data.get('ok') is False:
        raise RuntimeError(f'CLI 退出码 {result.returncode}，请检查登录、权限和作品状态')
    return data

def topic_line(conf):
    topics=conf.get('topics')
    if topics is None or topics==[]:
        return '尚未准备话题，请在确认投稿前补齐'
    if not isinstance(topics,list) or not all(isinstance(t,str) for t in topics):
        raise ValueError('douyin.topics 应为话题数组')
    tags=[]
    for raw in topics:
        name=raw.strip().lstrip('#＃').strip()
        if not name or any(c.isspace() or c in '#＃' for c in name):
            raise ValueError('请逐项填写完整的单个话题名')
        if name not in tags:
            tags.append(name)
    return '发布页待核对话题  '+' '.join('#'+t for t in tags)

def prepare(conf, channel, base, upload=False, submit=False, visibility=None, preview=False, cli_check=False):
    if channel not in ('bilibili','douyin','xiaohongshu'):
        raise ValueError('平台无效')
    if cli_check and (channel!='xiaohongshu' or upload):
        raise ValueError('--cli-check 仅用于小红书离线预检，不能同时上传')
    if preview and (channel!='xiaohongshu' or submit or not (upload or cli_check)):
        raise ValueError('--preview 仅用于小红书，需配合 --upload 或 --cli-check，不可同时提审')
    if channel=='xiaohongshu':
        if visibility or (submit and not (upload or cli_check)):
            raise ValueError('小红书不支持 --visibility，提审需 --upload，预检需 --cli-check')
    elif submit and (channel!='bilibili' or not upload or visibility not in ('public','link-only')):
        raise ValueError('B 站提审需 --upload 和 --visibility，抖音需本人确认投稿')
    if visibility and not submit:
        raise ValueError('--visibility 仅在明确提审时设置')
    title=conf['title'].strip()
    if not title or len(title)>30:
        raise ValueError('请使用 1–30 字标题')
    file=(base/conf['zip']).resolve()
    inspect_zip(file,channel)
    print(channel,title,file.name,file.stat().st_size,digest(file))
    if channel=='xiaohongshu':
        return xhs.run(conf,base,file,upload,preview,submit,cli_check,cli)
    cover=(base/conf['cover']).resolve()
    target=str(conf.get('id') or '')
    if target.startswith('-'):
        raise ValueError('作品 ID 无效')
    if channel=='bilibili':
        image(cover,(4,3))
        icon=(base/conf['icon']).resolve()
        image(icon,(1,1))
        cmd=['toy']+(['update',target] if target else ['create','--slug',conf['slug'],'--category',conf.get('category','GAME')])
        cmd.extend([str(file),'--title',title,'--poster',str(cover),'--icon',str(icon),'--json'])
        if submit:
            cmd.extend(['--yes','--visibility',visibility])
        if conf.get('theme') in ('light','dark'):
            cmd.extend(['--theme',conf['theme']])
        login=['toy','whoami','--json']
    else:
        image(cover,(9,16))
        print(topic_line(conf),flush=True)
        cmd=['douyin-interact-bridge-cli','upload',str(file),'--title',title,'--cover',str(cover),'--json']
        cmd.extend(['--task',target] if target else ['--new'])
        login=[cmd[0],'auth','status','--json']
    if not upload:
        print('仅本地校验，未上传')
        return
    exe=resolve_cli(cmd[0])
    cmd[0]=login[0]=exe
    cli(login,base)
    if channel=='douyin':
        import tempfile
        with tempfile.TemporaryDirectory(prefix='toy-stage-') as folder:
            with zipfile.ZipFile(file) as archive:
                archive.extractall(folder)
            cmd[2]=folder
            cli([exe,'check',folder,'--json'],base)
            dispatch(cmd,base,file,channel,target,title)
            print(topic_line(conf))
            return
    return dispatch(cmd,base,file,channel,target,title)

def dispatch(cmd,base,file,channel,target,title):
    key=hashlib.sha256((channel+':'+digest(file)).encode()).hexdigest()
    receipts=Path.home()/'.toy-publish'/'receipts'
    receipts.mkdir(exist_ok=True,parents=True)
    record=receipts/(key+'.json')
    now=datetime.datetime.now(datetime.timezone.utc).isoformat()
    stamp=dict(time=now,title=title,platform=channel,target=target,sha256=digest(file),state='pending')
    # Exclusive creation prevents two agents from uploading the same build.
    with record.open('x',encoding='utf8') as stream:
        json.dump(stamp,stream,ensure_ascii=False)
    print('回执',record,flush=True)
    result=cli(cmd,base)
    payload=result.get('data') or result
    receipt={k:payload[k] for k in ['id','task_id','task','version','status','preview_url','url'] if k in payload and isinstance(payload[k],(str,int))}
    stamp.update(state='returned',result=receipt)
    tmp=record.with_suffix('.tmp')
    tmp.write_text(json.dumps(stamp,ensure_ascii=False,indent=2),encoding='utf8')
    tmp.replace(record)
    print(json.dumps(receipt,ensure_ascii=False) if receipt else '请上平台核实结果，勿直接重试')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('plan',type=Path)
    parser.add_argument('platform',choices=['bilibili','douyin','xiaohongshu','xhs'])
    parser.add_argument('--upload',action='store_true')
    parser.add_argument('--preview',action='store_true',help='小红书手机预览，需 --upload 或 --cli-check')
    parser.add_argument('--cli-check',action='store_true',help='小红书官方 CLI 离线预检，不上传')
    parser.add_argument('--submit',action='store_true')
    parser.add_argument('--visibility',choices=['public','link-only'])
    a=parser.parse_args()
    try:
        plan=json.loads(a.plan.read_text('utf-8-sig'))
        platform='xiaohongshu' if a.platform=='xhs' else a.platform
        if platform=='xiaohongshu' and 'xhs' in plan:
            if 'xiaohongshu' in plan:
                raise ValueError('请只保留一份小红书配置')
            plan[platform]=plan['xhs']
        prepare(plan[platform],platform,a.plan.resolve().parent,a.upload,a.submit,a.visibility,a.preview,a.cli_check)
    except FileExistsError:
        sys.exit('已存在同包回执，先查作品管理和回执状态，禁止重复上传。')
    except Exception as err:
        sys.exit('未确认成功 · '+str(err))
