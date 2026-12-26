{ // the song as a 3D record: height is loudness. A turn holds 16 seconds of song and takes TURN seconds; the needle goes back by whole turns, so nothing jumps
const cv=document.getElementById('gl'),gl=cv.getContext('webgl2',{antialias:true,alpha:false});
const still=matchMedia('(prefers-reduced-motion:reduce)').matches;
if(gl){
const TURN=5,TURNS=16,R0=.955,R1=.25,PITCH=(R0-R1)/TURNS,verts=[],idx=[];
['low','mid','high'].forEach((k,b)=>{const e=SONG[k],n=e.length*2;
 for(let i=0;i<n;i++){const t=i/(n-1),j=t*(e.length-1),a=j|0,f=j-a,v=(e[a]*(1-f)+(e[a+1]??e[a])*f)/100;
  const r=R0-(R0-R1)*t-b*PITCH/3,w=PITCH*.085;
  const h=.004+Math.pow(v,.85)*[.056,.056,.056][b],o=verts.length/5;
  for(const[dr,up]of[[w,0],[w*.7,1],[-w*.7,1],[-w,0]])verts.push(r+dr,t,h*up,b,up);
  if(i<n-1)for(let q=0;q<3;q++)idx.push(o+q,o+q+1,o+q+4,o+q+1,o+q+5,o+q+4)}});
const common=`#version 300 es
precision highp float;uniform mat4 M;uniform vec2 shift;uniform float play;uniform vec3 eye;const float TAU=6.2831853;`;
const put=`vec4 proj(vec3 p){vec4 c=M*vec4(p,1.);c.xy+=shift*c.w;return c;}`;
const shade=`const vec3 G=vec3(.059,.071,.09);vec3 fog(vec3 c,vec3 p){float d=distance(p,eye);return mix(c,G,smoothstep(1.3,3.4,d));}`;
const prog=(v,f)=>{const p=gl.createProgram();for(const[t,s]of[[gl.VERTEX_SHADER,v],[gl.FRAGMENT_SHADER,f]]){const o=gl.createShader(t);gl.shaderSource(o,common+s);gl.compileShader(o);if(!gl.getShaderParameter(o,gl.COMPILE_STATUS))console.error(gl.getShaderInfoLog(o));gl.attachShader(p,o)}gl.linkProgram(p);return{p,u:n=>gl.getUniformLocation(p,n)}};
const ridge=prog(`layout(location=0)in vec2 a;layout(location=1)in vec3 b;out vec3 P;out float up,near;flat out int band;${put}
void main(){float ang=TAU*16.*(a.y-play)+1.9;near=a.y<=play?exp((a.y-play)*70.):exp((play-a.y)*900.);P=vec3(a.x*cos(ang),b.x*(1.+near*.55),a.x*sin(ang));up=b.z;band=int(b.y+.5);gl_Position=proj(P);}`,
`in vec3 P;in float up,near;flat in int band;out vec4 o;${shade}
void main(){vec3 c=band==0?vec3(.933,.365,.251):band==1?vec3(.835,.655,.369):vec3(.529,.659,.745);
vec3 n=normalize(cross(dFdx(P),dFdy(P)));if(n.y<0.)n=-n;vec3 L=normalize(vec3(-.55,.62,-.6)),V=normalize(eye-P),H=normalize(L+V);
float d=max(dot(n,L),0.),s=pow(max(dot(n,H),0.),34.),tall=smoothstep(.0,.05,P.y),crest=smoothstep(.82,1.,up);
vec3 k=c*c*(.05+.5*d)*(.08+.7*up*up*tall);k+=c*c*crest*(.16+.95*d+.5*tall)*.95+c*s*.5*crest;k+=c*near*(.25+1.1*up*tall)*.9;
o=vec4(fog(sqrt(k),P),1.);}`);
const flat_=prog(`layout(location=0)in vec2 a;out vec3 P;${put}void main(){P=vec3(a.x*1.012,0.,a.y*1.012);gl_Position=proj(P);}`,
`in vec3 P;out vec4 o;uniform sampler2D tex;${shade}
void main(){float r=length(P.xz);if(r>1.01)discard;vec3 V=normalize(eye-P),L=normalize(vec3(-.55,.5,-.65)),H=normalize(L+V);
vec3 T=normalize(vec3(-P.z,0.,P.x));float th=dot(T,H),s=pow(sqrt(max(1.-th*th,0.)),90.);
vec3 c=vec3(.028,.034,.044)+vec3(.23,.27,.33)*s*(.7+.3*sin(r*2400.));c+=vec3(.25)*smoothstep(.004,.0,abs(r-1.003));
float ang=-TAU*16.*play;vec2 q=mat2(cos(ang),-sin(ang),sin(ang),cos(ang))*P.xz;
if(r<.2){c=texture(tex,q/.4+.5).rgb*(.72+.3*s);}o=vec4(fog(c,P),1.);}`);
const beam=prog(`layout(location=0)in vec2 a;out vec2 q;uniform vec3 at,side;${put}void main(){q=a;gl_Position=proj(at+side*a.x*.014+vec3(0.,(a.y*.5+.5)*.62,0.));}`,
`in vec2 q;out vec4 o;void main(){float y=q.y*.5+.5;float g=exp(-q.x*q.x*60.)+.28*exp(-q.x*q.x*5.);o=vec4(vec3(1.,.55,.42)*g*pow(1.-y,1.6),1.);}`);
const vao=(data,sizes,ix)=>{const v=gl.createVertexArray();gl.bindVertexArray(v);gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer());gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(data),gl.STATIC_DRAW);const st=sizes.reduce((a,b)=>a+b)*4;let o=0;sizes.forEach((s,i)=>{gl.enableVertexAttribArray(i);gl.vertexAttribPointer(i,s,gl.FLOAT,false,st,o);o+=s*4});if(ix){gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,gl.createBuffer());gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,new Uint32Array(ix),gl.STATIC_DRAW)}return v};
const vr=vao(verts,[2,3],idx),vq=vao([-1,-1,1,-1,-1,1,1,1],[2]);
const tex=gl.createTexture(),label=()=>{const css=getComputedStyle(document.documentElement),fam=css.getPropertyValue('--display'),k=+css.getPropertyValue('--k');const c=document.createElement('canvas');c.width=c.height=1024;const x=c.getContext('2d');x.fillStyle='#E9EDF0';x.fillRect(0,0,1024,1024);x.strokeStyle='#0F121766';x.lineWidth=3;x.beginPath();x.arc(512,512,440,0,7);x.stroke();x.fillStyle='#0F1217';x.textAlign='center';x.font=`${css.getPropertyValue('--dw')} ${150*k}px ${fam}`;x.fillText('logic skills',512,400);x.font='500 44px Menlo,monospace';x.fillText('Test pressing',512,680);x.fillText('Side A',512,745);x.beginPath();x.arc(512,512,34,0,7);x.fill();gl.bindTexture(gl.TEXTURE_2D,tex);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,c);gl.generateMipmap(gl.TEXTURE_2D);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR)};
label();document.fonts?.ready.then(label);
// one camera per section: eye, target, sideways lens shift, scrim left and right
const cams=[[[-.35,.92,1.42],[0,0,0],.52,.5,0],[[.1,.3,1.16],[.12,.02,.1],.42,1,0],[[-.1,.62,.62],[0,0,0],-.5,0,1],[[0,2.25,.02],[0,0,0],0,.8,.8],[[.2,1.5,1.1],[0,0,0],0,.86,.86],[[-1.02,.5,.62],[.1,.03,-.1],0,.8,.8],[[.55,1.25,1.5],[0,0,0],.5,1,0]];
const secs=[...document.querySelectorAll('section')],mix=(a,b,t)=>a+(b-a)*t,sm=t=>t*t*(3-2*t);
let cur=0,px=0,py=0,mx=0,my=0,T0=.17,last=0;
const want=()=>{const y=scrollY+innerHeight/2;let i=0;const mids=secs.map(s=>s.offsetTop+s.offsetHeight/2);if(y<=mids[0])return 0;while(i<mids.length-1&&y>mids[i+1])i++;return i>=mids.length-1?mids.length-1:i+(y-mids[i])/(mids[i+1]-mids[i])};
addEventListener('pointermove',e=>{mx=e.clientX/innerWidth-.5;my=e.clientY/innerHeight-.5});
const sub=(a,b)=>a.map((v,i)=>v-b[i]),cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]],dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2],norm=a=>{const l=Math.hypot(...a);return a.map(v=>v/l)};
const frame=now=>{const dt=Math.min(.05,(now-last)/1000);last=now;if(document.hidden)return void requestAnimationFrame(frame);
 const dpr=Math.min(devicePixelRatio,2),w=Math.round(innerWidth*dpr),h=Math.round(innerHeight*dpr);if(cv.width!==w||cv.height!==h){cv.width=w;cv.height=h}
 const target=want();cur=still?Math.round(target):mix(cur,target,1-Math.exp(-dt*6)||0);if(!still)T0+=dt/(TURNS*TURN);if(T0>.95)T0-=14/TURNS;
 px=mix(px,mx,.05);py=mix(py,my,.05);
 const i=Math.min(cur|0,cams.length-2),f=sm(cur-i),A=cams[i],B=cams[i+1],nar=innerWidth<760;
 const eye=A[0].map((v,k)=>mix(v,B[0][k],f)),at=A[1].map((v,k)=>mix(v,B[1][k],f));eye[0]+=px*.16;eye[1]+=py*.10+(nar?.3:0);if(nar)eye[2]+=.55;
 document.documentElement.style.setProperty('--l',mix(A[3],B[3],f));document.documentElement.style.setProperty('--r',mix(A[4],B[4],f));document.documentElement.style.setProperty('--m',Math.min(1,cur)*.8);
 const z=norm(sub(eye,at)),x=norm(cross([0,1,0],z)),y=cross(z,x),fl=1/Math.tan(.36),as=w/h,n=.02,fr=8,c=(fr+n)/(n-fr),d=2*fr*n/(n-fr);
 const V=[x[0],y[0],z[0],0,x[1],y[1],z[1],0,x[2],y[2],z[2],0,-dot(x,eye),-dot(y,eye),-dot(z,eye),1],Pm=[fl/as*(as<1?1.1:1),0,0,0,0,fl*(as<1?1.1:1),0,0,0,0,c,-1,0,0,d,0],M=new Float32Array(16);
 for(let a=0;a<4;a++)for(let b=0;b<4;b++)for(let k=0;k<4;k++)M[a*4+b]+=Pm[k*4+b]*V[a*4+k];
 const set=p=>{gl.useProgram(p.p);gl.uniformMatrix4fv(p.u('M'),false,M);gl.uniform2f(p.u('shift'),nar?0:mix(A[2],B[2],f),nar?.38:0);gl.uniform1f(p.u('play'),T0);gl.uniform3fv(p.u('eye'),eye)};
 gl.viewport(0,0,w,h);gl.clearColor(.059,.071,.09,1);gl.clear(16640);gl.enable(gl.DEPTH_TEST);gl.disable(gl.BLEND);
 set(flat_);gl.bindVertexArray(vq);gl.drawArrays(gl.TRIANGLE_STRIP,0,4);
 set(ridge);gl.bindVertexArray(vr);gl.drawElements(gl.TRIANGLES,idx.length,gl.UNSIGNED_INT,0);
 set(beam);const r=R0-(R0-R1)*T0-PITCH/3;gl.uniform3f(beam.u('at'),r*Math.cos(1.9),0,r*Math.sin(1.9));gl.uniform3fv(beam.u('side'),x);gl.enable(gl.BLEND);gl.blendFunc(gl.ONE,gl.ONE);gl.depthMask(false);gl.bindVertexArray(vq);gl.drawArrays(gl.TRIANGLE_STRIP,0,4);gl.depthMask(true);
 requestAnimationFrame(frame)};
requestAnimationFrame(frame)}
}
