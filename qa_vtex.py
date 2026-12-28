"""Smoke-test the generated GitHub Pages build, never submit or open checkout."""
import functools
import http.server
import json
import re
import sys
import threading
from pathlib import Path
from urllib.parse import quote, parse_qs, urlsplit
from urllib.request import urlopen
from playwright.sync_api import sync_playwright
from build_vtex import SOURCE, key


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args): pass


def qa(page, url, products, width, folder):
    errors=[]
    page.on('pageerror',lambda exc: (errors.append(str(exc)),print('JS error',str(exc)[:450],(exc.stack or '')[:650])))
    page.set_default_timeout(12000)
    def visit(path, target):
        page.goto(url+'?qa='+str(hash(path))+path,wait_until='domcontentloaded')
        page.locator(target).first.wait_for(state='attached')
        assert not errors,errors
        print(width, path[:130] or '/', target, 'OK')
    # The local test server has a different origin from Pages. No credentials.
    visit('', '#home-merch .retail-card')
    assert page.locator('header a[href*="harmonia-prime"]').count(), 'Entrada do Prime ausente'
    assert page.locator('.retail-card .ha-details').count(), 'Ação secundária ausente'
    assert page.locator('.ha-recipe-guide .ha-download').count(), 'Guia de receitas ausente'
    if width==1440:
        # First paint uses the same VTEX offers, without any stale prices from the ZIP.
        home=folder/'index.html'
        output=home.read_text()
        markup=page.locator('main').inner_html()
        assert 'data-retail-id' in markup and '381962542' not in markup
        output=re.sub(r'(<main\b[^>]*>).*?(</main>)',lambda m:m[1]+markup+m[2],output,count=1,flags=re.S)
        home.write_text(output)
        assert 'data-retail-id' in urlopen(url).read().decode().split('id="source"')[0]
        print('HTML inicial da home com ofertas VTEX confirmado')
    tabs=page.locator('[data-home-shelf]')
    for i in range(tabs.count()):
        tabs.nth(i).click()
        assert page.locator('#home-merch .retail-card').count()>0
    assert not page.locator('main a[href=""]').count(), 'Link da home sem destino'
    assert page.locator('[data-retail-buy]').count()>0
    print('Home',width,'abas',tabs.count(),'kits',page.locator('#home-kit-track article').count())
    assert page.locator('body').evaluate('e=>e.scrollWidth<=innerWidth+3'), 'Largura da home'
    visit('#/catalogo','.catalog-room .retail-card')
    visit('#/busca?q=essencia','.catalog-room .retail-card')
    visit('#/busca?q=zzz_inexistente_2312','.catalog-room')
    assert page.locator('.catalog-room .retail-card').count()==0
    visit('#/monte-seu-kit','.kit-room')
    assert page.locator('.kit-room [data-scent]').count()>0
    visit('#/kit-look','main h1')
    visit('#/departamento/essencias','.catalog-room .retail-card')
    live=[p for p in products if p['offers'] and not p['requiresConfiguration']]
    sample=next((p for p in live if len(p['offers'])>1 and p['img']),live[0])
    control=next((p for p in live if any(o['sku']=='400' for o in p['offers'])),None)
    if control:
        visit('#/produto/'+quote(key(control),safe='')+'?sku=400','#detail-price strong')
        print('Kit 400',page.locator('#detail-price').inner_text()[:150])
    soldout=next((p for p in products if not p['offers']),None)
    if soldout:
        visit('#/produto/'+quote(key(soldout),safe=''),'#detail-price .stock-note')
        assert not page.locator('.pf-buy [data-add]').count()
    visit('#/produto/'+quote(key(sample),safe='')+'?sku='+sample['offers'][0]['sku'],'.pf-buy [data-add]')
    if width<=390:
        button=page.locator('.pf-buy [data-add]').first
        box=button.bounding_box()
        assert box and box['y']>=0 and box['y']+box['height']<=page.viewport_size['height']+1, ('Compra fora da tela', box)
        assert page.locator('body').evaluate('e=>e.scrollWidth<=innerWidth+3'), 'Largura da página de produto'
    selected=sample['offers'][0]
    if len(sample['offers'])>1:
        if page.locator('[data-variant="1"]').count():
            page.locator('[data-variant="1"]').click()
        else:
            page.locator('#choice').select_option('1')
        selected=sample['offers'][1]
    assert selected['sku'] in page.url
    displayed=page.locator('#detail-price strong').first.inner_text()
    expected=('{:.2f}'.format(selected['price'])).replace('.',',')
    assert expected in displayed.replace('.',''),(displayed,expected)
    page.locator('.pf-buy [data-add]').click()
    checkout=page.locator('.bag-checkout[href]')
    checkout.wait_for()
    dest=urlsplit(checkout.get_attribute('href'))
    assert dest.scheme=='https' and dest.netloc=='harmoniaromas.myvtex.com' and dest.path=='/checkout/cart/add'
    params=parse_qs(dest.query)
    assert params=={'seller':[selected['seller']],'sc':['1'],'sku':[selected['sku']],'qty':['1']}, params
    if selected['qty']>1:
        page.locator('.bag-line [data-delta="1"]').click()
        assert parse_qs(urlsplit(checkout.get_attribute('href')).query)['qty']==['2']
    page.locator('.bag-line [data-delete]').click()
    assert page.locator('.bag-line').count()==0
    assert not errors,errors
    print(width,'PDP e sacola OK',sample['id'],selected['sku'],displayed)


def main():
    folder=Path(sys.argv[1]).resolve()
    handler=functools.partial(Quiet,directory=str(folder))
    server=http.server.ThreadingHTTPServer(('127.0.0.1',0),handler)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    url=f'http://127.0.0.1:{server.server_port}/'
    for path in ('','quem-somos/'):
        response=urlopen(url+path)
        html=response.read().decode()
        assert response.status==200 and '<main' in html
        source=json.loads(SOURCE.search(html)[2])
        assert source['vtexCatalog']['products']==len(source['products'])
        print('HTML inicial',path or '/',response.status,len(source['products']))
    with sync_playwright() as runner:
        browser=runner.chromium.launch(channel='chrome',headless=True)
        for width in (1440,390,375):
            page=browser.new_page(viewport={'width':width,'height':812 if width==375 else 880},locale='pt-BR')
            qa(page,url,source['products'],width,folder)
            page.close()
        browser.close()
    server.shutdown()


if __name__=='__main__':
    main()
