"""OptiVoyage public promotion collector, no paid API, no login.
Fail closed: missing/ambiguous dates, access errors and unverified prizes are omitted.
"""
import datetime as dt
import html
import json
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from html.parser import HTMLParser
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

ROOT=Path(__file__).resolve().parent
UA="OptiVoyageRadar/1.0 (public promotion verification; no account access)"
try:
    TZ=ZoneInfo("America/Toronto")
except ZoneInfoNotFoundError:
    # Windows without IANA zone data: timezone of the Quebec PC is used.
    TZ=dt.datetime.now().astimezone().tzinfo
MAX_BYTES=2_000_000
MAX_PAGES=45
MONTHS={m:i for i,names in enumerate(["janvier janv january jan","fevrier fevr february feb","mars march mar","avril avr april apr","mai may","juin june jun","juillet juil july jul","aout august aug","septembre sept september sep","octobre oct october","novembre nov november","decembre dec december dec"],1) for m in names.split()}
M="(?:"+"|".join(sorted(MONTHS,key=len,reverse=True))+")"
DATE=r"(?:\d{1,2}\s*(?:er|st|nd|rd|th)?\s+"+M+r"\.?\s+20\d{2}|"+M+r"\.?\s+\d{1,2}(?:st|nd|rd|th)?(?:,)?\s+20\d{2})"
END=re.compile(r"(?:se termine(?:ra)?(?:\s+le)?|prend fin(?:\s+le)?|date limite(?:\s+(?:d'inscription|pour inscription|de participation))?(?:\s+le)?\s*:?|fin du concours\s*:?|reserv(?:ez|er)\s+(?:d(?:'|’)ici(?:\s+le)?|avant(?:\s+le)?|au plus tard(?:\s+le)?)|book\s+by|booking\s+deadline|ends?(?:\s+on)?|closes?(?:\s+on)?|jusqu(?:'|’)au|jusqu(?:'|’)a\s+(?:\d{1,2}\s*h\s*\d{0,2}\s*\([^)]*\)\s+)?le)\s*[:\-]?\s*("+DATE+r")",re.I)
RANGE=re.compile(r"(?:concours|contest)\s+(?:valide|ouvert|valid|open)\s+(?:du|from)\s*("+DATE+r")\s+(?:au|to)\s*("+DATE+r")",re.I)
START=re.compile(r"(?:debute(?:ra)?(?:\s+le)?|commence(?:\s+le)?|starts?(?:\s+on)?|begins?(?:\s+on)?)\s*("+DATE+")",re.I)
# Travel/prize words must appear together with an explicit contest or sale headline.
TRAVEL=re.compile(r"\b(voyages?|vols?|billets? d'avion|sejours?|forfaits?|vacances|croisieres?|hotels?|chalets?|escapades?|excursions?|travel|flights?|vacations?|cruise|resort|getaway|trip|airfare|accommodation)\b")
PROMO=re.compile(r"\b(promotion|aubaines?|rabais|economis|economies|solde|liquidation|offre|deal|sale|discount|save|savings|gratuit|offerte)\w*")
CONTEST=re.compile(r"\b(concours|contest|giveaway|sweepstakes|gagnez|remportez|win)\b")
PRIZE=re.compile(r"\b(gagnez|gagner|remportez|remporter|prix|credit voyage|win|prize|reward)\b")
INVALID=re.compile(r"(concours termine|inscriptions? (?:sont )?cloturees?|promotion expiree|offre expiree|contest (?:is )?closed|contest ended|sale ended|aucun concours|aucune promotion|pas de promotions pour le moment|no current promotions)")
GENERIC=re.compile(r"^(?:concours(?: de voyage)?|promotions?|offres(?: speciales)?|deals|contests?|travel deals|special offers|accueil|home|gagnez un voyage|offres de vols|vacances)\s*$")
def norm(v):
    v=unicodedata.normalize("NFKD",html.unescape(v).replace("’","'").replace("‘","'")).encode("ascii","ignore").decode().lower()
    return re.sub(r"\s+"," ",v).strip()
