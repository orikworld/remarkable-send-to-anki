"""Make reading cards from queued Paper Pro PDF crops or text selections."""
import argparse
import datetime
import hashlib
import html
import json
import math
import re
import subprocess
import tempfile
from pathlib import Path
import genanki
import pymupdf as pdf

QUEUE = '/home/root/.local/share/send-to-anki/queue'
LIBRARY = '/home/root/.local/share/remarkable/xochitl'
UUID = re.compile(r'[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}')
MODEL = genanki.Model(1773029153, 'Paper Pro Reading',
    fields=[{'name': name} for name in ('Excerpt', 'Source')],
    templates=[dict(name='Read', qfmt='{{Excerpt}}', afmt='{{FrontSide}}<hr id="answer">{{Source}}')],
    css='.card{text-align:center;font:20px sans-serif} img{max-width:100%;height:auto} .text{white-space:pre-wrap;text-align:left}')

def validate(item):
    if item['version'] != 1 or not UUID.fullmatch(item['doc']) or not UUID.fullmatch(item['pageId']):
        raise ValueError('Unknown document or page identity')
    if type(item['index']) is not int or item['index'] < 0 or not item['title'].strip():
        raise ValueError('Missing page or title')
    kind = item.get('kind', 'capture')
    if kind == 'text':
        text = item.get('text')
        if not isinstance(text, str) or not text.strip() or len(text) > 20000:
            raise ValueError('Invalid selected text')
    elif kind == 'capture':
        x, y, r, b = item['rect']
        if not (0 <= x < r <= 1 and 0 <= y < b <= 1 and 0 < item['aspect'] < 100):
            raise ValueError('Invalid bounds')
    else:
        raise ValueError('Unknown queue item kind')
    datetime.datetime.fromisoformat(item['created'].replace('Z', '+00:00'))

def page_number(content, item):
    # reMarkable's page UUID survives inserting or moving notebook pages.
    if 'cPages' in content:
        pages = [p for p in content['cPages']['pages'] if p['id'] == item['pageId']]
        if len(pages) != 1 or pages[0].get('deleted', {}).get('value'):
            raise ValueError('Page missing or deleted')
        number = pages[0].get('redir', {}).get('value')
    else:
        idx = content['pages'].index(item['pageId'])
        mapping = content.get('redirectionPageMap')
        number = mapping[idx] if mapping else idx
    if type(number) is not int or number < 0:
        raise ValueError('Cannot map captured page to original PDF')
    return number

def render(page, item):
    bounds = page.rect
    if not math.isclose(bounds.width / bounds.height, item['aspect'], rel_tol=.02):
        raise ValueError('PDF and device geometry differ')
    x, y, r, b = item['rect']
    clip = pdf.Rect(x*bounds.width, y*bounds.height, r*bounds.width, b*bounds.height)
    scale = min(3, 1800 / max(clip.width, clip.height))
    pix = page.get_pixmap(matrix=pdf.Matrix(scale, scale), clip=clip, alpha=False)
    if min(pix.width, pix.height) < 4:
        raise ValueError('Selection too small')
    return pix.tobytes('png')

def export(items, library, output):
    decks, seen, media = {}, set(), {}
    with tempfile.TemporaryDirectory() as tmp:
        for item in items:
            validate(item)
            key = item['doc']
            content = json.loads((library / (key+'.content')).read_text())
            page = page_number(content, item)
            with pdf.open(library / (key+'.pdf')) as book:
                author = book.metadata.get('author') or ''
                image = render(book[page], item) if item.get('kind', 'capture') == 'capture' else None
            identity_part = item['rect'] if item.get('kind', 'capture') == 'capture' else ['text', item['text']]
            guid = genanki.guid_for(key, item['pageId'], json.dumps(identity_part, ensure_ascii=False))
            if guid in seen:
                continue
            seen.add(guid)
            if image is not None:
                name = 'rm_'+hashlib.sha256(image).hexdigest()+'.png'
                media[name] = Path(tmp) / name
                media[name].write_bytes(image)
                excerpt = f'<img src="{name}">'
            else:
                excerpt = '<div class="text">'+html.escape(item['text']).replace('\r\n', '\n').replace('\r', '\n').replace('\n', '<br>')+'</div>'
            title = item['title'].strip()
            deckname = 'Books::'+re.sub(r'[:<>\x00-\x1f]', ' ', title).strip()
            deckid = 1000000000 + int(hashlib.sha256(deckname.encode()).hexdigest()[:12], 16) % 1000000000
            deck = decks.setdefault(deckname, genanki.Deck(deckid, deckname))
            source = '<br>'.join(html.escape(s) for s in (title, author, f'PDF · p. {page+1}', item['created'][:10]) if s)
            deck.add_note(genanki.Note(model=MODEL, fields=[excerpt, source], guid=guid))
        if not seen:
            raise ValueError('No queued captures')
        package = genanki.Package(list(decks.values()))
        package.media_files = [str(p) for p in media.values()]
        package.write_to_file(str(output))
        return len(seen)

def fetch(folder):
    # Only the user's USB tablet via an already trusted SSH connection.
    def read(command, target=None):
        return subprocess.run(['ssh','-oBatchMode=yes','-oStrictHostKeyChecking=yes','-oConnectTimeout=6',
            'root@10.11.99.1',command], check=True, stdout=target or subprocess.PIPE).stdout
    files = read(f'ls -1 {QUEUE}').decode().splitlines()
    items = []
    for name in files:
        if re.fullmatch(r'[0-9]+-[0-9]+\.json', name):
            item = json.loads(read(f'cat {QUEUE}/{name}'))
            validate(item)
            items.append(item)
    for key in {i['doc'] for i in items}:
        for ext in ('.content','.pdf'):
            with (folder / (key+ext)).open('wb') as file:
                read(f'cat {LIBRARY}/{key}{ext}', file)
    return items

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('output', type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--usb', action='store_true')
    mode.add_argument('--local', type=Path, help='Folder with queue/*.json and corresponding UUID.pdf + UUID.content')
    args = parser.parse_args()
    if args.output.suffix != '.apkg' or args.output.exists():
        parser.error('Choose a new .apkg file')
    with tempfile.TemporaryDirectory() as tmp:
        folder = args.local or Path(tmp)
        items = fetch(folder) if args.usb else [json.loads(p.read_text()) for p in sorted((folder/'queue').glob('*.json'))]
        print(export(items, folder, args.output), 'cards')
