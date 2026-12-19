// 3D viewer, UV sheet and material balls. All three read the same GLB, so they always agree.
import * as T from 'three'
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js'
import {OrbitControls} from 'three/addons/controls/OrbitControls.js'
import {RoomEnvironment} from 'three/addons/environments/RoomEnvironment.js'
const wrap=document.querySelector('#canvas'),scene=new T.Scene(),cam=new T.PerspectiveCamera(30,1,.01,50),r=new T.WebGLRenderer({antialias:true,alpha:true})
r.setPixelRatio(Math.min(devicePixelRatio,2));wrap.append(r.domElement)
const env=new T.PMREMGenerator(r).fromScene(new RoomEnvironment(),.04).texture;scene.environment=env;scene.environmentIntensity=.35
const orbit=new OrbitControls(cam,r.domElement);Object.assign(orbit,{enablePan:false,enableDamping:true,maxDistance:5,minDistance:.5,autoRotateSpeed:2})
const reset=()=>{cam.position.set(.91,.19,2.35);orbit.target.set(0,0,0);orbit.update()};reset()
scene.add(new T.HemisphereLight(0xfffafa,0xffddc7,1.5));for(const[x,y,z,c,p]of[[2,4,3,0xfff6ed,2],[-4,2,-4,0xff8239,2.4],[-4,1,3,0xbee2ff,.9]]){const l=new T.DirectionalLight(c,p);l.position.set(x,y,z);scene.add(l)}
const toon=new T.DataTexture(new Uint8Array([150,150,168,255,255,255,255,255]),2,1);toon.magFilter=toon.minFilter=T.NearestFilter;toon.needsUpdate=true
const HUES=['#ff8a4c','#5cc8ff','#8ee07a','#ffd75e','#c79bff','#ff7fb0','#62e6cf','#f0f0f4']
let root,mats=[],mixer,clips=[],skeleton,wire=false,bones=false,token=0,baseImage=null,picked=-1,current=null,channel='',sheets={},flat=null
const outline=h=>{const m=new T.MeshBasicMaterial({color:0x08060e,side:T.BackSide});m.onBeforeCompile=s=>{s.vertexShader=s.vertexShader.replace('#include <begin_vertex>','vec3 transformed=position+normalize(normal)*'+(h*.004).toFixed(5)+';')};return m}
function clear(){if(!root)return;scene.remove(root);if(skeleton){scene.remove(skeleton);skeleton.dispose();skeleton=null}root.traverse(x=>{if(x.isMesh){x.geometry.dispose();x.material.dispose()}});mats.forEach(m=>{for(const k of['map','normalMap','roughnessMap','metalnessMap','aoMap'])m.full[k]?.dispose();m.full.dispose()});for(const k in sheets)sheets[k].map?.dispose();sheets={};channel='';flat=null;root=mixer=null;mats=[];clips=[];baseImage=null;picked=-1}
/** Load a GLB. Resolves with false when a newer load replaced this one. */
async function load(url,style){
 const me=++token,g=await new GLTFLoader().loadAsync(url);if(me!==token)return false
 clear();root=g.scene;const box=new T.Box3().setFromObject(root,true),size=box.getSize(new T.Vector3()),k=1/Math.max(size.y,Math.hypot(size.x,size.z)*.9),meshes=[];root.position.sub(box.getCenter(new T.Vector3())).multiplyScalar(k);root.scale.setScalar(k)
 root.traverse(x=>{if(x.isMesh)meshes.push(x)});let tris=0
 for(const x of meshes){
  const s=x.material,u=s.userData||{},o={map:s.map,vertexColors:s.vertexColors,color:s.color},rough=u.roughness??s.roughness,metal=u.metallic??s.metalness,spec=u.specular??.5,pbr={...o,roughness:s.roughness,metalness:s.metalness,roughnessMap:s.roughnessMap,metalnessMap:s.metalnessMap,normalMap:s.normalMap,normalScale:s.normalScale,aoMap:s.aoMap,specularIntensity:Math.min(1,spec*2)};tris+=x.geometry.index.count/3;x.frustumCulled=false;if(s.map)baseImage=s.map.image
  const full=style==='Anime'?new T.MeshToonMaterial({...o,gradientMap:toon}):style==='Vinyl Toy'?new T.MeshPhysicalMaterial({...pbr,clearcoat:.7,clearcoatRoughness:.12}):new T.MeshPhysicalMaterial({...pbr,flatShading:style==='Low poly'||style==='Voxel'})
  if(metal>.3&&full.isMeshPhysicalMaterial)full.envMapIntensity=2.6;x.material=full
  let i=mats.findIndex(m=>m.name===s.name);if(i<0)i=mats.push({name:s.name,label:u.label||s.name,colors:u.colors?JSON.parse(u.colors):[],roughness:rough,metallic:metal,specular:spec,full,meshes:[],tris:0})-1
  mats[i].meshes.push(x);mats[i].tris+=x.geometry.index.count/3
  if(style==='Anime'){const l=x.isSkinnedMesh?new T.SkinnedMesh(x.geometry,outline(size.y)):new T.Mesh(x.geometry,outline(size.y));if(x.isSkinnedMesh)l.bind(x.skeleton,x.bindMatrix);l.userData.line=true;l.frustumCulled=false;x.parent.add(l);l.position.copy(x.position);l.quaternion.copy(x.quaternion);l.scale.copy(x.scale)}
 }
 clips=g.animations;mixer=clips.length?new T.AnimationMixer(root):null;scene.add(root);if(root.getObjectByProperty('isBone',true)){skeleton=new T.SkeletonHelper(root);skeleton.material.linewidth=2;skeleton.visible=bones;scene.add(skeleton)}
 show(-1);setWire(wire);wrap.classList.add('loaded');current={tris,height:size.y,hasUV:!!baseImage,bones:skeleton?.bones.length||0,materials:mats.map(({full,meshes,...m})=>m),clips:clips.map(c=>c.name)};return current
}
/** Give the viewer the separate PBR sheets of this model: {base:url, normal:url, ...}. Resolves with false when another model was loaded meanwhile. */
async function maps(urls){
 const me=token,got={};await Promise.all(Object.entries(urls).map(async([k,u])=>{const i=new Image;if(await new Promise(ok=>{i.onload=()=>ok(true);i.onerror=()=>ok(false);i.src=u}))got[k]={image:i}}));if(me!==token||!root)return false;sheets=got;return Object.keys(got)
}
/** Show one PBR channel on the model without lighting, exactly as it is stored. '' returns to the full material. */
function view(k){
 channel=k&&sheets[k]?k:'';flat?.dispose();flat=null
 if(channel){const s=sheets[channel];if(!s.map){s.map=new T.Texture(s.image);s.map.flipY=false;s.map.colorSpace=T.SRGBColorSpace;s.map.anisotropy=4;s.map.needsUpdate=true}flat=new T.MeshBasicMaterial({map:s.map,toneMapped:false})}
 show(picked);return channel
}
/** Keep one material in full colour and fade the rest. -1 shows everything. */
function show(i){
 picked=i;mats.forEach((m,n)=>m.meshes.forEach(x=>{const off=i>=0&&n!==i;if(off&&!x.userData.ghost)x.userData.ghost=new T.MeshStandardMaterial({color:0x6b6b78,transparent:true,opacity:.16,depthWrite:false});x.material=off?x.userData.ghost:flat||m.full;x.material.wireframe=wire}))
 root?.traverse(x=>{if(x.userData.line)x.visible=i<0&&!wire&&!flat})
}
function setWire(v){wire=v;show(picked)}
function play(name){if(!mixer)return;mixer.stopAllAction();const c=clips.find(x=>x.name===name);if(c)mixer.clipAction(c).play();else root.traverse(x=>x.isSkinnedMesh&&x.skeleton.pose())}

