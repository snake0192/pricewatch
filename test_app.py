import tempfile, unittest, os
import app
class TestPriceWatch(unittest.TestCase):
    def test_dashboard(self):
        with tempfile.TemporaryDirectory() as d:
            old = app.DB
            try:
                app.DB = os.path.join(d, 'test.db')
                app.init()
                c = app.app.test_client()
                self.assertIn('Garmin'.encode(), c.get('/').data)
                self.assertEqual(c.post('/action', data={'action':'add','name':'Test','target':'12.34'}).status_code,302)
                self.assertIn(b'Test',c.get('/').data)
            finally: app.DB = old
    def test_price(self):
        self.assertEqual(app.extract('<script type="application/ld+json">{"@type":"Product","offers":{"@type":"Offer","priceCurrency":"EUR","price":"199.99","availability":"https://schema.org/InStock"}}</script>'),19999)
    def test_no_price(self):
        with self.assertRaises(ValueError): app.extract('<html></html>')
