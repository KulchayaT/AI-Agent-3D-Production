// Task store, queues and the production line. Every step is a real program run with its own step ID.
const os=require('node:os'),fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),{spawn}=require('node:child_process')
const brief=require('./brief'),{assess,fields}=require('./qa'),{en}=require('./lang')
const DATA=process.env.A3PS_DATA?path.resolve(process.env.A3PS_DATA):path.join(__dirname,'data'),TASKS=path.join(DATA,'tasks'),DB=path.join(DATA,'studio.json')
fs.mkdirSync(TASKS,{recursive:true})
const db=fs.existsSync(DB)?JSON.parse(fs.readFileSync(DB,'utf8')):{seq:0,focus:'',tasks:[]}
let dirty=false
const save=()=>{dirty=true},flush=()=>{if(!dirty)return;dirty=false;fs.writeFileSync(DB+'.tmp',JSON.stringify(db));fs.renameSync(DB+'.tmp',DB)}
setInterval(flush,400).unref();process.on('exit',flush);for(const s of ['SIGINT','SIGTERM'])process.on(s,()=>process.exit(0))

const AGENTS=['Project Manager','2D Art Director','3D Modeler A','3D Modeler B','3D Modeler C','3D Modeler D','Technical Artist A','Technical Artist B']
const SHORT=['PM','Art Director','Modeler A','Modeler B','Modeler C','Modeler D','TA-A','TA-B']
const CAPACITY=2,BLENDERS=Math.max(1,Number(process.env.A3PS_BLENDERS)||3) // tasks one agent may hold, Blender programs at once
const STAGE={ // key: [agent, number, percent, label, Thai, uses Blender, time limit in seconds]
 brief:[0,'01',5,'Brief','อ่านบรีฟและแปลงเป็นสเปก',false,200],concept:[1,'02',14,'Concept','เรนเดอร์ภาพ 3 มุมจากสเปก',true,180],reference:[2,'03',26,'Reference','ตรวจสัดส่วนภาพ 3 มุมและตั้งงบโมเดล',true,120],
 shape:[2,'03',30,'Shape','ปั้นรูปทรงและลงสีจากภาพของลูกค้า',false,900],
 mesh:[3,'04',36,'Mesh','จัด Topology ตามที่เลือก',true,300],uv:[4,'05',52,'UV','คลี่ UV และอบ Texture',true,420],qa:[4,'06',62,'QA','วัดค่า UV จากไฟล์จริงและตัดสินด้วย ML กับเกณฑ์',true,180],rig:[5,'07',72,'Rig','สร้างกระดูกและผูกน้ำหนัก',true,240],ready:[5,'07',74,'Rig check','ตรวจความพร้อมของโมเดลก่อนทำ Rig',true,120],anim:[5,'08',80,'Animation','สร้างท่าเคลื่อนไหว',true,240],
 import:[6,'09',88,'Import check','ส่งออก FBX/GLB แล้วเปิดกลับมาตรวจ',true,240],profile:[7,'10',94,'Profile','คำนวณงบเฟรมและหน่วยความจำ',false,30],
 info:[0,'01',5,'Need details','รอลูกค้าเพิ่มรายละเอียดบรีฟ'],approval:[1,'02',22,'Approval','รอลูกค้าอนุมัติภาพแนวคิด'],delivery:[0,'11',97,'Delivery','รอลูกค้าตรวจรับงาน'],complete:[0,'12',100,'Complete','ลูกค้าตรวจรับแล้ว'],review:[6,'00',0,'Human review','รอผู้เชี่ยวชาญตรวจสอบ'],tested:[4,'06',100,'QA test done','ทดสอบ QA เสร็จแล้ว']}
const WAITING=['info','approval','delivery','review'],ENDED=['complete','tested']
const ANIMS={idle:'ยืนพัก',walk:'เดิน',run:'วิ่ง',wave:'โบกมือ',jump:'กระโดด'},RIGS={none:'ไม่มี',unreal:'Unreal Engine',unity:'Unity',mixamo:'Mixamo'}

function findBlender(){
 if(process.env.A3PS_BLENDER)return fs.existsSync(process.env.A3PS_BLENDER)?process.env.A3PS_BLENDER:null
 const root=path.join(process.env.ProgramFiles||'C:/Program Files','Blender Foundation');if(!fs.existsSync(root))return null
 const v=fs.readdirSync(root).map(d=>[parseFloat(d.replace(/[^\d.]/g,'')),path.join(root,d,'blender.exe')]).filter(([n,f])=>n>=5&&fs.existsSync(f)).sort((a,b)=>b[0]-a[0]);return v[0]?.[1]||null
}
// Image-to-3D lives outside this folder because it is large: its own Python, TripoSG and the model weights
const LAB=(process.env.A3PS_LAB||path.join(os.homedir(),'A3PS-Lab')).replace(/\\/g,'/'),SHAPE=['env/python.exe','TripoSG/triposg','weights/TripoSG/transformer/diffusion_pytorch_model.safetensors','weights/RMBG-1.4/model.safetensors'].every(f=>fs.existsSync(path.join(LAB,f)))
const PHOTO='ตามภาพ',isPhoto=t=>t.source==='photo'
const BLENDER=findBlender(),find=id=>db.tasks.find(t=>t.id===id),dirOf=t=>path.join(TASKS,t.id),running=new Map()
/** Work that needs the graphics card. One such program runs at a time. */
const onGpu=(t,key)=>key==='shape'||key==='concept'&&isPhoto(t),inBlender=(t,key)=>STAGE[key][5]&&!onGpu(t,key)
const LINE={concept:'ตัดภาพของคุณเป็นมุมหน้า ข้าง หลัง โดยไม่วาดใหม่',reference:'ตรวจความละเอียดและความตรงกันของภาพแต่ละมุม',approval:'รอลูกค้าตรวจมุมภาพ'},line=t=>isPhoto(t)&&LINE[t.stage]||STAGE[t.stage][4]
const fmt=n=>Number(n).toLocaleString('en-US')

