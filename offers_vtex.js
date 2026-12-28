function vtPaymentOptions(sale){
  let pix=null,card=null;
  for(const r of Array.isArray(sale.Installments)?sale.Installments:[]){
    if(!r||r.InterestRate!==0)continue;
    const count=r.NumberOfInstallments,value=r.Value,total=r.TotalValuePlusInterestRate;
    if(!Number.isInteger(count)||count<1||count>48||!Number.isFinite(total)||total<=0||!Number.isFinite(value)||value<=0||Math.abs(value*count-total)>count*.01+.000001)continue;
    const name=String(r.PaymentSystemName||'').trim().toLowerCase(),group=String(r.PaymentSystemGroupName||'').toLowerCase();
    if((name==='pix'||group==='pix')&&count===1&&total<=sale.Price)pix=value;
    else if((['creditcardpaymentgroup','creditcard'].includes(group)||['visa','mastercard','amex','elo','hipercard'].includes(name))&&Math.abs(total-sale.Price)<.005&&count>(card?.count||0))card={count,value};
  }
  return {pix,card};
}
// The server enables this only if VTEX explicitly accepts the Pages origin.
// A visitor never sends account data, credentials, basket contents or a postcode.
const lastOfferCheck = new Map(), vtPending = new Map();
const syncDate = 'Catálogo VTEX atualizado em '+source.vtexCatalog.display+' (Brasília).';
function priceNote(container,message){
  if(!container)return;
  const line=document.createElement('small');
  line.className='vtex-updated';line.setAttribute('role','status');
  line.textContent=message;
  container.append(line);
}
function freshOffer(p){
  const api=source.vtexCatalog.liveApi;
  if(!api)return Promise.resolve(null);
  if(Date.now()-(lastOfferCheck.get(p.id)||0)<45000)return Promise.resolve(true);
  if(vtPending.has(p.id))return vtPending.get(p.id);
  const job=(async()=>{
    const control=new AbortController(),timeout=setTimeout(()=>control.abort(),4200);
    try{
      const url=new URL(api);
      url.searchParams.set('sc','1');url.searchParams.set('fq','productId:'+p.id);
      const response=await fetch(url,{signal:control.signal,credentials:'omit',cache:'no-store',redirect:'error',referrerPolicy:'no-referrer'});
      if(!response.ok)return null;
      const records=await response.json();
      if(!Array.isArray(records)||records.length>1)return null;
      const raw=records[0];
      if(raw&&(String(raw.productId)!==p.id||!Array.isArray(raw.items)))return null;
      const next=p.offers.map(o=>{
        const item=raw?.items.find(row=>String(row.itemId)===o.sku);
        const sale=item?.sellers?.find(s=>String(s.sellerId)===o.seller)?.commertialOffer;
        if(sale?.IsAvailable!==true||!Number.isFinite(sale.Price)||sale.Price<=0||!Number.isFinite(sale.AvailableQuantity)||sale.AvailableQuantity<1)
          return {available:false,qty:0};
        const listPrice=Number.isFinite(sale.ListPrice)&&sale.ListPrice>sale.Price?sale.ListPrice:sale.Price;
        return {available:true,qty:Math.min(99,Math.floor(sale.AvailableQuantity)),price:sale.Price,listPrice,payments:vtPaymentOptions(sale)};
      });
      p.offers.forEach((o,i)=>Object.assign(o,next[i]));
      lastOfferCheck.set(p.id,Date.now());
      return true;
    }catch{return null;}
    finally{clearTimeout(timeout);vtPending.delete(p.id);}
  })();
  vtPending.set(p.id,job);return job;
}
async function refreshPDP(p){
  const box=document.getElementById('detail-price');
  if(!box)return;
  if(!p.offers.length||!source.vtexCatalog.liveApi){priceNote(box,syncDate);return;}
  const selected=activeOffer(p),old=offers(p);
  const ok=await freshOffer(p);
  if(!box.isConnected||document.getElementById('detail-price')!==box)return;
  if(ok){
    if(old.length!==offers(p).length){
      productDetail(p);
    }else box.innerHTML=priceLine(p);
    for(const article of main.querySelectorAll('.retail-card[data-retail-id]')){
      if(article.dataset.retailId===key(p.url))article.outerHTML=card(p,selected?.sku);
    }
  }
  priceNote(document.getElementById('detail-price'),ok?'Preço e disponibilidade consultados na VTEX.':syncDate);
}
async function refreshCart(){
  const link=dialogBody.querySelector('.bag-checkout');
  if(!link)return;
  const rows=bag.map(row=>pp.get(row.id)),anchor=link.getAttribute('href');
  const updated=rows.filter(p=>Date.now()-(lastOfferCheck.get(p.id)||0)>=45000);
  if(!source.vtexCatalog.liveApi||!updated.length){
    priceNote(dialogBody.querySelector('.bag-footer'),source.vtexCatalog.liveApi?'Ofertas conferidas na VTEX.':syncDate);return;
  }
  link.removeAttribute('href');link.setAttribute('aria-disabled','true');
  link.textContent='Conferindo disponibilidade…';
  const status=await Promise.all([...new Set(updated)].map(freshOffer));
  if(!link.isConnected)return;
  const valid=cleanBag(bag);
  if(valid.length!==bag.length){
    bag=valid;saveState();openDrawer('bag');
    priceNote(dialogBody,'A disponibilidade mudou. Removemos os itens sem quantidade suficiente. Confira a sacola.');return;
  }
  const summary=bagSummary();
  dialogBody.querySelector('.bag-scroll').innerHTML=summary.rows;
  dialogBody.querySelector('.bag-footer .total').outerHTML=subtotalMarkup(summary);
  link.href=anchor;link.removeAttribute('aria-disabled');link.textContent='Continuar na VTEX';
  priceNote(dialogBody.querySelector('.bag-footer'),status.every(Boolean)?'Ofertas conferidas na VTEX.':syncDate);
}