def parse_date(value):
    m=re.search(r"\b("+M+r")\.?\b",value)
    if not m:return None
    nums=re.findall(r"\d+",value)
    if len(nums)!=2:return None
    y=next((int(n) for n in nums if len(n)==4),0)
    day=next((int(n) for n in nums if len(n)<4),0)
    try:return dt.date(y,MONTHS[m.group(1)],day)
    except ValueError:return None
class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True); self.skip=0;self.text=[];self.heads=[];self.heading=None;self.links=[]
    def handle_starttag(self,tag,attrs):
        if tag in ("script","style","template","noscript","svg"):self.skip+=1
        if self.skip:return
        if tag in ("h1","h2","h3","title"):self.heading=[]
        if tag=="a":
            href=dict(attrs).get("href")
            if href:self.links.append(href)
        if tag in ("p","div","li","br","section","h1","h2","h3"):self.text.append(" ")
    def handle_endtag(self,tag):
        if tag in ("script","style","template","noscript","svg"):self.skip=max(0,self.skip-1);return
        if tag in ("h1","h2","h3","title") and self.heading is not None:
            self.heads.append(" ".join(" ".join(self.heading).split()));self.heading=None
        self.text.append(" ")
    def handle_data(self,data):
        if self.skip:return
        if self.heading is not None:self.heading.append(data)
        self.text.append(data)
def valid_url(v):
    u=urllib.parse.urlparse(v)
    return u.scheme=="https" and bool(u.hostname) and not u.username and not u.password
def make_record(page,src,url,now):
    raw=" ".join(" ".join(page.text).split())
    t=norm(raw)
    if INVALID.search(t):return None
    kind=src["kind"]
    if not TRAVEL.search(t):return None
    if kind=="contest" and not (CONTEST.search(t) and PRIZE.search(t)):return None
    if kind=="promotion" and not PROMO.search(t):return None
    # Only an exact, explicitly labelled date including a year. Do not use travel dates as a booking deadline.
    endings=[]
    for m in END.finditer(t):
        prefix=t[max(0,m.start()-55):m.start()]
        if "jusqu" in m.group(0) and not re.search(r"(?:reservation|concours|offre|promotion|inscription|booking|book|participations? acceptees)\W{0,4}$",prefix):continue
        day=parse_date(m.group(1))
        if day:endings.append(day)
    ranges=list(RANGE.finditer(t)) if kind=="contest" else []
    for m in ranges:
        start_day,end_day=parse_date(m.group(1)),parse_date(m.group(2))
        if start_day and start_day>now.date():return None
        if end_day:endings.append(end_day)
    days=sorted(set(endings))
    if len(days)!=1 or days[0]<now.date():return None
    start_days=[parse_date(m.group(1)) for m in START.finditer(t)]
    if any(d and d>now.date() for d in start_days):return None
    # Conservative: if exact closing time is not extracted, hide at beginning of closing day.
    end=dt.datetime.combine(days[0],dt.time(0),tzinfo=TZ)
    close=None
    for m in END.finditer(t):
        if parse_date(m.group(1))!=days[0]:continue
        h=re.match(r"\s*,?\s*(?:a\s+)?(\d{1,2})\s*h\s*(\d{2})\s*\(?(?:heure de l.est|he\b|hne\b|hae\b|heure du quebec)",t[m.end():])
        if h and int(h[1])<24 and int(h[2])<60:close=dt.time(int(h[1]),int(h[2]))
    if close:end=dt.datetime.combine(days[0],close,tzinfo=TZ)
    if end<=now:return None
    heads=[h for h in page.heads if 6<len(h)<180 and not GENERIC.match(norm(h))]
    if kind=="contest":
        def is_prize_heading(h):
            nh=norm(h); pos=t.find(nh)
            return bool(CONTEST.search(nh) and TRAVEL.search(nh) and (PRIZE.search(nh) or (pos>=0 and PRIZE.search(t[pos:pos+500]))))
        heads=[h for h in heads if is_prize_heading(h)]
    else:
        heads=[h for h in heads if PROMO.search(norm(h)) and (TRAVEL.search(norm(h)) or re.search(r"\d+\s*(?:%|\$)",h))]
    if not heads:return None
    title=heads[0][:165]
    # No inferred price, no copied terms. The page/title/date are the evidence.
    obj={"kind":kind,"source":src["name"],"title":title,"desc":"Offre avec échéance publiée. Vérifiez le détail, les conditions et l’admissibilité chez l’organisateur.","url":url,"status":"Concours voyage" if kind=="contest" else "Promotion publiée","img":src.get("img","resort"),"verified":now.strftime("%Y-%m-%d %H:%M HE"),"startAt":now.isoformat(),"endAt":end.isoformat(),"deadline":days[0].strftime("%Y-%m-%d")+ (" à "+close.strftime("%H h %M")+" HE" if close else " (heure non confirmée; retrait préventif à minuit)")}
    if kind=="contest":
        rules=url
        for href in page.links:
            candidate=urllib.parse.urljoin(url,href).split("#")[0]
            if valid_url(candidate) and urllib.parse.urlparse(candidate).hostname in src.get("hosts",[]) and re.search(r"reglement|rules|terms-and-conditions",norm(candidate)):
                rules=candidate;break
        obj.update(rules=rules,entry="Sans achat requis" if re.search(r"aucun achat requis|sans achat obligatoire|no purchase necessary",t) else "Conditions sur la source",draw="Voir le règlement")
    return obj
