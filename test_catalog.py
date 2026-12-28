"""Run with python3 -B -m unittest discover -s integration."""
import unittest
from unittest.mock import patch

import catalog

CDN = 'https://harmoniaromas.vtexassets.com/arquivos/ids/100101/kit.jpg?v=1'


def seller(key='1', default=True, price=12.50, stock=4, active=True):
    return dict(sellerId=key, sellerDefault=default, commertialOffer=dict(
        Price=price, ListPrice=19, AvailableQuantity=stock, IsAvailable=active,
        Installments=[{'Value': 999}], teasers=['not public here']
    ))


def sku(key, label='20 ml', **kwargs):
    return dict(itemId=str(key), name='Essência', variations=['Volume'], Volume=[label],
                images=[dict(imageUrl=CDN)], sellers=[seller(**kwargs)],
                referenceId=[dict(Key='RefId', Value='REF-' + str(key))])


def record(*items):
    return dict(productId='60', productName='Essência', linkText='essencia',
                productReference='REF', brand='Harmonia', categories=['/Essências/'],
                allSpecifications=['Família olfativa'], description='<p>Floral&nbsp;fresco</p><script>bad()</script>',
                items=list(items), **{'Família olfativa': ['Floral']})


class Normalize(unittest.TestCase):
    def test_distinct_skus_with_identical_labels(self):
        p = catalog.normalize_product(record(sku(14), sku(15)))
        self.assertEqual([o['label'] for o in p['offers']], ['20 ml · SKU 14', '20 ml · SKU 15'])

    def test_offer_binding(self):
        item = sku(42)
        item['sellers'] = [seller('other', False, 4, 88), seller('1', True, 15, 3)]
        p = catalog.normalize_product(record(item, sku(43, '10 ml', price=10)))
        self.assertEqual([o['sku'] for o in p['offers']], ['43', '42'])
        self.assertEqual(p['price'], 10)
        o = p['offers'][1]
        self.assertEqual((o['seller'], o['price'], o['listPrice'], o['qty']), ('1', 15, 19, 3))
        self.assertEqual(o['label'], '20 ml')
        self.assertEqual(o['ref'], 'REF-42')
        self.assertEqual(o['vtexUrl'], 'https://harmoniaromas.vtex.app/essencia-42/p')
        self.assertNotIn('Installments', o)
        self.assertEqual(p['specs'], {'Família olfativa': ['Floral']})
        self.assertEqual(p['description'], 'Floral fresco')
        self.assertEqual(p['images'], [CDN])

    def test_never_sell_missing_or_bad_offers(self):
        p = catalog.normalize_product(record(sku(1, stock=0), sku(2, active=False), sku(3, price=0),
                                             sku(4, price=float('nan')), sku(5, stock=None)))
        self.assertEqual((p['price'], p['offers'], len(p['unavailable'])), (0, [], 5))

    def test_required_and_url(self):
        item = sku(17, stock=100000)
        item['attachments'] = [dict(isRequired=True)]
        raw = record(item)
        raw['linkText'] = 'kit-17'
        p = catalog.normalize_product(raw)
        self.assertTrue(p['requiresConfiguration'])
        self.assertTrue(p['offers'][0]['requiresConfiguration'])
        self.assertEqual(p['offers'][0]['qty'], 99)
        self.assertEqual(p['vtexUrl'], 'https://harmoniaromas.vtex.app/kit-17/p')

    def test_images(self):
        self.assertEqual(catalog._image(CDN.replace('https:', 'http:')), CDN)
        for bad in (CDN.replace('.com/', '.com.attacker.net/'), 'javascript:alert(1)',
                    CDN.replace('https://', 'https://admin@'), CDN.replace('ids/100101', 'ids/100/..')):
            self.assertFalse(catalog._image(bad))

    def test_invalid_product(self):
        for raw in (record(), record(sku(1), sku(1)), {**record(sku(1)), 'linkText': '../checkout'}):
            with self.assertRaises(catalog.CatalogError):
                catalog.normalize_product(raw)


