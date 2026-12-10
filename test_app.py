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
    def test_migration(self):
        with tempfile.TemporaryDirectory() as d:
            old = app.DB
            try:
                app.DB = os.path.join(d, 'test.db')
                app.init()
                with app.db() as c:
                    p=c.execute('SELECT id FROM products').fetchone()[0]
                    c.execute('UPDATE products SET target=19900 WHERE id=?',(p,))
                    source=c.execute('SELECT id FROM sources LIMIT 1').fetchone()[0]
                    c.execute('INSERT INTO checks(source,stamp,price) VALUES (?,?,?)',(source,'test',20000))
                app.init()
                with app.db() as c:
                    self.assertEqual(c.execute('SELECT count(*) FROM sources').fetchone()[0],2)
                    self.assertEqual(c.execute('SELECT target FROM products').fetchone()[0],19900)
                    self.assertEqual(c.execute('SELECT price FROM checks').fetchone()[0],20000)
            finally: app.DB=old
    def test_denied_no_browser(self):
        from unittest.mock import patch
        from urllib.error import HTTPError
        from urllib.parse import urlsplit
        with patch.object(app,'validate',side_effect=urlsplit), patch.object(app,'fetch',side_effect=['User-agent: *\nAllow: /',HTTPError('https://example.com',403,'Forbidden',{},None)]), patch.object(app,'browser_fetch') as browser:
            with self.assertRaises(HTTPError): app.price_for('https://example.com/product')
            browser.assert_not_called()
    def test_localtime(self):
        self.assertIn('10.12.2026 10:55:05',app.localtime('2026-12-10T09:55:05+00:00'))
