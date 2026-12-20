const http=require('node:http'),fs=require('node:fs'),path=require('node:path')
const {assess}=require('./qa'),brief=require('./brief'),S=require('./studio'),{en,thai}=require('./lang')
const port=Number(process.env.A3PS_PORT||8532),base='127.0.0.1:'+port,dir=path.join(__dirname,'public'),uid=()=>require('node:crypto').randomUUID().slice(0,8)
// Jobs from the earlier scripted demo are listed, never changed
let legacy=[];try{legacy=JSON.parse(fs.readFileSync(path.join(__dirname,'jobs.json'),'utf8')).jobs.map(j=>({id:j.id,prompt:j.b.prompt.slice(0,90),label:j.state,created:j.created,legacy:true}))}catch{}
const mime={'.html':'text/html; charset=utf-8','.js':'text/javascript; charset=utf-8','.css':'text/css','.png':'image/png','.jpg':'image/jpeg','.webp':'image/webp','.glb':'model/gltf-binary','.svg':'image/svg+xml','.fbx':'application/octet-stream','.zip':'application/zip'}
const row=t=>({id:t.id,title:t.title||t.b.prompt.slice(0,60),prompt:t.b.prompt.slice(0,90),label:S.STAGE[t.stage][3],p:t.p,created:t.created})