function chat(t,a,to,th,step){t.log.push({a,to,th,t:Date.now(),stage:t.stage,step:step||null});if(t.log.length>250)t.log.splice(0,t.log.length-250);save()}
function enter(t,key){t.stage=key;t.at=Date.now();if(!WORK[key])t.paused=false;if(STAGE[key][2])t.p=STAGE[key][2];save()}
/** Put a task in an agent's queue. The step ID is the audit trail: task / number-name-run. */
function queue(t,key,args={}){
 const run=t.steps.filter(s=>s.key===key).length+1,s={id:`${t.id}/${STAGE[key][1]}-${key.toUpperCase()}-r${run}`,key,a:STAGE[key][0],status:'queued',q:Date.now(),s:0,e:0,tool:inBlender(t,key)?'Blender '+(BLENDER?.match(/Blender (\d[\d.]*)/)?.[1]||''):key==='concept'?'RMBG-1.4 (GPU)':key==='shape'?'TripoSG (GPU)':key==='brief'?isPhoto(t)?'พจนานุกรม':'พจนานุกรม + Ollama '+brief.MODEL:'Node.js',args,out:null,error:null,tries:0}
 t.steps.push(s);enter(t,key);setImmediate(pump);return s
}
const current=t=>{const s=t.steps.at(-1);return s&&['queued','running'].includes(s.status)?s:null}
const queued=()=>db.tasks.filter(t=>!t.paused).map(t=>[t,current(t)]).filter(([,s])=>s?.status==='queued').sort((a,b)=>a[1].q-b[1].q)
function pump(){
 for(const[t,s]of queued()){
  const live=[...running.values()];if(live.filter(x=>x.s.a===s.a).length>=CAPACITY||inBlender(t,s.key)&&live.filter(x=>inBlender(x.t,x.s.key)).length>=BLENDERS||onGpu(t,s.key)&&live.some(x=>onGpu(x.t,x.s.key)))continue
  s.status='running';s.s=Date.now();t.at=s.s;save();const job={t,s};running.set(s.id,job)
  WORK[s.key](t,s,job).then(out=>{s.out=out;s.status='done'},e=>{s.error=String(e.message||e).slice(0,400);s.status='failed'}).then(()=>{
   s.e=Date.now();running.delete(s.id)
   try{if(s.status==='done')NEXT[s.key](t,s.out,s);else failed(t,s)}catch(e){s.error='หลังจบขั้นตอน: '+e.message;console.error(e);toReview(t,'ระบบผิดพลาดในขั้น '+STAGE[s.key][3]+': '+e.message)}
   save();pump()})
 }
}
function failed(t,s){
 const n=t.steps.filter(x=>x.key===s.key&&x.status==='failed'&&x.q>=(t.retryFrom||0)).length
 if(n<2){chat(t,s.a,0,`ขั้น ${STAGE[s.key][3]} ล้มเหลว (${s.error.slice(0,90)}) กำลังลองใหม่อีกครั้ง`,s.id);queue(t,s.key,s.args)}
 else toReview(t,`ขั้น ${STAGE[s.key][3]} ล้มเหลว 2 ครั้ง: ${s.error.slice(0,140)}`)
}
function toReview(t,why){t.returnTo=t.stage;t.why=why;enter(t,'review');chat(t,6,0,'ส่งต่อผู้เชี่ยวชาญ: '+why)}

