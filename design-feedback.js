/* Approval theme. The site generator supplies the catalogue and service links. */
;(() => {
  'use strict'
  const content = document.getElementById('conteudo')
  if (!content) return
  const contact = document.querySelector('.footer-contact')
  const pages = document.getElementById('footer-pages')
  const services = document.getElementById('footer-service')
  const enterprise = '#/atendimento?motivo=Revenda'
  const documents = '#/documentos'
  const store = '#/retirada'
  // Only populate these fields from the approved business record in the build.
  const business = source.approvedBusiness || {}

  function element(tag, label, className) {
    const node = document.createElement(tag)
    if (label) node.textContent = label
    if (className) node.className = className
    return node
  }
  function link(href, text, className) {
    const node = element('a', text, className)
    node.setAttribute('href', href)
    return node
  }
  function configureHeader() {
    const utility = document.querySelector('header .utility-inner')
    const menu = utility?.querySelector('nav')
    if (!menu) return
    const story = menu.querySelector('a[href*="quem-somos"]')
    const dealer = menu.querySelector('a[href^="#/atendimento"]')
    const prime = utility.querySelector('a[href*="prime" i]')
    if (prime) prime.textContent = 'Harmonia Prime'
    if (dealer) {
      dealer.textContent = 'Revendas e Empresas'
      dealer.setAttribute('href', enterprise)
    }
    const pickup = menu.querySelector('a[href="#/retirada"]') || link(store, 'Encontre nossa loja')
    menu.setAttribute('aria-label', 'Sobre a Harmonia e serviços')
    menu.prepend(...[story, prime, dealer, pickup].filter(Boolean))
    if (prime && pages && !pages.querySelector('a[href*="prime" i]')) {
      pages.append(prime.cloneNode(true))
    }
  }
  function configureSubmenu() {
    const panel = document.getElementById('panel')
    if (!panel) return
    // Keep the featured destination as a text link when not already listed.
    new MutationObserver(() => {
      const groups = panel.querySelector('.mega-groups')
      if (!groups) return
      panel.querySelectorAll('.mega-body .menu-icon, .mega-foot .menu-icon, .mega-picture img')
        .forEach(node => node.remove())
      const promo = panel.querySelector('.mega-picture')
      const link = promo?.querySelector('a')
      if (!link || [...panel.querySelectorAll('.mega-groups a, .mega-foot a')].some(a => a.href === link.href)) {
        promo?.remove()
      }
    }).observe(panel, { childList: true })
  }
  function configureFooter() {
    const label = contact?.querySelector('h3')
    if (label) label.textContent = 'Fale Conosco'
    const pickup = pages?.querySelector('a[href="#/retirada"]')
    if (pickup) pickup.textContent = 'Encontre nossa loja'
    const pdf = pages?.querySelector('a[href*="drive.usercontent.google.com"]')
    if (pdf) pdf.textContent = 'Guia de Receitas (PDF)'
    if (services && !services.querySelector('a[href="#/documentos"]')) {
      services.append(link(documents, 'FDS e procedência'))
    }
    const footer = document.querySelector('.footer-credits')
    if (!footer) return
    const info = element('div', '', 'ha-location')
    const company = [business.legalName, business.cnpj && 'CNPJ ' + business.cnpj].filter(Boolean)
    if (company.length) info.append(element('span', company.join(' · ')))
    if (harmoniaCare.address) {
      const address = element('address')
      address.append(link(store, harmoniaCare.address))
      info.append(address)
    }
    if (info.childElementCount) footer.before(info)
    const hours = contact?.querySelector(':scope > span')
    if (hours && business.serviceHours) hours.textContent = business.serviceHours
  }
  function recipeGuide(home) {
    const old = home.querySelector('.project-section')
    if (!old || !harmoniaCare.recipes) return
    const section = home.querySelector('.guide-section') || element('section', '', 'guide-section frame')
    section.classList.add('ha-recipe-guide')
    section.setAttribute('aria-labelledby', 'ha-recipes-title')
    const copy = section.querySelector('.guide-links') || element('div', '', 'guide-links')
    const title = element('h2', 'Guia de Receitas')
    title.id = 'ha-recipes-title'
    const actions = element('div', '', 'ha-guide-actions')
    actions.append(link(harmoniaCare.recipes, 'Baixar guia (PDF)', 'ha-download'),
      link(documents, 'Consultar FDS e procedência', 'underlink'))
    const articles = Array.from(copy.querySelectorAll(':scope > a:not(.blog-link)'))
    const blog = copy.querySelector('.blog-link')
    copy.replaceChildren(element('span', 'Passo a passo', 'ha-eyebrow'), title,
      element('p', 'Aprenda a preparar perfumes e aromatizadores. Consulte a ficha de segurança dos materiais antes de começar.'),
      actions, ...articles)
    if (blog) copy.append(blog)
    if (!section.contains(copy)) section.append(copy)
    if (!section.querySelector('.guide-image')) section.classList.add('ha-guide-text')
    old.replaceWith(section)
  }
  function customerStories(home) {
    const entries = Array.isArray(source.approvedTestimonials)
      ? source.approvedTestimonials.filter(item => item?.quote && item?.author && item.authorized === true)
      : []
    const before = home.querySelector('.support-band')
    if (!entries.length || !before || home.querySelector('.ha-stories')) return
    const section = element('section', '', 'ha-stories frame')
    section.append(element('h2', 'Quem cria com a Harmonia'))
    const quotes = element('div')
    for (const entry of entries.slice(0, 3)) {
      const item = element('figure')
      item.append(element('blockquote', entry.quote), element('figcaption', entry.author))
      quotes.append(item)
    }
    section.append(quotes)
    before.before(section)
  }
  function configurePage() {
    const home = content.querySelector(':scope > .ha-home')
    if (home) {
      recipeGuide(home)
      customerStories(home)
      // A missing unit/box pair must not remove the route for business customers.
      if (!home.querySelector('.wholesale, .ha-partner')) {
        const partner = element('section', '', 'frame ha-partner')
        const copy = element('div')
        copy.append(element('h2', 'Revendas e Empresas'),
          element('p', 'Fale com a nossa equipe sobre materiais, embalagens e quantidades para sua produção.'))
        partner.append(copy, link(enterprise, 'Falar com a equipe', 'ha-download'))
        home.querySelector('.ha-stories, .support-band')?.before(partner)
      }
      home.querySelector('.creation-actions a[href="#/atendimento"]')?.setAttribute('href', enterprise)
    }
    // The original catalogue renderer owns the price query and the removable
    // chips for bookmarked URLs. Keep those chips even without the slider.
    const range = content.querySelector('.catalog-facets .price-facet')
    if (range) range.open = false
    const form = content.querySelector('form[data-contact]')
    if (form) {
      const reason = form.elements.namedItem('motivo')
      if (reason && routeParts().params.get('motivo') === 'Revenda') reason.value = 'Revenda'
      const hours = content.querySelector('.service-channels > div:last-child dd')
      if (hours && business.serviceHours) hours.textContent = business.serviceHours
    }
  }
  configureHeader()
  configureSubmenu()
  configureFooter()
  configurePage()
  // Navigation replaces the children of <main>. Ignore shelf, SKU and bag updates.
  new MutationObserver(configurePage).observe(content, { childList: true })
})()
