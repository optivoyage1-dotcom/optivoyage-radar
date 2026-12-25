import datetime as dt, unittest
from collect import Page,make_record,TZ,deduplicate,directory_links,rule_record,draw_date,participation_policy,official_leads
NOW=dt.datetime(2026,12,24,12,tzinfo=TZ)
SRC={'name':'Source de test','kind':'contest'}
def run(s,kind='contest'):
 p=Page();p.feed(s);return make_record(p,dict(SRC,kind=kind),'https://example.test/a',NOW)
class Test(unittest.TestCase):
 def test_verified_contest(self):
  d=run('<h1>Concours : gagnez un voyage en Grèce</h1><p>Le concours se termine le 31 décembre 2026.</p>')
  self.assertIsNotNone(d);self.assertEqual(d['kind'],'contest')
 def test_generic_excluded(self):self.assertIsNone(run('<h1>Concours</h1><p>Gagnez un voyage, se termine le 31 décembre 2026.</p>'))
 def test_expired(self):self.assertIsNone(run('<h1>Concours : gagnez un voyage</h1><p>Se termine le 20 décembre 2026</p>'))
 def test_unrelated(self):self.assertIsNone(run('<h1>Concours : gagnez un téléviseur</h1><p>Se termine le 31 décembre 2026</p>'))
 def test_missing_year(self):self.assertIsNone(run('<h1>Concours : gagnez un voyage</h1><p>Se termine le 31 décembre</p>'))
 def test_ambiguous(self):self.assertIsNone(run('<h1>Concours : gagnez un voyage</h1><p>Se termine le 31 décembre 2026; se termine le 3 janvier 2027.</p>'))
 def test_future(self):self.assertIsNone(run('<h1>Concours : gagnez un voyage</h1><p>Débute le 25 décembre 2026, se termine le 31 décembre 2026.</p>'))
 def test_promo(self):self.assertIsNotNone(run('<h1>Vols en solde : 20 % de rabais</h1><p>Réservez d’ici le 28 décembre 2026.</p>','promotion'))
 def test_supraz_range(self):
  d=run('<h2>Gagnez une croisière de rêve de 10 000 $ pour 2 personnes</h2><p>Aucun achat requis. Concours valide du 1er avril 2026 au 31 mars 2027.</p>')
  self.assertIsNotNone(d);self.assertIn('2027-03-31',d['endAt']);self.assertEqual(d['entry'],'Sans achat requis')
 def test_future_range(self):self.assertIsNone(run('<h2>Gagnez une croisière de rêve</h2><p>Concours valide du 1er janvier 2027 au 31 mars 2027.</p>'))
 def test_godefroy(self):
  r=run('<h2>Concours Séjour des Fêtes</h2><p>Courez la chance de gagner un séjour de 1200 $. Date limite pour inscription le 31 décembre 2026, à 11h59.</p>')
  self.assertIsNotNone(r)
 def test_stmethode(self):
  r=run('<h2>Gagnez un séjour en chalet en famille</h2><p>Aucun achat requis. Participations acceptées jusqu’au 5 janvier 2027 à 23 h 59 (HNE).</p>')
  self.assertIsNotNone(r);self.assertIn('23:59',r['endAt'])
 def test_dedup_language(self):
  a={'source':'Vacances Air Canada','title':'Boxing Week Travel Deals','url':'https://vacations.aircanada.com/en/all-deals/boxing-week-packages','endAt':'2027-01-03'}
  b=dict(a,title='Solde des fêtes',url='https://vacations.aircanada.com/fr/toutes-les-offres/solde-des-fetes-forfaits')
  c=dict(a,title='Offre différente',url='https://vacations.aircanada.com/fr/offre-differente')
  self.assertEqual(deduplicate([a,b,c]),[b,c])
 def test_directory_candidates_not_offers(self):
  p=Page();p.feed('<a href="/concours-gagnez-un-voyage/">Voyage</a><a href="/concours-gagnez-une-tv/">TV</a><a href="https://untrusted.test/concours-gagnez-un-voyage/">Voyage</a>')
  self.assertEqual(directory_links(p,{'hosts':['directory.test']},'https://directory.test/'),['https://directory.test/concours-gagnez-un-voyage/'])
 def test_other_directory_patterns(self):
  p=Page();p.feed('<a href="/concours/gagnez-un-voyage">Voyage</a><a href="/concours/gagnez-une-tv">TV</a>')
  self.assertEqual(directory_links(p,{'hosts':['directory.test']},'https://directory.test/concours'),['https://directory.test/concours/gagnez-un-voyage'])
  p=Page();p.feed('<a href="/concours-web/36569_concours-radio-canada">Radio</a><a href="/concours-web/categories/voyages">Index</a>')
  self.assertEqual(directory_links(p,{'hosts':['directory.test']},'https://directory.test/concours-web/categories/voyages'),['https://directory.test/concours-web/36569_concours-radio-canada'])
 def test_rules_crosscheck(self):
  p=Page();p.feed("<h1>La Grèce de La Belle Excuse</h1>")
  r=Page();r.feed("<h1>La Grèce de La Belle Excuse</h1><p>Aucun achat requis. Période du concours : Le concours débute le 1er octobre 2026 et se termine le 31 janvier 2027 à 23 h 59, heure de l’Est (HE). Admissibilité. Prix : voyage pour deux en Grèce. Utilisation avant le 1er juin 2028.</p>")
  src=dict(SRC,campaign="La Grèce de La Belle Excuse",label="Concours : gagnez un voyage en Grèce")
  out=rule_record(p,r,src,"https://example.test/a","https://example.test/rules",NOW)
  self.assertIsNotNone(out);self.assertIn("23:59",out["endAt"]);self.assertEqual(out["entry"],"Sans achat requis")
  self.assertIsNone(rule_record(p,r,dict(src,campaign="autre campagne"),"https://example.test/a","https://example.test/rules",NOW))
  self.assertIsNone(rule_record(p,r,src,"https://example.test/a","https://example.test/rules",dt.datetime(2027,2,1,tzinfo=TZ)))
 def test_pdf_style_gvq(self):
  p=Page();p.feed("<h1>Gagnez 2 billets d’avion Air Canada</h1>")
  r=Page();r.text=["Concours des Fêtes - Gagnez 2 billets d'avion Air Canada! PÉRIODE DU CONCOURS Le concours débute le 8 décembre 2026 et se termine le 31 décembre 2026 à 23h59, heure avancée de l’Est. ADMISSIBILITÉ. Aucun achat n’est requis. Prix : deux billets d’avion."]
  src=dict(SRC,campaign="Gagnez 2 billets d'avion Air Canada",label="Concours : gagnez 2 billets d’avion Air Canada")
  out=rule_record(p,r,src,"https://example.test/a","https://example.test/rules.pdf",NOW)
  self.assertIsNotNone(out);self.assertIn("23:59",out["endAt"])
 def test_draw_date(self):
  for sentence in ("Tirage le 31 mars 2027","Le tirage aura lieu le 31 mars 2027","Le 31 mars 2027, à 15 h HE, un (1) tirage au sort sera effectué","La personne gagnante sera pigée le mercredi 31 mars 2027"):
   p=Page();p.text=[sentence];self.assertEqual(draw_date(p,"2027-03-30T00:00:00-04:00"),"2027-03-31")
  p=Page();p.text=["Tirage le 31 mars 2027 et tirage le 1er avril 2027"];self.assertIsNone(draw_date(p,"2027-03-30T00:00:00-04:00"))
  p.text=["Le gagnant doit voyager avant le 31 mars 2027"];self.assertIsNone(draw_date(p,"2027-03-30T00:00:00-04:00"))
 def test_participation_frequency(self):
  tests=[("Limite d'un (1) bulletin de participation électronique par personne, par jour.","","daily"),("Une (1) participation par personne est permise pendant toute la durée du Concours.","","once"),("Les participations sont limitées à une participation par personne.","","once"),("Limite d'inscription : une inscription par personne par adresse de courriel valide pour toute la durée du concours.","","once"),("Limite d’une (1) participation par formulaire de participation par personne, pour un maximum de 7 participations.","Groupe Voyages Québec","forms"),("Une seule participation sans achat est permise par personne pendant toute la durée du concours.","Pièces d’auto Supra-Z","conditional"),("Une participation par personne par semaine.","","weekly"),("Dix chances de gagner!","","unknown")]
  for phrase,source,mode in tests:
   p=Page();p.text=[phrase]
   self.assertEqual(participation_policy(p,source)["mode"],mode,phrase)
 def test_conflicting_frequency(self):
  p=Page();p.text=["Une participation par personne par jour. Une participation par personne est permise pendant toute la durée du concours."]
  self.assertEqual(participation_policy(p)["mode"],"unknown")
 def test_timed_period_and_daily(self):
  p=Page();p.text=["Fuze et Peace Tea"]
  r=Page();r.text=["Peace Tea. Période du concours : Le Concours commence à 10 h 30, heure de l’Est (« HE »), le 2 novembre 2026 et se termine à 23 h 59, HE, le 2 janvier 2027. Comment participer : Une limite d’une (1) seule participation par participant et par jour s’applique. Prix : voyage. Tirage au sort le ou vers le 5 janvier 2027."]
  src=dict(SRC,campaign="Peace Tea",label="Concours : gagnez un voyage")
  row=rule_record(p,r,src,"https://example.test/a","https://example.test/rules",NOW)
  self.assertIsNotNone(row);self.assertEqual(draw_date(r,row["endAt"]),"2027-01-05")
  self.assertEqual(participation_policy(r)["mode"],"daily")
 def test_nontourism_and_qc_exclusion(self):
  row=run("<h1>Concours de voyage d'une valeur de 5 000$</h1><p>Période du concours : du 1 janvier 2026 au 31 décembre 2026. Tirage au sort : le 15 janvier 2027.</p>")
  self.assertIsNotNone(row)
  self.assertIsNone(run("<h1>Concours : gagnez un voyage</h1><p>Se termine le 31 décembre 2026. Residents of Quebec are not eligible.</p>"))
 def test_official_leads(self):
  p=Page();p.feed('<a href="https://brand.test/contest-new/">OK</a><a href="https://brand.test.evil.test/contest-new/">NO</a><a href="https://brand.test:444/contest-new/">NO</a>')
  src=dict(SRC,hosts=["brand.test"],rules_url="https://brand.test/old",campaign="old")
  result=official_leads(p,"https://directory.test/",[src])
  self.assertEqual(len(result),1);self.assertNotIn("rules_url",result[0])
 def test_english_directory(self):
  p=Page();p.feed('<a href="/win-a-trip-to-paris/?tracking=1">OK</a><a href="/win-a-tv/">NO</a>')
  self.assertEqual(directory_links(p,{"hosts":["directory.test"]},"https://directory.test/"),["https://directory.test/win-a-trip-to-paris/"])
 def test_linked_campaign_name_in_image(self):
  p=Page();p.feed('<h1>Concours des thés de la saison</h1><a href="/rules">Règlement</a>')
  r=Page();r.feed("<h1>Peace Tea</h1><p>Période du concours : le concours débute le 1er novembre 2026 et se termine le 2 janvier 2027. Comment participer : Prix : voyage.</p>")
  src=dict(SRC,campaign="Peace Tea",label="Concours : gagnez un voyage")
  self.assertIsNotNone(rule_record(p,r,src,"https://example.test/a","https://example.test/rules",NOW))
  self.assertIsNone(rule_record(p,r,src,"https://example.test/a","https://example.test/other",NOW))
 def test_mia_duration(self):
  p=Page();p.text=["Grèce"]
  r=Page();r.text=["Grèce. Durée du concours : Le concours débute le 1er novembre 2026 à 0 h 00 min 01 s (HE) et se termine le 31 décembre 2026 à 23 h 59 min 59 s (HE). Admissibilité. Sans achat : remplir formulaire. Limite d’une (1) participation par personne selon ce mode. Prix : crédit voyage. Tirage du grand prix : la personne gagnante du grand prix sera tirée au sort parmi les finalistes et dévoilée lors d’un événement en direct le 7 janvier 2027."]
  src=dict(SRC,campaign="Grèce",label="Concours : gagnez un voyage en Grèce")
  row=rule_record(p,r,src,"https://example.test/a","https://example.test/rules",NOW)
  self.assertIsNotNone(row);self.assertIn("23:59",row["endAt"]);self.assertEqual(draw_date(r,row["endAt"]),"2027-01-07");self.assertEqual(participation_policy(r)["mode"],"conditional")
