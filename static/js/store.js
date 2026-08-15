/* Marla Perfumaria - loja (front-end)
   Produtos vêm do backend Flask via window.PRODUCTS (renderizado pelo Jinja).
   Fotos reais enviadas pelo admin aparecem automaticamente (product.image). */

const products = window.PRODUCTS || [];
let activeFamily = 'Todas';
let selectedPay = 'pix';
let cart = JSON.parse(localStorage.getItem('marla_cart') || '[]');

function money(v){ return 'R$ ' + Number(v).toFixed(2).replace('.', ','); }
function photoUrl(p){ return p.image ? `/static/uploads/${p.image}` : null; }

function showToast(msg){
  const t = document.getElementById('toast');
  document.getElementById('toastMsg').textContent = msg;
  t.classList.add('show');
  setTimeout(() => t.classList.remove('show'), 2600);
}

function filterFamily(f){
  activeFamily = f;
  document.querySelectorAll('.chip').forEach(c => c.classList.toggle('active', c.textContent.trim() === f));
  renderGrid();
  document.getElementById('catalogo').scrollIntoView({behavior:'smooth'});
}

function renderGrid(){
  const grid = document.getElementById('productGrid');
  const list = activeFamily === 'Todas' ? products : products.filter(p => p.family === activeFamily);
  if(!list.length){
    grid.innerHTML = `<div class="empty-state"><i class="fa-solid fa-flask"></i><p>Nenhum produto nessa família ainda.</p></div>`;
    return;
  }
  grid.innerHTML = list.map(p => {
    const photo = photoUrl(p);
    const media = photo
      ? `<img class="product-photo" src="${photo}" alt="${p.name}">`
      : `<div class="mini-bottle"><div class="cap"></div><div class="body" style="background:linear-gradient(160deg,var(--lilac-soft),#fff)"></div></div>`;
    return `
    <div class="card" onclick="openProduct('${p.id}')">
      <div class="card-media">
        <span class="badge">${p.cat}</span>
        <button class="fav" onclick="event.stopPropagation()"><i class="fa-regular fa-heart"></i></button>
        ${media}
      </div>
      <div class="card-body">
        <div class="fam">${p.family}</div>
        <h3>${p.name}</h3>
        <div class="desc">${p.desc}</div>
        <div class="card-footer">
          <div class="price">${money(p.price)}<br><small>ou 3x sem juros</small></div>
          <button class="add-btn" onclick="event.stopPropagation(); addToCart('${p.id}')"><i class="fa-solid fa-plus"></i></button>
        </div>
      </div>
    </div>`;
  }).join('');
}

function pyrPct(text){ return text && text !== 'Variado' ? 85 : 40; }

function openProduct(id){
  const p = products.find(x => x.id === id);
  if(!p) return;
  const photo = photoUrl(p);
  const media = photo
    ? `<img class="product-photo" src="${photo}" alt="${p.name}">`
    : `<div class="bottle"><div class="cap"></div><div class="neck"></div><div class="body"></div></div>`;
  document.getElementById('pmContent').innerHTML = `
    <div class="pm-media">${media}</div>
    <div class="pm-info">
      <div class="fam">${p.family} · ${p.cat}</div>
      <h2>${p.name}</h2>
      <div class="desc">${p.desc}</div>
      <div class="pyramid">
        <div class="pyr-row"><div class="pyr-label">Topo</div><div class="pyr-bar"><span style="width:${pyrPct(p.top)}%"></span></div></div>
        <div style="margin:-4px 0 10px 76px;font-size:.72rem;color:var(--ink-soft);">${p.top}</div>
        <div class="pyr-row"><div class="pyr-label">Coração</div><div class="pyr-bar"><span style="width:${pyrPct(p.heart)}%"></span></div></div>
        <div style="margin:-4px 0 10px 76px;font-size:.72rem;color:var(--ink-soft);">${p.heart}</div>
        <div class="pyr-row"><div class="pyr-label">Fundo</div><div class="pyr-bar"><span style="width:${pyrPct(p.base)}%"></span></div></div>
        <div style="margin:-4px 0 0 76px;font-size:.72rem;color:var(--ink-soft);">${p.base}</div>
      </div>
      <div class="pm-price-row">
        <div class="pm-price">${money(p.price)}</div>
        <button class="btn btn-primary" onclick="addToCart('${p.id}');closeModal('productModal')"><i class="fa-solid fa-bag-shopping"></i> Adicionar</button>
      </div>
    </div>`;
  openModal('productModal');
}

