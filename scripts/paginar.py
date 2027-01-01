"""Gera arquivos estáticos a partir das categorias e do catálogo do Corte dos Esportes."""
from pathlib import Path
from datetime import datetime
from html import escape
from urllib.parse import urljoin, urlsplit
import json, re, unicodedata, subprocess, sys

ROOT = Path(__file__).resolve().parents[1]
BASE = 'https://cortedosesportes.com.br/'
SIZE = 30
CATEGORIES = 'atletismo automobilismo basquete esportes-olimpicos futebol futebol-americano futsal lutas skate surf tenis volei'.split()
START = '<!-- CDE lista paginada -->'
END = '<!-- CDE fim da lista -->'


def norm(s):
    return ''.join(c for c in unicodedata.normalize('NFD',s.lower().strip()) if not unicodedata.combining(c))


def filename(slug, n):
    return slug + (f'-{n}' if n > 1 else '') + '.html'


def pager(slug, name, n, count):
    total = (count + SIZE - 1) // SIZE
    if total <= 1:
        return ''
    def button(j, label, style='', aria=''):
        attrs = f'aria-label="{aria or f"Página {j}"}"'
        if not 1 <= j <= total:
            return f'<span class="off {style}" aria-disabled="true" {attrs}>{label}</span>'
        if j == n:
            return f'<span aria-current="page" {attrs}>{label}</span>'
        return f'<a href="{filename(slug,j)}" class="{style}" {attrs}>{label}</a>'
    start = max(1, min(n-2, total-4))
    nums = sorted({1,total,*range(start,min(total+1,start+5))})
    nav = [button(n-1,'‹ Anterior','step back','Página anterior')]
    prev = 0
    for j in nums:
        if j > prev+1:
            nav.append('<span class="gap" aria-hidden="true">…</span>')
        nav.append(button(j,str(j),'' if j in (1,total) or abs(j-n)<=1 else 'extra'))
        prev = j
    nav.append(button(n+1,'Próxima ›','step next','Próxima página'))
    return (f'<div class="bottom"><nav class="paging" aria-label="Páginas de {name}">'
            + ''.join(nav) + f'</nav><p>Página <b>{n} de {total}</b> &nbsp;·&nbsp; Matérias '
            f'{(n-1)*SIZE+1}–{min(count,n*SIZE)} de {count}</p></div>')


def item(i):
    url = urljoin(BASE,i['url'])
    if not url.startswith(BASE) or not urlsplit(url).path.endswith('.html'):
        raise ValueError(url)
    return (f'<li><a href="{escape(url)}">{escape(i["title"])}</a>'
            f'<p class="excerpt">{escape(i.get("excerpt",""))}</p>'
            f'<div class="meta">{escape(i["date"])} • {escape(i["category"])}</div></li>')


def generate(stage=False):
    data = json.loads((ROOT/'noticias.json').read_text(encoding='utf-8-sig'))
    if isinstance(data,dict):
        data = data['items']
    data.sort(key=lambda i: datetime.strptime(i['date'],'%d/%m/%Y'),reverse=True)
    files = {}
    for slug in CATEGORIES:
        path = ROOT/filename(slug,1)
        src = path.read_text(encoding='utf-8')
        name = re.search('<h1>([^<]+)</h1>',src)[1]
        if START not in src:
            src = re.sub(r'<script>\s*const NEWS_JSON_URL.*?</script>', '',src,flags=re.S)
            src = src.replace(f'data-slug="{slug}">', f'data-slug="{slug}" class="active" aria-current="page">')
            src = src.replace('</head>','  <link rel="stylesheet" href="paginacao-cde.css">\n</head>')
            src = re.sub(r'<div class="card">\s*(?:<h2 class="section-title"></h2>)?\s*<ul class="news-list" id="categoryList">.*?</ul>\s*</div>', START+END,src,flags=re.S)
        if src.count(START)!=1 or src.count(END)!=1 or 'NEWS_JSON_URL' in src:
            raise ValueError(path)
        template = src.split(START)[0]+START+'\n{LISTA}\n'+END+src.split(END)[1]
        group = [i for i in data if norm(i['category']) in (slug,norm(name))]
        if not group:
            raise ValueError(slug)
        for offset in range(0,len(group),SIZE):
            n = offset//SIZE+1
            file = filename(slug,n)
            rows = '\n'.join(map(item,group[offset:offset+SIZE]))
            block = '<div class="card"><ul class="news-list" id="categoryList">\n'+rows+'\n</ul></div>'+pager(slug,name,n,len(group))
            page = template
            if n>1:
                if (ROOT/file).exists() and START not in (ROOT/file).read_text():
                    raise ValueError('Arquivo existente fora da paginação: '+file)
                page = page.replace(BASE+path.name,BASE+file)
                page = page.replace(name+' | Corte dos Esportes',f'{name} – Página {n} | Corte dos Esportes')
            files[file] = page.replace('{LISTA}',block)
    # Remova somente páginas adicionais geradas por este script se o catálogo encolher.
    for slug in CATEGORIES:
        for old in ROOT.glob(f'{slug}-[0-9]*.html'):
            if (re.fullmatch(rf'{slug}-[0-9]+[.]html', old.name)
                    and old.name not in files and not old.is_symlink()
                    and START in old.read_text(encoding='utf-8')):
                old.unlink()
                if stage:
                    subprocess.run(['git','add','-u','--',old.name],cwd=ROOT,check=True)
    for file, page in files.items():
        path = ROOT/file
        if path.is_symlink():
            raise ValueError(path)
        if not path.exists() or path.read_text(encoding='utf-8') != page:
            path.write_text(page,encoding='utf-8')
    return files


if __name__ == '__main__':
    files = generate(stage='--stage' in sys.argv)
    if '--stage' in sys.argv:
        subprocess.run(['git', 'add', '--', *files], cwd=ROOT, check=True)
    print(len(files), 'páginas geradas')