if __name__=='__main__':unittest.main()

class ReviewedCampaignTests(unittest.TestCase):
 def setUp(self):
  self.page=Page();self.page.text=["Escapade exemple"]
  self.rules=Page();self.rules.text=["Escapade exemple. Résidents du Québec. Aucun achat requis. Prix : séjour de deux nuits. Début le 1 décembre 2026. Fin le 31 décembre 2026 à 23 h 59. Tirage vers le 5 janvier 2027. Une participation par personne."]
  self.src=dict(SRC,campaign="Escapade exemple",label="Concours voyage exemple",review={
   "required":[r"residents du quebec",r"aucun achat requis",r"prix : sejour"],
   "start":r"debut le {DATE}","end":r"fin le {DATE}","draw":r"tirage vers le {DATE}",
   "time_confirmed":r"fin le {DATE} a 23 h 59","approx":r"tirage vers le","once":r"une participation par personne"})
 def row(self):
  return rule_record(self.page,self.rules,self.src,"https://example.test/contest","https://example.test/rules",NOW)
 def test_reviewed_success(self):
  r=self.row();self.assertIsNotNone(r);self.assertEqual(r["drawAt"],"2027-01-05");self.assertTrue(r["drawApprox"]);self.assertEqual(r["participation"]["mode"],"once")
 def test_reviewed_removed_when_rule_changes(self):
  for original,replacement in [("Aucun achat requis.",""),("Tirage vers le 5 janvier 2027.",""),("31 décembre 2026","23 décembre 2026")]:
   old=self.rules.text[0];self.rules.text[0]=old.replace(original,replacement);self.assertIsNone(self.row());self.rules.text[0]=old
 def test_reviewed_unrelated_page(self):
  self.page.text=["Other campaign"];self.assertIsNone(self.row())
 def test_index_and_comment_pages_ignored(self):
  p=Page();p.feed('<a href="/win-vacation-trips/">Index</a><a href="/win-vacation-trips/page/2/">Page</a><a href="/win-trip/comment-page-1/">Comment</a>')
  self.assertEqual(directory_links(p,{"hosts":["example.test"]},"https://example.test"),[])

