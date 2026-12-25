"""OptiVoyage public promotion collector, no paid API, no login.
Fail closed for new or invalid offers. A recent, proven contest can survive a temporary access failure for at most 24 h, with its original verification date.
"""
import datetime as dt
import html
import hashlib
import json
import re
import time
import subprocess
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
MAX_PAGES=120
MAX_PROMO_WATCH=16
MAX_RUNTIME=480
MAX_DETAILS=18
CONTEST_GRACE=dt.timedelta(hours=24)
MONTHS={m:i for i,names in enumerate(["janvier janv january jan","fevrier fevr february feb","mars march mar","avril avr april apr","mai may","juin june jun","juillet juil july jul","aout august aug","septembre sept september sep","octobre oct october","novembre nov november","decembre dec december dec"],1) for m in names.split()}
M="(?:"+"|".join(sorted(MONTHS,key=len,reverse=True))+")"
DATE=r"(?:\d{1,2}\s*(?:er|st|nd|rd|th)?\s+"+M+r"\.?,?\s+20\d{2}|"+M+r"\.?\s+\d{1,2}(?:st|nd|rd|th)?(?:,)?\s+20\d{2})"
END=re.compile(r"(?:se termine(?:ra)?(?:\s+le)?|prend fin(?:\s+le)?|date limite(?:\s+(?:d'inscription|pour inscription|de participation))?(?:\s+le)?\s*:?|fin du concours\s*:?|reserv(?:ez|er)\s+(?:d(?:'|’)ici(?:\s+le)?|avant(?:\s+le)?|au plus tard(?:\s+le)?)|book\s+by|booking\s+deadline|ends?(?:\s+on)?|closes?(?:\s+on)?|jusqu(?:'|’)au|jusqu(?:'|’)a\s+(?:\d{1,2}\s*h\s*\d{0,2}\s*\([^)]*\)\s+)?le)\s*[:\-]?\s*("+DATE+r")",re.I)
RANGE=re.compile(r"(?:(?:concours|contest)\s+(?:valide|ouvert|valid|open)|(?:periode|duree) du concours\s*:|(?:le )?concours se deroule)\s+(?:du|from)\s*("+DATE+r")\s+(?:au|to)\s*("+DATE+r")",re.I)
PERIOD_TIMED=re.compile(r"(?:concours se deroule du|concours commence a)\s*(?:\d{1,2}\s*h\s*\d{2}.{0,65}?\ble\s+)?("+DATE+r").{0,100}?(?:jusqu'au|se termine(?: a \d{1,2}\s*h\s*\d{2}.{0,30}?\ble)?)\s*("+DATE+")",re.I)
QC_EXCLUDED=re.compile(r"excluant (?:les residents? (?:du|de la province du) )?quebec|excluding (?:residents of )?quebec|residents of quebec are not eligible|residents? du quebec (?:ne sont pas admissibles|sont exclus)|except (?:for )?(?:residents of )?quebec")
START=re.compile(r"(?:debute(?:ra)?(?:\s+le)?|commence(?:\s+le)?|starts?(?:\s+on)?|begins?(?:\s+on)?)\s*("+DATE+")",re.I)
# Travel/prize words must appear together with an explicit contest or sale headline.
TRAVEL=re.compile(r"\b(voyages?|vols?|billets? d'avion|sejours?|forfaits?|vacances|croisieres?|hotels?|chalets?|escapades?|excursions?|travel|flights?|vacations?|cruise|resort|getaway|trip|airfare|accommodation)\b")
PROMO=re.compile(r"\b(promotion|aubaines?|rabais|economis|economies|solde|liquidation|offre|deal|sale|discount|save|savings|gratuit|offerte)\w*")
CONTEST=re.compile(r"\b(concours|contest|giveaway|sweepstakes|gagnez|remportez|win)\b")
PRIZE=re.compile(r"\b(gagnez|gagner|remportez|remporter|prix|credit voyage|valeur de|win|prize|reward)\b")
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
    try:
        u=urllib.parse.urlparse(v)
        return u.scheme=="https" and bool(u.hostname) and not u.username and not u.password and u.port in (None,443)
    except ValueError:return False
