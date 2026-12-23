"""Bind editorial links to the current VTEX assortment. No legacy commercial data."""
import re
import unicodedata
from collections import defaultdict
from urllib.parse import urlsplit, unquote

# These internal keys are consumed by key()/slug(). They never request the old site.
BASE = 'https://www.harmoniaromas.com.br/'


def key(url):
    return urlsplit(url).path.strip('/')


def norm(s):
    text = unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode()
    return re.sub('[^a-z0-9]+', ' ', text.lower()).strip()


def slug(s):
    return norm(s).replace(' ', '-')


def aliases(old, products):
    """Only identify a product through an unambiguous reference, slug or exact name."""
    def identifiers(p):
        k = unquote(key(p['url'])).removeprefix('produto/').removesuffix('.html')
        return (str(p.get('sku') or '').strip().upper(), slug(k), norm(p['name']))

    index = defaultdict(set)
    for p in products:
        for pos, value in enumerate(identifiers(p)):
            if value:
                index[pos, value].add(key(p['url']))
        for offer in p['offers']:
            ref = str(offer.get('ref') or '').strip().upper()
            if ref:
                index[0, ref].add(key(p['url']))
    result = {}
    for p in old:
        for pos, value in enumerate(identifiers(p)):
            hits = index.get((pos, value))
            if hits and len(hits) == 1:
                result[key(p['url'])] = next(iter(hits))
                break
    return result


