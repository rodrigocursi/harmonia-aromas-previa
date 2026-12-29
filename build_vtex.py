"""Replace every commercial source in the pinned approval theme with public VTEX data."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import unicodedata
from datetime import datetime, timezone
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import catalog
import commerce
import navigation

HERE = Path(__file__).resolve().parent
SOURCE = re.compile(r'(<script [^>]*id="source"[^>]*>)(.*?)(</script>)', re.S)


def key(p):
    return urlsplit(p["url"]).path.strip("/")


def fold(text):
    return unicodedata.normalize('NFD', text).encode('ascii','ignore').decode().casefold()


def compact(data):
    return json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(',', ':')).replace('<', r'\u003c').replace('>', r'\u003e').replace('&', r'\u0026')


def section(js, start, end, replacement):
    a = js.index(start)
    b = js.index(end, a+len(start))
    return js[:a]+replacement+js[b:]


def prepare(products):
    info = {}
    ids = set()
    for p in products:
        if key(p) in info or not p.get('id') or not p['vtex']:
            raise ValueError('Chaves de produtos inválidas')
        for o in p['offers']:
            if o['sku'] in ids or o['price'] <= 0 or not o.get('seller') or o['qty'] <= 0:
                raise ValueError('Oferta inválida ou SKU duplicado')
            ids.add(o['sku'])
        # Conflicting AU005 volume is under review. Do not infer or sell a size.
        if p['sku'].upper()=='AU005' or any(o['sku']=='3' or o.get('ref')=='AU005' for o in p['offers']+p.get('unavailable',[])):
            if 'medidor' in fold(p['name']) or 'becker' in fold(p['name']) or p['sku'].upper()=='AU005':
                p.update(name='Medidor Copo Becker', description='Capacidade em confirmação no cadastro.', specs={}, offers=[], price=0, requiresConfiguration=True)
        specs={k:' · '.join(v) if isinstance(v,list) else str(v) for k,v in p.get('specs',{}).items() if v}
        family=next((v for k,v in specs.items() if 'familia olfativa' in fold(k)), '')
        p['family']=family
        info[key(p)]=dict(description=p.get('description',''), photos=p.get('images',[]), specs=specs,
            unavailable=not bool(p['offers']), family=family, applications=[],
            photoIndex={o['label']:p['images'].index(o['img']) for o in p['offers'] if o.get('img') in p['images']})
    return info


def curate(source, products, info):
    """Resolve editorial groups only to purchasable items. Never transfer prices from legacy URLs."""
    eligible=[p for p in products if p['offers'] and not p.get('requiresConfiguration') and p['img']]
    def find(regex, ref=''):
        matches=[p for p in eligible if re.search(regex,fold(p['name']))]
        return next((p for p in matches if p['sku']==ref), matches[0] if matches else None)
    perfume=find(r'^(?!.*(?:kit|amostras|embalagem))(?=.*essencia)(?=.*perfume)', 'HPF018')
    base=find(r'^base\s+(?:para\s+)?perfumaria\b','BP000') or find(r'^(?!.*kit)(?=.*base)(?=.*perfum)', 'BP000')
    signature=find(r'^frasco moiselle\b.*\bdourad[oa]\b') or find(r'^frasco moiselle\b')
    bottle=signature or find(r'^frasco\b.*perfume', 'FV186')
    if signature:
        source['signatureBottle']=key(signature)
    # One featured product per project, followed by other retail kits.
    ready=[p for p in eligible if re.search(r'\b(?:kits?|conjuntos?|amostras)\b', fold(p['name']))
           and not re.search(r'\b(?:kits?\s+(?:com\s+)?\d+\s+(?:frascos|tampas|valvulas|unidades|batoques)|atacado)\b',fold(p['name']))]
    featured=[]
    for pattern in ('amostras.*feminin','aromatizador.*iniciante','amostras.*masculin','velas?', 'lavabo', 'viagem','body splash','base.*essencia','aromatiz','amostras'):
        choice=next((q for q in ready if q not in featured and re.search(pattern,fold(q['name']))),None)
        if choice:featured.append(choice)
    source['readyKits']=[key(q) for q in (featured+[q for q in ready if q not in featured])[:12]]

    look=[p for p in [bottle,perfume,base] if p]
    source['kitLook']=[key(p) for p in look]
    for p in look:
        info[key(p)]['together']=[q['sku'] for q in look if p is not q and q['sku']!=p['sku']]
    unit=find(r'^(?!.*(?:kit|pacote|200|unidades))(?=.*batoque)(?=.*\b8\b)')
    pack=find(r'^(?=.*batoque)(?=.*\b8\b)(?=.*\b200\b)')
    if unit and pack and unit!=pack and len(unit['offers'])==len(pack['offers'])==1:
        info[key(unit)].update(count=1,packs=[key(pack)])
        info[key(pack)].update(count=200)
        source['packPair']=[key(unit),key(pack)]
    source['productInfo']=info


def home(js):
    js=js.replace('return pp.get(id);', 'return pp.get(id)||pp.get(source.productAliases?.[id]);')
    js=section(js, "const campaignBottle=", "  return '<section class=\"bottle-cover",r"""function studioHero() {
  const p=source.signatureBottle&&itemAt(source.signatureBottle);
  const o=p&&availableOffers(p)[0];
  const href=o?shelfProductLink(p,o):categoryLink('frascos-para-perfume')||brandCatalogLink();
  const detail=o?p.name.replace(/^frasco\s+moiselle\s*/i,'').replace(/(\d+)ml\b/i,'$1 ml').replace(/\bR(\d+)\//,'Rosca $1/'):'Frascos para perfume';
""")
    js=js.replace('<strong>Moiselle</strong><small>100 ml · Rosca 15/400</small>', """<strong>'+(o?'Moiselle':'Perfumaria')+'</strong><small>'+esc(detail)+'</small>""")
    js=js.replace('>Ver frasco</u>', """>Ver '+(o?'frasco':'frascos')+'</u>""")
    js=js.replace("const shelfChoices =", "let shelfChoices =").replace('const scentFamilies =','let scentFamilies =')
    js=js.replace("members(cc.get(id)).filter(p=>p.img)", "catalogGroup(id).filter(p=>p.img&&availableOffers(p).length)")
    js=js.replace("p.img && /natal", "p.img && availableOffers(p).length && /natal")
    js=js.replace('.map(u=>pp.get(key(u))).filter(Boolean);','.map(u=>pp.get(key(u))).filter(p=>p&&p.img&&availableOffers(p).length);')
    js=js.replace("'Os mais vendidos'", "'Em destaque'").replace('esc(name)+\'</button>\'',"""esc(name==='Mais vendidos'?'Em destaque':name)+'</button>'""")
    js=js.replace('const current=shelfChoices[homeShelf];', """if(!shelfChoices.length)return '';
  const current=shelfChoices[homeShelf]||shelfChoices[0];""")
    js=js.replace('const family=scentFamilies[homeFamily]', """if(!scentFamilies.length)return '';
  const family=scentFamilies[homeFamily]""")
    js=section(js,'  const familyTerms =','  const picks=',"""  const candidates=catalogGroup(family.url).filter(p=>p.img&&availableOffers(p).length);
""")
    js=section(js,"  const items=[\n    ['Perfumaria'", "  return '<section class=\"kit-section",r"""  const items=(source.readyKits||[]).map(itemAt).filter(p=>p&&availableOffers(p).length);
  if(!items.length)return '';
""")
    js=js.replace("items.map(([, , id])=>{const product=itemAt(id);return product?card(product):''})", "items.map(item=>card(item))")
    js=js.replace("const controls=track.closest", "if(!track)return;\n  const controls=track.closest")
    js=js.replace("const unit=itemAt('produto/batoque-n8.html'),pack=itemAt('produto/kit-200-batoques-n8.html');", "const [unit,pack]=(source.packPair||[]).map(itemAt);")
    js=js.replace("categoryLink('kits-promocionais')", "(categoryLink('kits-promocionais')||searchLink('kit'))")
    js=js.replace('projectTiles.map(project=>','projectTiles.filter(project=>catalogGroup(project.url).length).map(project=>').replace('project.links.map(', 'project.links.filter(([_,id])=>catalogGroup(id).length).map(')
    js=js.replace('function homeLayout() {',"""function homeLayout() {
  shelfChoices=shelfChoices.filter((_,index)=>shelfProducts(index).length);
  scentFamilies=scentFamilies.filter(f=>catalogGroup(f.url).some(p=>p.img&&availableOffers(p).length));
  if(!shelfChoices[homeShelf])homeShelf=0;
  if(!scentFamilies[homeFamily])homeFamily=0;""")
    return js


def kits(js):
    js=section(js,'const kitStorage','const kitDrafts','')
    js=section(js,'function kitCatalogue(', 'function shortScent(',r"""const kitCatalogues=new Map();
function kitCatalogue(type='perfumaria'){
  if(kitCatalogues.has(type))return kitCatalogues.get(type);
  const config=kitProjects[type];
  const lines={
    perfumaria:/^(?=.*essencia)(?=.*(?:perfume|perfumaria|feminin|masculin|compartilhavel))/,
    aromatizacao:/^(?=.*essencia)(?=.*(?:aromatiz|difusor|ambiente))/,
    velas:/^(?=.*essencia)(?=.*vela)/,lavabo:/lavabo/,embalagens:/frasco|embalagem|valvula|tampa|borrifador/
  };
  const scents=products.filter(p=>!p.requiresConfiguration&&lines[type]?.test(norm([p.name,...p.categoryPaths].join(' ')))
    &&(!config.volume||!/\b(?:kits?|amostras)\b/.test(norm(p.name))))
    .flatMap(p=>availableOffers(p).filter(o=>{
      if(!config.volume)return true;
      const volumes=(o.label.match(/\b\d+\s*ml\b/ig)||p.name.match(/\b\d+\s*ml\b/ig)||[]).map(v=>v.replace(/\s/g,'').toLowerCase());
      return volumes.length===1&&volumes[0]===config.volume;
    }).map(o=>({p,o})));
  const extras=(config.extras||[]).map(id=>skuIndex.get(id)).filter(p=>p&&!p.requiresConfiguration&&availableOffers(p).length&&!scents.some(x=>x.p===p));
  const result={scents,extras};kitCatalogues.set(type,result);return result;
}
""")
    js=section(js,"function kitPdpProfile(","function kitParts(", """function kitPdpProfile(){return false;}
""")
    js=js.replace("if(type==='componentes')return componentKitLines(record);","if(record.parent||record.slots)return [];")
    js=section(js,"  if(record.parent){","  const available=", "")
    js=section(js,"function loadKitBag()", "function visitKit(", """function kitRowTotal(lines){return lines.reduce((n,l)=>n+Math.round(l.o.price*100)*l.qty,0);}
function addCustomKit(record){
  const lines=kitParts(record);
  if(lines.length)addSelection(lines.map(({p,o,qty})=>({item:p,offer:o,qty})));
}
""")
    js=section(js,"  const requested=params.get('tipo')","  const config=kitProjects[type]", """  const requested=params.get('tipo'),projects=Object.keys(kitProjects).filter(t=>kitCatalogue(t).scents.length);
  if(!projects.length){
    main.innerHTML='<div class="frame empty"><h1>Monte seu kit</h1><p>Não há combinações disponíveis agora.</p><a class="underlink" href="#/departamento/kits">Conheça os kits prontos</a></div>';return;
  }
  const type=projects.includes(requested)?requested:projects[0];
""")
    js=js.replace('Object.entries(kitProjects).map(', 'Object.entries(kitProjects).filter(([id])=>projects.includes(id)).map(')
    js=section(js,'  const sampleProduct=', '  const profileControl=',"  const sampleLink='';\n")
    js=js.replace('Simulação com os preços avulsos do catálogo.', 'Os itens serão adicionados separadamente pelos valores da VTEX.')
    js=js.replace('Escolha as essências para velas e, se quiser, acrescente um corante na sua cor preferida.', 'Escolha as essências para velas disponíveis no catálogo.')
    js=js.replace("    room.querySelector('[data-kit-add]').disabled=!kitParts(draftRecord()).length;", """    const over=lines.some(x=>x.qty>offerLimit(x.o));
    if(over)room.querySelector('[data-kit-limit]').textContent='Escolha uma quantidade menor para os itens sem estoque suficiente.';
    room.querySelector('[data-kit-add]').disabled=over||!kitParts(draftRecord()).length;""")
    return js


def scripts(name, body):
    out=navigation.adapt_js(name,body) if name in ('taxonomy.js','departments.js','navigation.js','scent-guide.js') else body
    if name=='home.js': out=home(out)
    if name=='kit-builder.js':out=kits(out)
    if name=='kit-pdp.js':out="'use strict';\nfunction isComponentKit(){return false;}\n"
    if name=='volume-pricing.js':out="'use strict';\nconst previewQuantityPrices=new Map();\n"
    if name=='departments.js':
        out=out.replace('[p.name,p.sku,...membership(p)', '[p.name,p.sku,...availableOffers(p).flatMap(o=>[o.sku,o.ref,o.label]),...membership(p)')
    if name=='storefront.js':
        out=commerce.adapt(out)
        out=out.replace("function specs(p){const n=norm(p.name);",r"function specs(p){const n=norm(p.name).replace(/^(frasco.*)\bblack\b/,'$1preto').replace(/^(frasco.*)\bwhite\b/,'$1branco').replace(/\br(\d+)\/(\d+)\b/g,'rosca $1/$2');")
        out=out.replace("if (n.startsWith('kit'))", "if (/^\\d+\\s+essencias?\\b/.test(n))return 'Essências';\n  if (n.startsWith('kit'))")

        out=out.replace("function renderProduct(p){productDetail(p);}", "function renderProduct(p){productDetail(p);refreshPDP(p);}")
        out=out.replace("  '<div class=\"bag-footer\">'+subtotalMarkup(cart)+primary+'</div>':empty;", """  '<div class="bag-footer">'+subtotalMarkup(cart)+primary+'</div>':empty;
if(cart.rows)refreshCart();""")
        out=out.replace("bag=cleanBag(readLocal(commerceKeys.bag));", (HERE/'offers_vtex.js').read_text()+'\n'+"bag=cleanBag(readLocal(commerceKeys.bag));")
        out=section(out, '  if(loyalty){', "  document.getElementById('nav')", """  if(loyalty){
    loyalty.href='https://www.harmoniaromas.com.br/pagina/harmonia-prime.html';
    loyalty.textContent='Harmonia Prime';
  }
""")
        out=section(out, "  if(r.type==='pagina' && ii.get(r.id)?.name===guideLinks.prime){", "  if(Object.hasOwn(vtexRoutes", """  if(r.type==='pagina' && ii.get(r.id)?.name===guideLinks.prime){
    location.replace('https://www.harmoniaromas.com.br/pagina/harmonia-prime.html');
    return;
  }
""")
        out=out.replace("const terms=searchable(q).split", "const terms=retailSearch(q).split")
        out+='\n;'+(HERE/'design-feedback.js').read_text()
    if name=='departments.js':
        out=out.replace('const words=searchable(q).trim()', 'const words=retailSearch(q).trim()')
        out+="""
function retailSearch(query){
  const term=searchable(query).trim().replace(/\\s+/g,' ');
  // Normalize close spelling variants only when this catalog has the matching name.
  if(/\\bla vies? est bell[ei]\\b/.test(term)&&products.some(p=>searchable(p.name).includes('la vies est belli'))){
    return term.replace(/\\bla vies? est bell[ei]\\b/,'la vies est belli');
  }
  // Query only. HPM032 and HPM065 share an inspiration but are distinct products.
  const alias=term.replace(/^(?:essencia de perfume|essencia|perfume) /,'').replace(/^dior | dior$/g,'');
  let target;
  if(alias==='sauvage')target='selwagen';
  else if(/^(?:suavaje|(?:sauvage|suavaje) tradicional)$/.test(alias))target='selwagen tradicional';
  else if(/^(?:sauvage|suavaje) elix[io]r$/.test(alias)||alias==='selwagen elixir')target='selwagen elixor';
  if(target&&products.some(p=>['HPM032','HPM065'].includes(p.sku)&&searchable(p.name).includes(target)))return target;
  return term;
}
"""
    if name=='navigation.js':out=out.replace("const item = pp.get(id.slice(8));","const item = routeProduct(id.slice(8));")
    return out


def build(site,products,live_api=''):
    site=Path(site)
    info=prepare(products)
    htmls={path:path.read_text() for path in site.rglob('index.html')}
    assert len(htmls)==2
    source=json.loads(SOURCE.search(htmls[site/'index.html'])[2])
    source['productInfo']=info
    navigation.remap(source,products)
    curate(source,products,info)
    for p in products:
        for field in ('description','specs','images','family'):
            p.pop(field,None)
        for o in p['offers']:
            o.pop('images',None)
    live=[p for p in products if p['offers']]
    now=datetime.now(timezone.utc)
    metadata={'account':'harmoniaromas','channel':'1','version':os.environ.get('GITHUB_SHA','local'),
              'updatedAt':now.isoformat(timespec='seconds'),'display':now.astimezone(ZoneInfo('America/Sao_Paulo')).strftime('%d/%m %H:%M'),
              'products':len(products),'offered':len(live),'skus':sum(len(p['offers']) for p in products),
              'liveApi':live_api}
    print('Resumo público',metadata)
    print('Campanha',source.get('signatureBottle'),'Kit Look',source['kitLook'],'Kits',len(source['readyKits']))
    source['vtexCatalog']=metadata
    for p in live:
        for o in p['offers']:
            if o['sku']=='400':print('Controle SKU 400',p['name'],o['price'],o['seller'])
    (site/'catalogo-vtex.json').write_text(compact(metadata))
    payload=compact(source)
    for file in htmls:
        body,n=SOURCE.subn(lambda m:m[1]+payload+m[3],htmls[file])
        assert n==1
        if file==site/'index.html':
            body=re.sub(r'(<main\b[^>]*>).*?(</main>)',lambda m:m[1]+'<p role="status">Carregando a seleção da Harmonia…</p>'+m[2],body,count=1,flags=re.S)
        htmls[file]=body.replace('</head>','<meta name="robots" content="noindex,nofollow"></head>')
    for name in ('home.js','storefront.js','navigation.js','customer-care.js','edition.css','departments.js','kit-pdp.js','kit-builder.js','taxonomy.js','scent-guide.js','volume-pricing.js'):
        f=site/name
        code=scripts(name,f.read_text()) if name.endswith('.js') else f.read_text()+'\n'+STYLE+'\n'+(HERE/'design-feedback.css').read_text()+'\n'+PURCHASE_STYLE
        f.write_text(code)
        if name.endswith('.js'):
            subprocess.run(['node','--check',str(f)],check=True)
        old=list(site.glob(f'{f.stem}.*{f.suffix}'))
        if len(old)>1: raise ValueError('Múltiplas versões de '+name)
        previous=old[0] if old else f
        new=site/f'{f.stem}.{hashlib.sha256(code.encode()).hexdigest()[:16]}{f.suffix}'
        for page,html in htmls.items():
            if './'+previous.name not in html:raise ValueError('Arquivo ausente: '+previous.name)
            htmls[page]=html.replace('./'+previous.name,'./'+new.name)
        if previous!=new and previous!=f:previous.unlink()
        new.write_text(code)
    for path,html in htmls.items():
        path.write_text(html)
        for ref in re.findall(r'<(?:script|link)\b[^>]+(?:src|href)="\./([^"?]+)"',html):
            if not (site/ref).is_file():raise ValueError(ref)


STYLE="""
.retail-buy>button[data-retail-buy]{display:flex;justify-content:center;align-items:center;gap:8px;width:100%;min-height:44px;border:1px solid #421c29;background:#421c29;color:white;border-radius:4px;cursor:pointer;font:inherit;font-weight:600;padding:10px}
.retail-buy>button[data-retail-buy]:hover{background:#602c3d}
.retail-buy svg{width:18px;height:18px}
.retail-card .retail-picture img,.bag-line img,.pf-gallery img{object-fit:contain}
.retail-card .retail-configuration,.retail-native,.retail-native select,.pf-options{min-width:0;max-width:100%}
.pf-options button,.retail-native select,.one-presentation{overflow-wrap:anywhere;white-space:normal}
.retail-card .retail-title,.pf-buy h1{overflow-wrap:anywhere}
.vtex-updated{display:block;font-size:12px;line-height:1.45;color:#556159;margin:10px 0}
.bag-checkout[aria-disabled=true]{pointer-events:none;opacity:.6}
.pf-buyline[hidden],#pf-native[hidden]{display:none!important}
"""


PURCHASE_STYLE="""
body .retail-card .retail-buy{display:flex;flex-direction:column;justify-content:flex-end;align-items:stretch;gap:3px;width:100%;min-width:0}
body .retail-card .retail-buy .ha-details{color:#17130f;background:transparent;border:0;outline-offset:2px;display:flex;justify-content:center;align-items:center;height:auto;min-height:40px;font-size:.875rem;text-decoration:underline;text-underline-offset:3px}
body .retail-card .retail-buy :is(button[data-retail-buy],a.ha-choose){height:auto;min-height:46px;padding:9px 6px;background:#17130f;color:#fff;border:1px solid #17130f;line-height:1.25;font-size:clamp(.81rem,1.15vw,.975rem);white-space:normal;text-align:center;cursor:pointer}
body .retail-card .retail-buy :is(button[data-retail-buy],a.ha-choose):hover{background:#343532}
body .retail-price small.ha-method{display:block;color:#303730;font-size:.86rem;line-height:1.4;font-weight:500;overflow-wrap:anywhere}
[data-mobile-selection]{display:none}
@media(max-width:760px){
  body:has(.pf-buyline:not([hidden])){padding-bottom:calc(105px + env(safe-area-inset-bottom))}
  body .pf-buy .pf-buyline:not([hidden]){display:grid;position:fixed;inset:auto 0 0;z-index:22;background:white;border-top:1px solid #e3e1d9;padding:8px max(12px,env(safe-area-inset-right)) calc(10px + env(safe-area-inset-bottom)) max(12px,env(safe-area-inset-left));box-shadow:0 -4px 18px #17130f0c;grid-template-columns:minmax(102px,auto) minmax(0,1fr);gap:6px 10px;margin:0;width:auto}
  body .pf-buyline [data-mobile-selection]{display:block;grid-column:1/-1;font-size:.9rem;line-height:1.22;font-weight:600;text-overflow:ellipsis;white-space:nowrap;overflow:hidden;color:#17130f}
  body .pf-buyline .pf-add{min-width:0;min-height:46px;color:white;background:#17130f;font-size:.95rem;padding:6px;line-height:1.2}
  body .pf-buyline .pf-add svg{display:none}
  body .pf-buyline .pf-step{display:flex;width:109px;min-width:0;justify-content:space-between}
  body .pf-step :is(input,button){min-width:0;max-width:37px;flex:1;padding:0}
  body:has(.pf-buyline:not([hidden])) .ha-whatsapp{bottom:calc(104px + env(safe-area-inset-bottom))}
  body:has(.pf-buyline:not([hidden])) :is(input,select,a,button){scroll-margin-bottom:120px}
  body:has([data-drawer-open],dialog[open],header [aria-expanded=true]) .pf-buy .pf-buyline{visibility:hidden}
}
"""


def live_origin(products):
    # An API whose policy disallows Pages stays server-side. Do not send customer data.
    from urllib.request import build_opener, Request
    origin='https://rodrigocursi.github.io'
    sample=next(p for p in products if p['offers'])
    for host in catalog.HOSTS:
        endpoint='https://'+host+catalog.SEARCH
        try:
            request=Request(endpoint+'?sc=1&fq=productId%3A'+sample['id'],headers={'Origin':origin,'Accept':'application/json'})
            with build_opener(catalog.NoRedirect()).open(request,timeout=8) as response:
                allow=response.headers.get('Access-Control-Allow-Origin','')
                data=json.loads(response.read(4000000))
                if allow in (origin,'*') and len(data)==1 and str(data[0]['productId'])==sample['id']:
                    return endpoint
        except Exception as e:
            print('Consulta no navegador não confirmada',host,type(e).__name__)
    return ''


if __name__=='__main__':
    products=catalog.fetch_catalog()
    if sum(bool(p['offers']) for p in products)<500:
        raise SystemExit('Carga abaixo do mínimo da homologação de dezembro. Conferir o catálogo antes de substituir a prévia.')
    build(sys.argv[1],products,live_origin(products))
