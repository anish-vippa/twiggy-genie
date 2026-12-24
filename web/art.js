const icon = (name) => {
  const paths = {
    brand:'<path d="M5 15c3 4 11 4 14 0M4 13h16M7 10c0-3 2-4 2-6m3 6c0-3 2-4 2-6m3 6c0-2 1-3 1-4"/>',
    sparkle:'<path d="m12 2 2.2 6.4L21 11l-6.8 2.5L12 20l-2.4-6.5L3 11l6.6-2.6L12 2Z"/><path d="m19 16 1 2 2 1-2 1-1 2-1-2-2-1 2-1Z"/>',
    pin:'<path d="M20 10c0 5-8 11-8 11S4 15 4 10a8 8 0 1 1 16 0Z"/><circle cx="12" cy="10" r="2.5"/>',
    cart:'<path d="M3 4h2l2 11h11l3-8H6"/><circle cx="9" cy="19" r="1.5"/><circle cx="17" cy="19" r="1.5"/>',
    search:'<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5"/>',
    mic:'<rect x="9" y="2" width="6" height="13" rx="3"/><path d="M5 10v2a7 7 0 0 0 14 0v-2m-7 9v3m-4 0h8"/>'
  };
  return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+paths[name]+'</svg>';
};
function random(seed) {
  let n=seed>>>0;
  return ()=>{n=(Math.imul(n,1664525)+1013904223)>>>0;return n/4294967296};
}
function garnish(x,y,s=1) {
  return '<g transform="translate('+x+' '+y+') scale('+s+')" fill="#477f44" stroke="#295a36" stroke-width="1.2"><path d="M0 12Q-19 5-13-7Q-1-8 0 12Z"/><path d="M0 12Q3-12 17-13Q24 0 0 12Z"/><path d="M0 12Q-5-13 3-20Q14-11 0 12Z"/><path d="M0 13 3-14M0 12 13-7M0 12-10-3" fill="none"/></g>';
}
function foodPlate(seed, type, hero=false) {
  const r=random(seed), colors=type==='rice'?['#edbb64','#f4d18a','#c87535','#70934d']:
    type==='dosa'?['#d99545','#e9ae5b','#b65d28','#65874b']:
    ['#bd5c32','#d47b42','#e59b52','#75954e'];
  let food='';
  if(type==='vada'){
    for(const [x,y,rot] of [[-30,-22,-20],[31,-18,25],[-2,30,10]]){
      food+='<g transform="translate('+x+' '+y+') rotate('+rot+')"><ellipse cy="3" rx="29" ry="24" fill="#a76127"/><ellipse rx="28" ry="23" fill="#d99a43" stroke="#b77730" stroke-width="2"/><ellipse rx="8" ry="6" fill="#ad7230"/><ellipse cy="2" rx="5" ry="3" fill="#e8d7ac"/>';
      for(let i=0;i<22;i++){let a=r()*6.28,dist=10+r()*14;food+='<circle cx="'+(Math.cos(a)*dist).toFixed(1)+'" cy="'+(Math.sin(a)*dist*.8).toFixed(1)+'" r="1.2" fill="#a46d2d"/>'}
      food+='</g>';
    }
  }else if(type==='bhature'){
    food='<circle cx="-28" cy="-22" r="34" fill="#d99e48" stroke="#b87531" stroke-width="2"/><ellipse cx="-8" cy="18" rx="36" ry="28" fill="#e5ad58" stroke="#b87531" stroke-width="2"/><path d="M-54-25q22-19 45-2M-31 14q20-15 46-3" fill="none" stroke="#f3c979" stroke-width="4"/><circle cx="36" cy="-4" r="32" fill="#f5e4b6" stroke="#b9a578" stroke-width="2"/><circle cx="36" cy="-4" r="26" fill="#a55c32"/>';
    for(let i=0;i<32;i++){let a=r()*6.28,dist=r()*22;food+='<circle cx="'+(36+Math.cos(a)*dist).toFixed(1)+'" cy="'+(-4+Math.sin(a)*dist).toFixed(1)+'" r="3" fill="#d18b48"/>'}
  }else if(type==='sweet'){
    food='<circle r="73" fill="#f1d49a" stroke="#d1a45e" stroke-width="2"/>';
    for(const [x,y,rot] of [[-30,-22,-25],[26,-24,20],[-22,27,12],[29,24,-20]]){
      food+='<g transform="translate('+x+' '+y+') rotate('+rot+')"><ellipse cy="3" rx="25" ry="17" fill="#cc9e58"/><ellipse rx="25" ry="16" fill="#fff0cb" stroke="#d5b578"/><path d="M-10-3l7 3m5-6 6 3m-1 7 5-2" stroke="#8a9b51" stroke-width="2.5" stroke-linecap="round"/></g>';
    }
  }else if(type==='pav'){
    food='<circle r="72" fill="#c87937"/><g transform="rotate(-18)"><rect x="-58" y="-50" width="48" height="43" rx="16" fill="#e9ad5a" stroke="#b87932" stroke-width="2"/><rect x="-52" y="-6" width="49" height="44" rx="15" fill="#e6a34b" stroke="#b87932" stroke-width="2"/></g><circle cx="29" cy="17" r="35" fill="#f0deac" stroke="#b6a278" stroke-width="2"/><circle cx="29" cy="17" r="28" fill="#b56035"/>';
  }else if(type==='dosa'){
    food='<path d="M-70 26Q-51-53 56-48L73-29Q8-11-70 26Z" fill="#dda04c" stroke="#9c5d2c" stroke-width="2"/><path d="M-70 26Q-17-4 73-29Q39 18-70 26Z" fill="#c87b32" stroke="#9c5d2c" stroke-width="2"/>';
    for(let i=0;i<65;i++){let x=-54+r()*100,y=-34+r()*42;food+='<ellipse cx="'+x.toFixed(1)+'" cy="'+y.toFixed(1)+'" rx="'+(1+r()*2).toFixed(1)+'" ry="1.1" fill="#a35e30" opacity=".55"/>'}
  }else{
    food='<circle r="74" fill="'+colors[0]+'" stroke="#98592e" stroke-width="2"/>';
    for(let i=0;i<(type==='rice'?225:85);i++){
      let a=r()*Math.PI*2, dist=Math.sqrt(r())*67,x=Math.cos(a)*dist,y=Math.sin(a)*dist;
      let col=colors[Math.floor(r()*colors.length)];
      if(type==='rice') food+='<ellipse cx="'+x.toFixed(1)+'" cy="'+y.toFixed(1)+'" rx="3.8" ry="1.25" transform="rotate('+(r()*180).toFixed(0)+' '+x.toFixed(1)+' '+y.toFixed(1)+')" fill="'+col+'"/>';
      else food+='<rect x="'+x.toFixed(1)+'" y="'+y.toFixed(1)+'" width="'+(5+r()*8).toFixed(1)+'" height="'+(4+r()*7).toFixed(1)+'" rx="2" transform="rotate('+(r()*90).toFixed(0)+' '+x.toFixed(1)+' '+y.toFixed(1)+')" fill="'+col+'" stroke="#a75930" stroke-width=".6"/>';
    }
  }
  return '<g><circle cy="6" r="91" fill="#162d2250"/><circle r="91" fill="#f3e8cb" stroke="#b9a77b" stroke-width="2"/><circle r="84" fill="#fff4d9" stroke="#d3c29a" stroke-width="1.5"/><circle r="77" fill="#e4d3ac"/>'+food+garnish(15,-10,.72)+
    (type==='dosa'?'<circle cx="51" cy="34" r="15" fill="#eee2bc" stroke="#aa9871"/><circle cx="51" cy="34" r="11" fill="#d29142"/>':'')+'</g>';
}
function cardArt(id,name) {
  const seed=Number(id.replace(/\D/g,''))||1, t=/vada/i.test(name)?'vada':/bhature/i.test(name)?'bhature':/rasmalai|jamun|kheer|halwa/i.test(name)?'sweet':/pav/i.test(name)?'pav':/dosa|roti|naan|paratha/i.test(name)?'dosa':/rice|biryani|pulao|upma/i.test(name)?'rice':'curry';
  const bg=['#e9c58c','#c9d7a2','#e7b694','#d6c6a8','#b6cbb2','#e5c9aa'][seed%6];
  return '<svg viewBox="0 0 240 150" role="presentation" preserveAspectRatio="xMidYMid slice"><rect width="240" height="150" fill="'+bg+'"/><g opacity=".23" stroke="#765d39" fill="none"><path d="M-10 120 85 0M5 150 120 0M38 150 150 0M160 150 250 35"/></g><g transform="translate(123 76) rotate(-12) scale(.77)">'+foodPlate(seed,t)+'</g><g transform="translate(23 121) rotate(-38) scale(.52)">'+garnish(0,0,1)+'</g><circle cx="218" cy="29" r="3" fill="#b87537"/><circle cx="209" cy="36" r="2" fill="#b87537"/></svg>';
}
function heroArt() {
  return '<svg viewBox="0 0 500 270" role="presentation"><defs><pattern id="dots" width="15" height="15" patternUnits="userSpaceOnUse"><circle cx="3" cy="3" r="1" fill="#91aa75" opacity=".4"/></pattern></defs><rect width="500" height="270" fill="url(#dots)" opacity=".5"/><g fill="none" stroke="#76946b" opacity=".7"><ellipse cx="270" cy="138" rx="155" ry="113" transform="rotate(-13 270 138)"/><ellipse cx="270" cy="138" rx="168" ry="122" transform="rotate(-13 270 138)" stroke-dasharray="3 5"/></g><g transform="translate(265 135) rotate(-12) scale(1.23 .99)">'+foodPlate(193,'rice')+'</g><g transform="translate(413 61) rotate(30)"><path d="M0 0Q-18 18-7 37L-3 100Q0 107 4 100L8 37Q20 18 0 0Z" fill="#bdc69a" stroke="#80936b" stroke-width="2"/><path d="M0 9Q-9 22-3 30" fill="none" stroke="#e7e4b7" stroke-width="2"/></g><g transform="translate(87 185) rotate(-30) scale(1.3)">'+garnish(0,0,1)+'</g><g transform="translate(111 209) rotate(26) scale(.8)">'+garnish(0,0,1)+'</g><g fill="#e5a458"><circle cx="113" cy="66" r="3"/><circle cx="125" cy="55" r="2"/><circle cx="103" cy="79" r="2"/></g><path d="M407 210q20-15 36-4-15 14-36 4Z" fill="#dd854a" stroke="#a65031" stroke-width="2"/></svg>';
}
