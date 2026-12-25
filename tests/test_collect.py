import datetime as dt, unittest
from collect import Page,make_record,TZ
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
if __name__=='__main__':unittest.main()