def make_record(page,src,url,now):
    raw=" ".join(" ".join(page.text).split())
    t=norm(raw)
    if INVALID.search(t) or (src["kind"]=="contest" and QC_EXCLUDED.search(t)):return None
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
    ranges=[m for pattern in (RANGE,PERIOD_TIMED) for m in pattern.finditer(t)] if kind=="contest" else []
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
        h=re.match(r"\s*[,()]?\s*(?:a\s+)?(\d{1,2})\s*h\s*(\d{2})(?:\s*min\s*\d{1,2}\s*s)?\s*[,()]?\s*(?:heure (?:avancee |normale )?de l.est|he\b|hne\b|hae\b|heure du quebec)",t[m.end():])
        if h and int(h[1])<24 and int(h[2])<60:close=dt.time(int(h[1]),int(h[2]))
    for m in PERIOD_TIMED.finditer(t):
        if parse_date(m.group(2))!=days[0]:continue
        evidence=m.group(0)+" "+t[m.end():m.end()+60]
        if re.search(r"23\s*h\s*59(?:\s*min\s*59\s*s)?\s*[,()]?\s*(?:he\b|heure de l.est)",evidence):close=dt.time(23,59)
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
        obj.update(rules=rules,entry="Sans achat requis" if re.search(r"aucun achat (?:n.est )?requis|sans achat obligatoire|no purchase necessary",t) else "Conditions sur la source",draw="Voir le règlement")
    return obj
class ScopedRedirect(urllib.request.HTTPRedirectHandler):
    def __init__(self,allowed):self.allowed=allowed
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not valid_url(newurl) or urllib.parse.urlparse(newurl).hostname not in self.allowed:
            raise ValueError("redirection hors périmètre")
        return super().redirect_request(req,fp,code,msg,headers,newurl)
def get_page(url,allowed):
    if not valid_url(url) or urllib.parse.urlparse(url).hostname not in allowed:raise ValueError("URL hors périmètre")
    req=urllib.request.Request(url,headers={"User-Agent":UA,"Accept":"text/html,application/xhtml+xml"})
    with urllib.request.build_opener(ScopedRedirect(allowed)).open(req,timeout=12) as r:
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

DRAW_AFTER=re.compile(r"(?:\btirage(?: au sort)?(?: (?:du grand prix|final))?(?: (?:aura lieu|se tiendra|sera (?:effectue|realise|tenu)))?\s*(?::\s*)?(?:le\s*(?:ou vers le\s*)?)?|\b(?:gagnant(?:e)?|personne gagnante) sera (?:pigee?|selectionnee?) (?:le|en date du)\s*|\bdraw(?: will take place| will be held)? (?:on|:)\s*)(?:lundi |mardi |mercredi |jeudi |vendredi |samedi |dimanche )?("+DATE+")",re.I)
DRAW_GRAND=re.compile(r"tirage du grand prix\s*:.{0,170}?\bdevoilee lors d.un evenement en direct le ("+DATE+")",re.I)
DRAW_BEFORE=re.compile(r"\ble ("+DATE+r")(?:,? a \d{1,2}\s*h\s*\d{0,2}(?:\s*(?:he|hne|hae))?)?\s*,?\s*(?:un(?: \(1\))?|le) tirage(?: au sort)? sera (?:effectue|realise|tenu)",re.I)
def draw_date(page, end_at):
    t=norm(" ".join(page.text))
    close=dt.datetime.fromisoformat(end_at).date()
    dates={parse_date(m.group(1)) for pattern in (DRAW_AFTER,DRAW_BEFORE,DRAW_GRAND) for m in pattern.finditer(t)}
    dates={d for d in dates if d and d>=close}
    return next(iter(dates)).isoformat() if len(dates)==1 else None


