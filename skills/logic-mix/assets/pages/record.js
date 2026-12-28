// The song as a 3D record, adapted from the docs site: ridge height is loudness, one ring per band, the start at the
// rim. Returns draw(fraction of the song played), or null without WebGL 2.
function record(canvas, env, title, kind = 'song read') {
  const gl = canvas.getContext('webgl2', { antialias: true, alpha: false });
  if (!gl) return null;
  const theme = getComputedStyle(document.documentElement), css = name => theme.getPropertyValue(name).trim();
  const rgb = name => [1, 3, 5].map(i => parseInt(css(name).slice(i, i + 2), 16) / 255);
  const vec = name => 'vec3(' + rgb(name).map(v => v.toFixed(3)).join(',') + ')';
  const n = env.low.length, TURNS = Math.max(8, Math.min(20, Math.round(n / env.fps / 16))), R0 = .955, R1 = .25, PITCH = (R0 - R1) / TURNS;
  const POINTS = Math.max(2, Math.min(n * 2, TURNS * 420)), verts = [], idx = [];
  ['low', 'mid', 'high'].forEach((key, b) => {
    const e = env[key];
    for (let i = 0; i < POINTS; i++) {
      const t = i / (POINTS - 1), a = Math.min(n - 1, t * (n - 1) | 0), z = Math.min(n, Math.max(a + 1, (i + 1) / POINTS * n | 0));
      let v = 0; for (let j = a; j < z; j++) v = Math.max(v, e[j] / 100);
      const r = R0 - (R0 - R1) * t - b * PITCH / 3, w = v ? PITCH * .11 : 0,      // silence draws nothing
         h = .004 + Math.pow(v, 1.3) * .075, o = verts.length / 5;
      for (const [dr, up] of [[w, 0], [w * .7, 1], [-w * .7, 1], [-w, 0]]) verts.push(r + dr, t, h * up, b, up);
      if (i < POINTS - 1) for (let q = 0; q < 3; q++) idx.push(o + q, o + q + 1, o + q + 4, o + q + 1, o + q + 5, o + q + 4);
    }
  });
  const common = `#version 300 es
precision highp float;uniform mat4 M;uniform float play;uniform vec3 eye;const float TAU=6.2831853,TURNS=${TURNS}.;`;
  const shade = `const vec3 G=${vec('--ground')};vec3 fog(vec3 c,vec3 p){return mix(c,G,smoothstep(2.6,4.6,distance(p,eye)));}`;
  const program = (v, f) => {
    const p = gl.createProgram();
    for (const [type, source] of [[gl.VERTEX_SHADER, v], [gl.FRAGMENT_SHADER, f]]) {
      const s = gl.createShader(type); gl.shaderSource(s, common + source); gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) console.error(gl.getShaderInfoLog(s));
      gl.attachShader(p, s);
    }
    gl.linkProgram(p);
    return { p, u: name => gl.getUniformLocation(p, name) };
  };
  const ridge = program(`layout(location=0)in vec2 a;layout(location=1)in vec3 b;out vec3 P;out float up,near;flat out int band;
void main(){float ang=TAU*TURNS*(a.y-play)+1.9;near=a.y<=play?exp((a.y-play)*TURNS*5.):exp((play-a.y)*TURNS*60.);P=vec3(a.x*cos(ang),b.x*(1.+near*.55),a.x*sin(ang));up=b.z;band=int(b.y+.5);gl_Position=M*vec4(P,1.);}`,
  `in vec3 P;in float up,near;flat in int band;out vec4 o;${shade}
void main(){vec3 c=band==0?${vec('--low')}:band==1?${vec('--mid')}:${vec('--high')};
vec3 n=normalize(cross(dFdx(P),dFdy(P)));if(n.y<0.)n=-n;vec3 L=normalize(vec3(-.55,.62,-.6)),V=normalize(eye-P),H=normalize(L+V);
float d=max(dot(n,L),0.),s=pow(max(dot(n,H),0.),34.),tall=smoothstep(.0,.05,P.y),crest=smoothstep(.82,1.,up);
vec3 k=c*c*(.12+.5*d)*(.15+.75*up*up*tall);k+=c*c*crest*(.22+.95*d+.5*tall)*.95+c*s*.5*crest;k+=c*near*(.25+1.1*up*tall)*.9;
o=vec4(fog(sqrt(k),P),1.);}`);
  const disc = program(`layout(location=0)in vec2 a;out vec3 P;void main(){P=vec3(a.x*1.012,0.,a.y*1.012);gl_Position=M*vec4(P,1.);}`,
  `in vec3 P;out vec4 o;uniform sampler2D tex;${shade}
void main(){float r=length(P.xz);if(r>1.01)discard;vec3 V=normalize(eye-P),L=normalize(vec3(-.55,.5,-.65)),H=normalize(L+V);
vec3 T=normalize(vec3(-P.z,0.,P.x));float th=dot(T,H),s=pow(sqrt(max(1.-th*th,0.)),90.);
vec3 c=${vec('--ground')}*.5+vec3(.23,.27,.33)*s*(.7+.3*sin(r*2400.));c+=vec3(.25)*smoothstep(.004,.0,abs(r-1.003));
float ang=-TAU*TURNS*play;vec2 q=mat2(cos(ang),-sin(ang),sin(ang),cos(ang))*P.xz;
if(r<.22){c=texture(tex,q/.44+.5).rgb*(.72+.3*s);}o=vec4(fog(c,P),1.);}`);
  const beam = program(`layout(location=0)in vec2 a;out vec2 q;uniform vec3 at,side;void main(){q=a;gl_Position=M*vec4(at+side*a.x*.016+vec3(0.,(a.y*.5+.5)*.5,0.),1.);}`,
  `in vec2 q;out vec4 o;void main(){float y=q.y*.5+.5;float g=exp(-q.x*q.x*60.)+.28*exp(-q.x*q.x*5.);o=vec4(mix(${vec('--ember')},vec3(1.),.15)*g*pow(1.-y,1.6),1.);}`);
  const vao = (data, sizes, index) => {
    const v = gl.createVertexArray(), stride = sizes.reduce((a, b) => a + b) * 4;
    gl.bindVertexArray(v); gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(data), gl.STATIC_DRAW);
    let offset = 0;
    sizes.forEach((size, i) => { gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, size, gl.FLOAT, false, stride, offset); offset += size * 4; });
    if (index) { gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint32Array(index), gl.STATIC_DRAW); }
    return v;
  };
  const rings = vao(verts, [2, 3], idx), quad = vao([-1, -1, 1, -1, -1, 1, 1, 1], [2]);
  const texture = gl.createTexture(), label = () => {
    const c = document.createElement('canvas'); c.width = c.height = 512;
    const x = c.getContext('2d');
    x.fillStyle = css('--ivory'); x.fillRect(0, 0, 512, 512); x.fillStyle = css('--ground'); x.textAlign = 'center';
    x.font = '36px ' + css('--display'); x.fillText(title.slice(0, 22), 256, 170, 400);
    x.font = '26px ' + css('--mono'); x.fillText(kind, 256, 370);
    x.beginPath(); x.arc(256, 256, 17, 0, 7); x.fill();
    gl.bindTexture(gl.TEXTURE_2D, texture); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, c);
    gl.generateMipmap(gl.TEXTURE_2D);
  };
  label();
  const sub = (a, b) => a.map((v, i) => v - b[i]), dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const norm = a => { const l = Math.hypot(...a); return a.map(v => v / l); };
  const eye = [-.75, 2.1, 2.05], z = norm(sub(eye, [0, -.08, 0])), x = norm(cross([0, 1, 0], z)), y = cross(z, x);
  const V = [x[0], y[0], z[0], 0, x[1], y[1], z[1], 0, x[2], y[2], z[2], 0, -dot(x, eye), -dot(y, eye), -dot(z, eye), 1];
  let last = 0;
  const draw = play => {
    last = play;
    const dpr = Math.min(devicePixelRatio, 2), w = Math.round(canvas.clientWidth * dpr), h = Math.round(canvas.clientHeight * dpr);
    if (!w || !h) return;
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
    const fl = 1 / Math.tan(.36), aspect = w / h, fit = 1.22 * Math.min(1, aspect / 1.3), near = .02, far = 8, M = new Float32Array(16);
    const P = [fl * fit / aspect, 0, 0, 0, 0, fl * fit, 0, 0, 0, 0, (far + near) / (near - far), -1, 0, 0, 2 * far * near / (near - far), 0];
    for (let a = 0; a < 4; a++) for (let b = 0; b < 4; b++) for (let k = 0; k < 4; k++) M[a * 4 + b] += P[k * 4 + b] * V[a * 4 + k];
    const use = p => { gl.useProgram(p.p); gl.uniformMatrix4fv(p.u('M'), false, M); gl.uniform1f(p.u('play'), play); gl.uniform3fv(p.u('eye'), eye); };
    gl.viewport(0, 0, w, h); gl.clearColor(...rgb('--ground'), 1); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT); gl.enable(gl.DEPTH_TEST); gl.disable(gl.BLEND);
    use(disc); gl.bindVertexArray(quad); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    use(ridge); gl.bindVertexArray(rings); gl.drawElements(gl.TRIANGLES, idx.length, gl.UNSIGNED_INT, 0);
    use(beam);
    const r = R0 - (R0 - R1) * play - PITCH / 3;
    gl.uniform3f(beam.u('at'), r * Math.cos(1.9), 0, r * Math.sin(1.9)); gl.uniform3fv(beam.u('side'), x);
    gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE); gl.depthMask(false); gl.bindVertexArray(quad); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4); gl.depthMask(true);
  };
  document.fonts?.ready.then(() => { label(); draw(last); });
  return draw;
}