/** One Blender program per step. Arguments, log and result stay in the task folder. */
function blender(t,s,args,worker=s.key){
 if(!BLENDER)return Promise.reject(Error('ไม่พบ Blender 5 ในเครื่องนี้'))
 return program(t,s,{step:worker,dir:dirOf(t),spec:t.spec,style:t.style,platform:t.b.platform,rig:t.rig==='none'?null:t.rig,...args},BLENDER,f=>['-b','--factory-startup','--python',path.join(__dirname,'worker','worker.py'),'--',f],'Blender')
}
/** Programs on the graphics card. Nothing is sent out of this computer. */
async function gpu(t,s,script,args,label){if(!SHAPE)throw Error('ไม่พบชุด Image-to-3D ใน '+LAB);brief.cpu(true);try{await brief.unload();return await program(t,s,{lab:LAB,dir:dirOf(t).replace(/\\/g,'/'),...args},path.join(LAB,'env/python.exe'),f=>[path.join(__dirname,'worker',script),f],label)}finally{brief.cpu(false)}}
const VIEWS=['front','side','back'],shape=(t,s)=>gpu(t,s,'shape.py',{seed:t.seed},'TripoSG')
/** The Art Director cuts the customer's picture into views. Nothing is drawn: every pixel is the customer's own. */
function cutViews(t,s){const more=VIEWS.filter(v=>t.refs?.[v]);return gpu(t,s,'views.py',{images:more.length?[{file:t.ref,view:'front'},...more.map(v=>({file:t.refs[v],view:v}))]:[{file:t.ref}]},'RMBG')}
/** Keep each version of the views for the approval page and the record. */
const viewFile=(t,v)=>path.join(dirOf(t),`view_${v}.png`),keepViews=t=>t.views.map(v=>{const n=`concept_${t.ver}_${v.view}.png`;fs.copyFileSync(viewFile(t,v.view),path.join(dirOf(t),n));return n})
function program(t,s,input,exe,argv,label){
 const dir=dirOf(t),name=s.id.split('/')[1],file=path.join(dir,'steps',name+'.json'),limit=STAGE[s.key][6]*(isPhoto(t)&&['mesh','concept','uv'].includes(s.key)?3:maxTris(t)>40000?2:1)*(s.key==='uv'&&texture(t)>2048?3:1);fs.mkdirSync(path.dirname(file),{recursive:true});fs.writeFileSync(file,JSON.stringify(input,null,1))
 return new Promise((ok,no)=>{
  const p=spawn(exe,argv(file),{windowsHide:true,env:{...process.env,PYTHONIOENCODING:'utf-8',...(label!=='Blender'?{PYTHONNOUSERSITE:'1',HF_HUB_OFFLINE:'1'}:{})}});let log='',late=false
  const timer=setTimeout(()=>{late=true;p.kill()},limit*1000);for(const o of[p.stdout,p.stderr]){o.setEncoding('utf8');o.on('data',d=>{log+=d;if(log.length>4e5)log=log.slice(-2e5)})}
  p.on('error',e=>{clearTimeout(timer);no(e)});p.on('close',code=>{clearTimeout(timer);fs.writeFile(path.join(dir,'steps',name+'.log'),log,()=>{})
   const line=log.split(/\r?\n/).filter(x=>x.startsWith('A3PS_RESULT ')).at(-1);if(late)return no(Error('เกินเวลา '+limit+' วินาที'));if(!line)return no(Error(label+' ปิดก่อนส่งผล (code '+code+')'))
   const r=JSON.parse(line.slice(12));r.ok?ok(r.data):no(Error(r.error))})
 })
}
const platformBudget=b=>Math.round((b.platform==='Mobile'?20000:50000)*({hero_character:1,npc_character:.6,prop:.4}[b.asset_role]))
/** The chosen maximum, in triangles. Tasks from version 2.1 stored quads; older ones had only the platform budget. */
const maxTris=t=>t.b.max_tris||(t.b.quads?t.b.quads*2:platformBudget(t.b)),topo=t=>t.b.topology||'quad',budget=maxTris
const TEXTURES=[512,1024,2048,4096],texture=t=>t.b.texture||(t.b.platform==='Mobile'?1024:2048)
/** 512 is only for props and voxel characters: a face needs more pixels than that. */
const textures=b=>TEXTURES.filter(x=>x>512||b.asset_role==='prop'||(b.source==='photo'?/voxel|โว็?กเซล|ว็?อกเซล/i.test(b.prompt||''):b.style==='Voxel'))
/** Texture size that holds every pixel of the customer's picture. A larger sheet adds no detail. The surface is about four times what the front view covers and fills 55% of the sheet; 1.4 is the margin for pixels that do not line up. */
const enough=px=>TEXTURES.find(x=>x>=1.4*Math.sqrt(4*px/.55))||4096
/** How many triangles a brief needs, before anything is built. The numbers come from test models looked at side by side. Quads lose thin parts sooner, so they need more. */
const RANGE={person:[100,100000],prop:[10,10000]},KIT_MIN={person:13000,prop:9000},KIT_MIN_MOBILE={person:11000,prop:7000} // a kit model has many separate parts, and fewer triangles than this cannot pass the UV check
const NEED={tri:{person:25000,animal:12000,prop:3000},quad:{person:40000,animal:16000,prop:6000}}
function estimate(b){
 const prop=b.asset_role==='prop',who=prop?'prop':'person',photo=b.source==='photo',quad=b.topology!=='tri',r=brief.read(String(b.prompt||'').slice(0,1500),b.asset_role),animal=!prop&&!brief.person(String(b.prompt||''))&&r.src.species&&!['human','elf','robot'].includes(r.out.species),max=RANGE[who][1],min=photo?RANGE[who][0]:(b.platform==='Mobile'?KIT_MIN_MOBILE:KIT_MIN)[who],plat=platformBudget(b)
 const want=photo?NEED[quad?'quad':'tri'][prop?'prop':animal?'animal':'person']*(b.asset_role==='npc_character'?.8:1):prop?10000:18000,recommend=Math.max(min,Math.min(max,Math.round(Math.min(want,plat*.9)/100)*100)),n=Number(b.max_tris)||recommend
 const level=n<recommend*.2?'very_low':n<recommend*.5?'low':n>plat?'high':'ok'
 const why={very_low:prop?'ส่วนบาง เช่น หู ด้าม หรือขา จะหายไป และอาจเหลือเป็นทรงกล่องที่มีภาพแปะอยู่':'แว่น นิ้ว หู หรือใบหน้ามีโอกาสหายหรือเสียรูป',low:prop?'ขอบและส่วนบางจะบิ่นหรือเป็นเหลี่ยม':'แว่น มือ ผม และขอบเสื้อจะเป็นเหลี่ยมหรือแหว่ง',high:`เกินงบของ ${b.platform} สำหรับงานประเภทนี้ ซึ่งอยู่ที่ราว ${fmt(plat)} สามเหลี่ยม เกมอาจช้าลงและใช้เวลาผลิตนานขึ้น`,ok:''}[level]
 return {topology:quad?'quad':'tri',min,max,recommend,limit:plat,max_tris:n,level,why,textures:textures(b),texture:b.platform==='Mobile'?1024:2048,basis:(photo?(prop?'สิ่งของ':animal?'สัตว์':'คน')+'ที่ปั้นตามภาพ':prop?'สิ่งของจากชิ้นส่วน':'ตัวละครจากชิ้นส่วน')+(quad?' แบบ Quad':' แบบ Triangle')}
}
/** Check topology, maximum and texture together; throws words the customer can act on. */
function choose(b){
 const e=estimate(b);if(!['tri','quad'].includes(b.topology))throw Error('เลือก Topology เป็น Triangle หรือ Quad')
 if(!Number.isInteger(b.max_tris)||b.max_tris<e.min||b.max_tris>e.max)throw Error(`จำนวน Topology ของงานนี้ต้องอยู่ระหว่าง ${fmt(e.min)} ถึง ${fmt(e.max)} สามเหลี่ยม`)
 if(!TEXTURES.includes(b.texture))throw Error('เลือกขนาด Texture 512, 1024, 2048 หรือ 4096');if(!e.textures.includes(b.texture))throw Error('Texture 512 ใช้ได้กับ Prop และตัวละครสไตล์ Voxel เท่านั้น')
 return {topology:b.topology,max_tris:b.max_tris,texture:b.texture}
}
const topoText=b=>`${b.topology==='tri'?'Triangle':'Quad'} Max ${fmt(b.max_tris)} สามเหลี่ยม Texture ${b.texture}px`
const glb=t=>path.join(dirOf(t),'model.glb'),last=(t,k)=>t.steps.findLast(s=>s.key===k&&s.status==='done')?.out
function modelReady(t){if(!t.test){t.model=(t.model||0)+1;t.made=Date.now()}}

