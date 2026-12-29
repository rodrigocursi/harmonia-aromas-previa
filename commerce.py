"""Adapt the pinned approval storefront to the normalized, public VTEX catalog."""

import os


def adapt(s: str) -> str:
    # The static preview cannot read the CMS. Keep this in sync with the
    # promotion at build time. Zero hides the meter without changing checkout.
    limit_cents = int(os.getenv('HARMONIA_FREE_SHIPPING_LIMIT_CENTS', '25000'))
    if not 0 <= limit_cents < 2**53 - 1:
        raise ValueError('Invalid free shipping limit in cents')

    def replace(old, new):
        nonlocal s
        if s.count(old) != 1:
            raise ValueError(f"Unexpected storefront.js version at {old[:55]!r}")
        s = s.replace(old, new)

    def block(start, stop, code=""):
        i = s.index(start)
        replace(s[i:s.index(stop, i + len(start))], code)

    block("function safe(url,", "function slug(", r"""function safe(url, image=false){
  if(!url)return '';
  if(image && /^\.\/media\/[a-f0-9]{16}\.(png|jpg|webp)$/.test(url))return url;
  try{
    const u=new URL(url,base);
    if(u.password||u.username)return '';
    if(image)return /^https:\/\/harmoniaromas\.(vteximg\.com\.br|vtexassets\.com)\/arquivos\/ids\/\d+/i.test(u.href)?u.href:'';
    return ['https:','http:','mailto:','tel:'].includes(u.protocol)?u.href:'';
  }catch{return '';}
}
function nativeProductUrl(p,o){
  const address=safe(o?.vtexUrl||p.vtexUrl);
  return address.startsWith('https://harmoniaromas.vtex.app/')?address:'';
}
function routeProduct(id){
  return pp.get(id)||(Object.hasOwn(source.productAliases||{},id)?pp.get(source.productAliases[id]):undefined);
}
""")
    replace("r.type==='produto'?pp.get(r.id)", "r.type==='produto'?routeProduct(r.id)")
    replace("route.type==='produto'&&pp.get(route.id)", "route.type==='produto'&&routeProduct(route.id)")
    replace("else if(r.type==='produto'&&val)renderProduct(val);", """else if(r.type==='produto'){
    if(val)renderProduct(val);
    else main.innerHTML='<div class="frame empty"><h1>Produto indisponível</h1><a href="#/catalogo">Ver o catálogo</a></div>';
  }""")
    block('function pdp(p)', 'const servicePageTitles')
    replace("matches([p.name,p.sku].join(' '))", "matches([p.name,p.sku,...offers(p).flatMap(o=>[o.sku,o.ref,o.label])].join(' '))")
    block('const previewFreeFreightMinimumCents', 'function readLocal', """const commerceKeys={bag:'ha-vtex-cart-sc1',saved:'ha-vtex-favorites'};
""")
    block('let bag=readLocal(', 'let saved=', 'let bag=[];\n')
    replace('preserveBagOffers();try{localStorage.setItem(kitStorage,JSON.stringify(kitItems));', 'try{')
    replace('const count=kitBagCount()+bag.reduce','const count=bag.reduce')
    block('function offers(p)', 'function presentationText(', r"""function offerLimit(o){
  return Number.isSafeInteger(o?.qty)?Math.min(99,Math.max(0,o.qty)):0;
}
function offers(p){
  if(!p?.vtex || p.unavailable===true || infoOf(p).unavailable===true)return [];
  return (p.offers||[]).filter(o=>o?.available===true && o.label && /^[1-9]\d*$/.test(o.sku)
    && /^[\w.-]+$/.test(o.seller||'') && Number.isFinite(o.price) && o.price>0 && offerLimit(o)>0);
}
function availableOffers(p){return offers(p);}
function catalogPrice(p){
  const values=offers(p).map(o=>o.price);
  return values.length?Math.min(...values):null;
}
function stockNotice(p){return offers(p).length?'':'Indisponível';}
function displayPrice(p){
  const values=offers(p).map(o=>o.price);
  return values.length?(new Set(values).size>1?'A partir de ':'')+currency(Math.min(...values)):stockNotice(p);
}
function offerTerms(product,o){
  const original=Number.isFinite(o.listPrice)&&o.listPrice>o.price?o.listPrice:null;
  const discount=original?Math.floor(100*(1-o.price/original)+.0001):0;
  const pix=o.payments?.pix,card=o.payments?.card;
  return {price:o.price,original,discount,pix:Number.isFinite(pix)&&pix>0&&pix<=o.price?pix:null,
    card:Number.isInteger(card?.count)&&card.count>0&&card.value>0&&Math.abs(card.value*card.count-o.price)<=.01*card.count+.000001?card:null};
}
function purchasableFromShelf(p,o){
  return !!o && !p.requiresConfiguration && !o.requiresConfiguration && offers(p).includes(o);
}
function shelfPrice(p,offer){
  const chosen=offer||availableOffers(p)[0];
  if(!chosen)return '<div class="retail-price"><span class="stock-note">Indisponível</span></div>';
  const t=offerTerms(p,chosen);
  return '<div class="retail-price" data-fs-product-price>'+
    (t.original?'<del aria-label="Preço anterior '+esc(currency(t.original))+'">'+currency(t.original)+'</del>':'')+
    '<div class="retail-amount"><strong>'+currency(t.price)+'</strong></div>'+
    (t.pix?'<small class="ha-method">'+currency(t.pix)+' no Pix</small>':'')+
    (t.card?'<small class="ha-method">'+(t.card.count===1?currency(t.price)+' no cartão':t.card.count+'x de '+currency(t.card.value)+' sem juros')+'</small>':'')+'</div>';
}
""")
    replace("return safe((Number.isInteger(idx)?productMedia(product,rec).photos[idx]:'') || product.img,true);",
            "return safe(offer?.img,true)||safe(Number.isInteger(idx)?productMedia(product,rec).photos[idx]:'',true)||safe(product.img,true);")
    replace("  if (kitPdpProfile(product) || isComponentKit(product)) params.set('composicao',composition);\n","")
    block('function shelfAction(', 'function card(p,sku)', """function shelfAction(href,p,o){
  const secondary='<a class="ha-details" href="'+esc(href)+'" aria-label="Ver produto '+esc(p.name)+'">Ver produto</a>';
  if(purchasableFromShelf(p,o))return '<button type="button" data-retail-buy="'+esc(o.sku)+'" aria-label="Adicionar '+esc(p.name+' '+o.label)+' ao carrinho">Adicionar ao carrinho</button>'+secondary;
  if(o&&nativeProductUrl(p,o))return '<a class="ha-choose" href="'+esc(nativeProductUrl(p,o))+'">Escolher opções</a>'+secondary;
  return secondary;
}
""")
    replace("shelfAction(href)","shelfAction(href,p,offer)")
    replace('esc(img)+\'" loading="lazy" alt=""></a>\'', 'esc(img)+\'" loading="lazy" alt="\'+esc(p.name)+\'"></a>\'')
    block("""    '<div class="retail-configuration">""","    shelfPrice(p,offer)+", """    '<div class="retail-configuration">'+cardChoices(p,choices,offer)+'</div>'+
""")
    replace("+(p.sku?' (cód. '+p.sku+')':'')+'. '+p.url", "+(p.sku?' (cód. '+p.sku+')':'')+'. '+nativeProductUrl(p)")
    replace("if(!photos.length && p.img)photos.push(p.img);","if(!photos.length && safe(p.img,true))photos.push(p.img);")
    replace("...(p.photos||[])","...(p.photos||[]),...offers(p).map(o=>o.img)")
    replace("ext(p.url,'Ver imagens na loja oficial'", "ext(nativeProductUrl(p),'Ver imagens na loja oficial'")
    replace("const use=rec.applications||fields.application;", "const use=rec.applications||[];")
    block("function stockLine(", "function buyBox(", """function priceLine(p) {
  const offer=activeOffer(p),qty=document.getElementById('quantity'),button=main.querySelector('[data-add]');
  const nativeLink=document.getElementById('pf-native');
  const buyable=purchasableFromShelf(p,offer);
  const stock=offerLimit(offer)-(bag.find(l=>l.sku===offer?.sku&&l.seller===offer?.seller)?.qty||0);
  if(qty){
    qty.max=String(Math.max(1,stock));
    if(Number(qty.value)>Number(qty.max))qty.value=qty.max;
    qty.disabled=!buyable||stock<1;
    for(const step of main.querySelectorAll('[data-step]'))step.disabled=qty.disabled;
  }
  if(button){
    button.closest('.pf-buyline').hidden=!buyable;
    button.disabled=!buyable||stock<1;
  }
  const bar=main.querySelector('[data-mobile-selection]');
  if(bar&&button&&qty){
    const count=Number(qty.value);
    const valid=Number.isInteger(count)&&count>0&&count<=stock;
    bar.textContent=buyable&&valid?offer.label+' · '+currency(count*Math.round(offer.price*100)/100):stock<1?'Limite de estoque atingido':'Confira a quantidade';
    button.disabled=!buyable||stock<1;
  }
  if(nativeLink){
    const url=nativeProductUrl(p,offer);
    nativeLink.hidden=!url;
    nativeLink.href=url;
    nativeLink.textContent=!buyable&&offer?'Escolher opções na VTEX':'Ver produto e calcular frete na VTEX';
  }
  const discount=offer?offerTerms(p,offer).discount:0;
  return (discount?'<span class="pdp-off">'+discount+'% OFF</span>':'')+shelfPrice(p,offer)+
    (buyable&&stock<1?'<small role="status">Toda a quantidade disponível já está na sacola.</small>':'');
}
""")
    replace("p.sku==='HPC008'?'Suspiro':p.name", "p.name")
    block("+(p.sku==='HPC008'?", """+'<div class="pf-meta">""")
    block("""    (rec.description?'<p class="pf-lead">""","    (os.length?'<div class=\"pf-buyline\">", """    (rec.description&&rec.description.length<=260?'<p class="pf-lead">'+esc(rec.description)+'</p>':'')+
    variants+'<div class="pf-price" id="detail-price" aria-live="polite"></div>'+
""")
    block("+shippingForm(p):ext(", "function reviewSection(", """:'')+
    '<div class="pf-service"><a class="pf-inline" id="pf-native" hidden></a>'+pdWayfinding(p)+'</div></div>';
}
""")
    replace("    bundleSection(bundle)+(perfumeEssence(p)&&bundle.length?'<button data-kit-config type=\"button\" class=\"line-btn pf-config-trigger\">Montar kit de essências</button>':'')+pdTechnical(p,rec)", """    (rec.description?.length>260?productSection('descricao','Descrição',paragraphs(rec.description)):'')+
    bundleSection(bundle)+pdTechnical(p,rec)""")
    replace("  mountSampleEditor(p);mountComponentKit(p);\n","")
    replace("  invalidateFreight();\n","")
    replace("updateBundle(bundle);invalidateFreight();","updateBundle(bundle);")
    block("    if(qty){\n      qty.max=String(previewLineLimit(", "    document.getElementById('detail-price')")
    block("  function refreshQuantity()", "  const reviewForm=", """  function refreshQuantity(){document.getElementById('detail-price').innerHTML=priceLine(p);}
""")
    replace("const idx=rec.photoIndex?.[offers(p)[Number(options.value)]?.label];if(idx!=null)showMedia(p,rec,String(idx));","""const current=activeOffer(p),photos=productMedia(p,rec).photos;
        const idx=photos.indexOf(current?.img);
        if(photos.length)showMedia(p,rec,String(idx>=0?idx:(rec.photoIndex?.[current?.label]??0)));""")
    replace("  refreshVariant(selected>=0);","""  refreshVariant(!!options);
  if(requestedSku&&selected<0){
    const note=document.createElement('p');note.setAttribute('role','status');
    note.textContent=options?'A opção do link original mudou. Confira a apresentação escolhida.':'A opção do link original está indisponível.';
    document.getElementById('detail-price').after(note);
  }""")
    replace("else if('kitConfig' in b.dataset)location.hash=visitKit(p);else if(b.dataset.section)","else if(b.dataset.section)")
    block("    else if(b.dataset.volumeTarget)", "    else if(b.dataset.step)")
    replace("if(add&&selected.length){for(const {item,offer} of selected)addLine(item,offer,1);saveState();openDrawer('bag');}","if(add&&selected.length)addSelection(selected);")
    replace("if(add&&selected.length){selected.forEach(({item,offer})=>addLine(item,offer,1));saveState();openDrawer('bag');}","if(add&&selected.length)addSelection(selected);")
    block("  const featured=skuIndex.get('FV186');","  document.title='Monte seu kit por itens", """  const items=[...new Set((source.kitLook||[]).map(routeProduct))]
    .filter(item=>item&&offers(item).length&&offers(item).every(o=>purchasableFromShelf(item,o)));
  if(items.length<2){renderKit(new URLSearchParams());return;}
""")
    block("  if(items.length<2){main.innerHTML=", "  main.innerHTML='<div class=\"frame look-room\">")
    replace("Prévia demonstrativa. Valores e promoções serão confirmados pela VTEX na loja integrada.", "Frete e valor final confirmados no carrinho da VTEX.")
    replace("Condições de conjunto serão verificadas na loja.", "Confira os itens no carrinho.")
    replace("alt=\"Frascos de perfume da linha Moiselle\"", "alt=\"\"")
    block("function freeFreightMeter(", "function shelfSection(", """// A persisted row has no prices or URLs. Resolve every row against this snapshot.
function lineOffer(line){
  const item=pp.get(line?.id);
  const offer=offers(item).find(o=>o.sku===line?.sku && o.seller===line?.seller);
  return purchasableFromShelf(item,offer)?offer:null;
}
function cleanBag(lines){
  const valid=[];
  for(const row of lines){
    const o=lineOffer(row);
    if(!o||!Number.isSafeInteger(row.qty)||row.qty<1||row.qty>offerLimit(o))continue;
    if(valid.some(l=>l.sku===o.sku&&l.seller===o.seller))continue;
    valid.push({id:row.id,sku:o.sku,seller:o.seller,qty:row.qty});
  }
  return valid;
}
function addSelection(selection){
  if(!Array.isArray(selection)||!selection.length)return false;
  const next=cleanBag(bag);
  for(const {item,offer,qty=1} of selection){
    const id=key(item?.url),p=pp.get(id);
    const o=lineOffer({id,sku:offer?.sku,seller:offer?.seller});
    if(!o||p!==item||!Number.isSafeInteger(qty)||qty<1)return false;
    const existing=next.find(l=>l.sku===o.sku&&l.seller===o.seller);
    if((existing?.qty||0)+qty>offerLimit(o)){
      openDrawer('bag');
      const notice=document.createElement('p');
      notice.setAttribute('role','alert');
      notice.textContent='Quantidade acima do limite disponível para '+item.name+' · '+o.label+'.';
      dialogBody.prepend(notice);
      return false;
    }
    if(existing)existing.qty+=qty;
    else next.push({id,sku:o.sku,seller:o.seller,qty});
  }
  bag=next;saveState();openDrawer('bag');return true;
}
// https://help.vtex.com/en/docs/tutorials/how-to-assemble-the-cart-url
function vtexCartUrl(lines){
  const rows=cleanBag(lines);
  if(!rows.length||rows.length!==lines.length)return '';
  const url=new URL(vtexRoutes.checkout+'/cart/add');
  url.searchParams.set('sc','1');
  for(const {sku,qty,seller} of rows){
    url.searchParams.append('sku',sku);
    url.searchParams.append('qty',String(qty));
    url.searchParams.append('seller',seller);
  }
  return url.href;
}
""")
    block("const officialHost =", "function openDrawer(", """function renderProduct(p){productDetail(p);}
function persistAdd(p,o,qty){return addSelection([{item:p,offer:o,qty}]);}
""")
    block("const primary='<p class=\"bag-preview-note\"", "const empty='<p>Sua sacola", """const url=vtexCartUrl(bag);
const primary=url?'<p class="bag-preview-note" id="bag-preview-note">A VTEX confirma o estoque, o frete e o valor final. Os itens serão adicionados ao carrinho da loja.</p>'+
  '<a class="bag-checkout" href="'+esc(url)+'" aria-describedby="bag-preview-note">Continuar na VTEX</a>':'';
""")
    replace("cart.rows+freeFreightMeter(cart.total)+couponHelper()", "cart.rows")
    block("function bagSummary(", "function closeDrawer(", """function bagSummary(){
  bag=cleanBag(bag);
  let rows='',total=0;
  bag.forEach((line,index)=>{
    const p=pp.get(line.id),o=lineOffer(line);
    const cents=Math.round(o.price*100)*line.qty;
    total+=cents;
    const image=retailImage(p,o);
    const picture=image?'<img src="'+esc(image)+'" alt="">':'';
    const controls='<div class="line-qty"><button aria-label="Diminuir quantidade" data-line="'+index+'" data-delta="-1">−</button><span>'+line.qty+'</span>'+
      '<button aria-label="Aumentar quantidade" data-line="'+index+'" data-delta="1" '+(line.qty>=offerLimit(o)?'disabled':'')+'>+</button>'+
      '<button data-delete="'+index+'">Remover</button></div>';
    rows+='<article class="bag-line">'+picture+'<div><a class="inline" href="'+esc(shelfProductLink(p,o))+'">'+esc(p.name)+'</a>'+
      '<small>'+esc(presentationText(o.label))+'</small><strong>'+currency(cents/100)+'</strong>'+controls+'</div></article>';
  });
  // Both quantity changes and a VTEX price refresh replace these scrollable rows.
  return {rows:rows?shippingMeter(total)+rows:'',total};
}
function shippingMeter(total){
  const limit=__FREIGHT_LIMIT_CENTS__;
  if(!limit||!Number.isSafeInteger(total)||total<=0)return '';
  const target=limit+1; // The subtotal must strictly exceed the limit.
  const left=target-total;
  const title='Frete grátis no Sudeste acima de '+currency(limit/100);
  const message=left>0
    ?(left===1?'Falta ':'Faltam ')+currency(left/100)+' para atingir o valor mínimo. Consulte seu CEP no checkout.'
    :'Valor mínimo atingido. Confirme o frete pelo CEP no checkout.';
  const percent=left>0?Math.min(99,Math.floor(100*total/target)):100;
  return '<div class="pf-meter"><strong>'+title+'</strong>'+
    '<progress aria-label="'+esc(title)+'" value="'+percent+'" max="100"></progress>'+
    '<small role="status">'+message+'</small></div>';
}
function refreshBagAfterEdit(){openDrawer('bag');}
function subtotalMarkup(cart){
  return '<div class="total"><span>Subtotal dos produtos</span><strong>'+currency(cart.total/100)+'</strong></div>';
}
""".replace('__FREIGHT_LIMIT_CENTS__', str(limit_cents)))
    block("if(d.quick||d.add)", "if(d.line!==undefined", """if(d.quick||d.add){
  const p=pp.get(d.quick||d.add),qty=document.getElementById('quantity');
  if(!p||(d.add&&(!qty||!qty.reportValidity())))return;
  persistAdd(p,d.quick?offers(p)[0]:activeOffer(p),d.quick?1:Number(qty.value));return;
}
""")
    replace("previewLineLimit(bag[i].sku)", "offerLimit(lineOffer(bag[i]))")
    replace("loadKitBag();shopHeader();", "bag=cleanBag(readLocal(commerceKeys.bag));shopHeader();")
    # Apply the rules to the approved Kit Look only, leaving Compre Junto optional.
    a=s.index("function renderKitLook()")
    b=s.index("// A persisted row",a)
    look=s[a:b]
    look=look.replace("Escolha todos os itens ou só os que faltam para criar seu perfume.", "Escolha uma apresentação de cada produto para completar o kit.")
    look=look.replace("Marque os produtos e escolha a apresentação de cada um.", "Todos os itens fazem parte desta seleção.")
    look=look.replace(' checked><span>', ' checked disabled hidden><span>')
    look=look.replace('Adicionar selecionados à sacola','Adicionar kit ao carrinho')
    look=look.replace('!selected.length;', 'selected.length!==items.length;').replace('if(add&&selected.length)addSelection(selected);','if(add&&selected.length===items.length)addSelection(selected);')
    look=look.replace("const target=room.querySelector('[data-look-check=", "const target=room.querySelector('[data-look-offer=")
    look=look.replace("if(items.length<2)", "if(items.length<2||items.length!==source.kitLook.length)")
    s=s[:a]+look+s[b:]
    replace('<div class="pf-buyline"><div class="pf-step">', '<div class="pf-buyline"><span data-mobile-selection></span><div class="pf-step">')
    replace("  if(options)options.onchange=()=>refreshVariant(true);", """  if(options)options.onchange=()=>refreshVariant(true);
  document.getElementById('quantity')?.addEventListener('input',()=>{document.getElementById('detail-price').innerHTML=priceLine(p);});""")
    return s
