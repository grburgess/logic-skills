{ // a made-up two-bar loop, made in the browser, and a desk that plays it
const $=i=>document.getElementById(i),still=matchMedia('(prefers-reduced-motion:reduce)').matches;
if($('strips'))$('strips').innerHTML=[['Producer','What the song needs, and what can go'],['Mix engineer','Exact moves: faders, pans, mutes, fixes'],['Consultant','Odd ideas, only when you ask'],['Bass engineer','A bass guitar, recorded straight in'],['Synth engineer','Mono hardware synths'],['Drum designer','Two or three drum ideas to choose from'],['Mastering engineer','Plans each stage of the master']].map(([a,b])=>`<li><b>${a}</b><span>${b}</span></li>`).join('');
// each pattern: 32 sixteenths; numbers are semitones from A, null is silence
const _=null,BPM=104,S=60/BPM/4;
const ch=[{n:'Kick',db:-4,c:'#87A8BE',p:[0,_,_,_,_,_,0,_,_,_,0,_,_,_,_,_,0,_,_,_,_,_,0,_,_,0,0,_,_,_,_,_],d:.3},{n:'Snare',db:-7,c:'#87A8BE',p:[_,_,_,_,0,_,_,_,_,_,_,_,0,_,_,_,_,_,_,_,0,_,_,_,_,_,_,_,0,_,_,0],d:.2},{n:'Hats',db:-14,c:'#87A8BE',p:Array.from({length:32},(_,i)=>i%2&&i%8!==7?null:i%4),d:.05},{n:'Bass',db:-6,c:'#87A8BE',p:[0,_,0,_,_,0,0,_,0,_,0,_,3,_,_,_,-4,_,-4,_,_,-4,-4,_,-2,_,-2,_,_,-2,1,_],d:.2},{n:'Synth',db:-2,c:'#EE5D40',p:Array.from({length:32},(_,i)=>[0,7,12,15,12,7,10,7][i%8]+(i>15?(i>23?-2:-4):0)),d:.16},{n:'Pad',db:-16,c:'#87A8BE',p:Array.from({length:32},(_,i)=>i%16?null:i?-4:0),d:2.2},{n:'Lead',db:-9,c:'#87A8BE',p:[12,_,_,_,_,_,15,_,14,_,_,_,10,_,_,_,8,_,_,_,_,_,12,_,10,_,_,_,_,_,_,_],d:.5},{n:'Noise',db:-20,c:'#87A8BE',p:Array.from({length:32},(_,i)=>i===16?0:null),d:2}];
const LO=-40,HI=6,pos=db=>(1-(db-LO)/(HI-LO))*100;
$('desk').innerHTML=ch.map((c,i)=>`<div class="ch${i===4?' hot':''}" style="--c:${c.c}"><span class="name">${c.n}</span><span class="db"></span><div class="ticks"></div><div class="slot"></div><input type="range" min="${LO}" max="${HI}" step=".5" value="${c.db}" aria-label="${c.n} fader, dB"><div class="cap"></div>${i===4?'<div class="ghost"></div>':''}<div class="led"><i></i></div></div>`).join('');
const el=[...$('desk').children],y=db=>`calc(112px + (100% - 162px) * ${pos(db)/100})`;
let ac,noise,master,start=0,next=0,step=0,on=false;
el[4].querySelector('.ghost').style.top=y(-8);
const show=i=>{const c=ch[i],e=el[i];e.querySelector('.cap').style.top=y(c.db);e.querySelector('.db').textContent=c.db.toFixed(1);e.querySelector('input').value=c.db;c.g?.gain.setTargetAtTime(c.db<=LO?0:10**(c.db/20),ac.currentTime,.02)};
ch.forEach((_,i)=>{show(i);el[i].querySelector('input').oninput=e=>{ch[i].db=+e.target.value;show(i);if(i===4)say('You moved it yourself')}});
const say=t=>$('log').textContent=t,wait=ms=>new Promise(r=>setTimeout(r,ms));let job=0;
const glide=async(to,id)=>{const from=ch[4].db,n=still?1:34;for(let k=1;k<=n;k++){if(id!==job)return false;const t=k/n;ch[4].db=from+(to-from)*(t<.5?2*t*t:1-2*(1-t)**2);show(4);await wait(18)}return true};
const press=b=>{$('as').setAttribute('aria-pressed',!b);$('to').setAttribute('aria-pressed',b)};
$('as').onclick=()=>{press(false);glide(-2,++job);say('Hearing it as it is')};
$('to').onclick=()=>{press(true);glide(-8,++job);say('Hearing the change, nothing saved')};
$('no').onclick=()=>{press(false);glide(-2,++job);say('Left alone. Nothing was changed')};
$('yes').onclick=async()=>{const id=++job;press(true);ch[4].db=-2;show(4);say('Old value read: −2.0');await wait(700);if(id!==job||!await glide(-8,id))return;await wait(350);if(id!==job)return;say('Read back: −8.0');await wait(1000);if(id===job)say('Logged, so it can be undone')};
const hz=n=>110*2**(n/12);
const env=(g,t,a,d,v)=>{g.gain.setValueAtTime(0,t);g.gain.linearRampToValueAtTime(v,t+a);g.gain.exponentialRampToValueAtTime(.0008,t+a+d)};
const tone=(o,type,f,t,a,d,v,cut)=>{const s=ac.createOscillator(),g=ac.createGain(),l=ac.createBiquadFilter();s.type=type;s.frequency.value=f;l.frequency.setValueAtTime(cut,t);l.frequency.exponentialRampToValueAtTime(Math.max(120,cut*.25),t+a+d);env(g,t,a,d,v);s.connect(l).connect(g).connect(o);s.start(t);s.stop(t+a+d+.05);return s};
const hiss=(o,type,f,t,a,d,v)=>{const s=ac.createBufferSource(),g=ac.createGain(),l=ac.createBiquadFilter();s.buffer=noise;s.loop=true;l.type=type;l.frequency.value=f;env(g,t,a,d,v);s.connect(l).connect(g).connect(o);s.start(t);s.stop(t+a+d+.05)};
const hit=(i,n,t)=>{const o=ch[i].g;[()=>{const s=tone(o,'sine',150,t,.002,.32,.95,4000);s.frequency.setValueAtTime(150,t);s.frequency.exponentialRampToValueAtTime(46,t+.09)},()=>{hiss(o,'highpass',1300,t,.001,.17,.7);tone(o,'triangle',190,t,.001,.1,.5,3000)},()=>hiss(o,'highpass',8000,t,.001,n?.03:.07,.7),()=>tone(o,'sawtooth',hz(n-12),t,.004,.24,.7,900),()=>{tone(o,'sawtooth',hz(n+12),t,.003,.17,.34,3600);tone(o,'square',hz(n+12)*1.006,t,.003,.17,.22,3000)},()=>[0,7,12,15].forEach(k=>tone(o,'sawtooth',hz(n+k)*(1+k*.0004),t,.5,3.8,.22,1500)),()=>{tone(o,'square',hz(n+12),t,.012,.6,.34,2600);tone(o,'sawtooth',hz(n+12)*1.004,t,.012,.6,.25,2400)},()=>hiss(o,'bandpass',900,t,1.4,1,.5)][i]()};
const tick=()=>{while(on&&next<ac.currentTime+.14){ch.forEach((c,i)=>{if(c.p[step]!==null)hit(i,c.p[step],next)});next+=S;step=(step+1)%32}};
$('play').onclick=()=>{if(!ac){if(navigator.audioSession)navigator.audioSession.type='playback';/* or an iPhone on silent plays nothing */ac=new AudioContext();noise=ac.createBuffer(1,ac.sampleRate,ac.sampleRate);const d=noise.getChannelData(0);for(let i=0;i<d.length;i++)d[i]=Math.random()*2-1;const lim=ac.createDynamicsCompressor();master=ac.createGain();master.connect(lim).connect(ac.destination);ch.forEach((c,i)=>{c.g=ac.createGain();c.g.connect(master);show(i)});setInterval(tick,30)}
 on=!on;ac.resume();master.gain.setTargetAtTime(on?.55:0,ac.currentTime,.03);if(on){step=0;next=start=ac.currentTime+.06}$('play').textContent=on?'Stop':'Play'};
// the meters follow the same patterns, so they run before anyone presses play
const lv=ch.map(()=>0),leds=el.map(e=>e.querySelector('.led i'));
const draw=now=>{const t=on?ac.currentTime-start:now/1000,s=t/S;ch.forEach((c,i)=>{let v=0;for(let b=0;b<32;b++){if(c.p[((Math.floor(s)-b)%32+32)%32]!==null){v=Math.exp(-(s%1+b)*S/c.d);break}}const gain=Math.max(0,1+(c.db-2)/36);lv[i]=Math.max(v*gain,lv[i]*.9);leds[i].style.setProperty('--v',(100-lv[i]*100).toFixed(1)+'%')});if(!still)requestAnimationFrame(draw)};
requestAnimationFrame(draw);
}