def get_page(url,allowed):
    if not valid_url(url) or urllib.parse.urlparse(url).hostname not in allowed:raise ValueError("URL hors périmètre")
    req=urllib.request.Request(url,headers={"User-Agent":UA,"Accept":"text/html,application/xhtml+xml"})
    with urllib.request.urlopen(req,timeout=12) as r:
        final=r.geturl()
        if urllib.parse.urlparse(final).hostname not in allowed or not valid_url(final):raise ValueError("redirection hors périmètre")
        if "html" not in r.headers.get("Content-Type","").lower():raise ValueError("contenu non HTML")
        return r.read(MAX_BYTES+1).decode(r.headers.get_content_charset() or "utf-8","replace")[:MAX_BYTES],final
robots={}
def permitted(url):
    u=urllib.parse.urlparse(url); origin=f"{u.scheme}://{u.netloc}"
    if origin not in robots:
        # Do not bypass unavailable/restrictive robots.txt.
        rp=urllib.robotparser.RobotFileParser()
        try:
            with urllib.request.urlopen(urllib.request.Request(origin+"/robots.txt",headers={"User-Agent":UA}),timeout=8) as r:rp.parse(r.read(250000).decode("utf-8","replace").splitlines())
            robots[origin]=rp
        except urllib.error.HTTPError as e:
            robots[origin]=True if e.code==404 else False
        except Exception:robots[origin]=False
    rp=robots[origin]; return rp if isinstance(rp,bool) else rp.can_fetch(UA,url)
def deduplicate(records):
    out={}; aliases={"/fr/toutes-les-offres/solde-des-fetes-forfaits":"acv-boxing-week","/en/all-deals/boxing-week-packages":"acv-boxing-week"}
    for r in records:
        u=urllib.parse.urlparse(r["url"]); path=u.path.rstrip("/")
        campaign=aliases.get(path) if u.hostname=="vacations.aircanada.com" else None
        key=(r["source"],campaign or norm(r["title"]),r["endAt"])
        old=out.get(key)
        if not old or ("/fr/" in path and "/fr/" not in urllib.parse.urlparse(old["url"]).path):out[key]=r
    return list(out.values())
