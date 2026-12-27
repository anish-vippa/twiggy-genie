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
let s={profile:null,cart:{items:[],total:0,budget:0,eta:0},cities:['Bengaluru','Mumbai','Delhi','Hyderabad','Chennai','Pune'],context:{},last:null,conversation:null,mode:'chat',favDishes:new Set(),favRestaurants:new Set(),restaurants:[],tts:false,compare:[],activeGroupId:localStorage.getItem('twiggy-group-id')||''};
let modal='',toastTimer,searchTimer,suggestTimer,suggestAbort,suggestSeq=0,suggestItems=[],suggestIdx=-1,controller,orderStream=null;
let browse={offset:0,category:'',restaurant:''};
const LANGUAGES=['English','Hindi','Hinglish','Telugu','Telugu-English','Tamil','Kannada'];
const LANG_UI={
 English:{ask:'Ask Genie anything... e.g., I want dessert under ₹150',craving:'What are you craving today?',speech:'en-IN'},
 Hindi:{ask:'Genie से पूछें... जैसे ₹300 के अंदर कुछ मसालेदार',craving:'आज आप क्या खाना पसंद करेंगे?',speech:'hi-IN'},
 Hinglish:{ask:'Genie se kuch bhi poochein... e.g., ₹300 ke andar spicy khana',craving:'Aaj kya khane ka mann hai?',speech:'en-IN'},
 Telugu:{ask:'Genie ని అడగండి... ఉదా. ₹300 లోపు స్పైసీ ఫుడ్',craving:'ఈరోజు మీరు ఏమి తినాలనుకుంటున్నారు?',speech:'te-IN'},
 'Telugu-English':{ask:'Genie ni adagandi... e.g., ₹300 lopala spicy food kavali',craving:'Eeroju em tinalani undi?',speech:'te-IN'},
 Tamil:{ask:'Genie-விடம் கேளுங்கள்... எ.கா. ₹300க்குள் காரமான உணவு',craving:'இன்று என்ன சாப்பிட விரும்புகிறீர்கள்?',speech:'ta-IN'},
 Kannada:{ask:'Genie ಯನ್ನು ಕೇಳಿ... ಉದಾ. ₹300 ಒಳಗೆ ಖಾರದ ಆಹಾರ',craving:'ಇಂದು ನೀವು ಏನು ತಿನ್ನಲು ಬಯಸುತ್ತೀರಿ?',speech:'kn-IN'}
};
function applyLanguage(lang){
 const cfg=LANG_UI[lang]||LANG_UI.English;
 if($('#chat-input'))$('#chat-input').placeholder=cfg.ask;
 const h1=$('#welcome h1');if(h1)h1.textContent=cfg.craving;
}
function applyTheme(theme){
 const t=theme==='dark'?'dark':'light';
 document.documentElement.setAttribute('data-theme',t);
 localStorage.setItem('twiggy-theme',t);
 const lbl=$('#theme-label');if(lbl)lbl.textContent=t==='dark'?'Light mode':'Dark mode';
}
const ALL_STAGES=['PLACED','ACCEPTED','PREPARING','OUT_FOR_DELIVERY','DELIVERED'];
const mapInstances=new Map();
function renderDeliveryMap(containerEl,order){
 if(!containerEl||!order)return;
 const stagesHtml=ALL_STAGES.map(st=>{
  const done=(order.timeline||[]).includes(st);
  const curr=order.status===st;
  return '<span class="stage-pill '+(curr?'current':done?'done':'')+'">'+st.replace(/_/g,' ')+'</span>';
 }).join('');
 const rLat=Number(order.restaurant_lat||12.9716),rLng=Number(order.restaurant_lng||77.5946);
 const dLat=Number(order.delivery_lat||rLat+0.018),dLng=Number(order.delivery_lng||rLng+0.018);
 const prog=Math.max(0,Math.min(1,Number(order.rider_progress||0)));
 const curLat=rLat+(dLat-rLat)*prog,curLng=rLng+(dLng-rLng)*prog;
 const mapId='map-'+String(order.id).replace(/[^a-zA-Z0-9_-]/g,'');
 containerEl.innerHTML='<div class="track-meta"><b>Order #'+esc(String(order.id).slice(0,8))+' · '+esc(order.status)+'</b><span>'+(order.status==='DELIVERED'?'Delivered':order.status==='Cancelled'?'Cancelled':'ETA ~'+order.estimated_remaining_minutes+' min')+'</span></div>'+
 '<div class="timeline-pills">'+stagesHtml+'</div>'+
 '<div class="track-map" id="'+mapId+'"></div>'+
 '<div class="track-meta"><small>Simulated delivery · '+(order.location_estimated?'Approximate city destination':'Saved address area')+'</small>'+(order.scheduled_for?'<small>Scheduled: '+esc(order.scheduled_for)+'</small>':'')+'</div>';
 const mapEl=document.getElementById(mapId);
 if(!mapEl)return;
 if(typeof L==='undefined'){mapEl.innerHTML='<div style="padding:18px;font-size:12px;color:var(--muted)">Map preview offline · Route: Restaurant ('+rLat.toFixed(3)+', '+rLng.toFixed(3)+') → Destination ('+dLat.toFixed(3)+', '+dLng.toFixed(3)+') · Rider '+Math.round(prog*100)+'%</div>';return}
 try{
  const old=mapInstances.get(mapId);if(old){old.remove();mapInstances.delete(mapId)}
  const m=L.map(mapId,{zoomControl:true,attributionControl:true}).fitBounds([[rLat,rLng],[dLat,dLng]],{padding:[26,26],maxZoom:14});
  L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:19,attribution:'© OpenStreetMap contributors'}).addTo(m);
  L.polyline([[rLat,rLng],[dLat,dLng]],{color:'#236b45',weight:4,dashArray:'7 7'}).addTo(m);
  L.circleMarker([rLat,rLng],{radius:8,color:'#08271d',fillColor:'#236b45',fillOpacity:1}).bindPopup('Restaurant').addTo(m);
  L.circleMarker([dLat,dLng],{radius:8,color:'#08271d',fillColor:'#f2a65f',fillOpacity:1}).bindPopup('Destination (Estimated)').addTo(m);
  if(order.status!=='Cancelled'){
   L.circleMarker([curLat,curLng],{radius:9,color:'#fff',weight:2,fillColor:'#b23547',fillOpacity:1}).bindPopup('Simulated Rider ('+Math.round(prog*100)+'%)').addTo(m);
  }
  mapInstances.set(mapId,m);
  setTimeout(()=>m.invalidateSize(),120);
 }catch{}
}
function speak(text){
 if(!s.tts||!('speechSynthesis' in window)||!text)return;
 try{window.speechSynthesis.cancel();const u=new SpeechSynthesisUtterance(String(text).slice(0,500));u.lang=(LANG_UI[s.profile?.language]||LANG_UI.English).speech;window.speechSynthesis.speak(u)}catch{}
}
function stopOrderStream(){if(orderStream){orderStream.close();orderStream=null}}
function authDialog(tab='login'){
 const html='<div class="auth-brand"><img src="/assets/logo.jpg" alt="Twiggy Genie logo"><p>Your AI food concierge</p></div>'+
 '<div class="auth-tabs"><button type="button" class="'+(tab==='login'?'active':'')+'" data-auth-tab="login">Log in</button><button type="button" class="'+(tab==='signup'?'active':'')+'" data-auth-tab="signup">Sign up</button></div>'+
 (tab==='login'
  ?'<form id="login-form"><label class="field">Email<input name="email" type="email" required autocomplete="email"></label><label class="field">Password<input name="password" type="password" required autocomplete="current-password"></label><button class="primary" style="width:100%">Log in</button></form>'
  :'<form id="signup-form"><label class="field">Name<input name="name" required maxlength="80"></label><label class="field">Email<input name="email" type="email" required autocomplete="email"></label><label class="field">Password (min 8 chars)<input name="password" type="password" minlength="8" required autocomplete="new-password"></label><label class="field">Delivery address<input name="address" maxlength="240" placeholder="Street, area, landmark"></label><label class="field">City<select name="city">'+s.cities.map(c=>'<option>'+esc(c)+'</option>').join('')+'</select></label><label class="field">Diet<select name="diet">'+['veg','jain','eggetarian','nonveg'].map(d=>'<option>'+d+'</option>').join('')+'</select></label><label class="field">Listed allergens (comma-separated)<input name="allergens" placeholder="e.g. peanut, dairy"></label><label class="field">Budget ₹<input name="budget" type="number" min="1" max="100000" value="500"></label><button class="primary" style="width:100%">Create account</button></form>')+
 '<button type="button" class="auth-guest" id="guest-btn">Continue as local guest</button>'+
 (s.profile&&s.profile.email?'<button type="button" class="auth-guest" id="logout-btn">Sign out ('+esc(s.profile.email)+')</button>':'');
 dialog(tab==='login'?'Welcome back':'Create your account',html,'auth');
}
function hydrateLang(){applyLanguage(s.profile?.language||'English')}
async function hydrateApp(){
 const b=await api('/api/bootstrap');
 Object.assign(s,{profile:b.profile,cart:b.cart,cities:b.cities,mode:'chat',request_rules:b.request_rules});
 s.favDishes=new Set(b.favorites?.dish||[]);
 s.favRestaurants=new Set(b.favorites?.restaurant||[]);
 $('#account-label').textContent=b.profile.email?b.profile.email:'Sign in / Account';
 $('#mode-note').textContent=b.mode==='Gemini'?'Gemini configured':b.mode==='Groq'?'Groq fallback configured':'Genie unavailable · server configuration required';
 hydrateLang();sync();await home();
 restoreChat(await api('/api/conversations/active'));
}
async function api(path,method='GET',body){
 const r=await fetch(path,{method,credentials:'same-origin',headers:body?{'Content-Type':'application/json'}:{},body:body?JSON.stringify(body):undefined});
 const v=await r.json().catch(()=>({}));
 if(!r.ok){const msg=v.message||v.detail?.message||'Please check your input.';const err=Error(msg);err.status=r.status;throw err}
 return v;
}
function toast(t,ms=3200){$('#toast').textContent=t;$('#toast').style.display='block';clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('#toast').style.display='none',ms)}
function dialog(title,html,kind,wide=false){
 modal=kind;const dlg=$('#dialog');dlg.classList.toggle('dialog-wide',wide);
 $('#dialog-title').textContent=title;$('#dialog-body').innerHTML=html;$('#dialog-body').scrollTop=0;
 if(!dlg.open)dlg.showModal();
}
function isFav(kind,id){return (kind==='restaurant'?s.favRestaurants:s.favDishes).has(id)}
function syncFavButtons(kind,id){
 const saved=isFav(kind,id);
 document.querySelectorAll('[data-fav-kind="'+kind+'"][data-fav-id="'+CSS.escape(id)+'"]').forEach(btn=>{
  btn.classList.toggle('saved',saved);btn.setAttribute('aria-pressed',saved?'true':'false');
 });
}
async function loadFavoriteIds(){
 try{
  const r=await api('/api/favorites');
  s.favDishes=new Set(r.favorites.filter(x=>x.kind==='dish').map(x=>x.id));
  s.favRestaurants=new Set(r.favorites.filter(x=>x.kind==='restaurant').map(x=>x.id));
  document.querySelectorAll('[data-fav-kind][data-fav-id]').forEach(btn=>syncFavButtons(btn.dataset.favKind,btn.dataset.favId));
 }catch(e){console.warn('Could not load favourites',e)}
}
async function toggleFavorite(kind,id,name=''){
 const set=kind==='restaurant'?s.favRestaurants:s.favDishes;
 const was=set.has(id);const next=!was;
 if(next)set.add(id);else set.delete(id);
 syncFavButtons(kind,id);
 try{
  await api('/api/favorites/'+encodeURIComponent(kind)+'/'+encodeURIComponent(id),next?'PUT':'DELETE');
  toast((next?'Saved ':'Removed ')+(name||kind)+(next?' to favourites':' from favourites'),2200);
  if(modal==='favorites'&&$('#dialog').open)await showSide('favorites');
 }catch(e){
  if(was)set.add(id);else set.delete(id);
  syncFavButtons(kind,id);
  toast(e.message||'Could not update favourite.',4500);
 }
}
function favBtn(kind,id,name,cls='fav-inline'){
 const saved=isFav(kind,id);
 return '<button type="button" class="'+cls+' '+(saved?'saved':'')+'" data-fav-kind="'+kind+'" data-fav-id="'+esc(id)+'" data-fav-name="'+esc(name)+'" aria-pressed="'+(saved?'true':'false')+'" aria-label="'+(saved?'Remove ':'Save ')+esc(name)+' favourite">'+ico('heart')+'</button>';
}
function closePanels(){document.querySelectorAll('.sidebar,.cart-panel,.scrim').forEach(e=>e.classList.remove('open'));document.body.style.overflow=''}
function panel(which){closePanels();$(which).classList.add('open');$('#scrim').classList.add('open');document.body.style.overflow='hidden'}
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
 '<div class="empty-cart"><img src="/assets/icon-192.png" alt="Twiggy Genie">Your cart is waiting for a delicious choice.</div>';
 $('#cart-footer').innerHTML='<div class="summary-row"><span>Item total</span><b>'+money(c.subtotal||0)+'</b></div><div class="summary-row"><span>Delivery fee</span><b>Free</b></div><div class="summary-row total"><span>Total</span><span>'+money(c.total)+'</span></div>'+
 '<div class="budget-box '+(c.within_budget?'':'warn')+'">'+(c.within_budget?'✓ Within your '+money(c.budget)+' budget':'Budget exceeded')+'</div>'+
 '<button class="review-btn" id="preview" '+(!c.items.length?'disabled':'')+'>Review Order →</button>'+
 (c.items.length?'<div class="eta-box">◷ Estimated delivery<br><b>'+c.eta+' minutes</b></div>':'');
}
function card(d,reason='',quantity=1,available=true){
 const spice=d.spice_level>=3?' · Spice '+d.spice_level+'/5':'';
 const cmpOn=s.compare.some(x=>x.id===d.id);
 const whyItems=Array.isArray(d.reasons)&&d.reasons.length?d.reasons:(reason?[reason]:[]);
 const whyHtml=whyItems.length?'<button type="button" class="why-toggle" data-why>Why this dish? ▾</button><ul class="why-list" hidden>'+whyItems.map(r=>'<li>'+esc(r)+'</li>').join('')+'</ul>':(reason?'<div class="reason">'+esc(reason)+'</div>':'');
 return '<article class="dish-card'+(available?'':' unavailable')+'"><div class="food-art">'+cardArt(d.id,d.name)+'<button type="button" class="compare-btn'+(cmpOn?' active':'')+'" data-compare="'+esc(d.id)+'" title="Compare dish">⚖</button>'+favBtn('dish',d.id,d.name,'fav-btn')+'</div>'+
 '<div class="card-body"><div class="card-meta"><span>'+esc(d.cuisine)+'</span><span class="rating">★ '+Number(d.rating).toFixed(1)+'</span></div>'+
 '<h3 class="dish-name">'+esc(d.name)+(available?'':'<span class="unavail-tag">Unavailable</span>')+'</h3><div class="restaurant-name">'+esc(d.restaurant)+' · '+d.eta+' min · '+esc(d.veg_type)+spice+'</div>'+
 whyHtml+
 '<div class="card-bottom"><span class="price">'+money(d.price)+'</span><button class="add-btn" data-add="'+esc(d.id)+'" data-quantity="'+quantity+'" '+(available?'':'disabled')+'>'+(available?'+ Add'+(quantity>1?' '+quantity:''):'Unavailable')+'</button></div></div></article>';
}
async function add(id,quantity=1){try{s.cart=await api('/api/cart','POST',{dish_id:id,quantity});s.last=id;sync();toast('Added to cart',2000)}catch(e){toast(e.message,5200)}}
function restChip(r){
 return '<span class="rest-chip"><button type="button" class="rest-open" data-restaurant="'+esc(r.id)+'">'+esc(r.name)+' <small>★ '+Number(r.rating).toFixed(1)+'</small></button>'+favBtn('restaurant',r.id,r.name,'fav-inline')+'</span>';
}
function hideSuggestions(){
 suggestItems=[];suggestIdx=-1;$('#search-suggest').hidden=true;$('#search').setAttribute('aria-expanded','false');$('#search').removeAttribute('aria-activedescendant');
}
function renderSuggestions(items,status=''){
 const box=$('#search-suggest');suggestItems=items;suggestIdx=-1;
 if(status){box.innerHTML='<div class="suggest-status">'+esc(status)+'</div>';box.hidden=false;$('#search').setAttribute('aria-expanded','true');return}
 if(!items.length){box.innerHTML='<div class="suggest-status">No matching dishes, restaurants or cuisines</div>';box.hidden=false;$('#search').setAttribute('aria-expanded','true');return}
 box.innerHTML=items.map((it,i)=>{
  const meta=it.type==='dish'?esc(it.restaurant)+' · ★ '+Number(it.rating).toFixed(1):it.type==='restaurant'?esc(it.cuisine)+' · ★ '+Number(it.rating).toFixed(1):'Browse '+esc(it.type);
  const price=it.type==='dish'?'<span class="suggest-price">'+money(it.price)+'</span>':'';
  return '<button type="button" class="suggest-item" id="sug-'+i+'" role="option" data-sug-idx="'+i+'"><span class="suggest-kind '+esc(it.type)+'">'+esc(it.type)+'</span><span class="suggest-main"><b>'+esc(it.label)+'</b><small>'+meta+'</small></span>'+price+'</button>';
 }).join('');
 box.hidden=false;$('#search').setAttribute('aria-expanded','true');
}
function highlightSuggestion(idx){
 const box=$('#search-suggest');if(!suggestItems.length)return;
 suggestIdx=(idx+suggestItems.length)%suggestItems.length;
 box.querySelectorAll('.suggest-item').forEach((el,i)=>{el.classList.toggle('active',i===suggestIdx);if(i===suggestIdx)el.scrollIntoView({block:'nearest'})});
 $('#search').setAttribute('aria-activedescendant','sug-'+suggestIdx);
}
async function applySuggestion(it){
 hideSuggestions();if(!it)return;
 if(it.type==='restaurant'){$('#search').value='';browse.restaurant=it.id;browse.category='';await discover();$('#dish-grid').scrollIntoView({behavior:'smooth'});return}
 if(it.type==='category'){$('#search').value='';browse.category=it.label;browse.restaurant='';await discover();$('#dish-grid').scrollIntoView({behavior:'smooth'});return}
 if(it.type==='cuisine'){$('#search').value=it.label;browse.category='';browse.restaurant='';await discover();$('#dish-grid').scrollIntoView({behavior:'smooth'});return}
 const base=it.label.replace(/\s+\((?:regular|large|combo|special)\)$/i,'');
 $('#search').value=base;browse.category='';browse.restaurant='';await discover();$('#dish-grid').scrollIntoView({behavior:'smooth'});
}
async function fetchSuggestions(raw){
 const q=raw.trim();if(!q){hideSuggestions();return}
 if(suggestAbort)suggestAbort.abort();
 suggestAbort=new AbortController();const seq=++suggestSeq;
 renderSuggestions([],'Searching…');
 try{
  const r=await fetch('/api/suggestions?q='+encodeURIComponent(q)+'&limit=10',{signal:suggestAbort.signal});
  if(!r.ok)throw Error('Suggestions unavailable');
  const v=await r.json();if(seq!==suggestSeq)return;
  renderSuggestions(v.suggestions||[]);
 }catch(e){if(e.name!=='AbortError'&&seq===suggestSeq)renderSuggestions([],'Could not load suggestions')}
}
function renderActiveMenu(){
 const el=$('#active-menu');
 if(!browse.restaurant){el.hidden=true;el.innerHTML='';return}
 const r=s.restaurants.find(x=>x.id===browse.restaurant);
 const label=r?r.name+' · '+r.cuisine+' · ★ '+Number(r.rating).toFixed(1):'Restaurant '+browse.restaurant;
 el.innerHTML='<div class="active-menu-info"><b>'+esc(label)+'</b></div><div class="active-menu-actions">'+(r?favBtn('restaurant',r.id,r.name,'fav-inline'):'')+'<button type="button" class="subtle-btn" id="clear-menu">Show all dishes</button></div>';
 el.hidden=false;
}
function mode(m,skipExplore=false){
 s.mode=m;document.body.classList.toggle('explore-mode',m==='explore');
 $('#chat-view').hidden=m!=='chat';$('#explore-view').hidden=m!=='explore';
 document.querySelectorAll('.mode-toggle button').forEach(b=>b.classList.toggle('mode-active',b.dataset.mode===m));
 closePanels();if(m==='explore'&&!skipExplore)explore().catch(e=>toast(e.message));$('.main-area').scrollTop=0;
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
  const r=await fetch('/api/assistant',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},body:JSON.stringify({text,last_dish:s.last,context:s.context,conversation_id:s.conversation}),signal:controller.signal});
  if(r.status===401){authDialog('login');throw Error('Your session expired or you are not signed in. Please sign in or continue as guest.')}
  if(!r.ok){const err=await r.json().catch(()=>({}));throw Error(err.message||err.detail?.message||'Genie is temporarily unavailable (HTTP '+r.status+').')}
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
     if(v.message&&!v.error)speak(v.message);
    }
   }box.scrollTop=box.scrollHeight;
  }
 }catch(e){if(timedOut||e.name!=='AbortError')box.insertAdjacentHTML('beforeend','<div class="bubble assistant-bubble">'+esc(timedOut?'Genie took too long. Please try again.':e.message)+'</div>')}
 finally{clearTimeout(timeout);controller=null;$('#send-btn').textContent='➤';$('#send-btn').setAttribute('aria-label','Send message');box.scrollTop=box.scrollHeight}
}
async function home(){const r=await api('/api/recommendations');$('#home-grid').innerHTML=r.dishes.slice(0,4).map(d=>card(d)).join('')}
async function discover(append=false){
 if(!append)browse.offset=0;
 renderActiveMenu();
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
 s.restaurants=restaurants.restaurants;
 const counts=new Map();
 orders.orders.filter(o=>o.status!=='Cancelled').forEach(o=>o.items.forEach(d=>counts.set(d.id,(counts.get(d.id)||0)+d.quantity)));
 const recent=[...counts.keys()].sort((a,b)=>counts.get(b)-counts.get(a));
 const recentD=(await Promise.all(recent.slice(0,8).map(id=>api('/api/dish/'+id).catch(()=>null)))).filter(Boolean);
 const section=(title,items,featured=false)=>'<section class="explore-section"><div class="section-head"><h2>'+title+'</h2>'+(featured?'<div class="carousel-controls"><button data-slide="-1" aria-label="Previous picks">←</button><button data-slide="1" aria-label="Next picks">→</button></div>':'')+'</div><div class="carousel" '+(featured?'data-featured="true"':'')+'>'+items.map(d=>card(d)).join('')+'</div></section>';
 $('#explore-sections').innerHTML=section('Popular catalogue picks',popular.dishes,true)+
  (recentD.length?section('Frequently Ordered',recentD):'')+section('You Might Like',rec.dishes.slice(0,8))+
  '<section class="explore-section"><h2>What’s on Your Mind?</h2><div class="category-list">'+['dessert','snack','rice','curry','salad','noodles'].map(c=>'<button data-category="'+c+'">'+c+'</button>').join('')+'</div></section>'+
  '<section class="explore-section"><h2>Top-Rated Restaurants</h2><div class="rest-grid">'+restaurants.restaurants.slice(0,6).map(r=>restChip(r)).join('')+'</div></section>'+
  section('Quick Delivery',quick.dishes)+section('Budget-Friendly Meals',budget.dishes)+
  '<section class="explore-section"><h2>Explore All Restaurants</h2><div class="rest-grid">'+restaurants.restaurants.map(r=>restChip(r)).join('')+'</div></section>';
 await discover();
}
function profileDialog(){
 const p=s.profile;
 dialog('Your preferences','<form id="profile-form"><label class="field">Name<input name="name" value="'+esc(p.name)+'" required></label>'+
 '<label class="field">Delivery address<input name="address" value="'+esc(p.address||'')+'" maxlength="240" placeholder="Street, area, landmark"></label>'+
 '<label class="field">City<select name="city">'+s.cities.map(c=>'<option '+(c===p.city?'selected':'')+'>'+esc(c)+'</option>').join('')+'</select></label>'+
 '<label class="field">Diet<select name="diet">'+['veg','jain','eggetarian','nonveg'].map(d=>'<option '+(d===p.diet?'selected':'')+'>'+d+'</option>').join('')+'</select></label>'+
 '<label class="field">Listed allergen exclusions<input name="allergens" value="'+esc(p.allergens.join(', '))+'"></label>'+
 '<p class="muted">Verify ingredients and cross-contact with the restaurant.</p>'+
 '<label class="field">Budget ₹<input name="budget" type="number" min="1" max="100000" value="'+p.budget+'"></label>'+
 '<label class="field">Language<select name="language">'+LANGUAGES.map(l=>'<option '+(l===p.language?'selected':'')+'>'+l+'</option>').join('')+'</select></label><button class="primary">Save preferences</button></form>','profile');
}
function renderPreview(p){
 const prof=s.profile||{};
 const safety='✓ Diet ('+esc(prof.diet||'veg')+') verified · ✓ Listed allergens ('+esc((prof.allergens||[]).join(', ')||'none')+') checked · ✓ Open restaurant &amp; budget verified';
 dialog('Review your order',
  '<div class="safety-summary">'+safety+'</div>'+
  p.items.map(d=>'<div class="line-item"><span>'+esc(d.name)+' × '+d.quantity+'</span><b>'+money(d.price*d.quantity)+'</b></div>').join('')+
  (p.discount?'<div class="line-item"><span>Coupon ('+esc(p.coupon_code)+')</span><b>−'+money(p.discount)+'</b></div>':'')+
  '<div class="line-item"><span>Delivery</span><b>Free</b></div><div class="line-item"><b>Total</b><b>'+money(p.total)+'</b></div>'+
  (p.scheduled_for?'<p class="muted">Scheduled (simulated): '+esc(p.scheduled_for)+'</p>':'')+
  '<div class="coupon-row"><input id="coupon-input" placeholder="Coupon (TWIGGY50, SPICY20, WELCOME100)" value="'+esc(p.coupon_code||'')+'"><button type="button" class="subtle-btn" id="apply-coupon">Apply</button></div>'+
  '<label class="field">Schedule for later (optional, simulated)<input type="datetime-local" id="schedule-input" value="'+esc(p.scheduled_for||'')+'"></label>'+
  (p.additional_confirmation?'<label class="field"><span><input type="checkbox" id="extra-confirm"> Confirm high-value order (&gt;₹2,000)</span></label>':'')+
  '<div class="dialog-actions"><button class="primary" id="place" data-confirm="'+esc(p.confirmation_id)+'">Confirm order</button></div>','preview');
}
async function preview(couponCode=null,scheduledFor=null){try{const body=(couponCode||scheduledFor)?{coupon_code:couponCode,scheduled_for:scheduledFor}:undefined;renderPreview(await api('/api/preview','POST',body));closePanels()}catch(e){toast(e.message,5000)}}
async function orders(){
 stopOrderStream();
 const r=await api('/api/orders');
 dialog('My orders',r.orders.map(o=>'<div class="line-item" data-order-id="'+esc(o.id)+'"><div><b>'+esc(o.items.map(i=>i.name+' × '+i.quantity).join(', ')||'Order')+'</b><br><small class="order-status">'+esc(o.status)+' · '+money(o.total)+(o.scheduled_for?' · Scheduled '+esc(o.scheduled_for):'')+'</small></div><div class="order-actions">'+
 '<button class="subtle-btn" data-track-order="'+esc(o.id)+'">Map</button>'+
 (o.status!=='Cancelled'?'<button class="subtle-btn" data-repeat="'+esc(o.id)+'">Repeat</button>':'')+
 (['PLACED','ACCEPTED','PREPARING'].includes(o.status)?'<button class="subtle-btn" data-cancel="'+esc(o.id)+'">Cancel</button>':'')+'</div></div><div id="order-map-slot-'+esc(o.id)+'"></div>').join('')||'<p class="empty">No orders yet.</p>','orders',true);
 const live=r.orders.find(o=>!['DELIVERED','Cancelled'].includes(o.status));
 if(live){
  renderDeliveryMap(document.getElementById('order-map-slot-'+live.id),live);
  if('EventSource' in window){
   orderStream=new EventSource('/api/orders/'+encodeURIComponent(live.id)+'/stream');
   orderStream.onmessage=ev=>{
    try{
     const upd=JSON.parse(ev.data);
     const el=document.querySelector('[data-order-id="'+CSS.escape(upd.id)+'"] .order-status');
     if(el)el.textContent=upd.status+' · '+money(upd.total);
     renderDeliveryMap(document.getElementById('order-map-slot-'+upd.id),upd);
     if(['DELIVERED','Cancelled'].includes(upd.status))stopOrderStream();
    }catch{}
   };
   orderStream.onerror=()=>stopOrderStream();
  }
 }
}
function groupShareUrl(gid){return location.origin+'/#group='+encodeURIComponent(gid)}
async function groupDialog(groupId=null){
 const gid=groupId||s.activeGroupId;
 if(!gid){
  dialog('Collaborative Group Order','<p class="muted">Create a shared group order link. Friends can join with their own diet &amp; allergen rules and add dishes; only you (the host) can checkout.</p>'+
   '<form id="group-create-form"><label class="field">Group title<input name="title" value="Team Lunch" maxlength="80" required></label><label class="field">Group budget ₹<input name="budget" type="number" min="1" max="100000" value="'+(s.profile?.budget||1000)+'"></label><button class="primary">Create group session</button></form>','group');
  return;
 }
 try{
  const g=await api('/api/groups/'+encodeURIComponent(gid));
  s.activeGroupId=g.id;localStorage.setItem('twiggy-group-id',g.id);
  const meIn=g.participants.some(p=>p.user_id===s.profile?.id);
  const link=groupShareUrl(g.id);
  let html='<div class="track-meta"><b>'+esc(g.title)+' ('+esc(g.city)+')</b><span>Total: '+money(g.total)+' / '+money(g.budget)+'</span></div>';
  html+='<div class="share-box">Invite link: '+esc(link)+'</div><div class="dialog-actions" style="margin:6px 0 12px"><button type="button" class="subtle-btn" id="copy-group-link" data-gid="'+esc(g.id)+'">Copy invite link</button><button type="button" class="subtle-btn" id="new-group-btn">New group</button></div>';
  if(!meIn){
   html+='<form id="group-join-form" data-gid="'+esc(g.id)+'"><label class="field">Your name<input name="name" value="'+esc(s.profile?.name||'Friend')+'" required></label><label class="field">Your diet<select name="diet">'+['veg','jain','eggetarian','nonveg'].map(d=>'<option '+(d===s.profile?.diet?'selected':'')+'>'+d+'</option>').join('')+'</select></label><label class="field">Your allergens<input name="allergens" value="'+esc((s.profile?.allergens||[]).join(', '))+'"></label><button class="primary">Join group</button></form>';
  }else{
   html+='<form id="group-add-form" data-gid="'+esc(g.id)+'"><label class="field">Add dish ID (from Explore)<input name="dish_id" placeholder="e.g. D0001" required></label><button class="subtle-btn">+ Add to group</button></form>';
  }
  html+='<h3 class="fav-section-title">Participants &amp; Bill Split (Equal: '+money(g.equal_split)+' each)</h3>';
  html+=g.participants.map(p=>'<div class="summary-row"><span>'+esc(p.name)+(p.is_host?' (Host)':'')+' · <small>'+esc(p.diet)+'</small></span><b>'+money(p.subtotal)+'</b></div>').join('');
  html+='<h3 class="fav-section-title">Shared Items</h3>';
  html+=g.items.map(i=>'<div class="line-item"><div><b>'+esc(i.name)+' × '+i.quantity+'</b><br><small>Added by '+esc(i.participant_name)+' · '+esc(i.restaurant)+'</small></div><div class="order-actions"><b>'+money(i.line_total)+'</b>'+((i.user_id===s.profile?.id||g.is_host)&&!g.checked_out?'<button type="button" class="subtle-btn" data-grp-del="'+esc(i.item_id)+'" data-gid="'+esc(g.id)+'">×</button>':'')+'</div></div>').join('')||'<p class="empty">No items yet.</p>';
  if(g.is_host&&!g.checked_out&&g.items.length){
   html+='<div class="dialog-actions"><button type="button" class="primary" id="group-checkout" data-gid="'+esc(g.id)+'">Host Checkout →</button></div>';
  }
  dialog('Group Order',html,'group',true);
 }catch(e){
  s.activeGroupId='';localStorage.removeItem('twiggy-group-id');toast(e.message,4500);
 }
}
async function showSide(kind){
 closePanels();
 if(kind==='conversations'){const r=await api('/api/conversations');dialog('Chat history',r.conversations.filter(c=>c.title).map(c=>'<button class="restaurant-option" data-conversation="'+esc(c.id)+'"><b>'+esc(c.title)+'</b><small>'+esc(new Date(c.created*1000).toLocaleString())+'</small></button>').join('')||'<p class="empty">No saved conversations yet.</p>','conversations');return}
 if(kind==='home'){mode('chat');return}
 if(kind==='orders'){await orders();return}
 if(kind==='group'){groupDialog();return}
 if(kind==='favorites'){
  const r=await api('/api/favorites');
  const dishes=r.favorites.filter(x=>x.kind==='dish');
  const rests=r.favorites.filter(x=>x.kind==='restaurant');
  s.favDishes=new Set(dishes.map(x=>x.id));s.favRestaurants=new Set(rests.map(x=>x.id));
  let html='';
  if(dishes.length)html+='<h3 class="fav-section-title">Saved dishes</h3><div class="recommend-grid">'+dishes.map(x=>card(x.item,'',1,x.available)).join('')+'</div>';
  if(rests.length)html+='<h3 class="fav-section-title">Saved restaurants</h3>'+rests.map(x=>'<div class="restaurant-row"><button type="button" class="restaurant-option" data-restaurant="'+esc(x.id)+'"><b>'+esc(x.item.name)+(x.available?'':'<span class="unavail-tag">Unavailable</span>')+'</b><small>'+esc(x.item.cuisine)+' · '+esc(x.item.city)+' · ★ '+Number(x.item.rating).toFixed(1)+'</small></button>'+favBtn('restaurant',x.id,x.item.name,'fav-inline')+'</div>').join('');
  dialog('Favourites',html||'<p class="empty">No saved dishes or restaurants yet. Tap the heart icon on any dish or restaurant to save it.</p>','favorites',true);
  return;
 }
 let rows=[];
 if(kind==='recent'){const r=await api('/api/orders');const ids=[...new Set(r.orders.flatMap(o=>o.items.map(d=>d.id)))];rows=(await Promise.all(ids.map(id=>api('/api/dish/'+id).catch(()=>null)))).filter(Boolean)}
 if(kind==='popular')rows=(await api('/api/dishes?limit=24')).dishes;
 dialog(kind==='recent'?'Recently ordered':'Popular picks','<div class="recommend-grid">'+rows.map(d=>card(d)).join('')+'</div>'+(rows.length?'':'<p class="empty">Nothing here yet.</p>'),kind,true);
}
document.addEventListener('click',async e=>{
 if(!e.target.closest('#search-wrap'))hideSuggestions();
 const b=e.target.closest('button');if(!b)return;
 try{
  if(b.dataset.sugIdx!==undefined){await applySuggestion(suggestItems[Number(b.dataset.sugIdx)]);return}
  if(b.dataset.mode){if($('#dialog').open)$('#dialog').close();mode(b.dataset.mode);return}
  if(b.dataset.conversation){const c=await api('/api/conversations/'+encodeURIComponent(b.dataset.conversation)+'/select','POST');await newChatView(c);$('#dialog').close();return}
  if(b.dataset.side){await showSide(b.dataset.side);return}
  if(b.closest('.prompt-grid')){await send(b.textContent);return}
  if(b.dataset.add){await add(b.dataset.add,Number(b.dataset.quantity||1));return}
  if(b.dataset.slide){const rail=b.closest('.explore-section').querySelector('.carousel');rail.scrollBy({left:Number(b.dataset.slide)*rail.clientWidth*.75,behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'});return}
  if(b.dataset.favKind&&b.dataset.favId){await toggleFavorite(b.dataset.favKind,b.dataset.favId,b.dataset.favName||'');return}
  if(b.dataset.qty){s.cart=await api('/api/cart','POST',{dish_id:b.dataset.qty,quantity:Number(b.dataset.value),mode:'set'});s.last=b.dataset.qty;sync();return}
  if(b.dataset.repeat){const r=await api('/api/orders/'+encodeURIComponent(b.dataset.repeat)+'/repeat','POST');s.cart=r.cart;sync();toast(r.changes?.length?'Repeated order (prices updated)':'Repeated previous order into cart',3200);$('#dialog').close();return}
  if(b.dataset.cancel){await api('/api/orders/'+b.dataset.cancel+'/cancel','POST');await orders();return}
  if(b.dataset.category){$('#search').value='';browse.category=b.dataset.category;browse.restaurant='';await discover();$('#dish-grid').scrollIntoView({behavior:'smooth'});return}
  if(b.dataset.restaurant){if($('#dialog').open)$('#dialog').close();if(s.mode!=='explore'){mode('explore',true);await explore()}$('#search').value='';browse.restaurant=b.dataset.restaurant;browse.category='';await discover();$('#dish-grid').scrollIntoView({behavior:'smooth'});return}
  if(b.id==='clear-menu'){browse.restaurant='';await discover();return}
  if(b.id==='load-more'){await discover(true);return}
  if(b.dataset.filter){browse.category='';browse.restaurant='';document.querySelectorAll('.filter').forEach(x=>x.classList.toggle('selected',x===b));await discover();return}
  if(['side-profile','header-profile','settings','change-city','pref-diet','pref-allergy','pref-budget'].includes(b.id)){closePanels();profileDialog();return}
  if(b.id==='help'){closePanels();dialog('Help & support','<p>Choose a dish or ask Genie for suggestions. Review your cart before confirming a simulated order.</p>','help');return}
  if(b.id==='menu-btn'){panel('#sidebar');return}
  if(b.id==='open-cart'){panel('#cart-panel');return}
  if(b.id==='close-cart'){closePanels();return}
  if(b.hasAttribute('data-why')){const list=b.nextElementSibling;if(list){list.hidden=!list.hidden;b.textContent=list.hidden?'Why this dish? ▾':'Why this dish? ▴'}return}
  if(b.dataset.compare){
   const id=b.dataset.compare;const idx=s.compare.findIndex(x=>x.id===id);
   if(idx>=0){s.compare.splice(idx,1);b.classList.remove('active');return}
   if(s.compare.length>=3){toast('Compare up to 3 dishes at a time');return}
   const d=await api('/api/dish/'+encodeURIComponent(id));s.compare.push(d);b.classList.add('active');
   if(s.compare.length>=2){
    const rows=s.compare;
    dialog('Dish Comparison','<table class="compare-table"><tr><th>Attribute</th>'+rows.map(x=>'<th><b>'+esc(x.name)+'</b></th>').join('')+'</tr>'+
     '<tr><th>Price</th>'+rows.map(x=>'<td>'+money(x.price)+'</td>').join('')+'</tr>'+
     '<tr><th>Rating</th>'+rows.map(x=>'<td>★ '+Number(x.rating).toFixed(1)+'</td>').join('')+'</tr>'+
     '<tr><th>Spice</th>'+rows.map(x=>'<td>'+x.spice_level+'/5</td>').join('')+'</tr>'+
     '<tr><th>Diet</th>'+rows.map(x=>'<td>'+esc(x.veg_type)+(x.jain_friendly?' (Jain)':'')+'</td>').join('')+'</tr>'+
     '<tr><th>Allergens</th>'+rows.map(x=>'<td>'+esc(x.allergens.join(', ')||'None listed')+'</td>').join('')+'</tr>'+
     '<tr><th>Est. ETA</th>'+rows.map(x=>'<td>'+x.eta+' min</td>').join('')+'</tr></table><div class="dialog-actions"><button type="button" class="subtle-btn" id="clear-compare">Clear comparison</button></div>','compare',true);
   }else{toast('Select 1 more dish to compare ('+s.compare.length+'/3)')}
   return;
  }
  if(b.id==='clear-compare'){s.compare=[];document.querySelectorAll('.compare-btn.active').forEach(x=>x.classList.remove('active'));$('#dialog').close();return}
  if(b.id==='theme-toggle'){applyTheme(document.documentElement.getAttribute('data-theme')==='dark'?'light':'dark');return}
  if(b.id==='apply-coupon'){await preview($('#coupon-input')?.value||null,$('#schedule-input')?.value||null);return}
  if(b.dataset.trackOrder){const ord=await api('/api/orders/'+encodeURIComponent(b.dataset.trackOrder));renderDeliveryMap(document.getElementById('order-map-slot-'+ord.id),ord);return}
  if(b.dataset.grpDel){await api('/api/groups/'+encodeURIComponent(b.dataset.gid)+'/items/'+encodeURIComponent(b.dataset.grpDel),'DELETE');await groupDialog(b.dataset.gid);return}
  if(b.id==='new-group-btn'){s.activeGroupId='';localStorage.removeItem('twiggy-group-id');await groupDialog('');return}
  if(b.id==='group-checkout'){const pv=await api('/api/groups/'+encodeURIComponent(b.dataset.gid)+'/checkout','POST');s.cart=await api('/api/cart');sync();renderPreview(pv);return}
  if(b.id==='copy-group-link'){const u=groupShareUrl(b.dataset.gid||s.activeGroupId);if(navigator.clipboard)await navigator.clipboard.writeText(u);toast('Group invite link copied');return}
  if(b.dataset.authTab){authDialog(b.dataset.authTab);return}
  if(b.id==='account-btn'){closePanels();authDialog('login');return}
  if(b.id==='guest-btn'){await api('/api/auth/guest','POST');$('#dialog').close();await hydrateApp();toast('Signed in as local guest');return}
  if(b.id==='logout-btn'){await api('/api/auth/logout','POST');s.profile=null;s.cart={items:[],total:0,budget:0,eta:0};authDialog('login');toast('Signed out');return}
  if(b.id==='tts-toggle'){s.tts=!s.tts;b.setAttribute('aria-pressed',s.tts?'true':'false');b.textContent=s.tts?'🔊 Voice':'🔇 Voice';if(!s.tts&&'speechSynthesis' in window)window.speechSynthesis.cancel();return}
  if(b.id==='copy-group-link'){const u=groupShareUrl();if(navigator.clipboard)await navigator.clipboard.writeText(u);toast('Share link copied');return}
  if(b.id==='time-suggest'||b.id==='weather-suggest'){
   const isW=b.id==='weather-suggest';
   const r=await api('/api/context'+(isW?'?weather=true':''));
   const el=$('#context-banner');
   el.innerHTML='<div class="active-menu-info"><b>'+esc(r.label)+'</b></div><button type="button" class="subtle-btn" id="clear-context">Hide</button>';
   el.hidden=false;
   $('#dish-grid').innerHTML=r.dishes.map(d=>card(d)).join('')||'<p class="empty">No matching dishes.</p>';
   $('#result-count').textContent=r.dishes.length+' suggested dishes';$('#load-more').hidden=true;
   $('#dish-grid').scrollIntoView({behavior:'smooth'});return;
  }
  if(b.id==='clear-context'){$('#context-banner').hidden=true;await discover();return}
  if(b.id==='close-dialog'){stopOrderStream();$('#dialog').close();return}
  if(b.id==='new-chat'){await newChat();return}
  if(b.id==='send-btn'&&controller){e.preventDefault();controller.abort();return}
  if(b.id==='preview'){await preview();return}
  if(b.id==='place'){
   const placed=await api('/api/orders','POST',{confirmation_id:b.dataset.confirm,additional_confirmation:!!$('#extra-confirm')?.checked});
   s.cart=await api('/api/cart');sync();toast('Simulated order placed');
   if(s.mode==='chat'&&!$('#conversation').hidden){
    const tc=document.createElement('div');tc.className='track-card';$('#chat-scroll').append(tc);
    renderDeliveryMap(tc,placed);$('#chat-scroll').scrollTop=$('#chat-scroll').scrollHeight;
   }
   await orders();await home();return;
  }
  if(b.id==='restaurants-btn'){const r=await api('/api/restaurants');s.restaurants=r.restaurants;dialog('Restaurants',r.restaurants.map(x=>'<div class="restaurant-row"><button type="button" class="restaurant-option" data-restaurant="'+esc(x.id)+'"><b>'+esc(x.name)+'</b><small>'+esc(x.cuisine)+' · ★ '+Number(x.rating).toFixed(1)+'</small></button>'+favBtn('restaurant',x.id,x.name,'fav-inline')+'</div>').join(''),'restaurants');return}
  if(b.id==='mic-btn'){const R=window.SpeechRecognition||window.webkitSpeechRecognition;if(!R){toast('Voice input is unavailable in this browser.');return}const rec=new R();rec.lang=(LANG_UI[s.profile?.language]||LANG_UI.English).speech;rec.onresult=x=>$('#chat-input').value=x.results[0][0].transcript;rec.onerror=()=>toast('Voice input unavailable.');rec.start();toast('Listening via browser speech service');return}
 }catch(err){toast(err.message,5200)}
});
$('#scrim').addEventListener('click',closePanels);
document.addEventListener('keydown',e=>{
 if(e.key==='Escape'){
  if(!$('#search-suggest').hidden){hideSuggestions();return}
  if(document.querySelector('.sidebar.open,.cart-panel.open'))closePanels();
 }
});
document.addEventListener('submit',async e=>{
 if(e.target.id==='chat-form'){e.preventDefault();await send($('#chat-input').value)}
 if(e.target.id==='group-create-form'){e.preventDefault();const f=new FormData(e.target);
  try{const g=await api('/api/groups','POST',{title:f.get('title'),budget:Number(f.get('budget'))});await groupDialog(g.id)}catch(err){toast(err.message,4500)}return}
 if(e.target.id==='group-join-form'){e.preventDefault();const f=new FormData(e.target);const gid=e.target.dataset.gid;
  try{await api('/api/groups/'+encodeURIComponent(gid)+'/join','POST',{name:f.get('name'),diet:f.get('diet'),allergens:String(f.get('allergens')||'').split(',').map(x=>x.trim()).filter(Boolean)});await groupDialog(gid)}catch(err){toast(err.message,4500)}return}
 if(e.target.id==='group-add-form'){e.preventDefault();const f=new FormData(e.target);const gid=e.target.dataset.gid;
  try{await api('/api/groups/'+encodeURIComponent(gid)+'/items','POST',{dish_id:String(f.get('dish_id')).trim(),quantity:1});await groupDialog(gid)}catch(err){toast(err.message,4500)}return}
 if(e.target.id==='login-form'){e.preventDefault();const f=new FormData(e.target);
  try{await api('/api/auth/login','POST',{email:f.get('email'),password:f.get('password')});$('#dialog').close();await hydrateApp();toast('Logged in')}catch(err){toast(err.message,4500)}return}
 if(e.target.id==='signup-form'){e.preventDefault();const f=new FormData(e.target);
  try{await api('/api/auth/signup','POST',{name:f.get('name'),email:f.get('email'),password:f.get('password'),address:f.get('address'),city:f.get('city'),diet:f.get('diet'),budget:Number(f.get('budget')),allergens:String(f.get('allergens')||'').split(',').map(x=>x.trim()).filter(Boolean)});$('#dialog').close();await hydrateApp();toast('Account created')}catch(err){toast(err.message,4500)}return}
 if(e.target.id==='profile-form'){e.preventDefault();const f=new FormData(e.target);
  try{s.profile=await api('/api/profile','PUT',{name:f.get('name'),address:f.get('address')||'',city:f.get('city'),diet:f.get('diet'),budget:Number(f.get('budget')),language:f.get('language'),allergens:String(f.get('allergens')).split(',').map(x=>x.trim()).filter(Boolean)});s.cart=await api('/api/cart');await loadFavoriteIds();sync();$('#dialog').close();await home();if(s.mode==='explore')await explore();toast('Preferences saved')}catch(err){toast(err.message,4500)}
 }
});
$('#search').addEventListener('input',e=>{
 browse.category='';browse.restaurant='';
 const val=e.target.value;
 clearTimeout(suggestTimer);suggestTimer=setTimeout(()=>fetchSuggestions(val),180);
 clearTimeout(searchTimer);searchTimer=setTimeout(()=>discover().catch(err=>toast(err.message)),280);
});
$('#search').addEventListener('keydown',e=>{
 const open=!$('#search-suggest').hidden;
 if(e.key==='ArrowDown'&&open&&suggestItems.length){e.preventDefault();highlightSuggestion(suggestIdx+1)}
 else if(e.key==='ArrowUp'&&open&&suggestItems.length){e.preventDefault();highlightSuggestion(suggestIdx-1)}
 else if(e.key==='Enter'){
  if(open&&suggestIdx>=0&&suggestItems[suggestIdx]){e.preventDefault();applySuggestion(suggestItems[suggestIdx])}
  else{hideSuggestions();clearTimeout(searchTimer);discover().catch(err=>toast(err.message))}
 }else if(e.key==='Escape'&&open){e.preventDefault();hideSuggestions()}
});
$('#search').addEventListener('focus',e=>{if(e.target.value.trim())fetchSuggestions(e.target.value)});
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
 applyTheme(localStorage.getItem('twiggy-theme')||'light');
 if('serviceWorker' in navigator){navigator.serviceWorker.register('/sw.js').catch(()=>{})}
 $('#mascot').innerHTML=mascot();$('#mini-mascot').innerHTML=mascot();$('#mic-btn').innerHTML=ico('mic');$('#search-icon').innerHTML=ico('search');
 $('#dialog').addEventListener('close',stopOrderStream);
 const hashGroup=location.hash.startsWith('#group=')?decodeURIComponent(location.hash.slice(7)):'';
 try{
  await hydrateApp();
  if(hashGroup)await groupDialog(hashGroup);
 }catch(e){
  if(e.status===401)authDialog('login');
  else toast(e.message,4500);
 }
}
init();
setInterval(()=>{if(modal==='orders'&&$('#dialog').open&&!orderStream)orders()},10000);
