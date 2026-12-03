"""Generate SVGs from public GitHub data. No third-party Python dependencies."""
import collections, datetime as dt, html, json, math, os, pathlib, urllib.request, urllib.parse

USER = os.environ.get('PROFILE_USER', 'preview')
TOKEN = os.environ.get('GITHUB_TOKEN', '')
OUT = pathlib.Path('dist')
BG, BORDER, TEXT, MUTED, PURPLE, GREEN = '#0d1117', '#30363d', '#e6edf3', '#8b949e', '#a78bfa', '#3fb950'
COLORS = ['#a78bfa','#38bdf8','#facc15','#f97316','#3fb950','#f472b6','#94a3b8','#c084fc']

def request(url, body=None):
    headers = {'Accept':'application/vnd.github+json','User-Agent':'profile-svg-generator','Authorization':f'Bearer {TOKEN}'}
    if body is not None: headers['Content-Type']='application/json'
    req=urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None, headers=headers)
    with urllib.request.urlopen(req, timeout=40) as response:
        return json.load(response), response.headers.get('Link','')

def collect():
    repos=[]
    url=f'https://api.github.com/users/{urllib.parse.quote(USER)}/repos?type=owner&per_page=100'
    while url:
        page, links=request(url); repos.extend(page)
        url=next((s.split(';')[0].strip()[1:-1] for s in links.split(',') if 'rel="next"' in s),None)
    user,_=request(f'https://api.github.com/users/{urllib.parse.quote(USER)}')
    sources=[r for r in repos if not r['fork']]
    bytes_by=collections.Counter(); repos_by=collections.Counter()
    for r in sources:
        langs,_=request(r['languages_url']); bytes_by.update(langs); repos_by.update(langs.keys())
    q='''query($login:String!) { user(login:$login) { contributionsCollection { contributionCalendar { totalContributions weeks { contributionDays { date contributionCount } } } } } }'''
    result,_=request('https://api.github.com/graphql', {'query':q,'variables':{'login':USER}})
    if result.get('errors'): raise RuntimeError(result['errors'])
    cal=result['data']['user']['contributionsCollection']['contributionCalendar']
    days=sorted((d['date'],d['contributionCount']) for w in cal['weeks'] for d in w['contributionDays'])
    current=longest=run=0
    previous=None
    for date,count in days:
        date=dt.date.fromisoformat(date)
        run=(run+1 if previous and date-previous==dt.timedelta(days=1) else 1) if count else 0
        longest=max(longest,run); previous=date
    if days:
        # The calendar may include today's unfinished day; do not break yesterday's streak.
        end=len(days)-1
        if not days[end][1] and days[end][0]==dt.datetime.now(dt.timezone.utc).date().isoformat(): end-=1
        for i in range(end,-1,-1):
            if not days[i][1]: break
            if i<end and dt.date.fromisoformat(days[i+1][0])-dt.date.fromisoformat(days[i][0])!=dt.timedelta(days=1): break
            current+=1
    return {'stars':sum(r['stargazers_count'] for r in sources),'repos':user['public_repos'],'followers':user['followers'],'contrib':cal['totalContributions'],'current':current,'longest':longest,'bytes':bytes_by,'presence':repos_by,'source_count':len(sources)}

def t(x,y,value,size=14,color=TEXT,anchor='start',weight='normal'):
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" text-anchor="{anchor}" font-weight="{weight}">{html.escape(str(value))}</text>'
def rect(x,y,w,h,fill=BG,stroke=BORDER,rx=10):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}"/>'
def svg(w,h,parts):
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" font-family="Arial, sans-serif">'+''.join(parts)+'</svg>'
def num(v): return f'{v:,}'.replace(',','.')