def participation_policy(page, source=""):
    """Only explicit limits from the organizer. Unknown never triggers a repeat."""
    t=norm(" ".join(page.text))
    if source=="Groupe Voyages Québec" and re.search(r"une?\s*\(1\) participation par formulaire de participation par personne",t) and re.search(r"maximum\s+(?:de\s+)?(?:sept\s*\(7\)|7) participations",t):
        return {"mode":"forms","max":7}
    if re.search(r"une seule participation sans achat est permise par personne|sans achat\s*:.{0,450}?limite d.une?\s*\(1\) participation par personne selon ce mode",t):
        return {"mode":"conditional"}
    one=r"(?:une?\s*\(1\)(?: seule)?|une? seule|une?|1|one\s*\(1\)|one|single)"
    entry=r"(?:bulletin de participation(?: electronique)?|participation|inscription|entry)"
    day=bool(re.search(r"\b"+one+r"\s+"+entry+r"\s+(?:par (?:personne|participant)\s*,?\s*(?:et\s+)?)?(?:par jour|per day|daily)\b",t) or re.search(r"\b"+one+r"\s+entry per (?:person|entrant) per day\b",t))
    week=bool(re.search(r"\b"+one+r"\s+"+entry+r"\s+(?:par personne\s*,?\s*)?(?:par semaine|per week)\b",t))
    once=bool(re.search(r"\b"+one+r"\s+"+entry+r"\s+(?:par personne|per (?:person|entrant))(?!\s*[,;]?\s*(?:par jour|par semaine|per day|per week))(?=\s*(?:[.,;]|est permise|pour toute|pendant toute|par adresse|during|for the|$))",t))
    if sum((day,week,once))>1:return {"mode":"unknown"}
    if day:return {"mode":"daily"}
    if week:return {"mode":"weekly"}
    if once:return {"mode":"once"}
    return {"mode":"unknown"}

def reviewed_record(page,rules,src,url,rule_url,now):
    """Explicit campaign-specific evidence: never publish a configured date without extracting it."""
    spec=src["review"]
    t=norm(" ".join(rules.text));pt=norm(" ".join(page.text))
    marker=norm(src["campaign"])
    linked=any(urllib.parse.urljoin(url,h).split("#")[0].rstrip("/")==rule_url.rstrip("/") for h in page.links)
    cited=url.rstrip("/") in t and (urllib.parse.urlparse(url).path.rstrip("/") or "/") in t
    if marker not in t or (marker not in pt and not linked and not cited):return None
    if INVALID.search(pt) or INVALID.search(t) or QC_EXCLUDED.search(t):return None
    if not all(re.search(pattern,t) for pattern in spec["required"]):return None
    def date_for(key):
        matches=list(re.finditer(spec[key].replace("{DATE}","("+DATE+")"),t))
        dates={parse_date(m.group(1)) for m in matches}
        return next(iter(dates)) if len(dates)==1 and None not in dates else None
    start,end,draw=(date_for(k) for k in ("start","end","draw"))
    if not start or not end or not draw or start>now.date() or draw<end:return None
    minute=dt.time(23,59) if spec.get("time_confirmed") and re.search(spec["time_confirmed"].replace("{DATE}","("+DATE+")"),t) else dt.time(0)
    deadline=dt.datetime.combine(end,minute,tzinfo=TZ)
    if deadline<=now:return None
    mode=participation_policy(rules,src["name"])
    if spec.get("once") and re.search(spec["once"],t):mode={"mode":"once"}
    if spec.get("conditional") and re.search(spec["conditional"],t):mode={"mode":"conditional"}
    extra=[]
    for key in spec.get("extra_draws",[]):
        value=date_for(key)
        if not value or not start<=value<draw:return None
        extra.append(value.isoformat())
    if len(set(extra))!=len(extra):return None
    return {"kind":"contest","source":src["name"],"title":src["label"],"desc":spec.get("description","Prix, admissibilité, échéance et tirage contrôlés dans le règlement officiel."),"url":url,"rules":rule_url,"status":"Concours voyage","img":src.get("img","resort"),"verified":now.strftime("%Y-%m-%d %H:%M HE"),"startAt":now.isoformat(),"endAt":deadline.isoformat(),"deadline":end.isoformat()+(" à 23 h 59 HE" if minute.hour else " (heure exacte non confirmée; retrait préventif à minuit)"),"entry":"Sans achat requis (conditions au règlement)","draw":draw.isoformat(),"drawAt":draw.isoformat(),"drawDates":sorted(extra+[draw.isoformat()]),"drawApprox":bool(spec.get("approx") and re.search(spec["approx"],t)),"participation":mode}

