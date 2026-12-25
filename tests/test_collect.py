import datetime as dt, unittest
from collect import Page,make_record,TZ,deduplicate,directory_links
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
if __name__=='__main__':unittest.main()