function addToCart(id){
  const existing = cart.find(c => c.id === id);
  if(existing) existing.qty++; else cart.push({id, qty:1});
  localStorage.setItem('marla_cart', JSON.stringify(cart));
  renderCart();
  showToast('Produto adicionado à sacola');
}
function changeQty(id, delta){
  const item = cart.find(c => c.id === id);
  if(!item) return;
  item.qty += delta;
  if(item.qty <= 0) cart = cart.filter(c => c.id !== id);
  localStorage.setItem('marla_cart', JSON.stringify(cart));
  renderCart();
}
function removeFromCart(id){
  cart = cart.filter(c => c.id !== id);
  localStorage.setItem('marla_cart', JSON.stringify(cart));
  renderCart();
}
function cartTotal(){
  return cart.reduce((sum, c) => {
    const p = products.find(x => x.id === c.id);
    return sum + (p ? p.price * c.qty : 0);
  }, 0);
}
function renderCart(){
  const body = document.getElementById('cartBody');
  const foot = document.getElementById('cartFoot');
  const countEl = document.getElementById('cartCount');
  const totalQty = cart.reduce((s, c) => s + c.qty, 0);
  countEl.textContent = totalQty;
  countEl.style.display = totalQty ? 'flex' : 'none';
  if(!cart.length){
    body.innerHTML = `<div class="empty-state"><i class="fa-solid fa-bag-shopping"></i><p>Sua sacola está vazia.</p></div>`;
    foot.style.display = 'none';
    return;
  }
  body.innerHTML = cart.map(c => {
    const p = products.find(x => x.id === c.id);
    if(!p) return '';
    const photo = photoUrl(p);
    const thumb = photo ? `<img src="${photo}" alt="${p.name}">` : `<i class="fa-solid fa-spray-can-sparkles"></i>`;
    return `
      <div class="cart-item">
        <div class="thumb">${thumb}</div>
        <div class="info">
          <h4>${p.name}</h4>
          <div class="fam">${p.family}</div>
          <div class="qty-row">
            <button onclick="changeQty('${p.id}',-1)">−</button>
            <span>${c.qty}</span>
            <button onclick="changeQty('${p.id}',1)">+</button>
            <span class="rm" onclick="removeFromCart('${p.id}')">Remover</span>
          </div>
        </div>
        <div class="line-price">${money(p.price * c.qty)}</div>
      </div>`;
  }).join('');
  foot.style.display = 'block';
  const total = cartTotal();
  document.getElementById('cartSubtotal').textContent = money(total);
  document.getElementById('cartTotal').textContent = money(total);
  document.getElementById('ckTotal').textContent = money(selectedPay === 'pix' ? total * 0.95 : total);
}

function openCart(){ document.getElementById('cartDrawer').classList.add('show'); document.getElementById('overlay').classList.add('show'); }
function closeCart(){ document.getElementById('cartDrawer').classList.remove('show'); document.getElementById('overlay').classList.remove('show'); }
function openModal(id){ document.getElementById(id).classList.add('show'); }
function closeModal(id){ document.getElementById(id).classList.remove('show'); }

function openCheckout(){
  if(!cart.length){ showToast('Sua sacola está vazia'); return; }
  if(!window.CUSTOMER_LOGGED){
    showToast('Entre na sua conta para finalizar a compra');
    setTimeout(() => { window.location.href = '/conta/entrar'; }, 900);
    return;
  }
  closeCart();
  openModal('checkoutModal');
  renderCart();
}
function selectPay(type){
  selectedPay = type;
  document.querySelectorAll('.pay-method').forEach(el => el.classList.toggle('active', el.dataset.pay === type));
  document.getElementById('payPix').classList.toggle('hidden', type !== 'pix');
  document.getElementById('payCredit').classList.toggle('hidden', type !== 'credit');
  const total = cartTotal();
  document.getElementById('ckTotal').textContent = money(type === 'pix' ? total * 0.95 : total);
}

async function finalizeOrder(){
  const name = document.getElementById('ckName').value.trim();
  const phone = document.getElementById('ckPhone').value.trim();
  const street = document.getElementById('ckStreet').value.trim();
  const number = document.getElementById('ckNumber').value.trim();
  if(!name || !phone){ showToast('Preencha nome e telefone'); return; }
  if(!street || !number){ showToast('Preencha o endereço de entrega'); return; }
  const total = cartTotal();
  const finalTotal = selectedPay === 'pix' ? total * 0.95 : total;
  const payload = {
    name, phone,
    email: document.getElementById('ckEmail').value.trim(),
    address: {
      street,
      number,
      neighborhood: document.getElementById('ckNeighborhood').value.trim(),
      city: document.getElementById('ckCity').value.trim(),
      state: document.getElementById('ckState').value.trim(),
      zip: document.getElementById('ckZip').value.trim()
    },
    items: cart.map(c => {
      const p = products.find(x => x.id === c.id);
      return {id: c.id, qty: c.qty, name: p ? p.name : ''};
    }),
    payment: selectedPay === 'pix' ? 'Pix' : 'Cartão de Crédito',
    total: finalTotal
  };
  try{
    const res = await fetch('/api/checkout', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(payload)
    });
    const data = await res.json();
    if(data.ok){
      cart = [];
      localStorage.setItem('marla_cart', JSON.stringify(cart));
      renderCart();
      closeModal('checkoutModal');
      showToast('Pedido ' + data.order_id + ' realizado com sucesso!');
    }else{
      showToast('Não foi possível concluir o pedido');
    }
  }catch(err){
    showToast('Erro de conexão com o servidor');
  }
}

function dismissWelcome(){ sessionStorage.setItem('marla_welcome_seen', '1'); }
function maybeShowWelcome(){
  const modal = document.getElementById('welcomeModal');
  if(!modal) return; // já está logado
  if(sessionStorage.getItem('marla_welcome_seen')) return;
  setTimeout(() => openModal('welcomeModal'), 600);
}

renderGrid();
renderCart();
maybeShowWelcome();