class Paging(unittest.TestCase):
    @patch('catalog._get')
    def test_short_page_without_totals(self, read):
        read.side_effect = [([dict(productId=1)], {}), ([dict(productId=2)], {})]
        with self.assertRaises(catalog.CatalogError):
            catalog._pages('host')
        read.side_effect = [([dict(productId=1)], {}), ([], {})]
        self.assertEqual(len(catalog._pages('host')), 1)

    @patch('catalog.time.sleep')
    @patch('catalog.build_opener')
    def test_retry_throttling(self, opener, sleep):
        rate_limit = catalog.HTTPError('https://example.com/', 429, 'limit', {'Retry-After': '5'}, None)
        opener.return_value.open.side_effect = [rate_limit, OSError(), OSError(), OSError()]
        with self.assertRaises(catalog.CatalogError):
            catalog._get(catalog.HOSTS[0], catalog.SEARCH, {})
        self.assertEqual(opener.return_value.open.call_count, 4)
        self.assertEqual([c.args[0] for c in sleep.call_args_list], [5, 2, 4])

    @patch('catalog._get')
    def test_inclusive_paging(self, read):
        read.side_effect = [([dict(productId=i) for i in range(1, 51)], {'resources': '0-49/51'}),
                            ([dict(productId=51)], {'content-range': 'resources 50-50/51'})]
        self.assertEqual(len(catalog._pages('host')), 51)
        params = [c.args[-1] for c in read.call_args_list]
        self.assertEqual(params, [dict(_from=0, _to=49, sc='1'), dict(_from=50, _to=99, sc='1')])

    @patch('catalog._get')
    @patch('catalog.BATCH', 2)
    def test_reject_truncation_and_duplicates(self, read):
        page = [dict(productId=1), dict(productId=2)]
        for result in (([], {'resources': '2-2/3'}), ([page[0]], {}), ([dict(productId=3)], {'resources': '2-2/4'})):
            read.side_effect = [(page, {'resources': '0-1/3'}), result]
            with self.assertRaises(catalog.CatalogError):
                catalog._pages('host')

    @patch('catalog._get')
    @patch('catalog.LIMIT', 2)
    @patch('catalog.BATCH', 2)
    def test_category_partition(self, read):
        page = [dict(productId=1), dict(productId=2)]
        read.side_effect = [(page, {'resources': '0-1/3'}),
                            ([dict(id=21), dict(id=22)], {}),
                            (page, {'resources': '0-1/2'}),
                            ([page[0], dict(productId=3)], {'resources': '0-1/2'})]
        self.assertEqual(len(catalog._pages('host')), 3)
        self.assertEqual([c.args[-1]['fq'] for c in read.call_args_list[-2:]], ['C:/21/', 'C:/22/'])

    @patch('catalog._pages')
    def test_fallback(self, pages):
        pages.side_effect = [catalog.CatalogError('HTTP 503'), {'60': record(sku(42))}]
        self.assertEqual(catalog.fetch_catalog()[0]['id'], '60')
        self.assertEqual(pages.call_args.args[0], 'harmoniaromas.myvtex.com')



class Payments(unittest.TestCase):
    def test_payment_conditions(self):
        self.assertEqual(catalog._payment_options({},100),dict(pix=None,card=None))
        valid=dict(PaymentSystemName='Pix', InterestRate=0, NumberOfInstallments=1,Value=98,TotalValuePlusInterestRate=98)
        visa=dict(valid,PaymentSystemName='Visa',Value=50,NumberOfInstallments=2,TotalValuePlusInterestRate=100)
        self.assertEqual(catalog._payment_options({'Installments':[valid,visa]},100),dict(pix=98,card=dict(count=2,value=50)))
        for mistaken in (dict(valid,InterestRate=1),dict(valid,Value=101),dict(visa,TotalValuePlusInterestRate=92),dict(visa,PaymentSystemName="Boleto")):
            self.assertEqual(catalog._payment_options({'Installments':[mistaken]},100),dict(pix=None,card=None))

if __name__=='__main__':
    unittest.main()
