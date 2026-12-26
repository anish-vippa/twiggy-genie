const $=s=>document.querySelector(s);
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const money=n=>'₹'+Number(n).toLocaleString('en-IN');
const paths={
 home:'<path d="m3 10 9-7 9 7v11h-6v-7H9v7H3Z"/>',
 trending:'<path d="m3 17 6-7 5 4 8-10m-6 0h6v6"/>',
 clock:'<circle cx="12" cy="12" r="9"/><path d="M12 6v6l4 3"/>',
 heart:'<path d="M12 21 3.5 12C-2 5 7 0 12 7c5-7 14-2 8.5 5Z"/>',
 bag:'<path d="M4 8h16l1 13H3Zm4 0V6a4 4 0 0 1 8 0v2"/>',
 users:'<circle cx="9" cy="8" r="4"/><path d="M2 21v-3a7 7 0 0 1 14 0v3"/>',
 settings:'<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3"/>',
 help:'<circle cx="12" cy="12" r="9"/><path d="M9 8q3-4 6 0 2 3-3 5v2m0 3h.1"/>',
 user:'<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
 sparkle:'<path d="m12 2 2.4 7.4L22 12l-7.6 2.6L12 22l-2.4-7.4L2 12l7.6-2.6Z"/>',
 grid:'<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
 cart:'<path d="M2 4h3l3 12h11l3-9H6"/><circle cx="10" cy="20" r="1.5"/><circle cx="18" cy="20" r="1.5"/>',
 mic:'<rect x="9" y="2" width="6" height="13" rx="3"/><path d="M5 10v2a7 7 0 0 0 14 0v-2m-7 9v3"/>',
 search:'<circle cx="10" cy="10" r="6"/><path d="m15 15 6 6"/>',
 leaf:'<path d="M4 20Q2 5 21 3q0 18-17 17Zm0 0L17 8"/>',
 wallet:'<rect x="3" y="5" width="18" height="15" rx="3"/><path d="M21 10h-6v5h6"/>'
};
function ico(n){return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+(paths[n]||'')+'</svg>'}
document.querySelectorAll('[data-icon]').forEach(e=>e.innerHTML=ico(e.dataset.icon));
let s={profile:null,cart:{items:[],total:0,budget:0,eta:0},cities:[],context:{},last:null,conversation:null,mode:'chat',favorites:JSON.parse(localStorage.getItem('twiggy-favs')||'[]')};
let modal='',toastTimer,searchTimer,controller;
let browse={offset:0,category:'',restaurant:''};
let group=JSON.parse(localStorage.getItem('twiggy-group')||'{"names":[],"assigned":{}}');
async function api(path,method='GET',body){
 const r=await fetch(path,{method,headers:body?{'Content-Type':'application/json'}:{},body:body?JSON.stringify(body):undefined});
 const v=await r.json();if(!r.ok)throw Error(v.message||'Please check your input.');return v;
}
function toast(t){$('#toast').textContent=t;$('#toast').style.display='block';clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('#toast').style.display='none',3000)}
function dialog(title,html,kind){modal=kind;$('#dialog-title').textContent=title;$('#dialog-body').innerHTML=html;if(!$('#dialog').open)$('#dialog').showModal()}
function closePanels(){document.querySelectorAll('.sidebar,.cart-panel,.scrim').forEach(e=>e.classList.remove('open'))}
function panel(which){closePanels();$(which).classList.add('open');$('#scrim').classList.add('open')}
function sync(){
 const p=s.profile,c=s.cart;if(!p)return;
 $('#profile-name').textContent=p.name;$('#profile-city').textContent=p.city;$('#avatar').textContent=p.name[0]?.toUpperCase()||'G';
 $('#pref-diet').innerHTML=ico('leaf')+esc(p.diet);
 $('#pref-allergy').innerHTML=ico('leaf')+'Allergy: '+esc(p.allergens.join(', ')||'None listed');
 $('#pref-budget').innerHTML=ico('wallet')+'Budget: '+money(p.budget);
 $('#explore-city').textContent=p.city;
 const n=c.items.reduce((a,d)=>a+d.quantity,0);
 $('#side-count').textContent=n+' item'+(n===1?'':'s');$('#bottom-count').textContent=n;
 $('#open-cart').classList.toggle('empty-cart-btn',!n);
 $('#cart-items').innerHTML=c.items.length?c.items.map(d=>'<div class="cart-line"><div class="cart-thumb">'+cardArt(d.id,d.name)+'</div><div class="cart-line-info"><b>'+esc(d.name)+'</b><small>'+esc(d.restaurant)+'</small><b>'+money(d.price)+'</b><div class="qty"><button data-qty="'+d.id+'" data-value="'+(d.quantity-1)+'">−</button>'+d.quantity+'<button data-qty="'+d.id+'" data-value="'+(d.quantity+1)+'">+</button><button data-qty="'+d.id+'" data-value="0" aria-label="Remove item">×</button></div></div></div>').join(''):
 '<div class="empty-cart"><img src="/assets/brand.svg" alt="">Your cart is waiting for a delicious choice.</div>';
 $('#cart-footer').innerHTML='<div class="summary-row"><span>Item total</span><b>'+money(c.subtotal||0)+'</b></div><div class="summary-row"><span>Delivery fee</span><b>Free</b></div><div class="summary-row total"><span>Total</span><span>'+money(c.total)+'</span></div>'+
 '<div class="budget-box '+(c.within_budget?'':'warn')+'">'+(c.within_budget?'✓ Within your '+money(c.budget)+' budget':'Budget exceeded')+'</div>'+
 '<button class="review-btn" id="preview" '+(!c.items.length?'disabled':'')+'>Review Order →</button>'+
 (c.items.length?'<div class="eta-box">◷ Estimated delivery<br><b>'+c.eta+' minutes</b></div>':'');
}
function card(d,reason='',quantity=1){
 return '<article class="dish-card"><div class="food-art">'+cardArt(d.id,d.name)+'<button class="fav-btn '+(s.favorites.includes(d.id)?'saved':'')+'" data-fav="'+d.id+'" aria-label="Favourite '+esc(d.name)+'">'+ico('heart')+'</button></div>'+
 '<div class="card-body"><div class="card-meta"><span>'+esc(d.cuisine)+'</span><span class="rating">★ '+Number(d.rating).toFixed(1)+'</span></div>'+
 '<h3 class="dish-name">'+esc(d.name)+'</h3><div class="restaurant-name">'+esc(d.restaurant)+' · '+d.eta+' min · '+esc(d.veg_type)+'</div>'+
 (reason?'<div class="reason">'+esc(reason)+'</div>':'')+
 '<div class="card-bottom"><span class="price">'+money(d.price)+'</span><button class="add-btn" data-add="'+d.id+'" data-quantity="'+quantity+'">+ Add'+(quantity>1?' '+quantity:'')+'</button></div></div></article>';
}
async function add(id,quantity=1){try{s.cart=await api('/api/cart','POST',{dish_id:id,quantity});s.last=id;sync();toast('Added to cart')}catch(e){toast(e.message)}}
function mode(m){
 s.mode=m;document.body.classList.toggle('explore-mode',m==='explore');
 $('#chat-view').hidden=m!=='chat';$('#explore-view').hidden=m!=='explore';
 document.querySelectorAll('.mode-toggle button').forEach(b=>b.classList.toggle('mode-active',b.dataset.mode===m));
 closePanels();if(m==='explore')explore().catch(e=>toast(e.message));$('.main-area').scrollTop=0;
}
function newChatView(c){s.conversation=c.id;s.context={};s.last=null;$('#chat-scroll').innerHTML='';$('#conversation').hidden=true;$('#welcome').hidden=false;$('#home-recs').hidden=false;$('#chat-input').value='';mode('chat');restoreChat(c)}
async function newChat(){newChatView(await api('/api/conversations','POST'))}
function restoreChat(c){
 s.conversation=c.id;if(!c.turns.length)return;
 const box=$('#chat-scroll');$('#welcome').hidden=true;$('#home-recs').hidden=true;$('#conversation').hidden=false;
 for(const t of c.turns){const v=t.reply;
  box.insertAdjacentHTML('beforeend','<div class="bubble user-bubble">'+esc(t.prompt)+'</div><div class="bubble assistant-bubble">'+esc(v.message)+'</div>');
  if(v.items?.length)box.insertAdjacentHTML('beforeend','<div class="recommend-grid">'+v.items.map(d=>card(d,'',v.quantity||1)).join('')+'</div>');
  if(v.context)s.context=v.context;if(v.last_dish)s.last=v.last_dish;
 }
}
async function send(text){
 text=text.trim();if(!text||controller)return;
 $('#welcome').hidden=true;$('#home-recs').hidden=true;$('#conversation').hidden=false;
 const box=$('#chat-scroll');box.insertAdjacentHTML('beforeend','<div class="bubble user-bubble">'+esc(text)+'</div>');
 $('#chat-input').value='';$('#send-btn').textContent='■';$('#send-btn').setAttribute('aria-label','Stop response');controller=new AbortController();
 let timedOut=false;const timeout=setTimeout(()=>{timedOut=true;controller?.abort()},180000);
 let streamed=null;
 try{
  const r=await fetch('/api/assistant',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text,last_dish:s.last,context:s.context,conversation_id:s.conversation}),signal:controller.signal});
  if(!r.ok)throw Error('Genie is unavailable.');
  const reader=r.body.getReader(),dec=new TextDecoder();let buf='';
  while(true){const {done,value}=await reader.read();if(done)break;buf+=dec.decode(value,{stream:true});const lines=buf.split('\n');buf=lines.pop();
   for(const line of lines){if(!line)continue;const e=JSON.parse(line);
    if(e.event==='tool')box.insertAdjacentHTML('beforeend','<div class="trace">↳ '+esc(e.name)+'</div>');
    if(e.event==='notice')box.insertAdjacentHTML('beforeend','<div class="trace">'+esc(e.text)+'</div>');
    if(e.event==='state'&&e.cart){s.cart=e.cart;if(e.last_dish)s.last=e.last_dish;sync()}
    if(e.event==='delta'){if(!streamed){streamed=document.createElement('div');streamed.className='bubble assistant-bubble';box.append(streamed)}streamed.textContent+=e.text}
    if(e.event==='reply'){
     const v=e.data;if(!streamed||v.error)box.insertAdjacentHTML('beforeend','<div class="bubble assistant-bubble">'+esc(v.message)+'</div>');
     if(v.items?.length)box.insertAdjacentHTML('beforeend','<div class="recommend-grid">'+v.items.map(d=>card(d,(v.context?.filters?.category?'Matches '+v.context.filters.category+' craving · ':'')+'Listed allergens: '+(d.allergens.join(', ')||'none'),v.quantity||1)).join('')+'</div>');
     if(v.cart){s.cart=v.cart;sync()}if(v.context)s.context=v.context;if(v.last_dish)s.last=v.last_dish;
     if(v.preview)renderPreview(v.preview);
    }
   }box.scrollTop=box.scrollHeight;
  }
 }catch(e){if(timedOut||e.name!=='AbortError')box.insertAdjacentHTML('beforeend','<div class="bubble assistant-bubble">'+esc(timedOut?'Genie took too long. Please try again.':e.message)+'</div>')}
 finally{clearTimeout(timeout);controller=null;$('#send-btn').textContent='➤';$('#send-btn').setAttribute('aria-label','Send message');box.scrollTop=box.scrollHeight}
}
async function home(){const r=await api('/api/recommendations');$('#home-grid').innerHTML=r.dishes.slice(0,4).map(d=>card(d)).join('')}
async function discover(append=false){
 if(!append)browse.offset=0;
 const p=new URLSearchParams({query:$('#search').value,limit:24,offset:browse.offset});
 if(browse.category)p.set('category',browse.category);if(browse.restaurant)p.set('restaurant_id',browse.restaurant);
 const f=$('.filter.selected')?.dataset.filter;
 if(f==='spicy')p.set('min_spice',4);if(f==='jain')p.set('diet','jain');if(f==='budget')p.set('max_price',300);
 const r=await api('/api/dishes?'+p);const html=r.dishes.map(d=>card(d)).join('');
 if(append)$('#dish-grid').insertAdjacentHTML('beforeend',html);else $('#dish-grid').innerHTML=html||'<p class="empty">No matching dishes.</p>';
 browse.offset+=r.dishes.length;$('#result-count').textContent=browse.offset+' dishes shown';$('#load-more').hidden=r.dishes.length<24;
}
async function explore(){
 const [popular,quick,budget,rec,orders,restaurants]=await Promise.all([
  api('/api/dishes?limit=16'),api('/api/dishes?quick=true&limit=8'),api('/api/dishes?affordable=true&limit=8'),
  api('/api/recommendations'),api('/api/orders'),api('/api/restaurants')]);
 const counts=new Map();
 orders.orders.filter(o=>o.status!=='Cancelled').forEach(o=>o.items.forEach(d=>counts.set(d.id,(counts.get(d.id)||0)+d.quantity)));
 const recent=[...counts.keys()].sort((a,b)=>counts.get(b)-counts.get(a));
 const recentD=await Promise.all(recent.slice(0,8).map(id=>api('/api/dish/'+id)));
 const section=(title,items,featured=false)=>'<section class="explore-section"><div class="section-head"><h2>'+title+'</h2>'+(featured?'<div class="carousel-controls"><button data-slide="-1" aria-label="Previous picks">←</button><button data-slide="1" aria-label="Next picks">→</button></div>':'')+'</div><div class="carousel" '+(featured?'data-featured="true"':'')+'>'+items.map(d=>card(d)).join('')+'</div></section>';
 $('#explore-sections').innerHTML=section('Popular catalogue picks',popular.dishes,true)+
  (recentD.length?section('Frequently Ordered',recentD):'')+section('You Might Like',rec.dishes.slice(0,8))+
  '<section class="explore-section"><h2>What’s on Your Mind?</h2><div class="category-list">'+['dessert','snack','rice','curry','salad','noodles'].map(c=>'<button data-category="'+c+'">'+c+'</button>').join('')+'</div></section>'+
  '<section class="explore-section"><h2>Top-Rated Restaurants</h2><div class="category-list">'+restaurants.restaurants.slice(0,6).map(r=>'<button data-restaurant="'+r.id+'">'+esc(r.name)+' ★ '+r.rating+'</button>').join('')+'</div></section>'+
  section('Quick Delivery',quick.dishes)+section('Budget-Friendly Meals',budget.dishes)+
  '<section class="explore-section"><h2>Explore All Restaurants</h2><div class="category-list">'+restaurants.restaurants.map(r=>'<button data-restaurant="'+r.id+'">'+esc(r.name)+'</button>').join('')+'</div></section>';
 await discover();
}
function profileDialog(){
 const p=s.profile;
 dialog('Your preferences','<form id="profile-form"><label class="field">Name<input name="name" value="'+esc(p.name)+'" required></label>'+
 '<label class="field">City<select name="city">'+s.cities.map(c=>'<option '+(c===p.city?'selected':'')+'>'+esc(c)+'</option>').join('')+'</select></label>'+
 '<label class="field">Diet<select name="diet">'+['veg','jain','eggetarian','nonveg'].map(d=>'<option '+(d===p.diet?'selected':'')+'>'+d+'</option>').join('')+'</select></label>'+
 '<label class="field">Listed allergen exclusions<input name="allergens" value="'+esc(p.allergens.join(', '))+'"></label>'+
 '<p class="muted">Verify ingredients and cross-contact with the restaurant.</p>'+
 '<label class="field">Budget ₹<input name="budget" type="number" min="1" max="100000" value="'+p.budget+'"></label>'+
 '<label class="field">Language<select name="language">'+['English','Hinglish'].map(l=>'<option '+(l===p.language?'selected':'')+'>'+l+'</option>').join('')+'</select></label><button class="primary">Save preferences</button></form>','profile');
}
function renderPreview(p){
 dialog('Review your order',p.items.map(d=>'<div class="line-item"><span>'+esc(d.name)+' × '+d.quantity+'</span><b>'+money(d.price*d.quantity)+'</b></div>').join('')+
 '<div class="line-item"><span>Delivery</span><b>Free</b></div><div class="line-item"><b>Total</b><b>'+money(p.total)+'</b></div>'+
 (p.additional_confirmation?'<label class="field"><span><input type="checkbox" id="extra-confirm"> Confirm high-value order</span></label>':'')+
 '<div class="dialog-actions"><button class="primary" id="place" data-confirm="'+esc(p.confirmation_id)+'">Confirm order</button></div>','preview');
}
async function preview(){try{renderPreview(await api('/api/preview','POST'));closePanels()}catch(e){toast(e.message)}}
async function orders(){
 const r=await api('/api/orders');dialog('My orders',r.orders.map(o=>'<div class="line-item"><div><b>'+esc(o.items[0]?.name)+'</b><br><small>'+esc(o.status)+' · '+money(o.total)+'</small></div>'+
 (['PLACED','ACCEPTED','PREPARING'].includes(o.status)?'<button class="subtle-btn" data-cancel="'+o.id+'">Cancel</button>':'')+'</div>').join('')||'<p class="empty">No orders yet.</p>','orders');
}
function groupDialog(){
 const save=()=>localStorage.setItem('twiggy-group',JSON.stringify(group));
 dialog('Group planning','<p class="muted">Plan a shared cart on this device. Assign each dish to a participant.</p>'+
 '<form id="group-form"><label class="field">Participant name<input name="participant" maxlength="40" required></label><button class="primary">Add participant</button></form>'+
 '<p class="muted">'+esc(group.names.join(', ')||'No participants yet')+'</p>'+
 s.cart.items.map(d=>'<label class="field">'+esc(d.name)+' × '+d.quantity+'<select data-assign="'+d.id+'"><option value="">Unassigned</option>'+
 group.names.map(n=>'<option '+(group.assigned[d.id]===n?'selected':'')+'>'+esc(n)+'</option>').join('')+'</select></label>').join('')+
 group.names.map(n=>'<div class="summary-row"><span>'+esc(n)+'</span><b>'+money(s.cart.items.filter(d=>group.assigned[d.id]===n).reduce((a,d)=>a+d.price*d.quantity,0))+'</b></div>').join('')+
 '<button class="subtle-btn" data-mode="explore">Explore dishes</button>','group');
 $('#dialog-body').onchange=e=>{if(e.target.dataset.assign){group.assigned[e.target.dataset.assign]=e.target.value;save();groupDialog()}};
}
async function showSide(kind){
 closePanels();
 if(kind==='conversations'){const r=await api('/api/conversations');dialog('Chat history',r.conversations.filter(c=>c.title).map(c=>'<button class="restaurant-option" data-conversation="'+esc(c.id)+'"><b>'+esc(c.title)+'</b><small>'+esc(new Date(c.created*1000).toLocaleString())+'</small></button>').join('')||'<p class="empty">No saved conversations yet.</p>','conversations');return}
 if(kind==='home'){mode('chat');return}
 if(kind==='orders'){await orders();return}
 if(kind==='group'){groupDialog();return}
 let rows=[];
 if(kind==='favorites')rows=await Promise.all(s.favorites.map(id=>api('/api/dish/'+id).catch(()=>null)));
 if(kind==='recent'){const r=await api('/api/orders');const ids=[...new Set(r.orders.flatMap(o=>o.items.map(d=>d.id)))];rows=await Promise.all(ids.map(id=>api('/api/dish/'+id).catch(()=>null)))}
 if(kind==='popular')rows=(await api('/api/dishes?limit=12')).dishes;
 dialog(kind==='favorites'?'Favourites':kind==='recent'?'Recently ordered':'Popular picks','<div class="recommend-grid">'+rows.filter(Boolean).map(d=>card(d)).join('')+'</div>'+(rows.length?'':'<p class="empty">Nothing here yet.</p>'),kind);
}
document.addEventListener('click',async e=>{
 const b=e.target.closest('button');if(!b)return;
 try{
  if(b.dataset.mode){if($('#dialog').open)$('#dialog').close();mode(b.dataset.mode);return}
  if(b.dataset.conversation){const c=await api('/api/conversations/'+encodeURIComponent(b.dataset.conversation)+'/select','POST');await newChatView(c);$('#dialog').close();return}
  if(b.dataset.side){await showSide(b.dataset.side);return}
  if(b.closest('.prompt-grid')){await send(b.textContent);return}
  if(b.dataset.add){await add(b.dataset.add,Number(b.dataset.quantity||1));return}
  if(b.dataset.slide){const rail=b.closest('.explore-section').querySelector('.carousel');rail.scrollBy({left:Number(b.dataset.slide)*rail.clientWidth*.75,behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'});return}
  if(b.dataset.fav){const id=b.dataset.fav;s.favorites=s.favorites.includes(id)?s.favorites.filter(x=>x!==id):[...s.favorites,id];localStorage.setItem('twiggy-favs',JSON.stringify(s.favorites));b.classList.toggle('saved',s.favorites.includes(id));return}
  if(b.dataset.qty){s.cart=await api('/api/cart','POST',{dish_id:b.dataset.qty,quantity:Number(b.dataset.value),mode:'set'});s.last=b.dataset.qty;sync();return}
  if(b.dataset.cancel){await api('/api/orders/'+b.dataset.cancel+'/cancel','POST');await orders();return}
  if(b.dataset.category){$('#search').value='';browse.category=b.dataset.category;browse.restaurant='';await discover();$('#dish-grid').scrollIntoView();return}
  if(b.dataset.restaurant){$('#search').value='';browse.restaurant=b.dataset.restaurant;browse.category='';await discover();if($('#dialog').open)$('#dialog').close();$('#dish-grid').scrollIntoView();return}
  if(b.id==='load-more'){await discover(true);return}
  if(b.dataset.filter){browse.category='';browse.restaurant='';document.querySelectorAll('.filter').forEach(x=>x.classList.toggle('selected',x===b));await discover();return}
  if(['side-profile','header-profile','settings','change-city','pref-diet','pref-allergy','pref-budget'].includes(b.id)){closePanels();profileDialog();return}
  if(b.id==='help'){closePanels();dialog('Help & support','<p>Choose a dish or ask Genie for suggestions. Review your cart before confirming a simulated order.</p>','help');return}
  if(b.id==='menu-btn'){panel('#sidebar');return}
  if(b.id==='open-cart'){panel('#cart-panel');return}
  if(b.id==='close-cart'){closePanels();return}
  if(b.id==='close-dialog'){$('#dialog').close();return}
  if(b.id==='new-chat'){await newChat();return}
  if(b.id==='send-btn'&&controller){e.preventDefault();controller.abort();return}
  if(b.id==='preview'){await preview();return}
  if(b.id==='place'){await api('/api/orders','POST',{confirmation_id:b.dataset.confirm,additional_confirmation:!!$('#extra-confirm')?.checked});s.cart=await api('/api/cart');sync();toast('Simulated order placed');await orders();await home();return}
  if(b.id==='restaurants-btn'){const r=await api('/api/restaurants');dialog('Restaurants',r.restaurants.map(x=>'<button class="restaurant-option" data-restaurant="'+x.id+'"><b>'+esc(x.name)+'</b><small>'+esc(x.cuisine)+'</small></button>').join(''),'restaurants');return}
  if(b.id==='mic-btn'){const R=window.SpeechRecognition||window.webkitSpeechRecognition;if(!R){toast('Voice input is unavailable in this browser.');return}const rec=new R();rec.lang='en-IN';rec.onresult=x=>$('#chat-input').value=x.results[0][0].transcript;rec.onerror=()=>toast('Voice input unavailable.');rec.start();toast('Listening via browser speech service');return}
 }catch(err){toast(err.message)}
});
$('#scrim').addEventListener('click',closePanels);
document.addEventListener('submit',async e=>{
 if(e.target.id==='chat-form'){e.preventDefault();await send($('#chat-input').value)}
 if(e.target.id==='group-form'){e.preventDefault();const n=String(new FormData(e.target).get('participant')).trim();
  if(n&&!group.names.includes(n)){group.names.push(n);localStorage.setItem('twiggy-group',JSON.stringify(group))}groupDialog();return}
 if(e.target.id==='profile-form'){e.preventDefault();const f=new FormData(e.target);
  try{s.profile=await api('/api/profile','PUT',{name:f.get('name'),city:f.get('city'),diet:f.get('diet'),budget:Number(f.get('budget')),language:f.get('language'),allergens:String(f.get('allergens')).split(',').map(x=>x.trim()).filter(Boolean)});s.cart=await api('/api/cart');sync();$('#dialog').close();await home();if(s.mode==='explore')await explore();toast('Preferences saved')}catch(err){toast(err.message)}
 }
});
$('#search').addEventListener('input',()=>{browse.category='';browse.restaurant='';clearTimeout(searchTimer);searchTimer=setTimeout(()=>discover().catch(e=>toast(e.message)),250)});
let carouselPausedUntil=0;
['pointerover','pointerdown','focusin','touchstart','wheel'].forEach(event=>{
 $('#explore-sections').addEventListener(event,e=>{if(e.target.closest('.explore-section:has([data-featured])'))carouselPausedUntil=Date.now()+10000},{passive:true});
});
setInterval(()=>{
 const rail=$('[data-featured]');
 if(s.mode!=='explore'||!rail||document.hidden||matchMedia('(prefers-reduced-motion: reduce)').matches||Date.now()<carouselPausedUntil||rail.closest('section').matches(':hover,:focus-within'))return;
 if(rail.scrollWidth<=rail.clientWidth)return;
 const end=rail.scrollLeft+rail.clientWidth>=rail.scrollWidth-3;
 rail.scrollTo({left:end?0:rail.scrollLeft+(rail.firstElementChild?.offsetWidth||150)+11,behavior:'smooth'});
},5000);
async function init(){
 $('#mascot').innerHTML=mascot();$('#mini-mascot').innerHTML=mascot();$('#mic-btn').innerHTML=ico('mic');$('#search-icon').innerHTML=ico('search');
 try{const b=await api('/api/bootstrap');Object.assign(s,b);$('#mode-note').textContent=b.mode==='Gemini'?'Gemini configured':'Genie unavailable · server configuration required';sync();await home();
 restoreChat(await api('/api/conversations/active'));
 }catch(e){toast(e.message)}
}
init();
setInterval(()=>{if(modal==='orders'&&$('#dialog').open)orders()},10000);