def rule_record(page, rules, src, url, rule_url, now):
    """Only a curated official campaign whose identity is visible in BOTH documents."""
    if src.get("review"):return reviewed_record(page,rules,src,url,rule_url,now)
    marker=norm(src["campaign"])
    page_text=norm(" ".join(page.text))
    rule_text=norm(" ".join(rules.text))
    # A direct same-organizer link to this exact rule is corroboration even when
    # the campaign name is rendered as an image rather than visible text.
    linked_rule=any(urllib.parse.urljoin(url,h).split("#")[0].rstrip("/")==rule_url.rstrip("/") for h in page.links)
    if (marker not in page_text and not linked_rule) or marker not in rule_text or INVALID.search(page_text) or QC_EXCLUDED.search(rule_text):
        return None
    if not (TRAVEL.search(rule_text) and PRIZE.search(rule_text)):
        return None
    # Retain only contest-specific expiry statements, not redemption/travel dates.
    period=re.search(r"(?:periode|duree) du concours.{0,850}?(?=\b(?:admissibilite|eligibilite|modalites de participation|comment participer|description des prix)\b)",rule_text)
    evidence=period.group(0) if period and any(pattern.search(period.group(0)) for pattern in (END,RANGE,PERIOD_TIMED)) else rule_text
    if not any(pattern.search(evidence) for pattern in (END,RANGE,PERIOD_TIMED)):return None
    verified=Page()
    verified.heads=[src["label"]]
    verified.text=[src["label"],evidence, "aucun achat requis" if re.search(r"aucun achat (?:n.est )?(?:requis|necessaire)|no purchase necessary",rule_text) else ""]
    result=make_record(verified,src,url,now)
    if result:
        result["rules"]=rule_url
        result["desc"]="Échéance vérifiée dans le règlement officiel. Consultez les conditions et le détail du prix."
    return result

def get_rules(url, allowed):
    if not valid_url(url) or urllib.parse.urlparse(url).hostname not in allowed or not permitted(url):
        raise ValueError("règlement hors périmètre ou robots interdit")
    req=urllib.request.Request(url,headers={"User-Agent":UA,"Accept":"application/pdf,text/html"})
    with urllib.request.build_opener(ScopedRedirect(allowed)).open(req,timeout=12) as response:
        final=response.geturl()
        if not valid_url(final) or urllib.parse.urlparse(final).hostname not in allowed:raise ValueError("redirection du règlement hors périmètre")
        data=response.read(MAX_BYTES+1)
        if len(data)>MAX_BYTES:raise ValueError("règlement trop volumineux")
        if data.startswith(b"%PDF"):
            result=subprocess.run(["pdftotext","-enc","UTF-8","-","-"],input=data,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=10,check=True)
            page=Page();page.text=[result.stdout.decode("utf-8","replace")]
        elif "html" in response.headers.get("Content-Type","").lower():
            page=Page();page.feed(data.decode(response.headers.get_content_charset() or "utf-8","replace"))
        else:raise ValueError("format du règlement non reconnu")
        return page,final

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
        if re.search(r"/(?:comment-page-\d+|page/\d+)/?$",path) or path.rstrip("/") in ("/win-vacation-trips","/win-cruise","/voyages-sejours"):continue
        if re.search(r"/concours/(?:voyages|croisieres)/?$",path):continue
        if not re.search(r"concours-(?:gagnez|gagner|win)|concours-voyages/concours-|/concours/[^/]+|/concours-web/\d+_|/(?:win|enter|gagnez|gagner|remportez|contest|giveaway)-",path):continue
        if not (TRAVEL.search(norm(path.replace("-"," ").replace("_"," "))) or ("/concours-web/categories/voyages" in base and re.search(r"/concours-web/\d+_",path))):continue
        u=urllib.parse.urlunparse(parsed._replace(query="",fragment=""))
        results[u]=True
        if len(results)>=60:break
    return list(results)
def official_leads(page, base, sources):
    """A directory is a lead, not proof. Only reviewed organizer domains are followed."""
    result=[]
    for href in page.links:
        u=urllib.parse.urljoin(base,href).split("#")[0]
        if not valid_url(u):continue
        parsed=urllib.parse.urlparse(u)
        if not re.search(r"concours|contest|giveaway|sweepstakes|winatrip|/win(?:/|$)|gagnez",parsed.path,re.I):continue
        for src in sources:
            if src["kind"]!="contest" or src.get("review") or parsed.hostname not in src["hosts"]:continue
            if src.get("exact_url") and u.rstrip("/")!=src["url"].rstrip("/"):continue
            # Campaign-specific rules never carry over to other pages.
            new={k:v for k,v in src.items() if k not in ("rules_url","rules_hosts","draw_rules_url","label","campaign","review","exact_url","promotion_review")}
            new.update(url=urllib.parse.urlunparse(parsed._replace(query="",fragment="")),discover=False)
            result.append(new);break
    return result