const WORK={
 async brief(t,s){if(isPhoto(t))return brief.photo(t.b.prompt,t.b.asset_role);if(t.ref&&!t.palette)try{t.palette=(await blender(t,s,{image:t.ref},'palette')).colors}catch(e){t.palette=[]}return brief.understand(t.b.prompt,{role:t.b.asset_role,palette:t.palette})},
 shape,concept:(t,s)=>isPhoto(t)?cutViews(t,s):blender(t,s,{version:t.ver}),
 reference:(t,s)=>blender(t,s,{version:t.ver}),
 mesh:(t,s)=>blender(t,s,{max_tris:maxTris(t),topology:topo(t),detail:t.spec.kind==='prop'?1.5:1}),
 async uv(t,s){fs.copyFileSync(path.join(dirOf(t),'mesh.blend'),path.join(dirOf(t),'asset.blend'));return blender(t,s,{texture_res:texture(t),attempt:t.attempt,fix:t.fix||[],...(t.test&&(t.test.mode==='review'||t.test.mode==='repair'&&t.attempt===1)&&!t.test.fixed?{fault:'overlap'}:{})})},
 async qa(t,s){const m=await blender(t,s,{texture_res:texture(t)});return {...assess({features:m.features,context:{...t.b,max_tris:maxTris(t),topology:topo(t),texture:texture(t),photo:isPhoto(t),joined:t.mesh?.method==='joined'},attempt:t.attempt,request_id:s.id}),overlap_cells:m.overlap_cells.slice(0,900)}},
 rig:(t,s)=>blender(t,s,{}),ready:(t,s)=>blender(t,s,{}),
 anim:(t,s)=>blender(t,s,{anims:t.anims}),
 import:(t,s)=>blender(t,s,{},'deliver'),
 async profile(t){
  const f=fs.readFileSync(glb(t)),j=JSON.parse(f.subarray(20,20+f.readUInt32LE(12))),prims=j.meshes.flatMap(m=>m.primitives),tris=prims.reduce((n,p)=>n+j.accessors[p.indices].count/3,0),verts=prims.reduce((n,p)=>n+j.accessors[p.attributes.POSITION].count,0),res=texture(t),sheets=j.images?.length||1,bones=j.skins?.[0]?.joints.length||0
  const frame=1000/t.b.fps,lim=budget(t);return {tris,vertices:verts,draw_calls:prims.length,texture_sheets:sheets,texture_mb_bc7:+(sheets*res*res*1.333/1048576).toFixed(2),vertex_mb:+(verts*(bones?52:32)/1048576).toFixed(2),bones,file_mb:+(f.length/1048576).toFixed(2),fps_target:t.b.fps,frame_ms:+frame.toFixed(2),tri_budget:lim,tri_pct:+(100*tris/lim).toFixed(1),ok:tris<=lim&&prims.length<=(t.b.platform==='Mobile'?4:8)}
 }
}
const NEXT={
 brief(t,r,s){
  if(isPhoto(t)){t.spec=r.spec;t.need=null;t.cannot=[];t.asked=r.asked;t.title=brief.title(r.spec);t.understood=[...(r.named?[{field:'subject',label:'ตัวแบบ',value:r.named,color:null,from:'rule',words:r.named}]:[]),{field:'shape',label:'รูปทรงและสี',value:'ตามภาพตัวอย่าง',color:null,from:'image',words:''}]
   chat(t,0,1,'งานนี้ใช้ภาพของลูกค้าโดยไม่วาดใหม่ ฝากตัดภาพเป็นมุมหน้า ข้าง หลัง',s.id);if(r.asked.length)chat(t,0,1,`ข้อความ “${r.asked.join(', ')}” ไม่เปลี่ยนภาพ ทีมทำตามที่เห็นในภาพเท่านั้น`,s.id);t.ver++;queue(t,'concept');return}
  t.understood=r.spec?brief.describe(r.spec,r.src):[]
  if(r.need){t.need=r;enter(t,'info');chat(t,0,0,r.need==='cannot'?`ทีมยังสร้าง “${r.cannot.join(', ')}” ไม่ได้ ขอให้ลูกค้าเลือกจากรายการที่ทำได้`:'อ่านบรีฟแล้วยังไม่รู้ว่าต้องสร้างอะไร ขอรายละเอียดเพิ่มจากลูกค้า',s.id);return}
  t.spec=r.spec;t.need=null;t.cannot=r.cannot;t.title=brief.title(r.spec)
  if(r.spec.kind==='prop'&&t.rig!=='none'){t.rig='none';t.anims=[];chat(t,0,5,'งานนี้เป็นสิ่งของ ไม่ต้องสร้างกระดูก ฝากตรวจความพร้อมของโมเดลแทน',s.id)}
  const n=k=>t.understood.filter(x=>x.from===k).length;chat(t,0,1,`บรีฟนี้คือ ${t.title} สไตล์ ${t.style} อ่านจากข้อความได้ ${n('rule')} จุด${n('llm')?` โมเดลภาษาเสริม ${n('llm')} จุด`:''}${n('image')?` ใช้สีจากรูป ${n('image')} จุด`:''} ฝากทำภาพ 3 มุมด้วย`,s.id)
  if(r.cannot.length)chat(t,0,1,`ส่วน “${r.cannot.join(', ')}” ทีมยังทำไม่ได้ ข้ามส่วนนี้ไปก่อน`,s.id)
  t.ver++;queue(t,'concept')
 },
 shape(t,r,s){t.shape=r;chat(t,2,3,`ปั้นรูปทรงจากภาพเสร็จใน ${r.seconds} วินาที ${fmt(r.tris)} สามเหลี่ยม เงาตรงกับภาพ ${Math.round(100*r.view.iou)}% สีจากภาพจริงคลุมผิว ${Math.round(r.seen_pct)}% ส่งต่อจัด Topology`,s.id);queue(t,'mesh')},
 concept(t,r,s){
  if(isPhoto(t)){t.views=r.views;t.enough=enough(r.views.find(v=>v.view==='front').pixels);t.concept={ver:t.ver,images:keepViews(t)};enter(t,'approval')
   chat(t,1,0,`ตัดภาพของลูกค้าได้ ${r.views.length} มุม ตัวแบบสูง ${fmt(r.views[0].height)} พิกเซล ไม่มีการวาดใหม่ ส่งให้ลูกค้าตรวจมุมแล้ว`,s.id);if(t.b.texture>t.enough)chat(t,1,0,`ภาพมีรายละเอียดพอสำหรับ Texture ${t.enough}px เลือก ${t.b.texture}px ไฟล์จะใหญ่ขึ้นแต่ไม่คมขึ้น`,s.id);return}
  t.concept={ver:t.ver,images:r.images};enter(t,'approval');chat(t,1,0,`เรนเดอร์ภาพหน้า ข้าง หลัง เวอร์ชัน ${t.ver} เสร็จใน ${r.seconds} วินาที ส่งให้ลูกค้าอนุมัติแล้ว`,s.id)},
 reference(t,r,s){
  if(isPhoto(t)){if(!r.ok)return toReview(t,'ไม่มีภาพด้านหน้า');chat(t,2,2,`ตรวจภาพ ${r.views.length} มุมแล้ว${r.front_back_match_pct!=null?` เงาหน้ากับหลังตรงกัน ${r.front_back_match_pct}%`:''} ลูกค้าเลือก ${topoText(t.b)} เริ่มปั้นรูปทรง`,s.id);return queue(t,'shape')}
  if(!r.ok)return toReview(t,`ภาพ 3 มุมไม่ตรงกัน ความสูงต่าง ${r.height_diff_pct}% เงาหน้ากับหลังตรงกัน ${r.front_back_match_pct}%`);chat(t,2,3,`ภาพ 3 มุมตรงกัน ความสูงต่าง ${r.height_diff_pct}% เงาหน้ากับหลังตรงกัน ${r.front_back_match_pct}% ${t.b.max_tris?`ลูกค้าเลือก ${topoText(t.b)}`:`ตั้งงบไว้ ${fmt(budget(t))} สามเหลี่ยม`}`,s.id);queue(t,'mesh')},
 mesh(t,r,s){fs.copyFileSync(path.join(dirOf(t),'asset.blend'),path.join(dirOf(t),'mesh.blend'));t.materials=r.materials;t.mesh=r;modelReady(t);t.attempt=1;t.fix=[];chat(t,3,4,`Mesh ได้ ${topo(t)==='quad'?fmt(r.faces)+' หน้า Quad เท่ากับ ':''}${fmt(r.tris)} สามเหลี่ยม จาก Max ${fmt(maxTris(t))} สูง ${r.height_cm} ซม.${r.gap_pct!=null?` ต่างจากรูปทรงจริงไม่เกิน ${r.gap_pct}% ของขนาด`:''}${r.method==='joined'?` เครื่องมือจัดแถว Quad ใช้กับรูปทรงนี้ไม่ได้ จึงรวมสามเหลี่ยมเป็นคู่แทน ได้ Quad ${Math.round(200*r.quads/r.tris)}% แถวไม่ต่อเนื่องเท่าแบบปกติ`:''} ส่งต่อทำ UV`,s.id);queue(t,'uv')},
 uv(t,r,s){modelReady(t);t.uv=r;t.uvReady=true;t.maps=r.maps||null;chat(t,4,4,`คลี่ UV รอบ ${t.attempt} และอบ Texture PBR 6 แผ่น ${r.texture_res}px เสร็จใน ${r.seconds} วินาที${r.extra_cuts.length?` ตัดตะเข็บเพิ่ม ${r.extra_cuts.length} ชิ้น`:''} เข้าตรวจ QA`,s.id);queue(t,'qa')},
 qa(t,q,s){
  t.qa=q;t.history.push(q);const bad=q.issues.map(x=>x.name+' '+x.value).join(', '),pass=q.verdict==='PASS'&&q.status==='ok'
  if(pass){
   if(t.test){enter(t,'tested');chat(t,4,0,`ทดสอบ QA จบ: ผ่านในรอบ ${t.attempt} คะแนน ${q.readiness_score}/100`,s.id);return}
   const n=t.rig!=='none'?'rig':'ready';chat(t,4,STAGE[n][0],`QA ผ่านรอบ ${t.attempt} คะแนน ${q.readiness_score}/100 Overlap ${q.metrics[0].value}% Coverage ${q.metrics[5].value}`,s.id);return queue(t,n)}
  if(t.attempt>=3)return toReview(t,`QA ไม่ผ่านครบ 3 รอบ ${bad||'ML ให้โอกาสไม่ผ่าน '+Math.round(q.fail_probability*100)+'%'}`)
  const can=['uv_coverage','texel_density_cv','uv_stretch','islands_per_1k_tris'],near=q.metrics.filter(m=>can.includes(m.feature)).sort((a,b)=>b.ratio-a.ratio)
  t.fix=[...new Set([...(t.fix||[]),...(q.issues.length?q.issues.map(x=>x.feature):near.slice(0,1).map(x=>x.feature))])];t.attempt++
  chat(t,4,4,`QA ไม่ผ่าน: ${bad||'ค่าใกล้เกณฑ์เกินไป '+near[0].name+' '+near[0].value} แก้ UV รอบ ${t.attempt} จาก 3`,s.id);queue(t,'uv')
 },
 rig(t,r,s){modelReady(t);t.rigInfo=r;const n=t.anims.length?'anim':'import';chat(t,5,STAGE[n][0],`Rig แบบ ${RIGS[r.target]} ${r.bones} กระดูก ผูกน้ำหนักครบ ${fmt(r.weighted_vertices)}/${fmt(r.vertices)} จุด ท่าตั้งต้น ${r.pose}-pose`,s.id);queue(t,n)},
 ready(t,r,s){t.ready=r;const bad=r.checks.filter(c=>!c.ok);chat(t,5,6,bad.length?`ไม่ได้สั่ง Rig ตรวจความพร้อมแล้วพบ ${bad.map(c=>c.name+' '+c.value).join(', ')} ควรแก้ก่อนทำ Rig ภายหลัง`:`ไม่ได้สั่ง Rig ตรวจความพร้อมแล้ว ผ่าน ${r.checks.length} ข้อ ทำ Rig ภายหลังได้`,s.id);queue(t,'import')},
 anim(t,r,s){modelReady(t);t.clips=r.clips;chat(t,5,6,`สร้างท่า ${t.anims.map(a=>ANIMS[a]).join(', ')} รวม ${r.clips.length} คลิป ที่ 30 FPS`,s.id);queue(t,'import')},
 import(t,r,s){t.checks=r.checks;const ok=r.checks.filter(c=>c.ok).length;if(!r.ok)return toReview(t,'ไฟล์ส่งออกไม่ตรงกับต้นฉบับ: '+r.checks.filter(c=>!c.ok).map(c=>c.name+' '+c.value).join(', '));chat(t,6,7,`เปิด GLB และ FBX กลับมาตรวจ ผ่าน ${ok}/${r.checks.length} รายการ`,s.id);queue(t,'profile')},
 profile(t,r,s){t.profile=r;chat(t,7,0,`${fmt(r.tris)} สามเหลี่ยม (${r.tri_pct}% ของงบ) ${r.draw_calls} Draw calls Texture ${r.texture_mb_bc7} MB${r.ok?'':' เกินงบที่ตั้งไว้'}`,s.id);if(!r.ok)return toReview(t,'โมเดลเกินงบแพลตฟอร์ม');enter(t,'delivery');chat(t,0,0,'ไฟล์ครบแล้ว รอลูกค้าตรวจรับ',s.id)}
}