// Word ends are marked with zero-width spaces for the Unreal text wrapper
const soft=s=>en(s).replace(/ /g,' \u200b')
/** Everything the Unreal monitor draws, in flat fields that are easy to read in C++. */
function monitor(){
 const st=S.stats(),x=S.find(S.db.focus)||S.db.tasks[0],ended=t=>S.ENDED.includes(t.stage)
 // in production first (queue order), then work for a person, then the rest from newest to oldest
 const rank=t=>S.current(t)?0:t.stage==='review'?1:2,shown=[...S.db.tasks].sort((a,b)=>rank(a)-rank(b)||(rank(a)?b.created-a.created:a.created-b.created)).slice(0,40);if(x&&!shown.includes(x))shown.push(x)
 const task=t=>{const s=S.current(t),p=S.place(t);return {id:t.id,title:soft((t.test?'QA test: ':'')+(t.spec?brief.titleEn(t.spec):'New brief')),stage:S.STAGE[t.stage][3],agent:S.STAGE[t.stage][0],state:t.paused?'paused':s?s.status:ended(t)?'done':t.stage==='review'?'review':'customer',percent:t.p,pos:p.pos,ahead:p.ahead||0,seconds:Math.round((Date.now()-(s?.s||t.at))/1000),test:!!t.test}}
 const steps=(x?.steps||[]).slice(-14).map(s=>({id:s.id.split('/')[1],agent:s.a,status:s.status,seconds:s.s?Math.round(((s.e||Date.now())-s.s)/1000):0,note:en(s.error)})),q=x?.qa,held=x?.stage==='review'
 return {online:st.online,working:st.working,waiting:st.waiting,capacity:st.capacity,id:x?.id||'',sel:x?task(x):null,why:held?soft(x.why):'',can:{repair:held&&x.returnTo==='qa',waive:held&&x.returnTo==='qa'&&!x.test,resume:held&&x.returnTo!=='qa',pause:!!x&&!!S.current(x),test:!!x&&!!x.mesh},
  tasks:shown.map(task),agents:st.agents,steps,log:(x?.log||[]).slice(-40).map(m=>({a:m.a,to:m.to,text:soft(m.th),step:m.step?.split('/')[1]||''})),
  qa:q?{verdict:q.status==='ok'?q.verdict:'REVIEW',score:q.readiness_score,attempt:q.attempt,test:x.test?.mode||'',metrics:q.metrics.slice(0,6).map(m=>({name:en(m.name),value:m.value,op:m.op,limit:m.limit,ok:m.ok}))}:null}
}
http.createServer(async(req,res)=>{
 res.setHeader('Cache-Control','no-store');res.setHeader('X-Content-Type-Options','nosniff')
 const send=(o,status=200)=>{res.writeHead(status,{'Content-Type':'application/json; charset=utf-8'});res.end(JSON.stringify(o))}
 const file=(f,dl)=>{const b=fs.readFileSync(f);res.writeHead(200,{'Content-Type':mime[path.extname(f)],'Content-Length':b.length,...(dl?{'Content-Disposition':`attachment; filename="${dl}"`}:{})});res.end(b)}
 try{
  if(![base,'localhost:'+port].includes(req.headers.host)||req.headers.origin&&!['http://'+base,'http://localhost:'+port].includes(req.headers.origin))return send({error:'Local only'},403)
  const u=new URL(req.url,'http://'+base),r=u.pathname,post=req.method==='POST';if(!post&&req.method!=='GET')return send({},405)
  let b={};if(post){
   const beacon=r==='/api/v1/leave';if(!beacon&&!req.headers['content-type']?.startsWith('application/json'))return send({},415)
   let buf='',len=0;req.setEncoding('utf8');for await(const v of req){len+=v.length;if(len>27000000)return send({error:'ไฟล์ใหญ่เกินไป'},413);buf+=v}
   if(beacon){S.online.delete(buf);return send({})}
   b=JSON.parse(buf)
  }
  const id=String(b.id||r.split('/').at(-1)),t=S.find(id)
  if(r==='/api/v1/health')return send({status:'ok',app:'A3PS',demo:true,version:7,blender:!!S.BLENDER,image3d:S.SHAPE,llm:await brief.llmReady(),model:brief.MODEL})
  if(r==='/api/v1/assets/assess'&&post)return send(assess({request_id:uid(),...b}))
  if(r==='/api/v1/presence'&&post){S.seen(b.client);const st=S.stats(),mine=S.db.tasks.filter(x=>x.client===b.client&&S.current(x)).map(x=>({id:x.id,...S.place(x)}));return send({online:st.online,working:st.working,waiting:st.waiting,agents:st.agents.map(a=>({running:a.running.length,queued:a.queued.length})),mine})}
  if(r==='/api/v1/estimate'&&post){if(!['PC','Mobile','Console'].includes(b.platform)||!['npc_character','hero_character','prop'].includes(b.asset_role))return send({error:'กรุณาตรวจแพลตฟอร์มและประเภทงาน'},400);return send(S.estimate(b))}
  if(r==='/api/v1/jobs'){if(post){S.seen(b.client);return send(S.view(S.create(b,String(b.client||''))),202)}const c=u.searchParams.get('client');return send([...S.db.tasks.filter(x=>!x.test&&x.client===c).map(row),...legacy])}
  if(r==='/api/v1/feedback'&&post){if(!t)return send({error:'ไม่พบงาน'},404);return send(S.view(await S.action(t,b)),201)}
  if(r.startsWith('/api/v1/trace/')&&!post){if(!t)return send({error:'ไม่พบงาน'},404);res.setHeader('Content-Disposition',`attachment; filename="${t.id}-trace.json"`);return send(S.trace(t))}
  if((r.startsWith('/api/v1/status/')||r.startsWith('/api/v1/jobs/'))&&!post)return t?send(S.view(t)):send({error:'ไม่พบงาน'},404)
  if(r==='/monitor')return send(monitor())
  if(r==='/control'&&post){
   if(b.action==='next'){const l=S.db.tasks.filter(x=>!S.ENDED.includes(x.stage)),a=l.length?l:S.db.tasks;if(a.length)S.db.focus=a[(a.findIndex(x=>x.id===S.db.focus)+1)%a.length].id;S.save();return send({ok:true})}
   if(!t)throw Error('ไม่พบงาน');if(b.action==='qatest'){const n=S.qaTest(t,b.mode);return send({ok:true,id:n.id,message:soft('เริ่มทดสอบบนสำเนา '+n.id)})}
   await S.action(t,b,true);return send({ok:true,message:en('ส่งคำสั่งแล้ว')})
  }
  const m=/^\/files\/(A3-\d{4,}-[0-9A-F]{4}(?:-T\d+)?)\/(concept_\d+_(?:front|side|back)\.png|model\.glb|model\.fbx|T_(?:BaseColor|Metallic|Roughness|Occlusion|Normal|Specular)\.png|textures\.zip|reference(?:_side|_back)?\.(?:png|jpg|webp))$/.exec(r)
  if(m&&!post){const x=S.find(m[1]),f=x&&path.join(S.dirOf(x),m[2]),dl=u.searchParams.has('dl');if(!x||!fs.existsSync(f)||(dl||['model.fbx','textures.zip'].includes(m[2]))&&!['delivery','complete'].includes(x.stage))return send({error:'ยังไม่มีไฟล์นี้'},404);return file(f,dl?m[1]+'_'+m[2]:'')}
  const p=r==='/'?'index.html':r.slice(1);if(!post&&/^[A-Za-z0-9_.\/-]+$/.test(p)&&!p.includes('..')&&mime[path.extname(p)]&&fs.existsSync(path.join(dir,p)))return file(path.join(dir,p))
  send({error:'Not found'},404)
 }catch(e){if(!res.headersSent)send({error:req.url==='/control'?en(e.message):e.message},400)}
}).listen(port,'127.0.0.1',()=>{S.start();console.log('A3PS • http://'+base);console.log(S.SHAPE?'Image-to-3D: TripoSG (local graphics card)':'Image-to-3D is not installed. Pictures give colours only.');console.log(S.BLENDER?'Blender: '+S.BLENDER:'Blender 5 was not found. Models cannot be built.');brief.llmReady().then(ok=>console.log(ok?'Language model: '+brief.MODEL+' (Ollama, local)':'Ollama is offline. The built-in dictionary reads the briefs.'))})