def contest_key(row):
    return (row.get("source",row.get("name")),row.get("url","").rstrip("/"))

def temporary_error(error):
    if isinstance(error,urllib.error.HTTPError):
        return error.code in (401,403,408,425,429) or 500<=error.code<600
    if isinstance(error,(urllib.error.URLError,TimeoutError,ConnectionError,subprocess.SubprocessError)):
        return True
    return str(error) in ("robots.txt interdit ou inaccessible","règlement hors périmètre ou robots interdit","contenu non HTML","format du règlement non reconnu","règlement trop volumineux")

def verified_time(row):
    if row.get("lastVerifiedAt"):
        try:return dt.datetime.fromisoformat(row["lastVerifiedAt"])
        except (ValueError,TypeError):return None
    try:return dt.datetime.strptime(row["verified"],"%Y-%m-%d %H:%M HE").replace(tzinfo=TZ)
    except (ValueError,TypeError,KeyError):return None

def retained_contests(previous, fresh, outcomes, allowed, now):
    """Retain only recent, eligible, previously published contests after an inconclusive access attempt.
    An explicit negative result, removed authorization, elapsed cutoff or changed campaign wins.
    Never refresh lastVerifiedAt or extend the deadline on a failed check.
    """
    keep=[];current={contest_key(x) for x in fresh}
    for old in previous:
        key=contest_key(old)
        if old.get("kind")!="contest" or key in current or key not in allowed or outcomes.get(key) not in ("temporary",None):continue
        if any(x.get("source")==old.get("source") and norm(x.get("title",""))==norm(old.get("title","")) for x in fresh):continue
        try:
            ts=verified_time(old);end=dt.datetime.fromisoformat(old["endAt"]);start=dt.datetime.fromisoformat(old["startAt"]);draw=dt.date.fromisoformat(old["drawAt"])
            if not ts or not dt.timedelta(0)<=now-ts<CONTEST_GRACE or not start<=now<end or draw<end.date():continue
            if not valid_url(old["url"]) or not valid_url(old["rules"]):continue
        except (ValueError,TypeError,KeyError):continue
        keep.append(dict(old,lastVerifiedAt=ts.isoformat(),verificationState="recheck_pending",retainUntil=min(end,ts+CONTEST_GRACE).isoformat(),desc="Vérifié précédemment; contrôle récent impossible. Vérifiez les conditions chez l’organisateur avant de participer."))
        current.add(key)
    return keep

def reviewed_promotion(page, src, url, now):
    """Publish only a campaign whose current official booking conditions match the approved evidence."""
    spec=src["promotion_review"];t=norm(" ".join(page.text))
    if spec.get("scope"):
        scopes=re.findall(spec["scope"],t)
        if len(scopes)!=1:return None
        t=scopes[0]
    if INVALID.search(t) or not all(re.search(p,t) for p in spec["required"]):return None
    matches=list(re.finditer(spec["booking"].replace("{DATE}","("+DATE+")"),t))
    periods=set()
    for m in matches:
        try:
            if spec.get("short_range"):
                g=m.groupdict();month=MONTHS[g["month"]];year=int(g["year"]);start=dt.date(year,month,int(g["first"]));end=dt.date(year,month,int(g["last"]))
            elif spec.get("end_only"):
                start=now.date();end=parse_date(m.group(1))
            else:start,end=parse_date(m.group(1)),parse_date(m.group(2))
            if start and end:periods.add((start,end))
        except (KeyError,ValueError,TypeError):continue
    if len(periods)!=1:return None
    start,end=next(iter(periods))
    if start>now.date() or end<start:return None
    close=dt.time(23,59) if spec.get("time_confirmed") and re.search(spec["time_confirmed"],t) else dt.time(0)
    deadline=dt.datetime.combine(end,close,tzinfo=TZ)
    if deadline<=now:return None
    return {"kind":"promotion","source":src["name"],"title":spec["title"],"desc":spec["description"],"url":url,"status":src.get("category","Promotion publiée"),"img":src.get("img","resort"),"verified":now.strftime("%Y-%m-%d %H:%M HE"),"startAt":now.isoformat(),"endAt":deadline.isoformat(),"deadline":end.isoformat()+(" à 23 h 59 HE" if close.hour else " (heure non confirmée; retrait préventif à minuit)")}