const newId=()=>'A3-'+String(++db.seq).padStart(4,'0')+'-'+crypto.randomBytes(2).toString('hex').toUpperCase()
function create(b,client){
 const bad=m=>{throw Error(m)}
 if(!BLENDER)bad('ไม่พบ Blender 5 ในเครื่อง ทีมจึงสร้างโมเดลไม่ได้ ติดตั้ง Blender แล้วเปิด Start A3PS ใหม่')
 if(typeof b.prompt!=='string'||!b.prompt.trim()||b.prompt.length>1500)bad('กรุณาระบุบรีฟไม่เกิน 1,500 ตัวอักษร')
 if(!['PC','Mobile','Console'].includes(b.platform)||!['npc_character','hero_character','prop'].includes(b.asset_role)||!Number.isInteger(b.fps)||b.fps<15||b.fps>240||!brief.STYLES.includes(b.style)||!RIGS[b.rig]||!Array.isArray(b.anims)||!b.anims.every(a=>Object.hasOwn(ANIMS,a)))bad('กรุณาตรวจแพลตฟอร์ม สไตล์ Rig และค่า FPS')
 const read=x=>{const m=x?/^data:image\/(png|jpeg|webp);base64,([A-Za-z0-9+/=]+)$/.exec(x):null;if(x&&!m)bad('รูปไม่ถูกต้อง');return m},img=read(b.image),more={side:read(b.image_side),back:read(b.image_back)}
 const photo=b.source==='photo';if(photo&&!img)bad('แนบภาพตัวอย่างก่อน จึงจะปั้นตามภาพได้');if(photo&&!SHAPE)bad('เครื่องนี้ยังไม่ได้ติดตั้งชุด Image-to-3D เลือก “ใช้เฉพาะสี” แทนได้')
 const e=estimate(b),pick=choose({...b,topology:b.topology||'quad',max_tris:b.max_tris??e.recommend,texture:b.texture??e.texture})
 const t={id:newId(),client,source:photo?'photo':'parts',seed:42,b:{prompt:b.prompt.trim(),platform:b.platform,asset_role:b.asset_role,fps:b.fps,...pick},style:photo?PHOTO:b.style,rig:photo?'none':b.rig,anims:photo||b.rig==='none'?[]:[...new Set(b.anims)],created:Date.now(),p:0,ver:0,revs:0,attempt:1,fix:[],steps:[],log:[],history:[],feedback:[],understood:[],title:'',test:null}
 fs.mkdirSync(dirOf(t),{recursive:true});const put=(m,n)=>{n+='.'+(m[1]==='jpeg'?'jpg':m[1]);fs.writeFileSync(path.join(dirOf(t),n),Buffer.from(m[2],'base64'));return n};if(img)t.ref=put(img,'reference');if(photo)for(const v in more)if(more[v])(t.refs??={})[v]=put(more[v],'reference_'+v)
 db.tasks.unshift(t);db.focus=t.id;queue(t,'brief');return t
}
const OLD='งานนี้ปั้นจากภาพด้วยเวอร์ชันก่อน 2.2 จึงใช้คำสั่งนี้ไม่ได้ สร้างงานใหม่ด้วยภาพเดิมแทน'
/** QA tests run on a copy with its own ID, so the customer's files never change. */
function qaTest(src,mode){
 if(!['pass','repair','review'].includes(mode))throw Error('ไม่รู้จักแบบทดสอบ')
 if(src.test)src=find(src.test.of)||src
 if(!fs.existsSync(path.join(dirOf(src),'mesh.blend')))throw Error('งานนี้ยังไม่มี Mesh ให้ทดสอบ');if(isPhoto(src)&&!src.views)throw Error(OLD)
 const n=db.tasks.filter(x=>x.test?.of===src.id).length+1,t={...structuredClone({b:src.b,source:src.source||'parts',style:src.style,rig:src.rig,spec:src.spec,title:src.title,materials:src.materials,mesh:src.mesh}),id:src.id+'-T'+n,client:null,anims:[],created:Date.now(),p:0,ver:src.ver,revs:0,attempt:1,fix:[],steps:[],log:[],history:[],feedback:[],understood:[],test:{of:src.id,mode}}
 fs.mkdirSync(dirOf(t),{recursive:true});fs.copyFileSync(path.join(dirOf(src),'mesh.blend'),path.join(dirOf(t),'mesh.blend'));if(isPhoto(src))for(const f of fs.readdirSync(dirOf(src)).filter(f=>f==='shape.npz'||/^paint_\w+\.png$/.test(f)))fs.copyFileSync(path.join(dirOf(src),f),path.join(dirOf(t),f));db.tasks.unshift(t);db.focus=t.id
 chat(t,0,4,{pass:'ตรวจ QA ซ้ำด้วยขั้นตอนปกติ',repair:'ทดสอบ QA: จงใจซ้อน UV จริงในรอบแรก แล้วดูว่าทีมแก้ได้ไหม',review:'ทดสอบ QA: จงใจซ้อน UV จริงทั้ง 3 รอบ เพื่อดูการส่งต่อผู้เชี่ยวชาญ'}[mode]+' • งานของลูกค้าไม่ถูกแก้');queue(t,'uv');return t
}
/** Why a change request cannot start, in words the customer can act on. */
function refuse(note,r){
 const can=' งานยังไม่เริ่มแก้และไม่นับรอบ'
 if(/(?:เหมือน|ตาม|ตรง).{0,8}(?:ภาพ|รูป|ตัวอย่าง)|reference|like the (?:image|picture|photo)/i.test(note))return 'ทีมอ่านได้เฉพาะสีจากภาพ ยังเลียนรูปทรงจากภาพไม่ได้ กรุณาบอกส่วนที่ต่างเป็นคำ เช่น “ขนสีน้ำตาล” “ใส่ผ้าพันคอสีเขียว” “หัวโตขึ้น”'+can
 if(/\brig\b|กระดูก|animation|แอนิเมชัน|อนิเมชั่น|ท่า(?:เดิน|วิ่ง|ยืน|โบก|กระโดด|ทาง)/i.test(note))return 'Rig และ Animation เลือกได้ตอนสร้างงานใหม่เท่านั้น'+can
 if(r.cannot.length)return `ทีมยังปรับ “${r.cannot.join(', ')}” ไม่ได้ ปรับได้เฉพาะสี เสื้อผ้า ทรงผม หมวก แว่น ของที่ถือ ขนาดหัว ตา ความสูง และสไตล์`+can
 if(r.known.length)return `อ่านพบ “${r.known.join(', ')}” แต่โมเดลเป็นแบบนั้นอยู่แล้ว กรุณาระบุสีหรือแบบที่ต่างจากเดิม`+can
 return 'ทีมยังไม่เข้าใจคำขอนี้ กรุณาระบุส่วนและสี เช่น “เปลี่ยนขนเป็นสีน้ำตาล” “หัวเล็กลง” “เอาหมวกออก”'+can
}
async function action(t,b,staff=false){
 const reset=()=>Object.assign(t,{qa:null,fix:[],attempt:1,model:0,uvReady:false,maps:null,materials:null,checks:null,profile:null,ready:null,clips:null,rigInfo:null}),a=b.action,note=String(b.note||'').trim().slice(0,600),on=(...k)=>k.includes(t.stage),no=()=>{throw Error('สถานะงานเปลี่ยนแล้ว ลองใหม่อีกครั้ง')}
 const keep=()=>t.feedback.push({action:a,note,step:t.steps.at(-1)?.id||t.id,t:Date.now()})
 if(a==='focus'){db.focus=t.id;save();return t}
 if(a==='pause'){if(on(...WAITING,...ENDED))no();t.paused=!t.paused;keep();save();pump();return t}
 if(a==='help'){if(on('review',...ENDED)||current(t)?.status==='running')throw Error(on('review',...ENDED)?'งานนี้ขอความช่วยเหลือไม่ได้':'กำลังทำขั้นตอนนี้อยู่ รอให้จบก่อนแล้วลองใหม่');const s=current(t);if(s){s.status='cancelled';s.e=Date.now()}keep();toReview(t,'ลูกค้าขอให้ทีมงานช่วยตรวจ');return t}
 if(a==='approve'){if(!on('approval'))no();keep()
  if(isPhoto(t)&&!t.views){t.ver++;chat(t,0,1,'งานนี้เริ่มก่อนเวอร์ชัน 2.2 ขอตัดภาพของลูกค้าใหม่โดยไม่วาดซ้ำ แล้วให้ลูกค้าตรวจมุมอีกครั้ง');queue(t,'concept');return t}
  if(isPhoto(t)){chat(t,0,2,'ลูกค้ายืนยันมุมภาพแล้ว เริ่มงาน 3D ได้');queue(t,'reference');return t}
  chat(t,0,2,'ลูกค้าอนุมัติภาพแนวคิดแล้ว เริ่มงาน 3D ได้');queue(t,'reference');return t}
 if(a==='views'){ // the customer corrects which picture is the front, the side and the back
  if(!on('approval')||!t.views)no();const to=note.split(','),used=to.filter(x=>x!=='none');if(to.length!==t.views.length||!to.every(x=>x==='none'||VIEWS.includes(x))||new Set(used).size!==used.length||!used.includes('front'))throw Error('ต้องมีภาพด้านหน้า 1 ภาพ และแต่ละมุมใช้ได้ภาพเดียว')
  keep();const got=t.views.map((v,i)=>({...v,view:to[i],data:fs.readFileSync(viewFile(t,v.view))}));for(const v of VIEWS)fs.rmSync(viewFile(t,v),{force:true})
  t.views=got.filter(v=>v.view!=='none').sort((x,y)=>VIEWS.indexOf(x.view)-VIEWS.indexOf(y.view)).map(({data,...v})=>{fs.writeFileSync(viewFile(t,v.view),data);return v});t.enough=enough(t.views[0].pixels);t.ver++;t.concept={ver:t.ver,images:keepViews(t)};t.at=Date.now();chat(t,0,1,'ลูกค้าแก้มุมภาพเป็น '+t.views.map(v=>({front:'หน้า',side:'ข้าง',back:'หลัง'})[v.view]).join(', '));return t}
 if(a==='output'){ // another topology, count or texture. After delivery only the steps from the mesh on run again
  if(!on('approval','delivery'))no();let n;try{n=JSON.parse(note)}catch{no()};const pick=choose({...t.b,source:t.source,style:t.style,topology:n.topology,max_tris:n.max_tris,texture:n.texture}),again=on('delivery');if(again&&isPhoto(t)&&!t.views)throw Error(OLD)
  if(again&&['topology','max_tris','texture'].every(k=>pick[k]===t.b[k]))throw Error('ค่าเหมือนเดิม เลือก Topology จำนวน หรือ Texture ที่ต่างจากงานนี้')
  keep();Object.assign(t.b,pick);delete t.b.quads;t.at=Date.now();chat(t,0,3,`ลูกค้าเปลี่ยนเป็น ${topoText(t.b)}${again?' ใช้รูปทรงเดิม เริ่มใหม่จากขั้น Mesh':''}`);if(again){reset();t.waived=false;queue(t,'mesh')}return t}
 if(a==='accept'){if(!on('delivery'))no();keep();enter(t,'complete');chat(t,0,0,'ลูกค้าตรวจรับงานเรียบร้อย');return t}
 if(a==='rate'){if(!on('complete')||![1,2,3,4,5].includes(+note))no();keep();save();return t}
 if(a==='wrong_pass'){if(!on('delivery'))no();keep();toReview(t,'ลูกค้าทักท้วงผล QA');return t}
 if(a==='brief'){if(!on('info')||!note)no();keep();t.b.prompt=note;queue(t,'brief');return t}
 if(a==='revise'){
  if(!on('approval','delivery'))no();if(!note)throw Error('ระบุสิ่งที่ต้องการแก้ก่อนส่ง');if(t.busy)throw Error('กำลังอ่านคำขอก่อนหน้า')
  if(isPhoto(t)&&on('approval'))throw Error('ตอนนี้ยังไม่ได้ปั้น แก้มุมภาพได้ใต้ภาพแต่ละใบ ถ้าจะเปลี่ยนภาพให้สร้างงานใหม่')
  if(isPhoto(t)){ // the picture decides everything, so the only change is another attempt at the shape
   if(!/ปั้นใหม่|ทำใหม่|ลองใหม่|อีก(?:แบบ|ครั้ง|รอบ|ที)|ไม่เหมือน|ไม่ตรง|\b(?:again|retry|another|redo)\b/i.test(note)){const why='งานนี้ทำตามภาพ ทีมยังแก้สีหรือเพิ่มเสื้อผ้าจากข้อความไม่ได้ ถ้าอยากได้รูปทรงอีกแบบจากภาพเดิมให้พิมพ์ “ปั้นใหม่” ถ้าอยากเปลี่ยนสีหรือชุด ให้สร้างงานใหม่ด้วยภาพที่แก้แล้ว งานยังไม่เริ่มแก้และไม่นับรอบ';t.feedback.push({action:a,note,refused:why,step:t.steps.at(-1)?.id||t.id,t:Date.now()});save();throw Error(why)}
   keep();if(++t.revs>3){toReview(t,'ขอแก้ไขเกิน 3 รอบ');return t}
   t.seed=42+t.revs*101;reset();t.shape=null;chat(t,0,2,`ลูกค้าขอแก้รอบ ${t.revs}: ปั้นรูปทรงจากภาพเดิมอีกแบบ`);if(t.views)queue(t,'shape');else{t.ver++;queue(t,'concept')}return t
  }
  t.busy=true
  try{
   const at=t.stage,r=await brief.change(note,t.spec,t.style);if(t.stage!==at)no()
   if(!r.changed.length&&!r.style){const why=refuse(note,r);t.feedback.push({action:a,note,refused:why,step:t.steps.at(-1)?.id||t.id,t:Date.now()});save();throw Error(why)}
   keep();if(++t.revs>3){toReview(t,'ขอแก้ไขเกิน 3 รอบ');return t}
   t.spec=r.spec;t.title=brief.title(r.spec);if(r.style)t.style=r.style;const list=brief.describe(r.spec,r.src,r.changed);for(const x of list){const i=t.understood.findIndex(y=>y.field===x.field);i<0?t.understood.push(x):t.understood[i]=x}
   t.understood=t.understood.filter(x=>r.spec[x.field]!==false&&r.spec[x.field]!=null);reset();t.ver++
   chat(t,0,1,`ลูกค้าขอแก้รอบ ${t.revs}: ${[...list.map(x=>x.label+' → '+x.value),...r.changed.filter(k=>r.spec[k]===false||r.spec[k]==null).map(()=>'เอาออก 1 รายการ'),...(r.style?['สไตล์ → '+r.style]:[])].join(', ')}`);if(r.cannot.length)chat(t,0,1,`ส่วน “${r.cannot.join(', ')}” ทีมยังทำไม่ได้ ข้ามส่วนนี้ไปก่อน`);queue(t,'concept');return t
  }finally{t.busy=false}
 }
 if(!staff)throw Error('คำสั่งนี้ใช้ได้ใน Studio Monitor เท่านั้น')
 if(a==='repair'){if(!on('review')||t.returnTo!=='qa')throw Error('ใช้ได้เมื่องานหยุดที่ QA');keep();if(t.test)t.test.fixed=true;t.attempt=t.test?1:3;t.fix=t.test?[]:['uv_coverage','texel_density_cv','uv_stretch'];chat(t,6,4,'TA ตรวจแล้ว สั่งคลี่ UV ใหม่และตรวจ QA ซ้ำ');queue(t,'uv');return t}
 if(a==='waive'){if(!on('review')||t.returnTo!=='qa'||t.test)throw Error('ใช้ได้เมื่องานลูกค้าหยุดที่ QA');keep();chat(t,6,5,'TA ตรวจแล้วรับผลนี้ได้ บันทึกเป็นการตัดสินโดยคน');t.waived=true;queue(t,t.rig!=='none'?'rig':'ready');return t}
 if(a==='resume'){if(!on('review'))no();if(t.returnTo==='qa')throw Error('งานนี้หยุดที่ QA ให้เลือกแก้ UV หรือรับผลแทน');keep();t.retryFrom=Date.now();const k=t.returnTo;chat(t,6,0,'TA ตรวจแล้ว ส่งงานกลับเข้าสายการผลิต');const old=isPhoto(t)&&!t.views&&['shape','reference','mesh','uv','qa'].includes(k);if(old)t.ver++;old?queue(t,'concept'):WORK[k]?queue(t,k):enter(t,k);return t}
 throw Error('ไม่รู้จักคำสั่ง')
}

