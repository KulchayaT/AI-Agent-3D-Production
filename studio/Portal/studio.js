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
 shape:[3,'02',9,'Shape','ปั้นรูปทรงและสีจากภาพตัวอย่าง',false,900],
 mesh:[3,'04',36,'Mesh','ขึ้นรูป Quad Mesh',true,240],uv:[4,'05',52,'UV','คลี่ UV และอบ Texture',true,420],qa:[4,'06',62,'QA','วัดค่า UV จากไฟล์จริงและตัดสินด้วย ML กับเกณฑ์',true,180],rig:[5,'07',72,'Rig','สร้างกระดูกและผูกน้ำหนัก',true,240],anim:[5,'08',80,'Animation','สร้างท่าเคลื่อนไหว',true,240],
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
const fmt=n=>Number(n).toLocaleString('en-US')

function chat(t,a,to,th,step){t.log.push({a,to,th,t:Date.now(),stage:t.stage,step:step||null});if(t.log.length>250)t.log.splice(0,t.log.length-250);save()}
function enter(t,key){t.stage=key;t.at=Date.now();if(!WORK[key])t.paused=false;if(STAGE[key][2])t.p=STAGE[key][2];save()}
/** Put a task in an agent's queue. The step ID is the audit trail: task / number-name-run. */
function queue(t,key,args={}){
 const run=t.steps.filter(s=>s.key===key).length+1,s={id:`${t.id}/${STAGE[key][1]}-${key.toUpperCase()}-r${run}`,key,a:STAGE[key][0],status:'queued',q:Date.now(),s:0,e:0,tool:STAGE[key][5]?'Blender '+(BLENDER?.match(/Blender (\d[\d.]*)/)?.[1]||''):key==='shape'?'TripoSG (GPU)':key==='brief'?isPhoto(t)?'พจนานุกรม':'พจนานุกรม + Ollama '+brief.MODEL:'Node.js',args,out:null,error:null,tries:0}
 t.steps.push(s);enter(t,key);setImmediate(pump);return s
}
const current=t=>{const s=t.steps.at(-1);return s&&['queued','running'].includes(s.status)?s:null}
const queued=()=>db.tasks.filter(t=>!t.paused).map(t=>[t,current(t)]).filter(([,s])=>s?.status==='queued').sort((a,b)=>a[1].q-b[1].q)
function pump(){
 for(const[t,s]of queued()){
  const live=[...running.values()];if(live.filter(x=>x.s.a===s.a).length>=CAPACITY||STAGE[s.key][5]&&live.filter(x=>STAGE[x.s.key][5]).length>=BLENDERS||s.key==='shape'&&live.some(x=>x.s.key==='shape'))continue // one graphics card, one shape at a time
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
/** The picture becomes a shape on the graphics card. Nothing is sent out of this computer. */
async function shape(t,s){if(!SHAPE)throw Error('ไม่พบชุด Image-to-3D ใน '+LAB);brief.cpu(true);try{await brief.unload();return await program(t,s,{lab:LAB,dir:dirOf(t).replace(/\\/g,'/'),image:t.ref,seed:t.seed},path.join(LAB,'env/python.exe'),f=>[path.join(__dirname,'worker','shape.py'),f],'TripoSG')}finally{brief.cpu(false)}}
function program(t,s,input,exe,argv,label){
 const dir=dirOf(t),name=s.id.split('/')[1],file=path.join(dir,'steps',name+'.json'),limit=STAGE[s.key][6]*(isPhoto(t)&&['mesh','concept'].includes(s.key)?3:(t.b.quads||0)>20000?2:1);fs.mkdirSync(path.dirname(file),{recursive:true});fs.writeFileSync(file,JSON.stringify(input,null,1))
 return new Promise((ok,no)=>{
  const p=spawn(exe,argv(file),{windowsHide:true,env:{...process.env,PYTHONIOENCODING:'utf-8',...(label==='TripoSG'?{PYTHONNOUSERSITE:'1',HF_HUB_OFFLINE:'1'}:{})}});let log='',late=false
  const timer=setTimeout(()=>{late=true;p.kill()},limit*1000);for(const o of[p.stdout,p.stderr]){o.setEncoding('utf8');o.on('data',d=>{log+=d;if(log.length>4e5)log=log.slice(-2e5)})}
  p.on('error',e=>{clearTimeout(timer);no(e)});p.on('close',code=>{clearTimeout(timer);fs.writeFile(path.join(dir,'steps',name+'.log'),log,()=>{})
   const line=log.split(/\r?\n/).filter(x=>x.startsWith('A3PS_RESULT ')).at(-1);if(late)return no(Error('เกินเวลา '+limit+' วินาที'));if(!line)return no(Error(label+' ปิดก่อนส่งผล (code '+code+')'))
   const r=JSON.parse(line.slice(12));r.ok?ok(r.data):no(Error(r.error))})
 })
}
const platformBudget=b=>Math.round((b.platform==='Mobile'?20000:50000)*({hero_character:1,npc_character:.6,prop:.4}[b.asset_role]))
const budget=t=>t.b.quads?Math.round(t.b.quads*2.2):platformBudget(t.b),texture=t=>t.b.platform==='Mobile'?1024:2048
/** How many quads a brief needs, before anything is built. The numbers come from measured test models; the real shape is measured again before approval. */
const QUADS={person:[100,100000],prop:[5,5000]},KIT_MIN={person:6500,prop:4500},KIT_MIN_MOBILE={person:5500,prop:3500} // a kit model has many separate parts, and fewer quads than this cannot pass the UV check
function estimate(b){
 const prop=b.asset_role==='prop',who=prop?'prop':'person',photo=b.source==='photo',r=brief.read(String(b.prompt||'').slice(0,1500),b.asset_role),animal=!prop&&r.src.species&&!['human','elf','robot'].includes(r.out.species),max=QUADS[who][1],min=photo?QUADS[who][0]:(b.platform==='Mobile'?KIT_MIN_MOBILE:KIT_MIN)[who],plat=platformBudget(b)/2
 const want=photo?prop?900:(animal?2000:4500)*(b.asset_role==='npc_character'?.8:1):prop?5000:9000,recommend=Math.max(min,Math.min(max,Math.round(Math.min(want,plat*.9)/100)*100)),n=Number(b.quads)||recommend
 const level=n<recommend*.25?'very_low':n<recommend*.6?'low':n>plat?'high':'ok'
 const why={very_low:prop?'ส่วนบาง เช่น หู ด้าม หรือขา จะหายไป และอาจเหลือเป็นทรงกล่องที่มีภาพแปะอยู่':'แขน ขา หู หรือใบหน้ามีโอกาสหายหรือเสียรูป',low:prop?'ขอบและส่วนบางจะบิ่นหรือเป็นเหลี่ยม':'มือ ผม หู และขอบเสื้อจะเป็นเหลี่ยมหรือแหว่ง',high:`เกินงบของ ${b.platform} สำหรับงานประเภทนี้ ซึ่งอยู่ที่ราว ${fmt(plat)} Quad เกมอาจช้าลงและใช้เวลาผลิตนานขึ้น`,ok:''}[level]
 return {min,max,recommend,limit:plat,quads:n,level,why,basis:photo?(prop?'สิ่งของ':animal?'สัตว์':'คน')+'ที่ปั้นตามภาพ':prop?'สิ่งของจากชิ้นส่วน':'ตัวละครจากชิ้นส่วน'}
}
const glb=t=>path.join(dirOf(t),'model.glb'),last=(t,k)=>t.steps.findLast(s=>s.key===k&&s.status==='done')?.out
function modelReady(t){if(!t.test){t.model=(t.model||0)+1;t.made=Date.now()}}

const WORK={
 async brief(t,s){if(isPhoto(t))return brief.photo(t.b.prompt,t.b.asset_role);if(t.ref&&!t.palette)try{t.palette=(await blender(t,s,{image:t.ref},'palette')).colors}catch(e){t.palette=[]}return brief.understand(t.b.prompt,{role:t.b.asset_role,palette:t.palette})},
 shape,concept:(t,s)=>blender(t,s,{version:t.ver,advise:isPhoto(t)&&!!t.b.quads&&!t.advice}),
 reference:(t,s)=>blender(t,s,{version:t.ver}),
 mesh:(t,s)=>blender(t,s,{tri_budget:t.b.quads?t.b.quads*2:budget(t),quads:t.b.quads||null,detail:t.spec.kind==='prop'?1.5:1}),
 async uv(t,s){fs.copyFileSync(path.join(dirOf(t),'mesh.blend'),path.join(dirOf(t),'asset.blend'));return blender(t,s,{texture_res:texture(t),attempt:t.attempt,fix:t.fix||[],...(t.test&&(t.test.mode==='review'||t.test.mode==='repair'&&t.attempt===1)&&!t.test.fixed?{fault:'overlap'}:{})})},
 async qa(t,s){const m=await blender(t,s,{texture_res:texture(t)});return {...assess({features:m.features,context:{...t.b,small:isPhoto(t)&&!!t.b.quads},attempt:t.attempt,request_id:s.id}),overlap_cells:m.overlap_cells.slice(0,900)}},
 rig:(t,s)=>blender(t,s,{}),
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
   chat(t,0,3,'งานนี้ทำตามภาพตัวอย่างของลูกค้า ฝากปั้นรูปทรงจากภาพก่อน',s.id);if(r.asked.length)chat(t,0,3,`ข้อความ “${r.asked.join(', ')}” ไม่เปลี่ยนภาพ ทีมทำตามที่เห็นในภาพเท่านั้น`,s.id);queue(t,'shape');return}
  t.understood=r.spec?brief.describe(r.spec,r.src):[]
  if(r.need){t.need=r;enter(t,'info');chat(t,0,0,r.need==='cannot'?`ทีมยังสร้าง “${r.cannot.join(', ')}” ไม่ได้ ขอให้ลูกค้าเลือกจากรายการที่ทำได้`:'อ่านบรีฟแล้วยังไม่รู้ว่าต้องสร้างอะไร ขอรายละเอียดเพิ่มจากลูกค้า',s.id);return}
  t.spec=r.spec;t.need=null;t.cannot=r.cannot;t.title=brief.title(r.spec)
  if(r.spec.kind==='prop'&&t.rig!=='none'){t.rig='none';t.anims=[];chat(t,0,5,'งานนี้เป็นสิ่งของ จึงข้าม Rig และ Animation',s.id)}
  const n=k=>t.understood.filter(x=>x.from===k).length;chat(t,0,1,`บรีฟนี้คือ ${t.title} สไตล์ ${t.style} อ่านจากข้อความได้ ${n('rule')} จุด${n('llm')?` โมเดลภาษาเสริม ${n('llm')} จุด`:''}${n('image')?` ใช้สีจากรูป ${n('image')} จุด`:''} ฝากทำภาพ 3 มุมด้วย`,s.id)
  if(r.cannot.length)chat(t,0,1,`ส่วน “${r.cannot.join(', ')}” ทีมยังทำไม่ได้ ข้ามส่วนนี้ไปก่อน`,s.id)
  t.ver++;queue(t,'concept')
 },
 shape(t,r,s){t.shape=r;chat(t,3,1,`ปั้นรูปทรงจากภาพเสร็จใน ${r.seconds} วินาที ${fmt(r.tris)} สามเหลี่ยม เงาตรงกับภาพ ${Math.round(100*r.view.iou)}% ภาพเห็นผิวโมเดล ${Math.round(r.seen_pct)}% ส่วนที่เหลือทีมเติมสีให้`,s.id);t.ver++;queue(t,'concept')},
 concept(t,r,s){if(r.recommend){t.advice=Math.min(r.recommend,QUADS[t.b.asset_role==='prop'?'prop':'person'][1]);if(t.b.quads<t.advice*.75)chat(t,3,0,`วัดจากรูปทรงจริง ควรใช้ราว ${fmt(t.advice)} Quad แต่ลูกค้าเลือก ${fmt(t.b.quads)} Quad`,s.id)}t.concept={ver:t.ver,images:r.images};enter(t,'approval');chat(t,1,0,`เรนเดอร์ภาพหน้า ข้าง หลัง เวอร์ชัน ${t.ver} เสร็จใน ${r.seconds} วินาที ส่งให้ลูกค้าอนุมัติแล้ว`,s.id)},
 reference(t,r,s){if(!r.ok)return toReview(t,`ภาพ 3 มุมไม่ตรงกัน ความสูงต่าง ${r.height_diff_pct}% เงาหน้ากับหลังตรงกัน ${r.front_back_match_pct}%`);chat(t,2,3,`ภาพ 3 มุมตรงกัน ความสูงต่าง ${r.height_diff_pct}% เงาหน้ากับหลังตรงกัน ${r.front_back_match_pct}% ${t.b.quads?`ลูกค้าเลือก ${fmt(t.b.quads)} Quad`:`ตั้งงบไว้ ${fmt(budget(t))} สามเหลี่ยม`}`,s.id);queue(t,'mesh')},
 mesh(t,r,s){fs.copyFileSync(path.join(dirOf(t),'asset.blend'),path.join(dirOf(t),'mesh.blend'));t.materials=r.materials;t.mesh=r;modelReady(t);t.attempt=1;t.fix=[];chat(t,3,4,t.b.quads?`Mesh ได้ ${fmt(r.faces)} Quad จากที่เลือก ${fmt(t.b.quads)} สูง ${r.height_cm} ซม.${r.gap_pct!=null?` ต่างจากรูปทรงจริงไม่เกิน ${r.gap_pct}% ของขนาด`:''} ส่งต่อทำ UV`:`Mesh ${r.parts} ชิ้น ${fmt(r.tris)} สามเหลี่ยม (${Math.round(100*r.tris/r.budget)}% ของงบ) สูง ${r.height_cm} ซม. ${r.materials.length} Material ส่งต่อทำ UV`,s.id);queue(t,'uv')},
 uv(t,r,s){modelReady(t);t.uv=r;t.uvReady=true;t.maps=r.maps||null;chat(t,4,4,`คลี่ UV รอบ ${t.attempt} และอบ Texture PBR 6 แผ่น ${r.texture_res}px เสร็จใน ${r.seconds} วินาที${r.extra_cuts.length?` ตัดตะเข็บเพิ่ม ${r.extra_cuts.length} ชิ้น`:''} เข้าตรวจ QA`,s.id);queue(t,'qa')},
 qa(t,q,s){
  t.qa=q;t.history.push(q);const bad=q.issues.map(x=>x.name+' '+x.value).join(', '),pass=q.verdict==='PASS'&&q.status==='ok'
  if(pass){
   if(t.test){enter(t,'tested');chat(t,4,0,`ทดสอบ QA จบ: ผ่านในรอบ ${t.attempt} คะแนน ${q.readiness_score}/100`,s.id);return}
   const n=t.rig!=='none'?'rig':'import';chat(t,4,STAGE[n][0],`QA ผ่านรอบ ${t.attempt} คะแนน ${q.readiness_score}/100 Overlap ${q.metrics[0].value}% Coverage ${q.metrics[5].value}`,s.id);return queue(t,n)}
  if(t.attempt>=3)return toReview(t,`QA ไม่ผ่านครบ 3 รอบ ${bad||'ML ให้โอกาสไม่ผ่าน '+Math.round(q.fail_probability*100)+'%'}`)
  const can=['uv_coverage','texel_density_cv','uv_stretch','islands_per_1k_tris'],near=q.metrics.filter(m=>can.includes(m.feature)).sort((a,b)=>b.ratio-a.ratio)
  t.fix=[...new Set([...(t.fix||[]),...(q.issues.length?q.issues.map(x=>x.feature):near.slice(0,1).map(x=>x.feature))])];t.attempt++
  chat(t,4,4,`QA ไม่ผ่าน: ${bad||'ค่าใกล้เกณฑ์เกินไป '+near[0].name+' '+near[0].value} แก้ UV รอบ ${t.attempt} จาก 3`,s.id);queue(t,'uv')
 },
 rig(t,r,s){modelReady(t);t.rigInfo=r;const n=t.anims.length?'anim':'import';chat(t,5,STAGE[n][0],`Rig แบบ ${RIGS[r.target]} ${r.bones} กระดูก ผูกน้ำหนักครบ ${fmt(r.weighted_vertices)}/${fmt(r.vertices)} จุด ท่าตั้งต้น ${r.pose}-pose`,s.id);queue(t,n)},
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
 const img=b.image?/^data:image\/(png|jpeg|webp);base64,([A-Za-z0-9+/=]+)$/.exec(b.image):null;if(b.image&&!img)bad('รูปไม่ถูกต้อง')
 const photo=b.source==='photo';if(photo&&!img)bad('แนบภาพตัวอย่างก่อน จึงจะปั้นตามภาพได้');if(photo&&!SHAPE)bad('เครื่องนี้ยังไม่ได้ติดตั้งชุด Image-to-3D เลือก “ใช้เฉพาะสี” แทนได้')
 const q=b.quads;if(q!=null){const e=estimate(b);if(!Number.isInteger(q)||q<e.min||q>e.max)bad(`จำนวน Quad ของงานนี้ต้องอยู่ระหว่าง ${fmt(e.min)} ถึง ${fmt(e.max)}`)}
 const t={id:newId(),client,source:photo?'photo':'parts',seed:42,b:{prompt:b.prompt.trim(),platform:b.platform,asset_role:b.asset_role,fps:b.fps,...(q?{quads:q}:{})},style:photo?PHOTO:b.style,rig:photo?'none':b.rig,anims:photo||b.rig==='none'?[]:[...new Set(b.anims)],created:Date.now(),p:0,ver:0,revs:0,attempt:1,fix:[],steps:[],log:[],history:[],feedback:[],understood:[],title:'',test:null}
 fs.mkdirSync(dirOf(t),{recursive:true});if(img){t.ref='reference.'+(img[1]==='jpeg'?'jpg':img[1]);fs.writeFileSync(path.join(dirOf(t),t.ref),Buffer.from(img[2],'base64'))}
 db.tasks.unshift(t);db.focus=t.id;queue(t,'brief');return t
}
/** QA tests run on a copy with its own ID, so the customer's files never change. */
function qaTest(src,mode){
 if(!['pass','repair','review'].includes(mode))throw Error('ไม่รู้จักแบบทดสอบ')
 if(src.test)src=find(src.test.of)||src
 if(!fs.existsSync(path.join(dirOf(src),'mesh.blend')))throw Error('งานนี้ยังไม่มี Mesh ให้ทดสอบ')
 const n=db.tasks.filter(x=>x.test?.of===src.id).length+1,t={...structuredClone({b:src.b,source:src.source||'parts',style:src.style,rig:src.rig,spec:src.spec,title:src.title,materials:src.materials,mesh:src.mesh}),id:src.id+'-T'+n,client:null,anims:[],created:Date.now(),p:0,ver:src.ver,revs:0,attempt:1,fix:[],steps:[],log:[],history:[],feedback:[],understood:[],test:{of:src.id,mode}}
 fs.mkdirSync(dirOf(t),{recursive:true});fs.copyFileSync(path.join(dirOf(src),'mesh.blend'),path.join(dirOf(t),'mesh.blend'));if(isPhoto(src))for(const f of['shape.npz','shape_ref.png'])fs.copyFileSync(path.join(dirOf(src),f),path.join(dirOf(t),f));db.tasks.unshift(t);db.focus=t.id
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
 const reset=()=>Object.assign(t,{qa:null,fix:[],attempt:1,model:0,uvReady:false,maps:null,materials:null,checks:null,profile:null,clips:null,rigInfo:null}),a=b.action,note=String(b.note||'').trim().slice(0,600),on=(...k)=>k.includes(t.stage),no=()=>{throw Error('สถานะงานเปลี่ยนแล้ว ลองใหม่อีกครั้ง')}
 const keep=()=>t.feedback.push({action:a,note,step:t.steps.at(-1)?.id||t.id,t:Date.now()})
 if(a==='focus'){db.focus=t.id;save();return t}
 if(a==='pause'){if(on(...WAITING,...ENDED))no();t.paused=!t.paused;keep();save();pump();return t}
 if(a==='help'){if(on('review',...ENDED)||current(t)?.status==='running')throw Error(on('review',...ENDED)?'งานนี้ขอความช่วยเหลือไม่ได้':'กำลังทำขั้นตอนนี้อยู่ รอให้จบก่อนแล้วลองใหม่');const s=current(t);if(s){s.status='cancelled';s.e=Date.now()}keep();toReview(t,'ลูกค้าขอให้ทีมงานช่วยตรวจ');return t}
 if(a==='approve'){if(!on('approval'))no();keep();chat(t,0,2,'ลูกค้าอนุมัติภาพแนวคิดแล้ว เริ่มงาน 3D ได้');queue(t,'reference');return t}
 if(a==='quads'){const n=Number(note),e=estimate({...t.b,source:t.source,quads:n});if(!on('approval')||!t.b.quads)no();if(!Number.isInteger(n)||n<e.min||n>e.max)throw Error(`จำนวน Quad ของงานนี้ต้องอยู่ระหว่าง ${fmt(e.min)} ถึง ${fmt(e.max)}`);keep();t.b.quads=n;t.at=Date.now();chat(t,0,3,`ลูกค้าเปลี่ยนเป็น ${fmt(n)} Quad`);return t}
 if(a==='accept'){if(!on('delivery'))no();keep();enter(t,'complete');chat(t,0,0,'ลูกค้าตรวจรับงานเรียบร้อย');return t}
 if(a==='rate'){if(!on('complete')||![1,2,3,4,5].includes(+note))no();keep();save();return t}
 if(a==='wrong_pass'){if(!on('delivery'))no();keep();toReview(t,'ลูกค้าทักท้วงผล QA');return t}
 if(a==='brief'){if(!on('info')||!note)no();keep();t.b.prompt=note;queue(t,'brief');return t}
 if(a==='revise'){
  if(!on('approval','delivery'))no();if(!note)throw Error('ระบุสิ่งที่ต้องการแก้ก่อนส่ง');if(t.busy)throw Error('กำลังอ่านคำขอก่อนหน้า')
  if(isPhoto(t)){ // the picture decides everything, so the only change is another attempt at the shape
   if(!/ปั้นใหม่|ทำใหม่|ลองใหม่|อีก(?:แบบ|ครั้ง|รอบ|ที)|ไม่เหมือน|ไม่ตรง|\b(?:again|retry|another|redo)\b/i.test(note)){const why='งานนี้ทำตามภาพ ทีมยังแก้สีหรือเพิ่มเสื้อผ้าจากข้อความไม่ได้ ถ้าอยากได้รูปทรงอีกแบบจากภาพเดิมให้พิมพ์ “ปั้นใหม่” ถ้าอยากเปลี่ยนสีหรือชุด ให้สร้างงานใหม่ด้วยภาพที่แก้แล้ว งานยังไม่เริ่มแก้และไม่นับรอบ';t.feedback.push({action:a,note,refused:why,step:t.steps.at(-1)?.id||t.id,t:Date.now()});save();throw Error(why)}
   keep();if(++t.revs>3){toReview(t,'ขอแก้ไขเกิน 3 รอบ');return t}
   t.seed=42+t.revs*101;reset();t.shape=null;t.advice=null;chat(t,0,3,`ลูกค้าขอแก้รอบ ${t.revs}: ปั้นรูปทรงจากภาพเดิมอีกแบบ`);queue(t,'shape');return t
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
 if(a==='waive'){if(!on('review')||t.returnTo!=='qa'||t.test)throw Error('ใช้ได้เมื่องานลูกค้าหยุดที่ QA');keep();chat(t,6,5,'TA ตรวจแล้วรับผลนี้ได้ บันทึกเป็นการตัดสินโดยคน');t.waived=true;queue(t,t.rig!=='none'?'rig':'import');return t}
 if(a==='resume'){if(!on('review'))no();if(t.returnTo==='qa')throw Error('งานนี้หยุดที่ QA ให้เลือกแก้ UV หรือรับผลแทน');keep();t.retryFrom=Date.now();const k=t.returnTo;chat(t,6,0,'TA ตรวจแล้ว ส่งงานกลับเข้าสายการผลิต');WORK[k]?queue(t,k):enter(t,k);return t}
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
function view(t){const{client,spec,fix,palette,busy,...v}=t;return {...v,label:STAGE[t.stage][3],line:STAGE[t.stage][4],agent:STAGE[t.stage][0],rigName:RIGS[t.rig],animNames:t.anims.map(a=>ANIMS[a]),files:files(t),place:place(t),catalog:t.need?brief.catalog:undefined,steps:t.steps.map(({args,out,...s})=>({...s,seconds:s.e&&s.s?+((s.e-s.s)/1000).toFixed(1):null}))}}
const trace=t=>({task:t.id,test_of:t.test?.of||null,prompt:t.b.prompt,settings:{...t.b,prompt:undefined,style:t.style,rig:t.rig,animations:t.anims},spec:t.spec,understood:t.understood,stage:t.stage,created:new Date(t.created).toISOString(),steps:t.steps.map(s=>({id:s.id,agent:AGENTS[s.a],status:s.status,tool:s.tool,queued:new Date(s.q).toISOString(),started:s.s?new Date(s.s).toISOString():null,ended:s.e?new Date(s.e).toISOString():null,input:s.args,output:s.out,error:s.error})),messages:t.log.map(m=>({time:new Date(m.t).toISOString(),from:AGENTS[m.a],to:AGENTS[m.to],step:m.step,text:m.th,text_en:en(m.th)})),customer:t.feedback})

// Steps that were running when the program closed start again
for(const t of db.tasks){const s=t.steps.at(-1);if(s?.status==='running'){s.status='queued';s.s=0}t.busy=false}
function start(){setImmediate(pump);setInterval(pump,1000).unref()}
module.exports={SHAPE,estimate,db,find,create,action,qaTest,view,trace,stats,place,seen,online,start,save,current,AGENTS,SHORT,STAGE,WAITING,ENDED,ANIMS,RIGS,BLENDER,DATA,dirOf,fields}