def merchandising(p):
    """Additional display groups for editorial shortcuts. They do not change VTEX breadcrumbs."""
    name = norm(p['name'])
    path = norm(' '.join(p.get('categoryPaths') or []))
    text = name + ' ' + path
    groups = set()

    def add(group, pattern, value=text):
        if re.search(pattern, value):
            groups.add(group)

    if re.search(r'\bkits?\b|\bconjunto\b', text) or re.match(r'^(?:\d+\s+)?amostras?\b', name):
        groups.add('kits-promocionais')
        for group, match in [('kits-perfumes-23072066', 'perfum'), ('kits-aromatizantes-23072067', 'aromatiz|difusor'),
                             ('kits-producao-velas', 'vela'), ('amostras-essencias', 'amostra'),
                             ('kit-lavabo', 'lavabo'), ('kits-de-viagem', 'viagem'), ('kit-frasco-pet-aromatizante', r'\bpet\b')]:
            add(group, match)
    elif re.search(r'\bessencias?\b', text) and not re.match(r'(frasco|base|fixador|tampa|valvula|vidro)', name):
        groups.add('essencias')
        add('perfumaria-fina', 'perfum|colonia|masculin|feminin|compartilhavel|unissex')
        add('aromatizador-e-cosmeticos', 'aromatiz|difusor|cosmetico|saboaria|home spray|ambiente')
        add('categoria/hidrossoluvel-.html', 'hidrossolu')
        add('categoria/vela.html', r'\bvelas?\b')
        add('saboaria', r'\bsabonetes?\b|\bsaboaria\b')
        add('domissanitaria', 'dom[io]ssanit|limpeza|desinfetante|amaciante')
        if 'perfumaria-fina' in groups:
            prefix = 'linha-premium-' + ('-rabe-' if 'arabe' in text else '')
            add(prefix + 'masculina', 'masculin')
            add(prefix + 'feminina', 'feminin')
            add('linha-premium-unissex', 'compartilhavel|unissex')
            add('perfumaria-nicho', 'nicho')
        specs = p.get('specs') or {}
        field = re.search(r'fam[ií]lia olfativa\s*[:–-]\s*([^\r\n.;]{1,80})', p.get('description') or '', re.I)
        family = norm([specs.get('Família olfativa'), specs.get('Família Olfativa'), p.get('family'),
                       path, field.group(1) if field else ''])
        for group, pattern in [('adocicadas','adocic|gourmand'),('amadeirados','amadeir'),
                               ('floral','floral|florais'),('frutal','frutad|frutal|frutais'),('herbais','herbal|herbais')]:
            add(group, pattern, family)
    elif re.search(r'\bfrascos?\b|\bvidros? para perfume', text):
        if re.search(r'\bpets?\b', text):
            groups.add('pets')
        elif re.search(r'aromatiz|difusor|ambiente', text):
            groups.add('frascos-para-aromatizante')
        elif 'perfum' in text:
            groups.add('frascos-para-perfume')
        elif 'vidro' in text:
            groups.add('frascos-vidro')
        groups.add('frascos')
    elif re.search(r'\bfixador(?:es)?\b', name) or (re.search(r'\bfixador(?:es)?\b', path) and not re.search(r'\bbases?\b', text)):
        groups.add('fixadores')
    elif re.search(r'\bbases?\b', text):
        groups.add('bases')
        add('perfumaria', 'perfum|aromatiz|difusor')
        add('agua-de-lencol', 'lencol')
    else:
        add('materiais-para-fazer-velas', r'\bvelas?\b|pavios? |ilhos|cera de')
        add('cera-de-coco', 'cera .*coco')
        add('ilhos', 'pavio|ilhos')
        add('copos-para-velas', r'(copo|pote).*vela')
        add('latas-para-velas', 'lata.*vela')
        add('acessorios', 'acessorio|embalage|componente|medicao|utensilio')
        for group, pattern in [
            ('medidores-24161467',r'\b(becker|beker|bequer|medidor)'),('almotolia','almotolia'),
            ('termometro-digital','termometro'),('balanca-digital','balanca'),('seringas','seringa'),
            ('pisseta-graduada','pisseta'),('espatulas','espatula'),('espatula-silicone','espatula.*silicone'),
            ('categoria/funil-polipropileno','funil'),('bandejas','bandeja'),('categoria/canula','canula'),
            ('dispensador-de-perfume','dispensador'),('fita-olfativa','fita olfativa'),
            ('gotejadores','gotejador'),('tesoura','tesoura'),('tampas',r'^tampas?\b'),('valvulas',r'^valvulas?\b'),
            ('sacola-presente-plastica','sacola.*presente'),('categoria/varetas-.html',r'^varetas?\b'),
            ('batoques',r'^batoques?\b')]:
            if re.search(pattern, name):
                groups.update((group, 'acessorios'))

    if any(o.get('listPrice', 0) and 0 < o['price'] < o['listPrice'] for o in p['offers']):
        groups.add('ofertas-vtex')
    pack = text + ' ' + norm(' '.join(o['label'] for o in p['offers']))
    add('pacotes', r'\b(pacotes?|atacado|cx com|caixa com)\b|\b(?:[2-9]|\d{2,})\s*(?:un|und|unidades|pecas|unid)\b', pack)
    return groups