const online=new Map(),seen=c=>{if(/^[a-z0-9-]{8,40}$/i.test(c||''))online.set(c,Date.now())},people=()=>{const n=Date.now();for(const[c,t]of online)if(n-t>75000)online.delete(c);return online.size}
/** Where a task stands: position among tasks in production, and how many wait ahead for the same agent. */
function place(t){
 const line=db.tasks.filter(x=>current(x)&&!x.paused&&!x.test).sort((a,b)=>a.created-b.created),s=current(t);if(!s)return {total:line.length,pos:0,state:ENDED.includes(t.stage)?'done':'waiting'}
 const ahead=s.status==='queued'?queued().filter(([x,y])=>y.a===s.a&&y.q<s.q&&x!==t).length:0
 return {total:line.length,pos:line.indexOf(t)+1,state:t.paused?'paused':s.status,agent:s.a,ahead,since:s.s||s.q}
}
const stats=()=>{const line=db.tasks.filter(x=>current(x)&&!x.paused);return {online:people(),working:line.filter(x=>current(x).status==='running').length,waiting:line.filter(x=>current(x).status==='queued').length,agents:AGENTS.map((_,a)=>({running:[...running.values()].filter(x=>x.s.a===a).map(x=>x.t.id),queued:queued().filter(([,s])=>s.a===a).map(([t])=>t.id)})),capacity:CAPACITY,blenders:BLENDERS}}
function files(t){const f={};if(t.concept)f.concept=t.concept.images.map(n=>`/files/${t.id}/${n}`);if(t.model){f.model=`/files/${t.id}/model.glb?v=${t.made||t.model}`;if(t.uvReady){f.texture=`/files/${t.id}/T_BaseColor.png?v=${t.made||t.model}`;f.maps=Object.fromEntries((t.maps||['BaseColor']).map(n=>[n,`/files/${t.id}/T_${n}.png?v=${t.made||t.model}`]))}}if(t.ref)f.reference=`/files/${t.id}/${t.ref}`;if(['delivery','complete'].includes(t.stage))f.downloads=['model.glb','model.fbx',fs.existsSync(path.join(dirOf(t),'textures.zip'))&&t.maps?'textures.zip':'T_BaseColor.png'].map(n=>`/files/${t.id}/${n}?dl=1`);return f}
function view(t){const{client,spec,fix,palette,busy,...v}=t;return {...v,max_tris:maxTris(t),topology:topo(t),texture:texture(t),textures:textures({...t.b,source:t.source,style:t.style}),range:['approval','delivery'].includes(t.stage)?['tri','quad'].map(x=>estimate({...t.b,source:t.source,style:t.style,topology:x})):undefined,old:isPhoto(t)&&!t.views,label:STAGE[t.stage][3],line:line(t),agent:STAGE[t.stage][0],rigName:RIGS[t.rig],animNames:t.anims.map(a=>ANIMS[a]),files:files(t),place:place(t),catalog:t.need?brief.catalog:undefined,steps:t.steps.map(({args,out,...s})=>({...s,seconds:s.e&&s.s?+((s.e-s.s)/1000).toFixed(1):null}))}}
const trace=t=>({task:t.id,test_of:t.test?.of||null,prompt:t.b.prompt,settings:{...t.b,prompt:undefined,style:t.style,rig:t.rig,animations:t.anims},spec:t.spec,understood:t.understood,stage:t.stage,created:new Date(t.created).toISOString(),steps:t.steps.map(s=>({id:s.id,agent:AGENTS[s.a],status:s.status,tool:s.tool,queued:new Date(s.q).toISOString(),started:s.s?new Date(s.s).toISOString():null,ended:s.e?new Date(s.e).toISOString():null,input:s.args,output:s.out,error:s.error})),messages:t.log.map(m=>({time:new Date(m.t).toISOString(),from:AGENTS[m.a],to:AGENTS[m.to],step:m.step,text:m.th,text_en:en(m.th)})),customer:t.feedback})

// Steps that were running when the program closed start again
for(const t of db.tasks){const s=t.steps.at(-1);if(s?.status==='running'){s.status='queued';s.s=0}t.busy=false
 if(s?.status==='queued'&&isPhoto(t)&&!t.test&&!t.views&&['shape','reference','mesh','uv','qa'].includes(s.key)){s.status='cancelled';t.ver++;queue(t,'concept')}} // a picture task caught in the middle of the update starts again from the customer's picture
function start(){setImmediate(pump);setInterval(pump,1000).unref()}
module.exports={line,SHAPE,estimate,db,find,create,action,qaTest,view,trace,stats,place,seen,online,start,save,current,AGENTS,SHORT,STAGE,WAITING,ENDED,ANIMS,RIGS,BLENDER,DATA,dirOf,fields}
