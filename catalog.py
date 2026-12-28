"""Public channel 1 of Harmonia. No cookies, keys, order forms or account data.

VTEX Legacy Search API, ProductSearchFilteredandOrdered. A failed or incomplete
read raises CatalogError so Pages can keep the last successful publication.
"""
import json
import math
import re
import time
from html.parser import HTMLParser
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

HOSTS = ('harmoniaromas.vtexcommercestable.com.br', 'harmoniaromas.myvtex.com')
SEARCH = '/api/catalog_system/pub/products/search'
BATCH, LIMIT = 50, 2500
CDNS = {'harmoniaromas.vteximg.com.br', 'harmoniaromas.vtexassets.com'}


class CatalogError(RuntimeError):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # A public API returning a login page must not replace an existing build.
        return None


def _get(host, path, params):
    url = 'https://' + host + path + '?' + urlencode(params)
    req = Request(url, headers={'Accept': 'application/json', 'User-Agent': 'HarmoniaPreview/1.0'})
    opener = build_opener(NoRedirect())
    for attempt in range(4):
        delay = 2 ** attempt
        try:
            with opener.open(req, timeout=25) as response:
                raw = response.read(32 * 1024 * 1024 + 1)
                if len(raw) > 32 * 1024 * 1024:
                    raise CatalogError('Página de catálogo excessivamente grande')
                items = json.loads(raw)
                if not isinstance(items, list):
                    raise CatalogError('Resposta VTEX fora do formato esperado')
                return items, response.headers
        except HTTPError as exc:
            reason = 'HTTP ' + str(exc.code)
            if exc.code not in (408, 429, 500, 502, 503, 504):
                raise CatalogError(reason) from exc
            retry = exc.headers.get('Retry-After', '')
            if retry.isdigit():
                delay = max(delay, min(60, int(retry)))
        except (HTTPException, OSError, UnicodeError, ValueError) as exc:
            reason = type(exc).__name__
        if attempt < 3:
            time.sleep(delay)
    raise CatalogError('Falha na leitura da API VTEX, ' + reason)


def _total(headers):
    for key in ('resources', 'content-range', 'x-vtex-resources'):
        match = re.search(r'/\s*(\d+)\s*$', headers.get(key, ''))
        if match:
            return int(match[1])
    return None


def _list(value):
    return value if isinstance(value, list) else []


def _identifier(value):
    if not re.fullmatch(r'[1-9][0-9]{0,18}', str(value)):
        raise CatalogError('Identificador VTEX inválido')
    return str(value)


def _pages(host, order='', category='', children=None):
    """Use the API default (descending product ID) and inclusive page bounds."""
    entries, total = {}, None
    for offset in range(0, LIMIT, BATCH):
        params = {'sc': '1', '_from': offset, '_to': offset + BATCH - 1}
        if category:
            params['fq'] = 'C:' + category
        if order:
            params['O'] = order
        items, headers = _get(host, SEARCH, params)
        declared = _total(headers)
        if declared is not None:
            if total is not None and declared != total:
                raise CatalogError('Catálogo mudou durante a leitura')
            total = declared
        if total is not None and total > LIMIT:
            break
        if len(items) > BATCH:
            raise CatalogError('Paginação VTEX ignorada')
        for item in items:
            if not isinstance(item, dict):
                raise CatalogError('Produto inválido na busca')
            pid = _identifier(item.get('productId'))
            if pid in entries:
                raise CatalogError('Páginas sobrepostas na busca')
            entries[pid] = item
        if len(items) < BATCH or len(entries) == total:
            if total is not None and len(entries) != total:
                raise CatalogError(f'Catálogo parcial ({len(entries)}/{total})')
            if total is None and items:
                # A proxy can cap the response size and drop Resources. Probe
                # the first missing row before treating a short page as final.
                params.update(_from=len(entries), _to=len(entries))
                more, last_headers = _get(host, SEARCH, params)
                if more or _total(last_headers) not in (None, len(entries)):
                    raise CatalogError('Página curta sem confirmação do fim do catálogo')
            return entries
    # Legacy Search only serves 2,500 records per query. Reconcile each
    # department before publishing. A product may appear in multiple paths.
    if children is None:
        children, _ = _get(host, '/api/catalog_system/pub/category/tree/5', {})
    if not children:
        raise CatalogError('Limite da API sem categorias para subdivisão')
    for child in children:
        path = (category or '/') + _identifier(child.get('id')) + '/'
        entries.update(_pages(host, order, path, _list(child.get('children'))))
    if total is None or len(entries) != total:
        raise CatalogError(f'Falha de reconciliação das categorias ({len(entries)}/{total})')
    return entries


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style', 'noscript', 'iframe', 'object', 'template'):
            self.skip += 1
        elif not self.skip and tag in ('br', 'p', 'li', 'div', 'tr', 'h1', 'h2', 'h3', 'h4'):
            self.parts.append('\n')

    def handle_endtag(self, tag):
        if tag in ('script', 'style', 'noscript', 'iframe', 'object', 'template'):
            self.skip = max(0, self.skip - 1)
        if not self.skip and tag in ('p', 'li', 'div', 'tr', 'h1', 'h2', 'h3', 'h4'):
            self.parts.append('\n')

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def _plain(value):
    parser = _Text()
    parser.feed(str(value or '')[:120000])
    parser.close()
    lines = [' '.join(line.split()) for line in ''.join(parser.parts).splitlines()]
    return '\n\n'.join(line for line in lines if line)