def radar(data):
    parts=[rect(1,1,998,365)]
    parts.append('<path d="M500 18V348" stroke="#30363d"/>')
    for cx,title,counter,denom in [(250,'Volume de código (%)',data['bytes'],sum(data['bytes'].values())),(750,'Presença nos repositórios (%)',data['presence'],data['source_count'])]:
        cy=188; radius=107
        items=counter.most_common(6)
        parts.append(t(cx,28,title,16,TEXT,'middle','bold'))
        if len(items)<3 or not denom:
            parts.append(t(cx,180,'Dados insuficientes para radar',15,MUTED,'middle'))
            for i,(name,val) in enumerate(items): parts.append(t(cx,211+i*25,f'{name}: {100*val/denom:.1f}%',14,PURPLE,'middle'))
            continue
        n=len(items)
        def point(i,r):
            angle=-math.pi/2+i*2*math.pi/n
            return cx+math.cos(angle)*r,cy+math.sin(angle)*r
        def poly(points,fill,stroke):
            return '<polygon points="'+' '.join(f'{x:.1f},{y:.1f}' for x,y in points)+f'" fill="{fill}" stroke="{stroke}"/>'
        for scale in (.25,.5,.75,1): parts.append(poly([point(i,radius*scale) for i in range(n)],'none',BORDER))
        for i,(name,val) in enumerate(items):
            x,y=point(i,radius); parts.append(f'<path d="M{cx} {cy}L{x:.1f} {y:.1f}" stroke="{BORDER}"/>')
            x,y=point(i,radius+26); parts.append(t(round(x,1),round(y,1),name,12,TEXT,'middle')); parts.append(t(round(x,1),round(y+15,1),f'{100*val/denom:.1f}%',11,MUTED,'middle'))
        points=[point(i,radius*val/denom) for i,(_,val) in enumerate(items)]
        parts.append(poly(points,'#a78bfa33',GREEN))
        for x,y in points: parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3" fill="{GREEN}"/>')
    parts.append(t(500,350,'Dados públicos • repositórios próprios, sem forks • escala 0–100%',11,MUTED,'middle'))
    return svg(1000,367,parts)

def stats(data):
    p=[rect(1,1,758,365),t(24,29,USER,16,PURPLE,weight='bold'),t(736,29,'GitHub / dados públicos',12,MUTED,'end'),'<path d="M24 43H736" stroke="#30363d"/>']
    labels=[('stars','Estrelas recebidas'),('repos','Repositórios públicos'),('followers','Seguidores'),('contrib','Contribuições (1 ano)'),('current','Sequência atual (dias)'),('longest','Maior sequência (1 ano)')]
    for i,(key,label) in enumerate(labels):
        x=24+(i%3)*242; y=77+(i//3)*65
        p.extend([t(x,y,num(data[key]),25,TEXT,weight='bold'),t(x,y+19,label,12,MUTED)])
    p.extend(['<path d="M24 164H736" stroke="#30363d"/>',t(24,188,'Linguagens mais utilizadas',15,TEXT,weight='bold'),t(736,188,f"{len(data['bytes'])} linguagens",12,MUTED,'end')])
    total=sum(data['bytes'].values()); items=data['bytes'].most_common(7)
    if total:
        other=total-sum(v for _,v in items)
        if other: items.append(('Outras',other))
        x=24
        for i,(name,v) in enumerate(items):
            w=712*v/total; p.append(rect(round(x,3),202,round(w,3),9,COLORS[i],'none',0)); x+=w
        for i,(name,v) in enumerate(items):
            x=24+(i%2)*365; y=240+(i//2)*25
            p.append(f'<circle cx="{x+5}" cy="{y-4}" r="4" fill="{COLORS[i]}"/>'); p.extend([t(x+16,y,name,13,TEXT),t(x+325,y,f'{100*v/total:.1f}%',13,MUTED,'end')])
    else: p.append(t(24,244,'Nenhum código público disponível para análise.',14,MUTED))
    p.append(t(24,350,'Linguagens por bytes em repositórios próprios, sem forks.',11,MUTED))
    return svg(760,367,p)

if __name__=='__main__':
    if not TOKEN: raise SystemExit('Configure GITHUB_TOKEN no ambiente do workflow.')
    OUT.mkdir(exist_ok=True)
    data=collect()
    (OUT/'stats.svg').write_text(stats(data),encoding='utf-8')
    (OUT/'radars.svg').write_text(radar(data),encoding='utf-8')
