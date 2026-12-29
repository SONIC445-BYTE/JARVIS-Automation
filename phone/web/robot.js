/* The robot (Ayan's figure). Drawn as SVG, moved with small springs; the same shapes as on
 * the PC. Robot.add(svg) shows it somewhere, Robot.mood('listen') changes every copy. */
(function(root){
'use strict';
const still=matchMedia('(prefers-reduced-motion:reduce)');
const M={
 sleep:{n:'Sleep',w:'Asleep',L:[22,-7,12,0,0,6],R:[24,-7,12,0,0,6],m:[7,4,6,0,0],h:[5,8,0,.6],sym:'z'},
 hello:{n:'Hello',w:'Hello',L:[23,27,-10,0,0,0],R:[27,29,-11,0,0,0],m:[19,-6,19,0,0],h:[0,0,0,0]},
 listen:{n:'Listen',w:'Listening',L:[17,25,25,0,0,0],R:[20,28,28,0,0,0],m:[11,-3,9,0,4],h:[8,0,.5,0]},
 think:{n:'Think',w:'Thinking',L:[15,17,17,0,10,-14],R:[20,24,24,0,10,-16],m:[10,2,3,12,2],h:[-6,0,.7,-.8],sym:'...'},
 work:{n:'Work',w:'Working',L:[20,15,18,0,0,2],R:[23,17,20,0,0,2],m:[12,2,3,0,0],h:[0,2,0,.3]},
 speak:{n:'Speak',w:'Speaking',L:[18,23,21,0,0,0],R:[21,26,24,0,0,0],m:[17,3,14,0,0],h:[0,0,0,0]},
 ask:{n:'Ask',w:'Asking you',L:[18,17,18,0,0,2],R:[22,29,26,0,0,-8],m:[8,6,7,3,2],h:[-10,0,.2,-.2],sym:'?'},
 done:{n:'Done',w:'Done',L:[25,30,-11,0,0,0],R:[29,32,-12,0,0,0],m:[27,-5,27,0,-4],h:[0,-4,0,0],sym:'ok',act:'nod'},
 failed:{n:'Failed',w:'Not done',L:[20,8,20,-14,0,4],R:[23,9,22,14,0,4],m:[15,12,-5,0,8],h:[4,8,0,.7],tone:'bad',act:'shake'},
 warn:{n:'Warning',w:'Look here',L:[19,29,29,0,0,-2],R:[22,32,32,0,0,-2],m:[9,8,9,0,2],h:[0,-4,0,0],tone:'warn',sym:'!',act:'jump'}};
const AT={nod:1.1,shake:1.1,jump:.75,look:2.2,wink:.7,laugh:.9};
let uid=0;
function robot(svg,base){
 const u='r'+uid++,g=(id,a,s)=>`<linearGradient id="${u}${id}" ${a}>${s.map(([o,c,p])=>`<stop offset="${o}" style="stop-color:${c}${p!=null?';stop-opacity:'+p:''}"/>`).join('')}</linearGradient>`,r=(id,a,s)=>g(id,a,s).replace(/linearG/g,'radialG'),f=id=>`url(#${u}${id})`;
 svg.innerHTML=`<defs>
 ${r('h','cx=".66" cy=".26" r=".85"',[[0,'#4a4656'],[.3,'#1d1926'],[.62,'#0b0812'],[1,'#050309']])}
 ${g('rim','x1="0" y1="0" x2="1" y2="1"',[[0,'#efe4ff'],[.3,'#7d55d8'],[.6,'#a58ae6'],[1,'#6a24d8']])}
 ${r('un','cx=".5" cy=".5" r=".5"',[[0,'#b566ff',1],[.45,'#7427e0',.8],[1,'#5c1fc0',0]])}
 ${r('hi','cx=".5" cy=".5" r=".5"',[[0,'#fff',.72],[.55,'#dcd2f5',.25],[1,'#dcd2f5',0]])}
 ${g('vr','x1=".2" y1="0" x2=".7" y2="1"',[[0,'#f3e8ff'],[.25,'#9a5cff'],[.6,'#33206b'],[1,'#8a4bf0']])}
 ${g('gl','x1="0" y1="0" x2=".5" y2="1"',[[0,'#d9cdf2',.62],[1,'#8f7fb5',.12]])}
 ${g('ea','x1="0" y1="0" x2="1" y2="1"',[[0,'#8478b8'],[.35,'#2a2148'],[1,'#0b0716']])}
 ${g('di','x1="0" y1="0" x2="1" y2="1"',[[0,'#3a2a66'],[.4,'#0d0818'],[1,'#3b1782']])}
 ${g('st','x1="0" y1="0" x2="1" y2="0"',[[0,'#17131f'],[.45,'#cfc6e2'],[1,'#1b1427']])}
 ${r('ba','cx=".38" cy=".3" r=".8"',[[0,'var(--c3)'],[.25,'var(--c1)'],[1,'var(--c2)']])}
 ${g('fa','x1="0" y1="0" x2="0" y2="1"',[[0,'var(--c1)'],[1,'var(--c2)']])}
 ${g('po','x1="0" y1="0" x2="1" y2="0"',[[0,'#08050d'],[.3,'#120a20'],[.66,'#43188c'],[.8,'#1a0d30'],[1,'#08050d']])}
 <clipPath id="${u}cv"><path d="M50 172C74 140 204 134 246 160C276 180 280 286 256 312C224 344 88 340 60 312C36 290 34 196 50 172Z"/></clipPath><clipPath id="${u}ch"><ellipse cx="199" cy="238" rx="151" ry="148"/></clipPath></defs>
 ${base?`<ellipse cx="199" cy="380" rx="216" ry="30" fill="#0f0918"/><path d="M-17 380V474H415V380A216 30 0 0 1 -17 380Z" fill="${f('po')}"/><path d="M-17 380A216 30 0 0 0 415 380" fill="none" stroke="#cdb2ff" stroke-width="2.5"/><ellipse class="refl" cx="196" cy="384" rx="112" ry="13" fill="#7428e6" opacity=".55"/><text class="word" x="199" y="449" text-anchor="middle" font-size="25" font-weight="800" fill="#f5f0ff"></text>`:`<ellipse class="refl" cx="199" cy="386" rx="104" ry="10" fill="#05030a" opacity=".45"/>`}
 <g class="all">
 <g class="el"><ellipse cx="40" cy="246" rx="27" ry="56" fill="${f('ea')}"/><path class="ring" d="M31 200C15 220 15 272 33 294" fill="none" stroke="#d9a8ff" stroke-width="6" stroke-linecap="round"/></g>
 <g class="wl" fill="none" stroke="#c79bff" stroke-width="5" stroke-linecap="round"><path d="M0 214Q-9 246 2 278"/></g>
 <g class="an"><path d="M213 92L223 42H234L228 92Z" fill="${f('st')}"/><circle cx="232" cy="28" r="23" fill="${f('ba')}"/><ellipse cx="223" cy="19" rx="6" ry="4.5" fill="#fff" opacity=".8" transform="rotate(-35 223 19)"/></g>
 <path d="M190 99Q194 80 220 79T250 99Z" fill="${f('ea')}" stroke="#8a7bc0" stroke-width="1.5"/>
 <ellipse cx="199" cy="238" rx="150" ry="147" fill="${f('h')}"/>
 <g clip-path="url(#${u}ch)"><ellipse cx="150" cy="376" rx="92" ry="44" fill="${f('un')}"/><ellipse cx="262" cy="360" rx="92" ry="42" fill="${f('un')}"/><path d="M108 352Q112 366 124 382M210 360Q216 376 226 386M288 316Q256 350 206 360" fill="none" stroke="#07040d" stroke-width="2.5"/><path d="M268 102Q330 150 334 214" fill="none" stroke="#3a3350" stroke-width="2"/></g>
 <g class="sh"><ellipse cx="258" cy="152" rx="52" ry="34" fill="${f('hi')}" transform="rotate(38 258 152)"/></g>
 <ellipse cx="199" cy="238" rx="149" ry="146" fill="none" stroke="${f('rim')}" stroke-width="2.5" opacity=".8"/>
 <g class="vi"><path d="M50 172C74 140 204 134 246 160C276 180 280 286 256 312C224 344 88 340 60 312C36 290 34 196 50 172Z" fill="#040208" stroke="${f('vr')}" stroke-width="8"/>
 <g clip-path="url(#${u}cv)"><path d="M100 194Q112 164 138 156L200 164Q160 178 138 210Z" fill="${f('gl')}"/><path d="M226 172Q254 180 258 212L246 216Q240 190 222 178Z" fill="${f('gl')}"/>
 <g class="fc">${['L','R','m'].map(k=>`<g class="p${k}"><path class="g1" fill="none" stroke="var(--c2)" stroke-width="20" stroke-linejoin="round" opacity=".16"/><path class="g2" fill="none" stroke="var(--c1)" stroke-width="10" stroke-linejoin="round" opacity=".26"/><path class="b" fill="${f('fa')}" stroke="${f('fa')}" stroke-width="4" stroke-linejoin="round"/><path class="e" fill="none" stroke="var(--c3)" stroke-width="2.6" stroke-linecap="round"/></g>`).join('')}</g></g></g>
 <g class="er"><ellipse cx="322" cy="262" rx="32" ry="66" fill="${f('ea')}"/><ellipse cx="338" cy="262" rx="31" ry="60" fill="#120b22"/><ellipse class="ring" cx="340" cy="262" rx="27" ry="54" fill="${f('di')}" stroke="#b77cff" stroke-width="7"/><ellipse class="spin" cx="340" cy="262" rx="27" ry="54" fill="none" stroke="#fff" stroke-width="7" pathLength="100" stroke-dasharray="22 78" stroke-linecap="round" opacity="0"/><path d="M328 228Q340 214 354 230" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round" opacity=".45"/></g>
 <g class="wr" fill="none" stroke="#c79bff" stroke-width="5" stroke-linecap="round"><path d="M384 220Q396 262 384 304"/></g></g>
 <g class="sy" font-weight="800" fill="var(--c1)"><text class="tx" x="300" y="44" font-size="50"></text><path class="ck" d="M290 26L306 42L336 4" fill="none" stroke="var(--c1)" stroke-width="11" stroke-linecap="round" stroke-linejoin="round" pathLength="100" stroke-dasharray="100"/></g>`;
 const q=c=>svg.querySelector(c),P={L:q('.pL'),R:q('.pR'),m:q('.pm')},paths={};for(const k in P)paths[k]=['g1','g2','b','e'].map(c=>P[k].querySelector('.'+c));
 return{svg,on:true,all:q('.all'),el:q('.el'),er:q('.er'),an:q('.an'),sh:q('.sh'),vi:q('.vi'),fc:q('.fc'),wl:q('.wl'),wr:q('.wr'),spin:q('.spin'),refl:q('.refl'),word:q('.word'),tx:q('.tx'),ck:q('.ck'),sy:q('.sy'),P,paths}}
const R=[];
const vec=k=>{const m=M[k];return[...m.L,...m.R,...m.m,...m.h]};
let mood='hello',S=vec('hello'),V=S.map(()=>0),T0=0,act=null,actAt=0,blink=2,ant=0,antV=0,ptr=[0,0],lastX=0,now=0;
const set=(e,t)=>e.setAttribute('transform',t),n=x=>x.toFixed(2);
function shape(w,t,b){const a=1.333*t,c=1.333*b;return[`M${n(-w)} 0C${n(-w)} ${n(-a)} ${n(w)} ${n(-a)} ${n(w)} 0C${n(w)} ${n(c)} ${n(-w)} ${n(c)} ${n(-w)} 0Z`,`M${n(w)} 0C${n(w)} ${n(c)} ${n(-w)} ${n(c)} ${n(-w)} 0`]}
function draw(dt){
 const G=vec(mood),t=now-T0,calm=still.matches;
 for(let i=0;i<S.length;i++){if(calm){S[i]=G[i];V[i]=0}else{const k=i<17?210:90,c=i<17?20:12;V[i]+=((G[i]-S[i])*k-V[i]*c)*dt;S[i]+=V[i]*dt}}
 let s=S.slice(),x=0,y=0,rot=s[17],sq=1,lx=s[19],ly=s[20];y+=s[18];
 let ea=0,sp=0,wv=0;
 if(!calm){
  const br=Math.sin(now*(mood=='sleep'?1.5:2.3));y+=br*(mood=='sleep'?4:2);sq+=br*(mood=='sleep'?.014:.005);
  if(mood=='listen'){wv=.5+.5*Math.sin(now*7);ea=wv}
  if(mood=='work'){lx+=Math.sin(now*3.1)*.55;sp=1}
  if(mood=='think'){lx+=Math.sin(now*1.3)*.25}
  if(mood=='speak'){const o=Math.abs(Math.sin(now*9)*.7+Math.sin(now*14.3)*.4);s[12]=17-o*4;s[13]=1+o*8;s[14]=5+o*17;rot+=Math.sin(now*2.6)*2}
  if(mood=='failed')y+=2;
  if(mood=='warn')rot+=Math.sin(now*16)*(t<1.2?2.4:.5);
  if('hello listen speak ask'.includes(mood)){lx+=ptr[0]*.8;ly+=ptr[1]*.7}
  if(act){const q=(now-actAt)/AT[act];if(q>=1||q<0)act=null;else{const f=Math.sin(Math.PI*q);
   if(act=='nod'){const a=Math.sin(q*Math.PI*4)*(1-q*.5);ly+=a*1.5;y+=a*8}
   if(act=='shake'){const a=Math.sin(q*Math.PI*5)*(1-q*.6);lx+=a*1.9;rot+=a*3}
   if(act=='jump'){const h=Math.sin(Math.PI*Math.min(1,Math.max(0,(q-.16)/.62)));y-=h*46;sq+=q<.16?-.1*q/.16:q>.78?-.1*Math.sin((q-.78)/.22*Math.PI):.05*h}
   if(act=='look'){lx+=Math.sin(q*Math.PI*2)*1.7;ly+=-.4*f;rot+=Math.sin(q*Math.PI*2)*6}
   if(act=='laugh'){y+=Math.abs(Math.sin(q*Math.PI*5))*-11*(1-q);rot+=Math.sin(q*Math.PI*6)*3*(1-q)}
   if(act=='wink'){const k=Math.min(1,f*2.4);s[7]+=(27-s[7])*k;s[8]+=(-15-s[8])*k;if(G[2]<0){const W=[18,24,22];for(let i=0;i<3;i++)s[i]+=(W[i]-s[i])*k}rot-=6*f}
   if(act=='laugh'){const H=vec('done'),k=Math.min(1,f*3);for(let i=0;i<17;i++)s[i]+=(H[i]-s[i])*k}}}
  blink-=dt;if(blink<0)blink=2.4+Math.random()*3.2;
  if(blink<.15&&!'sleep hello done'.includes(mood)&&act!='wink'&&act!='laugh'){const k=Math.max(.08,Math.abs(blink-.075)/.075);for(const i of[1,2,7,8])s[i]*=k}
  const hx=lx*8+rot*3;antV+=(-(hx-lastX)*26-ant*150-antV*7)*dt+(-(hx-lastX))*.6;lastX=hx;ant=Math.max(-26,Math.min(26,ant+antV*dt))
 }else{act=null;ant=0}
 const g=[[s[0],s[1],s[2],s[3],84+s[4],232+s[5]],[s[6],s[7],s[8],s[9],189+s[10],236+s[11]],[s[12],s[13],s[14],0,132+s[15],277+s[16]]],sh=g.map(e=>shape(e[0],e[1],e[2]));
 for(const b of R){if(!b.on||!b.svg.getClientRects().length)continue;
  set(b.all,`translate(199 385) rotate(${n(rot)}) translate(0 ${n(y)}) scale(${n(2-sq)} ${sq.toFixed(4)}) translate(-199 -385)`);
  set(b.vi,`translate(${n(lx*8)} ${n(ly*7)})`);set(b.fc,`translate(${n(lx*11)} ${n(ly*9)})`);set(b.sh,`translate(${n(lx*3)} ${n(ly*2)})`);
  set(b.er,`translate(${n(-lx*6)} ${n(-ly*3)})`);set(b.el,`translate(${n(-lx*6)} ${n(-ly*3)})`);set(b.an,`rotate(${n(ant)} 220 92)`);
  ['L','R','m'].forEach((k,i)=>{const e=g[i];set(b.P[k],`translate(${n(e[4])} ${n(e[5])}) rotate(${n(e[3])})`);b.paths[k].forEach((p,j)=>p.setAttribute('d',sh[i][j==3?1:0]))});
  const wo=mood=='listen'?(calm?1:.25+.75*wv):0;b.wl.setAttribute('opacity',n(wo));b.wr.setAttribute('opacity',n(wo));set(b.wl,`translate(${n(-ea*7)} 0)`);set(b.wr,`translate(${n(ea*7)} 0)`);
  b.spin.setAttribute('opacity',mood=='work'?1:0);b.spin.setAttribute('stroke-dashoffset',n(-(now*70)%100));
  b.refl.setAttribute('rx',n((b.word?112:104)*(1+Math.min(0,y)/130)));
  const sy=M[mood].sym,tx=!sy||sy=='ok'?'':sy=='...'?'.'.repeat(calm?3:1+Math.floor(t*2.6)%3):sy=='z'?(calm?'zZ':['z','zz','zzZ'][Math.floor(t*1.1)%3]):sy;
  if(b.tx.textContent!==tx)b.tx.textContent=tx;b.ck.setAttribute('stroke-dashoffset',sy=='ok'?(calm?0:n(Math.max(0,100-Math.max(0,t-.25)*330))):101);b.ck.setAttribute('opacity',sy=='ok'&&(calm||t>.25)?1:0);
  set(b.sy,`translate(0 ${n(calm?0:Math.sin(now*2.6)*4)})`)}
}
/* 30 pictures a second while something happens, 12 while it only breathes, none when the page is
 * hidden or the person wants no movement: a phone's battery pays for every one. */
let drawn=0,shown='';
function loop(ms){
 requestAnimationFrame(loop);
 const s=ms/1000;if(document.hidden)return;
 if(still.matches){const k=mood+R.length;if(k===shown)return;shown=k;now=s;draw(.04);return}
 shown='';
 const busy=act||s-T0<3||!'hello sleep'.includes(mood);
 if(s-drawn<(busy?.03:.08))return;
 now=s;draw(Math.min(.04,Math.max(.001,s-drawn)));if(s-drawn>.05)draw(.03);drawn=s}
requestAnimationFrame(ms=>{drawn=now=T0=ms/1000;loop(ms)});
root.Robot={
 add(svg){const b=robot(svg,1);R.push(b);return b},
 mood(k){if(!M[k]||k===mood)return;mood=k;T0=now;document.documentElement.dataset.tone=M[k].tone||'';if(M[k].act)this.move(M[k].act,.1)},
 move(a,wait=0){act=a;actAt=now+wait},
 now(){return mood}
};
addEventListener('pointermove',e=>{ptr=[Math.max(-1,Math.min(1,(e.clientX/innerWidth-.5)*1.6)),Math.max(-1,Math.min(1,(e.clientY/innerHeight-.35)*1.6))]},{passive:true});
})(window);
