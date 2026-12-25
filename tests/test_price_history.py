import unittest
from price_history import merge, validate
class History(unittest.TestCase):
    def setUp(self):
        self.r=dict(kind='releve-public',observedDay='2026-12-24',title='Test',source='Test',type='Tout inclus',price=100,currency='CAD',unit='par personne',occupancy='double',taxStatus='inclus',url='https://example.com/',departure='2027-01-01',room='Standard',origin='YUL',duration=7,durationUnit='jours')
    def test_no_duplicates(self):
        self.assertEqual(len(merge([self.r],[self.r])),1)
    def test_changes_preserved(self):
        self.assertEqual(len(merge([self.r],[dict(self.r,price=90),dict(self.r,observedDay='2026-12-25'),dict(self.r,room='Suite')])),4)
    def test_invalid(self):
        for r in [dict(self.r,price=-1),dict(self.r,url='javascript:hi'),dict(self.r,observedDay='bad'),dict(self.r,kind='inventé'),dict(self.r,price=True)]:
            self.assertIsNone(validate(r))
if __name__=='__main__': unittest.main()