# Editorial menu slots match the approved theme. Each item points to a real listing.
BRANCH_GROUPS = {
    'Essências para Perfume':'perfumaria-fina', 'Linha Premium Masculino':'linha-premium-masculina',
    'Linha Premium Feminino':'linha-premium-feminina', 'Linha Premium Compartilhável':'linha-premium-unissex',
    'Linha Premium Árabe':'linha-premium--rabe-feminina linha-premium--rabe-masculina',
    'Linha Perfumaria de Nicho':'perfumaria-nicho', 'Essências para Aromatizantes':'aromatizador-e-cosmeticos',
    'Essências Hidrossolúveis':'categoria/hidrossoluvel-.html', 'Essências para Velas':'categoria/vela.html essencia-para-velas',
    'Essências Domissanitárias':'domissanitaria', 'Copos':'copos-para-velas', 'Potes':'copos-para-velas',
    'Latas':'latas-para-velas', 'Adesivos para Pavios':'adesivo-para-ilhos-dupla-face', 'Mica Colorida':'mica-colorida',
    'Corantes e Pigmentos':'corante-liquido corante-em-po pigmento-em-po corantes',
    'Canecas, Bules e Papeiros':'panelascanecas', 'Ceras para Velas':'cera-de-coco', 'Pavios e Ilhós':'ilhos',
    'Fogão':'fogao-inducao', 'Soprador Térmico':'soprador-termico',
    'Frascos de Vidro':'frascos-para-perfume frascos-para-aromatizante frascos-vidro', 'Frascos PET':'pets',
    'Bases para Perfumes e Aromatizadores':'perfumaria bases', 'Fixadores':'fixadores',
    'Copos Becker':'medidores medidores-24161467', 'Almotolias':'almotolia', 'Pissetas':'pisseta-graduada',
    'Termômetros':'termometro-digital', 'Balança':'balanca-digital', 'Seringa':'seringas',
    'Espátulas Atóxicas':'espatulas', 'Espátulas de Silicone':'espatula-silicone',
    'Funil de Polipropileno':'categoria/funil-polipropileno', 'Bandejas':'bandejas', 'Cânula de Vidro':'categoria/canula',
    'Dispensador de Perfume':'dispensador-de-perfume', 'Fita Olfativa':'fita-olfativa', 'Gotejador':'gotejadores',
    'Tesoura':'tesoura', 'Tampas e Válvulas':'tampas valvulas', 'Sacola Presente':'sacola-presente-plastica',
}
ROOT_GROUPS = {
    'essencias':'essencias', 'velas':'materiais-para-fazer-velas categoria/vela.html saboaria corante-cosmetico pigmento-liquido-cosmetico',
    'frascos':'frascos frascos-para-perfume frascos-para-aromatizante pets body-splash',
    'bases':'bases fixadores', 'embalagens':'acessorios sacola-presente-plastica', 'atacados':'pacotes',
    'kits':'kits-promocionais kits-perfumes-23072066 kits-aromatizantes-23072067 amostras-essencias',
}


def tree(nodes, groups, by_key):
    result = []
    for node in nodes:
        name = node['name']
        children = tree(node.get('children', []), groups, by_key)
        ids = ROOT_GROUPS.get(node.get('id'), BRANCH_GROUPS.get(name, ''))
        keys = set().union(*(groups[g] for g in ids.split()))
        guard = {'Copos':'copo', 'Potes':'pote', 'Espátulas Atóxicas':'atoxic', 'Espátulas de Silicone':'silicone'}.get(name)
        if guard:
            keys = {k for k in keys if guard in norm(by_key[k]['name'])}
        for child in children:
            keys.update(child['keys'])
        if keys:
            result.append(dict(node, children=children, keys=[k for k in by_key if k in keys]))
    return result