def _label(value):
    return ' '.join(_plain(value).split())[:350]


def _image(value):
    if not isinstance(value, str) or re.search(r'[\x00-\x1f\\<>"\x7f]', value):
        return ''
    try:
        url = urlsplit(value)
    except ValueError:
        return ''
    if url.scheme not in ('http', 'https') or url.netloc.lower() not in CDNS:
        return ''
    if not re.match(r'^/arquivos/ids/\d+', url.path) or '..' in url.path.split('/'):
        return ''
    return url._replace(scheme='https', fragment='').geturl()


def _positive(value):
    return (type(value) in (int, float) and math.isfinite(value) and value > 0)


def _payment_options(offer, price):
    """Only explicit interest-free options for the same seller and one SKU."""
    pix, card = None, None
    for row in _list(offer.get("Installments")):
        if not isinstance(row, dict) or row.get('InterestRate') != 0:
            continue
        count, value = row.get('NumberOfInstallments'), row.get('Value')
        total = row.get('TotalValuePlusInterestRate')
        if type(count) is not int or not 1 <= count <= 48 or not _positive(value) or not _positive(total):
            continue
        if abs(value * count - total) > count * .01 + 1e-6:
            continue
        name = str(row.get('PaymentSystemName') or '').lower().strip()
        group = str(row.get('PaymentSystemGroupName') or '').lower()
        if (name == 'pix' or group == 'pix') and count == 1 and total <= price:
            pix = value
        elif group in ('creditcardpaymentgroup','creditcard') or name in ('visa','mastercard','amex','elo','hipercard'):
            if abs(total - price) < .005 and (not card or count > card['count']):
                card = dict(count=count, value=value)
    return dict(pix=pix, card=card)


def _sale(item):
    # Keep the channel's default seller when available. Never combine a
    # seller's price with another seller's inventory or checkout identifier.
    sellers = sorted(_list(item.get('sellers')), key=lambda s: s.get('sellerDefault') is not True)
    for seller in sellers:
        sid = str(seller.get('sellerId') or '')
        offer = seller.get('commertialOffer') or {}
        price, stock = offer.get('Price'), offer.get('AvailableQuantity')
        if (not re.fullmatch(r'[a-zA-Z0-9_.-]{1,100}', sid)
                or offer.get('IsAvailable') is not True
                or not _positive(stock) or stock < 1 or not _positive(price)):
            continue
        listed = offer.get('ListPrice')
        return dict(seller=sid, price=price, qty=min(99, int(stock)), available=True,
                    payments=_payment_options(offer, price), listPrice=listed if _positive(listed) and listed > price else price)
    return None


def _requires(item):
    for attachment in _list(item.get('attachments')) + _list(item.get('Attachments')):
        if isinstance(attachment, dict) and any(
            str(attachment.get(k)).lower() in ('true', '1')
            for k in ('required', 'isRequired', 'Required', 'IsRequired')
        ):
            return True
    return False


def _values(obj, key):
    data = obj.get(key)
    return [t for t in map(_label, data if isinstance(data, list) else [data]) if t]