class RetentionTests(unittest.TestCase):
 def setUp(self):
  from collect import contest_key
  self.old={"kind":"contest","source":"Test","title":"Concours séjour","url":"https://example.test/contest","rules":"https://example.test/rules","verified":"2026-12-24 10:00 HE","startAt":"2026-12-24T10:00:00-05:00","endAt":"2026-12-31T23:59:00-05:00","drawAt":"2027-01-05"}
  self.k=contest_key(self.old)
 def retained(self,state="temporary",now=NOW,allowed=True,fresh=None):
  from collect import retained_contests
  return retained_contests([self.old],fresh or [],{self.k:state} if state else {},{self.k} if allowed else set(),now)
 def test_transient_failure_retains_without_refresh(self):
  r=self.retained()[0];self.assertEqual(r["verificationState"],"recheck_pending");self.assertEqual(r["verified"],self.old["verified"]);self.assertEqual(r["endAt"],self.old["endAt"]);self.assertEqual(r["retainUntil"],"2026-12-25T10:00:00-05:00")
 def test_unattempted_prior_source_retains(self):
  self.assertEqual(len(self.retained(None)),1)
 def test_authoritative_negative_or_removed_source_drops(self):
  self.assertEqual(self.retained("invalid"),[]);self.assertEqual(self.retained(allowed=False),[])
 def test_retention_never_renews_or_survives_expiry(self):
  self.old=self.retained()[0];self.assertEqual(self.retained(now=dt.datetime(2026,12,25,10,tzinfo=TZ)),[])
  self.old=dict(self.old,endAt="2026-12-24T11:00:00-05:00");self.assertEqual(self.retained(),[])
 def test_fresh_result_wins_and_new_result_stays(self):
  from collect import retained_contests
  fresh=[dict(self.old,drawAt="2027-01-06"),dict(self.old,source="New",url="https://new.test/contest")]
  self.assertEqual(retained_contests([self.old],fresh,{self.k:"temporary"},{self.k},NOW),[])
  self.assertEqual(len(fresh),2)
 def test_http_404_is_not_a_temporary_error(self):
  import urllib.error
  from collect import temporary_error
  def error(code):return urllib.error.HTTPError(self.old["url"],code,"",None,None)
  self.assertFalse(temporary_error(error(404)));self.assertTrue(temporary_error(error(503)))