// ---- UV sheet
const paths=()=>mats.map(m=>{if(m.path)return m.path;const p=new Path2D;for(const x of m.meshes){const uv=x.geometry.attributes.uv,ix=x.geometry.index;if(!uv)continue;for(let i=0;i<ix.count;i+=3){const[a,b,c]=[0,1,2].map(k=>ix.getX(i+k));p.moveTo(uv.getX(a),uv.getY(a));p.lineTo(uv.getX(b),uv.getY(b));p.lineTo(uv.getX(c),uv.getY(c));p.closePath()}}return m.path=p})
/** Draw the sheet. o: {scale,x,y,lines,texture,only,overlap,channel} in canvas pixels. */
function drawUV(cv,o={}){
 const image=sheets[o.channel]?.image||baseImage,g=cv.getContext('2d'),S=o.scale||cv.width,x=o.x||0,y=o.y||0;g.setTransform(1,0,0,1,0,0);g.clearRect(0,0,cv.width,cv.height);if(!image)return false
 g.setTransform(S,0,0,S,x,y);g.fillStyle='#1b1b20';g.fillRect(0,0,1,1);if(o.texture!==false){g.imageSmoothingEnabled=S<image.width*2;g.globalAlpha=o.only>=0?.25:1;g.drawImage(image,0,0,1,1);g.globalAlpha=1}
 paths().forEach((p,i)=>{if(o.only>=0&&i!==o.only)return;if(o.only>=0){g.save();g.clip(p);g.drawImage(image,0,0,1,1);g.restore()}if(o.lines!==false){g.strokeStyle=HUES[i%HUES.length];g.lineWidth=(o.only===i?1.3:.7)/S*(devicePixelRatio||1);g.globalAlpha=.75;g.stroke(p);g.globalAlpha=1}})
 if(o.overlap){g.fillStyle='#ff2d2dcc';for(const[a,b]of o.overlap)g.fillRect(a/64,1-(b+1)/64,1/64,1/64)}
 g.setTransform(1,0,0,1,0,0);return true
}
// ---- material balls: each ball wears a patch cut from this material's own area of the sheet
function patch(i,image=baseImage){
 const n=192,c=document.createElement('canvas');c.width=c.height=n;const g=c.getContext('2d',{willReadFrequently:true});g.setTransform(n,0,0,n,0,0);g.fillStyle='#fff';g.fill(paths()[i]);const d=g.getImageData(0,0,n,n).data,q=new Uint16Array(n*n);let best=0,bx=0,by=0
 for(let y=1;y<n;y++)for(let x=1;x<n;x++)if(d[(y*n+x)*4+3]>250){const v=q[y*n+x]=1+Math.min(q[y*n+x-1],q[(y-1)*n+x],q[(y-1)*n+x-1]);if(v>best){best=v;bx=x;by=y}}
 if(!image||best<3)return null;const s=image.width/n,p=document.createElement('canvas');p.width=p.height=128;p.getContext('2d').drawImage(image,(bx-best+1.5)*s,(by-best+1.5)*s,(best-1)*s,(best-1)*s,0,0,128,128);const t=new T.CanvasTexture(p);t.colorSpace=T.SRGBColorSpace;t.wrapS=t.wrapT=T.MirroredRepeatWrapping;t.repeat.set(4,2);return t
}
function studio(size,paint){
 const b=new T.Scene(),c=new T.PerspectiveCamera(28,1,.1,10);c.position.z=4.6;b.environmentIntensity=.7;b.add(new T.HemisphereLight(0xffffff,0x554444,1));const l=new T.DirectionalLight(0xffffff,2.6);l.position.set(-2,3,3);b.add(l);const ball=new T.Mesh(new T.SphereGeometry(1,48,32));b.add(ball)
 const R=new T.WebGLRenderer({antialias:true,alpha:true,preserveDrawingBuffer:true});R.setSize(size,size,false);const pm=new T.PMREMGenerator(R);b.environment=pm.fromScene(new RoomEnvironment(),.04).texture // a render target belongs to one renderer, so it cannot be shared
 const out=paint((mat,map)=>{ball.material=mat;R.render(b,c);const u=R.domElement.toDataURL();map?.dispose();mat.dispose();return u})
 ball.geometry.dispose();b.environment.dispose();pm.dispose();R.dispose();R.forceContextLoss();return out
}
const balls=size=>mats.length?studio(size||112,shot=>mats.map((m,i)=>{const map=patch(i),mat=m.full.clone();mat.wireframe=false;for(const k of['normalMap','roughnessMap','metalnessMap','aoMap'])if(mat[k])mat[k]=null;if('metalness'in mat){mat.roughness=m.roughness;mat.metalness=m.metallic}mat.vertexColors=false;mat.map=map;mat.color=new T.Color(map?'#ffffff':m.colors[0]||'#999999');return shot(mat,map)})):[]
// parts hidden inside the model are black in these sheets and would make a misleading ball
function lightest(image){
 let best=null,top=-1;mats.forEach((_,i)=>{const t=patch(i,image);if(!t)return;const d=t.image.getContext('2d').getImageData(0,0,128,128).data;let n=0;for(let k=0;k<d.length;k+=64)n+=d[k];if(n>top){best?.dispose();best=t;top=n}else t.dispose()});return best
}
/** One ball per PBR channel. It wears the material that shows the channel best. */
function channelBalls(keys,size=112){
 const top=f=>mats.reduce((a,m,i)=>f(m)>f(mats[a])?i:a,0),big=top(m=>m.tris),shiny=top(m=>m.metallic*1e6+m.tris)
 return mats.length?studio(size,shot=>keys.map(k=>{const s=sheets[k];if(!s)return '';const map=k==='Occlusion'||k==='Specular'?lightest(s.image):patch(k==='Metallic'?shiny:big,s.image);return shot(new T.MeshStandardMaterial({map,color:map?'#ffffff':'#777777',roughness:1,metalness:0}),map)})):[]
}
new ResizeObserver(()=>{const{clientWidth:w,clientHeight:h}=wrap;if(!w||!h)return;r.setSize(w,h);cam.aspect=w/h;cam.updateProjectionMatrix()}).observe(wrap)
const clock=new T.Clock();r.setAnimationLoop(()=>{const d=Math.min(.05,clock.getDelta());if(wrap.offsetWidth&&document.visibilityState==='visible'){mixer?.update(d);orbit.update();r.render(scene,cam)}})
window.viewer={load,show,maps,view,channelBalls,get channel(){return channel},play,reset,drawUV,balls,HUES,clear(){token++;clear();wrap.classList.remove('loaded');current=null},get info(){return current},get picked(){return picked},
 wire(){setWire(!wire);return wire},rotate(){return orbit.autoRotate=!orbit.autoRotate},bones(){bones=!bones;if(skeleton)skeleton.visible=bones;return bones}}
window.dispatchEvent(new Event('viewer-ready'))
