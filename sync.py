"""Import queued Paper Pro PDF crops and text selections into Anki."""
import argparse, time, base64, hashlib, html, http.client, json, os, re, sqlite3, subprocess, tempfile
from pathlib import Path
from export import page_number, pdf, render, validate

BASE = Path.home()/'.send-to-anki'
MODEL = 'Paper Pro Capture'
FIELDS = ['CaptureID','Excerpt','Source']
ENTRY = re.compile(r'[0-9]+-[0-9]+\.json')

def api(action, **params):
    client = http.client.HTTPConnection('127.0.0.1', 8765, timeout=15)
    try:
        data = dict(version=6, action=action, params=params, key=(BASE/'api-key').read_text().strip() if (BASE/'api-key').exists() else None)
        client.request('POST','/',json.dumps(data),{'Content-Type':'application/json'})
        response = json.loads(client.getresponse().read())
        if response['error']:
            raise RuntimeError(action)
        return response['result']
    finally:
        client.close()

def remote(host, command, output=None):
    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._@-]*',host):
        raise ValueError('Invalid SSH destination, use a host alias for IPv6')
    if command != 'list' and not re.fullmatch(r'(entry|pdf|content):[0-9]+-[0-9]+[.]json', command):
        raise ValueError('Invalid request')
    argv = ['ssh','-T','-oBatchMode=yes','-oConnectTimeout=5','-oStrictHostKeyChecking=yes',
            '-oClearAllForwardings=yes',host,'/bin/bash','/home/root/.local/lib/send-to-anki/read-queue.sh',command]
    return subprocess.run(argv, check=True, stdin=subprocess.DEVNULL, stdout=output or subprocess.PIPE,
                          stderr=subprocess.DEVNULL, timeout=180 if output else 15).stdout

def identity(item):
    identity_part = item['rect'] if item.get('kind', 'capture') == 'capture' else ['text', item['text']]
    return hashlib.sha256(json.dumps([item['doc'],item['pageId'],identity_part],ensure_ascii=False).encode()).hexdigest()

def deliver(item, page, image, author, profile):
    key = identity(item)
    if api('getActiveProfile') != profile:
        raise RuntimeError('profile')
    if MODEL not in api('modelNames'):
        api('createModel', modelName=MODEL, inOrderFields=FIELDS,
            css='.card{text-align:center;font:20px sans-serif} img{max-width:100%;height:auto} .text{white-space:pre-wrap;text-align:left}',
            cardTemplates=[dict(Name='Read',Front='{{Excerpt}}',Back='{{FrontSide}}<hr id="answer">{{Source}}')])
    if api('modelFieldNames', modelName=MODEL) != FIELDS:
        raise RuntimeError('model')
    if api('findNotes',query=f'"note:{MODEL}" CaptureID:{key}'):
        return
    title = item['title'].strip()
    deck = 'Books::'+re.sub(r'[:<>\x00-\x1f]', ' ', title).strip()
    api('createDeck',deck=deck)
    if image is None:
        excerpt = '<div class="text">'+html.escape(item['text']).replace('\r\n', '\n').replace('\r', '\n').replace('\n', '<br>')+'</div>'
    else:
        name = 'rm_'+hashlib.sha256(image).hexdigest()+'.png'
        if api('storeMediaFile',filename=name,data=base64.b64encode(image).decode()) != name:
            raise RuntimeError('media')
        excerpt = f'<img src="{name}">'
    source = '<br>'.join(html.escape(s) for s in (title,author,f'PDF · p. {page+1}',item['created'][:10]) if s)
    fields = dict(CaptureID=key,Excerpt=excerpt,Source=source)
    if api('getActiveProfile') != profile or not api('addNote',note=dict(deckName=deck,modelName=MODEL,
            fields=fields,tags=['rm_capture'],options=dict(allowDuplicate=False))):
        raise RuntimeError('addNote')

def run():
    profile = (BASE/'profile').read_text()
    if api('getActiveProfile') != profile:
        return 'waiting for profile'
    for host in (BASE/'hosts').read_text().splitlines():
        try:
            names = remote(host,'list').decode().splitlines()
            break
        except subprocess.SubprocessError:
            continue
    else:
        return 'waiting for tablet'
    db = sqlite3.connect(BASE/'receipts.db')
    db.execute('create table if not exists done (name text primary key, capture text)')
    success = failures = 0
    reason = ''
    with tempfile.TemporaryDirectory(dir=BASE) as folder:
        for name in names:
            if not ENTRY.fullmatch(name) or db.execute('select 1 from done where name=?',(name,)).fetchone():
                continue
            try:
                item = json.loads(remote(host,'entry:'+name))
                validate(item)
                key = identity(item)
                if not db.execute('select 1 from done where capture=?',(key,)).fetchone():
                    page = page_number(json.loads(remote(host,'content:'+name)),item)
                    source = Path(folder)/(item['doc']+'.pdf')
                    if not source.exists():
                        temp = source.with_suffix('.part')
                        with temp.open('wb') as f:
                            remote(host,'pdf:'+name,f)
                        temp.rename(source)
                    with pdf.open(source) as book:
                        image = render(book[page],item) if item.get('kind', 'capture') == 'capture' else None
                        author = book.metadata.get('author') or ''
                    deliver(item,page,image,author,profile)
                with db:
                    db.execute('insert into done values (?,?)',(name,key))
                success += 1
            except Exception as exc:
                failures += 1
                reason = type(exc).__name__
    db.close()
    return f'ready: {success} processed, {failures} pending {reason}'

def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--setup',metavar='SSH_HOST', help='Test an existing SSH connection and select the current Anki profile')
    parser.add_argument('--watch',action='store_true',help='Repeat every two minutes until interrupted')
    args = parser.parse_args()
    BASE.mkdir(mode=0o700,exist_ok=True)
    if args.setup:
        remote(args.setup,'list')
        profile = api('getActiveProfile')
        if not profile:
            raise RuntimeError('Open your Anki profile first')
        if (BASE/'profile').exists() and (BASE/'profile').read_text()!=profile:
            raise RuntimeError('This installation is already paired with another profile')
        (BASE/'profile').write_text(profile)
        (BASE/'hosts').write_text(args.setup+'\n')
        print('Connected. Run sync.py to import queued captures.')
        return
    if not (BASE/'hosts').exists():
        parser.error('Run --setup with a trusted SSH host first')
    while True:
        try:
            result = run()
        except ConnectionError:
            result = 'waiting for Anki'
        except (RuntimeError, OSError, ValueError) as exc:
            result = 'retry: '+type(exc).__name__
        print(result, flush=True)
        if not args.watch:
            return
        time.sleep(120)

if __name__ == '__main__':
    main()
