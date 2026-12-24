const $ = s=>document.querySelector(s);
const esc = v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const money = n=>'₹'+Number(n).toLocaleString('en-IN');
let state={profile:null,cart:null,cities:[],filter:'all',query:'',limit:window.innerWidth<=740?6:18,restaurant:'',lastDish:null,mode:'Local assistant',request_rules:{}};
let dialogMode='', toastTimer, searchTimer;
async function api(path,method='GET',body){
  const res=await fetch(path,{method,headers:body?{'Content-Type':'application/json'}:{},body:body?JSON.stringify(body):undefined});
  const data=await res.json();
  if(!res.ok) throw Error(data.message||'Something went wrong. Check your input.');
  return data;
}
function toast(msg){
  $('#toast').textContent=msg;$('#toast').style.display='block';clearTimeout(toastTimer);
  toastTimer=setTimeout(()=>$('#toast').style.display='none',3000);
}
function updateNav(){
  $('#location').innerHTML=icon('pin')+esc(state.profile.city);
  $('#open-cart').innerHTML=icon('cart')+' Cart <span class="cart-count">'+state.cart.items.reduce((a,d)=>a+d.quantity,0)+'</span>';
}
function renderRules(){
  const r=state.request_rules||{}, parts=[];
  if(r.max_price)parts.push('Budget '+money(r.max_price));
  if(r.max_eta)parts.push(r.max_eta+' min max');
  if(r.diet)parts.push(r.diet);
  if(r.exclude?.length)parts.push('Exclude '+r.exclude.join(', '));
  if(r.min_spice>1)parts.push('Spice '+r.min_spice+'+');
  const box=$('#request-limits');box.hidden=!parts.length;
  box.innerHTML=parts.length?'<span>Current request · '+esc(parts.join(' · '))+'</span><button id="reset-rules">Reset</button>':'';
}
function cards(items){
  return items.map(d=>'<article class="dish-card"><div class="food-art">'+cardArt(d.id,d.name)+'<span class="food-tag">'+esc(d.veg_type==='veg'?'Vegetarian':d.veg_type)+'</span></div>'+
    '<div class="card-body"><div class="card-meta"><span>'+esc(d.cuisine)+'</span><span class="rating">★ '+Number(d.rating).toFixed(1)+'</span></div>'+
    '<h3 class="dish-name">'+esc(d.name)+'</h3><div class="restaurant-name">'+esc(d.restaurant)+' · '+d.eta+' min est.</div>'+
    '<div class="card-bottom"><span class="price">'+money(d.price)+'</span><button class="add-btn" data-add="'+esc(d.id)+'">+ Add</button></div></div></article>').join('');
}
async function discover(){
  const p=new URLSearchParams({query:state.query,limit:state.limit});
  if(state.filter==='spicy')p.set('min_spice','4');
  if(state.filter==='jain')p.set('diet','jain');
  if(state.filter==='budget')p.set('max_price','300');
  if(state.restaurant)p.set('restaurant_id',state.restaurant);
  try{
    const data=await api('/api/dishes?'+p);
    $('#dish-grid').innerHTML=cards(data.dishes)||'<p class="empty">No matching dishes. Try another search or filter.</p>';
    $('#result-count').textContent=data.dishes.length+' dishes shown';
    $('#load-more').hidden=data.dishes.length<state.limit||state.limit>=100;
  }catch(e){toast(e.message)}
}
async function add(id,quantity=1){
  try{
    state.cart=await api('/api/cart','POST',{dish_id:id,quantity});
    state.lastDish=id;updateNav();toast('Added to your cart');
  }catch(e){toast(e.message)}
}
function dialog(title,html,mode){
  dialogMode=mode;$('#dialog-title').textContent=title;$('#dialog-body').innerHTML=html;
  if(!$('#dialog').open)$('#dialog').showModal();
}
function cartDialog(){
  const c=state.cart;
  const lines=c.items.map(d=>'<div class="line-item"><div><b>'+esc(d.name)+'</b><br><small>'+money(d.price)+' each</small></div>'+
    '<div class="qty"><button data-qty="'+d.id+'" data-value="'+(d.quantity-1)+'" aria-label="Decrease quantity">−</button>'+d.quantity+
    '<button data-qty="'+d.id+'" data-value="'+(d.quantity+1)+'" aria-label="Increase quantity">+</button></div></div>').join('');
  dialog('Your cart', (lines||'<p class="empty">Your cart is empty. Explore dishes to get started.</p>')+
    (lines?'<div class="line-item"><span>Delivery</span><b>Free</b></div><div class="line-item"><b>Total</b><b>'+money(c.total)+'</b></div>'+
    '<p class="muted">Estimated delivery '+c.eta+' min · Budget '+money(c.budget)+'</p><div class="dialog-actions"><button class="primary" id="preview">Preview order</button><button class="outline-btn" id="clear">Clear cart</button><button class="outline-btn" id="reset-rules">Reset request limits</button></div>':''),'cart');
}
async function showPreview(){
  try{
    const p=await api('/api/preview','POST');
    dialog('Review your order',p.items.map(d=>'<div class="line-item"><span>'+esc(d.name)+' × '+d.quantity+'</span><b>'+money(d.price*d.quantity)+'</b></div>').join('')+
      '<div class="line-item"><span>Delivery</span><b>Free</b></div><div class="line-item"><b>Payable total</b><b>'+money(p.total)+'</b></div>'+
      '<p class="muted">Estimated delivery '+p.eta+' min. This is a simulated order.</p>'+
      (p.additional_confirmation?'<label class="field"><span><input type="checkbox" id="extra-confirm"> I also confirm this order exceeds ₹2,000.</span></label>':'')+
      '<div class="dialog-actions"><button class="primary" id="place" data-confirm="'+esc(p.confirmation_id)+'">Confirm order</button><button class="outline-btn" id="back-cart">Back</button></div>','preview');
  }catch(e){toast(e.message)}
}
async function showOrders(){
  try{
    const {orders}=await api('/api/orders');
    dialog('Your orders',orders.map(o=>'<div class="line-item"><div><b>'+esc(o.items[0]?.name||'Order')+'</b><br><small>'+esc(o.status)+' · '+money(o.total)+'</small></div>'+
      (['Confirmed','Preparing'].includes(o.status)?'<button class="outline-btn" data-cancel="'+esc(o.id)+'">Cancel</button>':'')+'</div>'+
      '<p class="muted">'+o.timeline.map(esc).join(' → ')+'</p>').join('')||'<p class="empty">No orders yet.</p>','orders');
  }catch(e){toast(e.message)}
}
function profileDialog(){
  const p=state.profile;
  dialog('Your preferences','<form id="profile-form"><label class="field">Name<input name="name" value="'+esc(p.name)+'" required></label>'+
    '<label class="field">City<select name="city">'+state.cities.map(c=>'<option '+(c===p.city?'selected':'')+'>'+esc(c)+'</option>').join('')+'</select></label>'+
    '<label class="field">Diet<select name="diet">'+['veg','jain','eggetarian','nonveg'].map(d=>'<option '+(d===p.diet?'selected':'')+'>'+d+'</option>').join('')+'</select></label>'+
    '<label class="field">Allergens, comma separated<input name="allergens" value="'+esc(p.allergens.join(', '))+'" placeholder="peanut, dairy"></label>'+
    '<p class="muted">Filters use listed ingredients. Verify ingredients and cross-contact with the restaurant for allergies.</p>'+
    '<label class="field">Language<select name="language">'+['English','Hinglish'].map(l=>'<option '+(l===(p.language||'English')?'selected':'')+'>'+l+'</option>').join('')+'</select></label>'+
    '<label class="field">Budget in rupees<input name="budget" type="number" min="1" max="100000" value="'+p.budget+'" required></label>'+
    '<button class="primary">Save preferences</button></form>','profile');
}
async function restaurantDialog(){
  try{
    const {restaurants}=await api('/api/restaurants');
    dialog('Restaurants in '+state.profile.city,restaurants.map(r=>'<button class="restaurant-option" data-restaurant="'+esc(r.id)+'"><b>'+esc(r.name)+'</b><small>'+esc(r.cuisine)+' · ★ '+r.rating+'</small></button>').join(''),'restaurants');
  }catch(e){toast(e.message)}
}
async function sendChat(text){
  text=text.trim();if(!text)return;
  const box=$('#chat-scroll');
  box.insertAdjacentHTML('beforeend','<div class="bubble user-bubble">'+esc(text)+'</div>');
  $('#chat-input').value='';$('#send-btn').disabled=true;box.scrollTop=box.scrollHeight;
  try{
    const res=await fetch('/api/assistant',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text,last_dish:state.lastDish})});
    if(!res.ok)throw Error('Assistant unavailable');
    const reader=res.body.getReader(), decoder=new TextDecoder();let buffer='', streamed=null;
    while(true){
      const {done,value}=await reader.read();if(done)break;
      buffer+=decoder.decode(value,{stream:true});let lines=buffer.split('\n');buffer=lines.pop();
      for(const line of lines){
        if(!line)continue;const event=JSON.parse(line);
        if(event.event==='tool')box.insertAdjacentHTML('beforeend','<div class="trace">↳ '+esc(event.name)+'</div>');
        if(event.event==='delta'){
          if(!streamed){streamed=document.createElement('div');streamed.className='bubble assistant-bubble';box.appendChild(streamed)}
          streamed.textContent+=event.text;
        }
        if(event.event==='reply'){
          const r=event.data;
          box.insertAdjacentHTML('beforeend',(streamed?'':'<div class="bubble assistant-bubble">'+esc(r.message)+'</div>')+
            (r.items||[]).map(d=>'<div class="chat-item"><span>'+esc(d.name)+' · '+money(d.price*(r.quantity||1))+'</span><button class="add-btn" data-add="'+d.id+'" data-quantity="'+(r.quantity||1)+'">'+(r.quantity>1?'+ '+r.quantity:'+')+'</button></div>').join(''));
          if(r.cart){state.cart=r.cart;updateNav()}
          if(r.request_rules){state.request_rules=r.request_rules;renderRules()}
          if(r.last_dish)state.lastDish=r.last_dish;
          if($('#speak-replies').checked && 'speechSynthesis' in window){
            speechSynthesis.cancel();speechSynthesis.speak(new SpeechSynthesisUtterance(r.message));
          }
        }
      }
      box.scrollTop=box.scrollHeight;
    }
  }catch(e){box.insertAdjacentHTML('beforeend','<div class="bubble assistant-bubble">'+esc(e.message)+'</div>')}
  finally{$('#send-btn').disabled=false;box.scrollTop=box.scrollHeight}
}
async function contextSuggestions(weather){
  const box=$('#chat-scroll');
  try{
    const r=await api('/api/context?weather='+weather);
    box.insertAdjacentHTML('beforeend','<div class="bubble assistant-bubble">'+esc(r.label)+'</div>'+
      (r.weather?'<div class="trace">Weather by <a href="https://open-meteo.com/" target="_blank" rel="noreferrer">Open-Meteo</a></div>':'')+
      r.dishes.map(d=>'<div class="chat-item"><span>'+esc(d.name)+' · '+money(d.price)+'</span><button class="add-btn" data-add="'+d.id+'">+</button></div>').join(''));
    box.scrollTop=box.scrollHeight;
  }catch(e){toast(e.message)}
}
document.addEventListener('click',async e=>{
  const b=e.target.closest('button');if(!b)return;
  if(b.dataset.add){await add(b.dataset.add,Number(b.dataset.quantity||1));return}
  if(b.id==='time-suggestions'||b.id==='weather-suggestions'){await contextSuggestions(b.id==='weather-suggestions');return}
  if(b.dataset.filter){
    state.filter=b.dataset.filter;state.limit=18;state.restaurant='';
    document.querySelectorAll('.filter').forEach(x=>x.classList.toggle('selected',x===b));await discover();return
  }
  if(b.dataset.nav==='profile'||b.id==='location'){profileDialog();return}
  if(b.dataset.nav==='orders'){await showOrders();return}
  if(b.dataset.nav==='discover'){$('#dialog').close();window.scrollTo({top:0,behavior:'smooth'});return}
  if(b.id==='open-cart'){cartDialog();return}
  if(b.id==='close-dialog'){$('#dialog').close();return}
  if(b.id==='preview'){await showPreview();return}
  if(b.id==='back-cart'){cartDialog();return}
  if(b.id==='reset-rules'){try{await api('/api/request-rules','DELETE');state.request_rules={};renderRules();toast('Request limits reset')}catch(e){toast(e.message)}return}
  if(b.id==='mic-btn'){
    const Recognition=window.SpeechRecognition||window.webkitSpeechRecognition;
    if(!Recognition){toast('Voice input is unavailable in this browser.');return}
    const rec=new Recognition();rec.lang='en-IN';rec.interimResults=false;
    rec.onresult=event=>{$('#chat-input').value=event.results[0][0].transcript;$('#chat-input').focus()};
    rec.onerror=()=>toast('Voice input could not start.');
    try{rec.start();toast('Listening. Your browser may use its speech service.')}catch(e){toast('Voice input could not start.')}return
  }
  if(b.id==='clear'){try{state.cart=await api('/api/cart','DELETE');updateNav();cartDialog()}catch(e){toast(e.message)}return}
  if(b.dataset.qty){
    try{state.cart=await api('/api/cart','POST',{dish_id:b.dataset.qty,quantity:Number(b.dataset.value),mode:'set'});state.lastDish=b.dataset.qty;updateNav();cartDialog()}catch(e){toast(e.message)}return
  }
  if(b.id==='place'){
    try{await api('/api/orders','POST',{confirmation_id:b.dataset.confirm,additional_confirmation:!!$('#extra-confirm')?.checked});
      state.cart=await api('/api/cart');updateNav();toast('Simulated order placed');await showOrders()}catch(e){toast(e.message)}return
  }
  if(b.dataset.cancel){try{await api('/api/orders/'+b.dataset.cancel+'/cancel','POST');await showOrders()}catch(e){toast(e.message)}return}
  if(b.id==='restaurants-btn'){await restaurantDialog();return}
  if(b.dataset.restaurant){state.restaurant=b.dataset.restaurant;state.filter='all';state.query='';$('#search').value='';$('#dialog').close();await discover();return}
  if(b.id==='load-more'){state.limit=Math.min(100,state.limit+18);await discover();return}
  if(b.id==='ask-genie'){$('.genie-panel').scrollIntoView({behavior:'smooth',block:'center'});$('#chat-input').focus();return}
  if(b.closest('.suggestions')){await sendChat(b.textContent);return}
});
$('#profile-form')?.addEventListener('submit',()=>{});
document.addEventListener('submit',async e=>{
  if(e.target.id==='chat-form'){e.preventDefault();await sendChat($('#chat-input').value)}
  if(e.target.id==='profile-form'){
    e.preventDefault();const f=new FormData(e.target);
    try{state.profile=await api('/api/profile','PUT',{name:f.get('name'),city:f.get('city'),diet:f.get('diet'),
      allergens:String(f.get('allergens')).split(',').map(s=>s.trim()).filter(Boolean),budget:Number(f.get('budget')),language:f.get('language')});
      state.cart=await api('/api/cart');state.request_rules={};renderRules();updateNav();$('#dialog').close();await discover();toast('Preferences saved');
    }catch(err){toast(err.message)}
  }
});
$('#search').addEventListener('input',e=>{state.query=e.target.value;state.restaurant='';state.limit=18;clearTimeout(searchTimer);searchTimer=setTimeout(discover,250)});
async function init(){
  $('#brand-mark').innerHTML=icon('brand');$('#genie-icon').innerHTML=icon('sparkle');
  $('#mic-btn').innerHTML=icon('mic');
  $('#search-icon').innerHTML=icon('search');$('#hero-art').innerHTML=heroArt();
  try{const b=await api('/api/bootstrap');Object.assign(state,b);updateNav();renderRules();
    $('#chat-note').textContent=state.mode+' · simulated orders';await discover();
  }catch(e){toast('Could not load the local catalogue.')}
}
init();
setInterval(()=>{if(dialogMode==='orders'&&$('#dialog').open)showOrders()},10000);