def remap(source, products):
    if not products or not any(p['offers'] for p in products):
        raise ValueError('Catálogo sem ofertas')
    # Keep ordering stable and place sellable items with photos above unavailable items.
    ordered = sorted(products, key=lambda p: (not p['offers'], not p.get('img')))
    by_key = {key(p['url']): p for p in ordered}
    if len(by_key) != len(products):
        raise ValueError('Chaves de produtos repetidas')
    old = source['products']
    links = aliases(old, products)
    source['productAliases'] = links
    groups = defaultdict(set)
    paths, brands = {}, {}
    for k, p in by_key.items():
        p['cats'] = []
        for path in sorted(p.get('categoryPaths') or [], key=lambda x: x.count('/')):
            nodes = [node.strip() for node in path.split('/') if node.strip()]
            current = 'vtex'
            for depth, label in enumerate(nodes):
                current += '/' + (slug(label) or 'categoria')
                url = BASE + current
                paths.setdefault(current, dict(name=label, url=url, depth=depth, products=[]))
                if url not in p['cats']:
                    p['cats'].append(url)
                    paths[current]['products'].append(p['url'])
        brand = p.get('brand') or ''
        if slug(brand):
            brands.setdefault(slug(brand), dict(name=brand, url=BASE+'marca/'+slug(brand)+'.html', products=[]))['products'].append(p['url'])
        for group in merchandising(p):
            groups[group].add(k)

    # Only hand-picked editorial associations survive a verified product match.
    # Discounts, prices, stock, seasonal badges and markup from the old shop never carry over.
    skipped = {'black-friday','ocultar','essencias-promocionais','frascos-promocionais',
               '20-off-essencias-premium','30-off-frascos-selecionados','40-off-essencias-limitados','kits-promocionais'}
    titles = {key(c['url']): c['name'] for c in source['categories'] if key(c['url']) not in skipped}
    titles.update({'kits-promocionais':'Kits', 'pacotes':'Pacotes e caixas', 'ofertas-vtex':'Ofertas',
                   'frascos':'Frascos', 'frascos-vidro':'Frascos de vidro', 'perfumaria-nicho':'Perfumaria de nicho',
                   'seringas':'Seringas'})
    for c in source['categories']:
        g = key(c['url'])
        if g not in titles or re.match(r'^\d', titles[g]):
            continue
        for url in c.get('products', []):
            matched = links.get(key(url))
            if matched:
                groups[g].add(matched)
    for g, name in titles.items():
        if groups[g]:
            paths[g] = dict(name=name, url=BASE+g, depth=0, editorial=True,
                            products=[by_key[k]['url'] for k in by_key if k in groups[g]])
    # Sorting on path components, not the joined string, keeps each subtree contiguous.
    source['categories'] = [paths[k] for k in sorted(paths, key=lambda k: (paths[k].get('editorial', False), k.split('/')))]
    source['brands'] = list(brands.values())
    source['products'] = ordered
    source['collectionHighlights'] = {}
    source['navigationTree'] = tree(source['navigationTree'], groups, by_key)
    source['shelves'] = shelves(source['shelves'], by_key, links, groups)
    guide(source['scentGuide'], groups, by_key, titles)
    print('VTEX |', len(source['navigationTree']), 'departamentos |',
          len([p for p in paths.values() if not p.get('editorial')]), 'categorias |',
          len(links), 'links de produtos reconhecidos |', len(source['shelves']), 'seleções')


def shelves(old, by_key, links, groups):
    live = [k for k,p in by_key.items() if p.get('offers')]
    result = []
    for shelf in old:
        name = shelf['name']
        if name == 'Kits Perfumes':
            choices = [k for k in live if k in groups['kits-perfumes-23072066']]
        elif name == 'Kits Aromatizantes':
            choices = [k for k in live if k in groups['kits-aromatizantes-23072067']]
        else:
            choices = live
        hits = [links.get(key(u)) for u in shelf['urls']]
        picks = list(dict.fromkeys([k for k in hits if k in choices] + choices))[:12]
        if picks:
            result.append({'name':name, 'urls':[by_key[k]['url'] for k in picks]})
    return result


def guide(data, groups, by_key, titles):
    refs = defaultdict(list)
    for k,p in by_key.items():
        if p['offers'] and p.get('sku'):
            refs[p['sku']].append(k)
    lines = []
    for line in data['lines']:
        title = line['name']
        line_id = next((g for g,n in titles.items() if n == title), None)
        def bind(entry, group):
            keys = [refs[x['code']][0] for x in entry.get('products', []) if len(refs[x.get('code')]) == 1]
            keys += [k for k,p in by_key.items() if k in groups[group] and p['offers'] and p.get('sku')]
            entry['products'] = [dict(name=by_key[k]['name'], code=by_key[k]['sku'], key=k)
                                 for k in list(dict.fromkeys(keys))[:4]]
            entry['category'] = group if groups[group] else ''
            return bool(entry['products'])
        valid = bind(line, line_id)
        kept = []
        for group in line.get('groups', []):
            candidates = [g for g,n in titles.items() if norm(n) == norm(group['name'])]
            match = next((g for g in candidates if groups[g] & groups[line_id]), None)
            if bind(group, match):
                kept.append(group)
        if kept or valid:
            lines.append(dict(line, groups=kept))
    if lines:
        data['lines'] = lines