def directory_links(page,src,base):
    results={}
    for href in page.links:
        u=urllib.parse.urljoin(base,href).split("#")[0]
        parsed=urllib.parse.urlparse(u)
        if not valid_url(u) or parsed.hostname not in src["hosts"]:continue
        path=parsed.path.lower()
        if not re.search(r"concours-(?:gagnez|gagner|win)|concours-voyages/concours-|/concours/[^/]+|/concours-web/\d+_",path):continue
        if not (TRAVEL.search(norm(path.replace("-"," ").replace("_"," "))) or ("/concours-web/categories/voyages" in base and re.search(r"/concours-web/\d+_",path))):continue
        results[u]=True
        if len(results)>=20:break
    return list(results)
def run():
    now=dt.datetime.now(TZ);queue=json.loads((ROOT/"sources.json").read_text(encoding="utf-8")); seen=set(); records=[];report=[];discovery=[]
    while queue and len(seen)<MAX_PAGES:
        src=queue.pop(0); url=src["url"]
        if url in seen:continue
        seen.add(url)
        try:
            if not permitted(url):raise ValueError("robots.txt interdit ou inaccessible")
            text,final=get_page(url,set(src["hosts"]));page=Page();page.feed(text)
            if src["kind"]=="official_index":
                # Only the official domain's individual contest pages; never publish the index.
                links=[]
                for href in page.links:
                    candidate=urllib.parse.urljoin(final,href).split("#")[0]
                    path=urllib.parse.urlparse(candidate).path
                    if valid_url(candidate) and urllib.parse.urlparse(candidate).hostname in src["hosts"] and re.search(r"/fr/concours/\d+-",path) and candidate not in links and candidate not in seen:
                        links.append(candidate)
                    if len(links)>=4:break
                queue[:0]=[dict(src,name="Groupe Voyages Québec",kind="contest",url=u,discover=False) for u in links if not any(c["url"]==u for c in queue)]
                report.append({"source":src["name"],"status":"répertoire officiel consulté","candidates":len(links)})
                continue
            if src["kind"]=="directory":
                links=directory_links(page,src,final)
                discovery.extend({"directory":src["name"],"url":u,"status":"À vérifier auprès de l’organisateur"} for u in links)
                report.append({"source":src["name"],"status":"répertoire consulté","candidates":len(links)})
                continue
            row=make_record(page,src,final,now)
            if row:records.append(row)
            report.append({"source":src["name"],"status":"confirmée" if row else "aucune offre datée clairement reconnue"})
            # Discovery is intentionally bounded and restricted to official provider domains.
            if src.get("discover"):
                n=0
                for href in page.links:
                    candidate=urllib.parse.urljoin(final,href).split("#")[0]
                    if candidate in seen or not valid_url(candidate) or urllib.parse.urlparse(candidate).hostname not in src["hosts"]:continue
                    path=urllib.parse.urlparse(candidate).path.lower()
                    pattern=r"concours|contest|giveaway" if src["kind"]=="contest" else r"promotion|offres-speciales|special-offers|boxing|deals|solde"
                    if not re.search(pattern,path):continue
                    if any(c["url"]==candidate for c in queue):continue
                    queue.append(dict(src,url=candidate,discover=False));n+=1
                    if n>=2:break
        except Exception as e:report.append({"source":src["name"],"status":"non vérifiée", "reason":str(e)[:140]})
        time.sleep(1)
    unique=deduplicate(records)
    feed={"version":1,"generatedAt":now.isoformat(),"sourcesChecked":len(seen),"offers":unique,"report":report,"discovery":list({d["url"]:d for d in discovery}.values())}
    path=ROOT/"feed.json";temp=path.with_suffix(".tmp");temp.write_text(json.dumps(feed,ensure_ascii=False,indent=2),encoding="utf-8");temp.replace(path)
    print(f"{len(feed['offers'])} offres confirmées sur {len(seen)} pages; aucun tarif inventé.")
if __name__=="__main__":run()