def _sku_ref(item):
    for row in _list(item.get('referenceId')):
        if isinstance(row, dict) and str(row.get('Key')).lower() in ('refid', 'referenceid'):
            return _label(row.get('Value'))
    return ''


def normalize_product(raw):
    pid, name = _identifier(raw.get('productId')), _label(raw.get('productName'))
    slug = str(raw.get('linkText') or '').strip().strip('/')
    if not name or not slug or slug in ('.', '..') or re.search(r'[/\\?#\x00-\x1f]', slug):
        raise CatalogError(f'Nome ou URL inválida no produto {pid}')
    slug = quote(slug, safe='-._~')
    items = _list(raw.get('items'))
    if not items:
        raise CatalogError(f'Produto {pid} sem dados de SKU')
    offers, unavailable, gallery, seen = [], [], [], set()
    required = _requires(raw)
    for item in items:
        sku = _identifier(item.get('itemId'))
        if sku in seen:
            raise CatalogError(f'SKU repetido no produto {pid}')
        seen.add(sku)
        variations = [' / '.join(_values(item, key)) for key in _list(item.get('variations'))
                      if isinstance(key, str)]
        label = ' · '.join(filter(None, variations)) or _label(item.get('name'))
        if not label or label.casefold() == name.casefold():
            label = 'Unidade' if len(items) == 1 else _sku_ref(item) or 'SKU ' + sku
        images = list(dict.fromkeys(img for row in _list(item.get('images'))
                                    if isinstance(row, dict) and (img := _image(row.get('imageUrl')))))
        gallery.extend(images)
        sale = _sale(item)
        if not sale:
            unavailable.append(dict(sku=sku, label=label))
            continue
        native = slug if slug.endswith('-' + sku) else slug + '-' + sku
        offers.append(dict(**sale, sku=sku, label=label, ref=_sku_ref(item),
                           img=images[0] if images else '', images=images,
                           vtexUrl='https://harmoniaromas.vtex.app/' + native + '/p',
                           requiresConfiguration=required or _requires(item)))
    # Distinct SKUs can share a trade name. Keep them selectable by reference.
    labels = [o['label'].casefold() for o in offers]
    for offer in offers:
        if labels.count(offer['label'].casefold()) > 1:
            offer['label'] += ' · SKU ' + offer['sku']
    offers.sort(key=lambda o: o['price'])
    first = offers[0] if offers else {}
    images = list(dict.fromkeys(first.get('images', []) + gallery))
    specs = {key: _values(raw, key) for key in _list(raw.get('allSpecifications'))
             if isinstance(key, str) and 0 < len(key) < 120 and key not in
             ('__proto__', 'constructor', 'prototype')}
    return dict(
        id=pid, url='https://www.harmoniaromas.com.br/' + slug,
        vtexUrl=first.get('vtexUrl', 'https://harmoniaromas.vtex.app/' + slug + '/p'),
        vtex=True, name=name, sku=_label(raw.get('productReference')) or _sku_ref(items[0])
        or _label(raw.get('productReferenceCode')) or pid, price=first.get('price', 0),
        img=images[0] if images else '', images=images, offers=offers, unavailable=unavailable,
        brand=_label(raw.get('brand')), description=_plain(raw.get('description')),
        cats=[], categoryPaths=[_label(path) for path in _list(raw.get('categories')) if path],
        specs=specs, requiresConfiguration=required or any(o['requiresConfiguration'] for o in offers)
    )


def fetch_catalog():
    failures = []
    for host, order in [(HOSTS[0], ''), (HOSTS[1], ''), (HOSTS[0], 'OrderByNameASC')]:
        try:
            records = _pages(host, order)
            products = [normalize_product(raw) for raw in records.values()]
            if len({p['url'].casefold() for p in products}) != len(products):
                raise CatalogError('URLs de produto duplicadas')
            live = [p for p in products if p['offers']]
            if not live or not any(p['img'] for p in live):
                raise CatalogError('Catálogo sem ofertas ou imagens válidas')
            print(f'VTEX {host} sc=1 | {len(products)} produtos | {len(live)} com oferta | '
                  f'{sum(len(p["offers"]) for p in live)} SKUs disponíveis')
            return products
        except CatalogError as exc:
            failures.append(f'{host} {order} {exc}')
    raise CatalogError(' | '.join(failures))