def strict_promotion(page,src,url,now):
    """For previously unseen dedicated offer pages, a booking deadline and substantive savings must co-occur.
    Reject generic catalogues, stale/multiple booking dates, and travel dates without booking evidence."""
    t=norm(" ".join(page.text))
    if INVALID.search(t):return None
    dates=set();starts=set()
    for pattern in (r"(?:book(?:ing)? by|reserv(?:ez|er) d.ici(?: le)?|reserve before|offer expires|offre expire le)\s*:?\s*({DATE})",):
        for m in re.finditer(pattern.replace("{DATE}",DATE),t):
            d=parse_date(m.group(1))
            if d:dates.add(d)
    for pattern in (r"(?:booking window|booking period|periode de reservation|periode promotionnelle)\s*:\s*({DATE})\s*(?:through|to|and|au|jusqu.au|-)\s*({DATE})",r"(?:bookings made|reservations effectuees)\s*(?:between|from|du|entre le)\s*({DATE})\s*(?:through|and|to|au|et le)\s*({DATE})"):
        for m in re.finditer(pattern.replace("{DATE}",DATE),t):
            a,b=parse_date(m.group(1)),parse_date(m.group(2))
            if a and b:starts.add(a);dates.add(b)
    if len(dates)!=1 or len(starts)>1 or any(a>now.date() for a in starts):return None
    end=next(iter(dates));deadline=dt.datetime.combine(end,dt.time(0),tzinfo=TZ)
    if deadline<=now:return None
    heads=[h for h in page.heads if 8<len(h)<160 and not GENERIC.match(norm(h)) and PROMO.search(norm(h)) and (TRAVEL.search(norm(h)) or re.search(r"\d+\s*%|\$\s*\d+",h))]
    if not heads:return None
    if not re.search(r"(?:\d+\s*%\s*(?:off|de rabais)|(?:save|economisez|rabais|discount|savings)\s*(?:up to|jusqu.a|de)?\s*\$?\s*\d+|free (?:airfare|night|upgrade)|nuit offerte)",t):return None
    if not TRAVEL.search(t):return None
    return {"kind":"promotion","source":src["name"],"title":heads[0][:155],"desc":"Réduction et date limite de réservation publiées par le fournisseur. Conditions, devises et disponibilités à vérifier sur le site officiel.","url":url,"status":src.get("category","Promotion publiée"),"img":src.get("img","resort"),"verified":now.strftime("%Y-%m-%d %H:%M HE"),"startAt":now.isoformat(),"endAt":deadline.isoformat(),"deadline":end.isoformat()+" (heure non confirmée; retrait préventif à minuit)"}

def rotating_promotion_sources(sources,now,limit=MAX_PROMO_WATCH):
    """Five slots with deterministic rotation, each watch source gets a turn every day if <= 5*limit."""
    watch=[s for s in sources if s.get("watch")]
    if not watch:return []
    # Fixed local-time slots; an update outside the schedule uses the most recent slot.
    slots=(6,10,14,18,22);slot=max((i for i,h in enumerate(slots) if h<=now.hour),default=4)
    start=(slot*limit)%len(watch)
    return [watch[(start+i)%len(watch)] for i in range(min(limit,len(watch)))]

def promo_links(page,src,base):
    links={}
    for h in page.links:
        u=urllib.parse.urljoin(base,h).split("#")[0]
        if not valid_url(u):continue
        p=urllib.parse.urlparse(u);path=p.path.lower()
        if p.hostname not in src["hosts"] or not re.search(r"(?:promotion|offers?|offres?|deals?|sale|solde|rabais|boxing|special)",path):continue
        if re.search(r"casino|loyalty|reward|credit-card|carte-credit|rewards|login|account|agent|terms-of-use|privacy|past|expired",path):continue
        if path.rstrip("/") in ("","/deals","/offers","/promotions","/fr/offres","/en-ca/deals"):continue
        u=urllib.parse.urlunparse(p._replace(query="",fragment=""))
        if u.rstrip("/")!=base.rstrip("/"):links[u]=True
        if len(links)>=2:break
    return list(links)