class MultiDrawTests(unittest.TestCase):
 def test_two_draws_one_campaign(self):
  p=Page();p.text=["Escapade test. Résidents du Québec. Aucun achat requis. Prix : séjour. Début le 1 décembre 2026. Fin le 31 mars 2027 à 23 h 59. Tirage intermédiaire le 25 january, 2027. Tirage final le 1 avril 2027. Une participation par personne."]
  src=dict(SRC,campaign="Escapade test",label="Concours séjour",review={"required":["residents du quebec","aucun achat requis","prix : sejour"],"start":"debut le {DATE}","end":"fin le {DATE}","draw":"tirage final le {DATE}","first":"tirage intermediaire le {DATE}","extra_draws":["first"],"time_confirmed":"fin le {DATE} a 23 h 59","once":"une participation par personne"})
  url="https://example.test/rules"
  r=rule_record(p,p,src,url,url,NOW)
  self.assertEqual(r["drawDates"],["2027-01-25","2027-04-01"]);self.assertEqual(r["drawAt"],"2027-04-01");self.assertEqual(r["participation"]["mode"],"once")
  p.text[0]=p.text[0].replace("Tirage intermédiaire le 25 january, 2027.","")
  self.assertIsNone(rule_record(p,p,src,url,url,NOW))

class PromotionWatchTests(unittest.TestCase):
 def test_reviewed_booking_window(self):
  from collect import reviewed_promotion
  src=dict(SRC,kind='promotion',promotion_review={'title':'Vols en solde','description':'Rabais vérifié','required':[r'20 % de rabais'],'booking':r'reservation du {DATE} au {DATE}'})
  p=Page();p.feed('<h1>Vols : 20 % de rabais</h1><p>Réservation du 20 décembre 2026 au 31 décembre 2026.</p>')
  self.assertIsNotNone(reviewed_promotion(p,src,'https://example.test/a',NOW))
  self.assertIsNone(reviewed_promotion(p,src,'https://example.test/a',dt.datetime(2027,1,1,tzinfo=TZ)))
  self.assertIsNone(reviewed_promotion(p,src,'https://example.test/a',dt.datetime(2026,12,19,tzinfo=TZ)))
 def test_strict_requires_booking(self):
  from collect import strict_promotion
  p=Page();p.feed('<h1>Vols en solde : 20 % de rabais</h1><p>Voyagez le 31 décembre 2026.</p>')
  self.assertIsNone(strict_promotion(p,SRC,'https://example.test/a',NOW))
 def test_rotation_covers_sources(self):
  from collect import rotating_promotion_sources
  src=[dict(watch=True,id=i) for i in range(39)]
  seen={x['id'] for h in (6,10,14,18,22) for x in rotating_promotion_sources(src,NOW.replace(hour=h))}
  self.assertEqual(seen,set(range(39)))
 def test_links_restrict_hosts(self):
  from collect import promo_links
  p=Page();p.feed('<a href="/offers/boxing-week">Offre</a><a href="https://outside.test/offers/boxing">Autre</a>')
  self.assertEqual(promo_links(p,{'hosts':['example.test']},'https://example.test/offers'),['https://example.test/offers/boxing-week'])