def adapt_js(filename, js):
    """Replace hard-coded collections, placeholder volume prices and disconnected links."""
    def section(start, stop, updated):
        nonlocal js
        left = js.index(start)
        right = js.index(stop, left)
        js = js[:left] + updated + js[right:]

    if filename == 'taxonomy.js':
        section('// The department tree', 'const taxonomyPaths', '')
        section('function branchProducts(node)', 'function branchLink', """function branchProducts(node) {
  return node.keys.map(id=>pp.get(id)).filter(Boolean);
}
""")
        section('const scentFacetAliases=', 'function measureInMl', '')
        section('  const allowed=branch?.facets', '  const values=facetValues', '')
        section("  if(field==='volume'", '\n}', """  if(field==='volume'||field==='capacity') return distinct(values.map(measureInMl));
  return values;""")
    elif filename == 'departments.js':
        js = js.replace("roots:['black-friday','essencias-promocionais','frascos-promocionais']", "roots:['ofertas-vtex']")
        js = js.replace("Compare a compra por quantidade e as apresentações em pacotes fechados.", "Confira os pacotes e as caixas disponíveis para a sua produção.")
        section("  if (id === 'atacados')", '  return distinct(departmentContent', """  if(id==='atacados')return catalogGroup('pacotes');
""")
        section("    const configured=branch?.facets?.[field];", "    for(const p of pool)", "    const counts=new Map();\n")
        js = js.replace("facets[field]=configured?[...counts]:[...counts].sort", "facets[field]=[...counts].sort")
        js = js.replace("p.name,p.sku,...membership", "p.name,p.sku,...offers(p).flatMap(o=>[o.sku,o.ref,o.label]),...membership")
        js = js.replace("const menus=shopMenus.filter(m=>departmentContent", "const menus=shopMenus.filter(m=>taxonomyPaths.has(m.id)&&departmentContent")
    elif filename == 'navigation.js':
        js = js.replace("const brand=brands.find(item=>norm(item.name)==='harmonia aromas');",
                        "const brand=brands.find(item=>norm(item.name)==='harmonia aromas'&&item.products.length===products.length);")
        js = js.replace("shopMenus.filter(item => !item.utility)", "shopMenus.filter(item => !item.utility && taxonomyPaths.has(item.id))")
        js = js.replace("shopMenus.map(item=>", "shopMenus.filter(item=>taxonomyPaths.has(item.id)||item.id==='aprenda'||(item.id==='ofertas'&&cc.has('ofertas-vtex'))).map(item=>")
        section("    groups:[['Por apresentação'", "  {id:'kits'", """    groups:[['Por apresentação',[['Pacotes e caixas','pacotes','kit']]]]},
""")
        section("    groups:[['Seleções da loja'", "\n];", """    groups:[['Seleções da loja',[['Produtos com desconto','ofertas-vtex','tag']]]]}""")
        js = js.replace("'black-friday'", "'ofertas-vtex'")
        js = js.replace("else if (id.startsWith('search:')) href = searchLink(id.slice(7));",
                        """else if (id.startsWith('search:')) {
    const words=searchable(id.slice(7)).split(/\\s+/);
    if(products.some(p=>words.every(w=>searchable([p.name,...membership(p).map(c=>c.name)].join(' ')).includes(w))))href=searchLink(id.slice(7));
  }""")
    elif filename == 'scent-guide.js':
        section('const scentGroupCatalog', 'function guideElement', '')
        js = js.replace('const product=p=>skuIndex.get(p.code);', 'const product=p=>pp.get(p.key);')
        section('    collection:(_,g)=>', '    fds:p=>', """    collection:(line,g)=>categoryLink((g||line).category),
""")
    return js