def run():
    started=time.monotonic()
    now=dt.datetime.now(TZ);queue=json.loads((ROOT/"sources.json").read_text(encoding="utf-8")); seen=set(); records=[];report=[];discovery=[];rule_cache={}
    sources=list(queue);queue=[x for x in sources if not x.get("watch")]+rotating_promotion_sources(sources,now);detail_pool={};detail_count=0;outcomes={}
    try:previous=json.loads((ROOT/"feed.json").read_text(encoding="utf-8")).get("offers",[])
    except (OSError,ValueError,TypeError):previous=[]
    # Previously confirmed exact campaign URLs are revisited before rotating discovery leads.
    allowed={contest_key(x) for x in sources if x["kind"]=="contest"}
    for old in previous:
        if old.get("kind")!="contest" or contest_key(old) in allowed:continue
        if not valid_url(old.get("url","")):continue
        host=urllib.parse.urlparse(old["url"]).hostname
        src=next((x for x in sources if x["kind"]=="contest" and x["name"]==old.get("source") and host in x["hosts"] and not x.get("review") and not x.get("exact_url")),None)
        if src and len(queue)<MAX_PAGES-20:
            candidate={k:v for k,v in src.items() if k not in ("rules_url","rules_hosts","draw_rules_url","label","campaign","review","exact_url","promotion_review")}
            candidate.update(url=old["url"],discover=False);queue.append(candidate);allowed.add(contest_key(candidate))
    for old in previous:
        if old.get("kind")!="promotion" or not valid_url(old.get("url","")) or any(x["url"]==old["url"] for x in queue):continue
        source=next((x for x in sources if x.get("watch") and x["name"]==old.get("source") and urllib.parse.urlparse(old["url"]).hostname in x["hosts"]),None)
        if source:queue.append(dict(source,url=old["url"],watch=False,strict_promotion=True,discover=False))
    # Protect the known contest checks from a long unresponsive directory.
    previous_keys={contest_key(o) for o in previous}
    queue.sort(key=lambda x:0 if x["kind"]=="contest" and contest_key(x) in previous_keys else 1 if x.get("promotion_review") else 2 if x.get("watch") or (x["kind"]=="promotion" and contest_key(x) in previous_keys) else 3)
    while (queue or detail_pool) and len(seen)<MAX_PAGES and time.monotonic()-started<MAX_RUNTIME:
        if not queue:
            if detail_count>=MAX_DETAILS:break
            # Rotate the leads daily and across the five scheduled scans.
            slot=now.strftime("%Y-%m-%d")+str(now.hour//4)
            key=min(detail_pool,key=lambda u:hashlib.sha256((slot+u).encode()).hexdigest())
            queue.append(detail_pool.pop(key));detail_count+=1
        src=queue.pop(0); url=src["url"]
        if url in seen:continue
        seen.add(url);key=contest_key(src);outcomes[key]="invalid";unavailable=False
        try:
            if not permitted(url):raise ValueError("robots.txt interdit ou inaccessible")
            if src.get("document_only") and src.get("review") and src.get("exact_url"):
                page,final=get_rules(url,set(src["hosts"]))
            else:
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
                for u in links:
                    if u not in seen:detail_pool[u]=dict(src,url=u,kind="directory_detail",discover=False)
                for entry in official_leads(page,final,sources):
                    if entry["url"] not in seen and not any(c["url"]==entry["url"] for c in queue):queue.append(entry)
                report.append({"source":src["name"],"status":"répertoire consulté","candidates":len(links)})
                continue
            if src["kind"]=="directory_detail":
                leads=official_leads(page,final,sources)
                for entry in leads:
                    if entry["url"] not in seen and not any(c["url"]==entry["url"] for c in queue):queue.append(entry)
                report.append({"source":src["name"],"status":"fiche de découverte consultée","candidates":len(leads)})
                continue
            if src.get("promotion_review"):row=reviewed_promotion(page,src,final,now)
            elif src.get("watch") or src.get("strict_promotion"):row=strict_promotion(page,src,final,now)
            else:row=make_record(page,src,final,now)
            if src.get("watch"):
                for candidate in promo_links(page,src,final):
                    if candidate not in seen and not any(x["url"]==candidate for x in queue):
                        queue.append(dict(src,url=candidate,watch=False,strict_promotion=True,discover=False))
            draw_page=page
            if src.get("rules_url"):
                try:
                    ru=src["rules_url"]
                    if ru not in rule_cache:rule_cache[ru]=(page,final) if ru==final else get_rules(ru,set(src.get("rules_hosts",src["hosts"])))
                    rules,rule_final=rule_cache[ru]
                    row=rule_record(page,rules,src,final,rule_final,now)
                    draw_page=rules
                except Exception as e:
                    row=None
                    unavailable=temporary_error(e) and not (INVALID.search(norm(" ".join(page.text))) or QC_EXCLUDED.search(norm(" ".join(page.text))))
                    report.append({"source":src["name"],"status":"règlement non vérifié","reason":str(e)[:140]})
            if row and row["kind"]=="contest":
                draw=row.get("drawAt") or draw_date(draw_page,row["endAt"])
                if not src.get("rules_url"):
                    # Follow explicitly linked, reviewed official rules only.
                    ru=src.get("draw_rules_url")
                    links={urllib.parse.urljoin(final,h).split("#")[0] for h in page.links}
                    if ru and ru in links:
                        try:
                            if ru not in rule_cache:rule_cache[ru]=get_rules(ru,set(src["hosts"]))
                            rules,rule_final=rule_cache[ru]
                            draw=draw or draw_date(rules,row["endAt"])
                            draw_page=rules
                            if draw:row["rules"]=rule_final
                        except Exception as e:
                            unavailable=temporary_error(e)
                            report.append({"source":src["name"],"status":"tirage non vérifié","reason":str(e)[:140]})
                if draw and not row.get("drawAt"):
                    row.update(draw=draw,drawAt=draw,drawApprox=bool(re.search(r"tirage au sort le ou vers le",norm(" ".join(draw_page.text)))),participation=participation_policy(draw_page,src["name"]))
                elif draw:pass
                else:
                    row=None
                    report.append({"source":src["name"],"status":"date de tirage non confirmée"})
            if row:
                row.update(lastVerifiedAt=now.isoformat(),verificationState="confirmed")
                records.append(row);outcomes[key]="confirmed"
            elif unavailable:outcomes[key]="temporary"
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
                    queue.append(dict({k:v for k,v in src.items() if k not in ("rules_url","rules_hosts","draw_rules_url","label","campaign","review","exact_url","promotion_review")},url=candidate,discover=False));n+=1
                    if n>=2:break
        except Exception as e:
            outcomes[key]="temporary" if temporary_error(e) else "invalid"
            report.append({"source":src["name"],"status":"non vérifiée","reason":str(e)[:140]})
        time.sleep(1)
    unique=deduplicate(records)
    retained=retained_contests(previous,unique,outcomes,allowed,dt.datetime.now(TZ))
    unique.extend(retained)
    report.extend({"source":r["source"],"status":"dernière validation conservée — nouvelle vérification en attente","reason":"Maximum 24 h; échéance inchangée"} for r in retained)
    approved_urls=sorted({u for r in unique for u in (r.get("url"),r.get("rules")) if u and valid_url(u)})
    feed={"version":1,"generatedAt":now.isoformat(),"sourcesChecked":len(seen),"offers":unique,"approvedUrls":approved_urls,"report":report,"discovery":list({d["url"]:d for d in discovery}.values())}
    # Audit only affects the pending counter, never which pages are scanned.
    try:
        audit=json.loads((ROOT/"lead-audit.json").read_text(encoding="utf-8"))
        if now-dt.datetime.fromisoformat(audit["checkedAt"])<dt.timedelta(days=7):
            done={x["url"] for x in audit["leads"] if x["status"] not in ("à revoir","à venir")}
            feed["discovery"]=[x for x in feed["discovery"] if x["url"] not in done]
    except (OSError,ValueError,KeyError,TypeError):pass
    path=ROOT/"feed.json";temp=path.with_suffix(".tmp");temp.write_text(json.dumps(feed,ensure_ascii=False,indent=2),encoding="utf-8");temp.replace(path)
    print(f"{len(unique)-len(retained)} offres revérifiées, {len(retained)} concours conservés temporairement, {len(seen)} pages; aucun tarif inventé.")
if __name__=="__main__":run()
