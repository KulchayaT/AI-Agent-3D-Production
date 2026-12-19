const $=s=>document.querySelector(s),esc=s=>String(s??'').replace(/[&<>"']/g,c=>'&#'+c.charCodeAt(0)+';')
const icons={cube:'M3 7 12 2 21 7v10l-9 5-9-5zM3 7l9 5 9-5M12 12v10',folder:'M2 6a2 2 0 012-2h5l3 3h8a2 2 0 012 2v9a2 2 0 01-2 2H4a2 2 0 01-2-2z',rotate:'M4 11c-6 6 6 10 14 6 6-3 1-8-8-8m3-4-4 4 4 4',wire:'M12 2 2 9l4 10 6 3 6-3 4-10zM2 9l10 13L22 9H2l10-7 6 17H6l6-17',home:'M3 9V3h6M15 3h6v6M21 15v6h-6M9 21H3v-6M9 12a3 3 0 106 0 3 3 0 10-6 0',mouse:'M5 10a7 7 0 0114 0v4a7 7 0 01-14 0zM12 6v5',spark:'M10 3q0 9-8 10 8 0 8 9 0-9 9-9-9-1-9-10M19 2v6m-3-3h6',pic:'M3 4h18v16H3zM3 17l6-6 5 5 3-3 4 4M14 9h1',arrow:'M4 12h16m-6-6 6 6-6 6',bone:'M8 16 16 8M16 8a2.5 2.5 0 113.500-3 2.500 2.500 0 11-1 4.500M8 16a2.500 2.500 0 11-3.500 3 2.500 2.500 0 111-4.500'}
const icon=n=>'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round"><path d="'+icons[n]+'"/></svg>'
document.querySelectorAll('[data-i]').forEach(el=>el.innerHTML=icon(el.dataset.i))
const names=['Project Manager','2D Art Director','3D Modeler A','3D Modeler B','3D Modeler C','3D Modeler D','Technical Artist A','Technical Artist B'],roles=['อ่านบรีฟและส่งมอบ','เรนเดอร์ภาพ 3 มุม','ตรวจภาพอ้างอิง','ขึ้นรูป Quad Mesh','UV, Texture และ QA','Rig และ Animation','ส่งออกและตรวจไฟล์','วัดงบประสิทธิภาพ'],faces=['MG','CA','ModelerA','ModelerB','ModelerC','ModelerD','TAA','TAB']
const STYLES=[['Chibi','หัวโต ตัวเล็ก'],['Stylized','สัดส่วนการ์ตูน'],['Low poly','เหลี่ยมชัด'],['Anime','แสงเงาแบบเซล'],['Voxel','ทรงบล็อก'],['Clay','ดินปั้น'],['Vinyl Toy','ของเล่นเงา'],['Hand-painted','วาดมือ']],slug=s=>s.toLowerCase().replace(' ','-')
const RIGS=[['none','ไม่ทำ Rig'],['unreal','Unreal Engine'],['unity','Unity'],['mixamo','Mixamo']],RIGNOTE={none:'ได้โมเดลนิ่ง ไม่มีกระดูก',unreal:'ชื่อกระดูกแบบ UE Mannequin ท่า A-pose',unity:'ชื่อกระดูกตาม Unity Humanoid ท่า T-pose',mixamo:'ชื่อกระดูก mixamorig: ท่า T-pose'},ANIMS=[['idle','ยืนพัก'],['walk','เดิน'],['run','วิ่ง'],['wave','โบกมือ'],['jump','กระโดด']]
const PBR=[['BaseColor','Base Color','สีพื้นผิวก่อนโดนแสงในฉาก'],['Metallic','Metallic','ขาวคือโลหะ ดำคือไม่ใช่โลหะ'],['Roughness','Roughness','ขาวคือผิวด้าน ดำคือผิวเงา'],['Occlusion','Occlusion','ดำคือซอกที่แสงเข้าไม่ถึง'],['Normal','Normal','รายละเอียดนูนต่ำของผิว เช่น ลายผ้า ลายไม้'],['Specular','Specular','ยิ่งขาวยิ่งสะท้อนแสงมาก']]
let client;try{client=localStorage.a3ps||(localStorage.a3ps=crypto.randomUUID())}catch{client=crypto.randomUUID()}
let j=null,picture='',sig='',timer,live=null,shown='',opt={style:'Chibi',rig:'unreal',anims:['idle','walk']}
const popup=(title,body,wide)=>{$('#modal').className=wide?'wide':'';$('#modal').innerHTML='<div class="title"><h2>'+title+'</h2><button aria-label="ปิด" onclick="this.closest(\'dialog\').close()">✕</button></div>'+body;if(!$('#modal').open)$('#modal').showModal()}
function toast(t){const d=document.querySelector('dialog[open]'),say=d?.querySelector('.say');if(say){say.textContent=t;say.hidden=false;say.scrollIntoView({block:'nearest'});return}$('#toast').textContent=t;if(d)try{$('#toast').popover='manual';$('#toast').hidePopover();$('#toast').showPopover()}catch{}clearTimeout(timer);timer=setTimeout(()=>$('#toast').textContent='',Math.max(4000,t.length*70))}
async function api(url,b,quiet){try{const r=await fetch('/api/v1/'+url,b?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)}:{}),v=await r.json();if(!r.ok){if(!quiet)toast(v.error);return}return v}catch{offline();if(!quiet)toast('เชื่อมต่อเซิร์ฟเวอร์ไม่ได้ เปิด Start A3PS แล้วลองอีกครั้ง')}}
const offline=()=>{live=null;$('#live').className='online off';$('#live').innerHTML='<b></b> ออฟไลน์ • เปิด Start A3PS'}
async function beat(){const v=await api('presence',{client},true);if(!v)return offline();live=v;$('#live').className='online';$('#live').innerHTML=`<span><b></b> ออนไลน์ <strong>${v.online}</strong> คน</span><span>กำลังทำ <strong>${v.working}</strong> งาน</span><span>รอคิว <strong>${v.waiting}</strong> งาน</span>`;roster();nextQueue()}
function nextQueue(){const el=$('#next');if(!el||!live)return;const n=live.working+live.waiting;el.className='queue'+(n?'':' calm');el.innerHTML=`<b>${n+1}</b><div><strong>${n?'ถ้าส่งตอนนี้ คุณจะอยู่คิวที่ '+(n+1):'ไม่มีคิว เริ่มงานได้ทันที'}</strong><p>${n?`มี ${n} งานกำลังผลิตอยู่ก่อนคุณ`:'ทีมว่างทั้ง 8 ตำแหน่ง'}</p></div>`}

// ---------------------------------------------------------------- 3D view
const ready=new Promise(ok=>window.viewer?ok():addEventListener('viewer-ready',ok,{once:true}))
function label(tag,name,info){$('#vtag').textContent=tag;$('#vname').textContent=name;$('#vinfo').textContent=info}
async function model(url,style,tag,name,inspect,maps){
 const key=url+style;label(tag,name,$('#vinfo').textContent);if(key===shown)return;shown=key;await ready;let v;try{v=await viewer.load(url,style)}catch{if(shown===key){shown='';label(tag,name,'เปิดไฟล์โมเดลไม่ได้')}return}if(!v||shown!==key)return
 label(tag,name,Math.round(v.tris).toLocaleString('en-US')+' สามเหลี่ยม · '+v.materials.length+' Material'+(v.bones?' · '+v.bones+' กระดูก':''));$('#matinfo').hidden=true;$('#bone').hidden=!v.bones;$('#inspect').hidden=!inspect
 const c=$('#clips');c.style.visibility='';c.hidden=!v.clips.length;c.innerHTML=v.clips.length?[['','ท่าตั้งต้น'],...v.clips.map(n=>[n,ANIMS.find(a=>'A3PS_'+a[0][0].toUpperCase()+a[0].slice(1)===n)?.[1]||n])].map(([n,t])=>`<button data-clip="${esc(n)}">${t}</button>`).join(''):'';if(v.clips.length)clip(v.clips[0])
 if(inspect){
  if(v.hasUV)viewer.drawUV($('#uvcard canvas'));else{ const g=$('#uvcard canvas').getContext('2d');g.fillStyle='#1b1b20';g.fillRect(0,0,360,360);g.fillStyle='#a4a4af';g.font='20px Segoe UI';g.textAlign='center';g.fillText('รอ Modeler C คลี่ UV',180,185)}
  $('#uvcard').disabled=!v.hasUV;$('#matcount').textContent=v.materials.length+' ลูก';$('#balls').innerHTML=viewer.balls().map((u,i)=>`<button data-mat="${i}" aria-pressed="false" title="แสดง ${esc(v.materials[i].label)} บนโมเดล"><img src="${u}" alt="">${esc(v.materials[i].label)}</button>`).join('')
  const box=$('#pbr');box.innerHTML=PBR.map(([k,t,d])=>`<button data-ch="${k}" aria-pressed="false" disabled title="${d}"><i></i>${t}</button>`).join('');$('#pbrnote').textContent=v.hasUV?'กำลังโหลดแผ่น Texture':'รออบ Texture หลังคลี่ UV'
  if(maps&&v.hasUV){const got=await viewer.maps(maps);if(!got||shown!==key)return;const keys=PBR.map(x=>x[0]),pics=viewer.channelBalls(keys);keys.forEach((k,i)=>{if(!got.includes(k))return;const b=box.children[i];b.disabled=false;b.firstChild.outerHTML=`<img src="${pics[i]}" alt="">`});$('#pbrnote').textContent=got.length<6?'งานนี้ทำก่อนมีแผ่น PBR ครบ จึงมีเฉพาะ '+PBR.filter(x=>got.includes(x[0])).map(x=>x[1]).join(', '):''}
 }
}
function clip(n){viewer.play(n);document.querySelectorAll('#clips button').forEach(b=>b.classList.toggle('sel',b.dataset.clip===n))}
$('#clips').onclick=e=>{const b=e.target.closest('button');if(b)clip(b.dataset.clip)}
function pick(i){
 viewer.show(viewer.picked===i?-1:i);paintMat()
}
function channel(k){viewer.view(viewer.channel===k?'':k);paintMat()}
function whole(){viewer.view('');viewer.show(-1);paintMat()}
/** Buttons, the info bar and the small UV sheet follow what the model shows. */
function paintMat(){
 const i=viewer.picked,ch=PBR.find(x=>x[0]===viewer.channel);document.querySelectorAll('#balls button').forEach((b,n)=>{b.classList.toggle('sel',n===i);b.setAttribute('aria-pressed',n===i)});document.querySelectorAll('#pbr button').forEach(b=>{const on=b.dataset.ch===ch?.[0];b.classList.toggle('sel',on);b.setAttribute('aria-pressed',on)})
 const m=viewer.info.materials[i],box=$('#matinfo'),off=i<0&&!ch;box.hidden=off;$('#clips').style.visibility=off?'':'hidden'
 const sw=m?`<span class="sw">${m.colors.map(c=>`<i style="background:${esc(c)}" title="${esc(c)}"></i>`).join('')}</span>`:'',val=m&&{BaseColor:sw,Metallic:m.metallic.toFixed(2),Roughness:m.roughness.toFixed(2),Specular:m.specular.toFixed(2)}
 if(!off)box.innerHTML=(ch?`<b>${ch[1]}</b>${m?`<span>${esc(m.label)}</span>${val[ch[0]]?(ch[0]==='BaseColor'?sw:`<strong>${val[ch[0]]}</strong>`):''}`:''}<span>${ch[2]}</span>`:`<b>${esc(m.label)}</b><span>Base Color</span>${sw}<span>Metallic ${val.Metallic}</span><span>Roughness ${val.Roughness}</span><span>Specular ${val.Specular}</span><span>${Math.round(m.tris).toLocaleString('en-US')} สามเหลี่ยม</span>`)+'<button onclick="whole()">แสดงโมเดลเต็ม</button>'
 if(viewer.info.hasUV)viewer.drawUV($('#uvcard canvas'),{only:i,channel:viewer.channel})
}
$('#balls').onclick=e=>{const b=e.target.closest('button');if(b)pick(+b.dataset.mat)}
$('#pbr').onclick=e=>{const b=e.target.closest('button');if(b)channel(b.dataset.ch)}
for(const[id,fn]of[['rotate',()=>viewer.rotate()],['wire',()=>viewer.wire()],['bone',()=>viewer.bones()]])$('#'+id).onclick=e=>e.currentTarget.classList.toggle('on',fn())
$('#home').onclick=()=>viewer.reset()

// UV light box: wheel to zoom at the pointer, drag to move
const uv={s:1,x:0,y:0,only:-1,ch:'BaseColor'},big=$('#uvbig')
function uvDraw(){const q=j?.qa,bad=$('#uvbad').checked&&q?.overlap_cells?.length?q.overlap_cells:null;viewer.drawUV(big,{scale:uv.s,x:uv.x,y:uv.y,only:uv.only,channel:uv.ch,lines:$('#uvline').checked,texture:$('#uvtex').checked,overlap:bad})}
function uvFit(){const r=big.getBoundingClientRect(),d=devicePixelRatio||1;big.width=r.width*d;big.height=r.height*d;uv.s=Math.min(big.width,big.height)*.96;uv.x=(big.width-uv.s)/2;uv.y=(big.height-uv.s)/2;uvDraw()}
function uvKeys(){$('#uvkeys').innerHTML=[['-1','ทุก Material',''],...viewer.info.materials.map((m,i)=>[i,m.label,viewer.HUES[i%8]])].map(([i,t,c])=>`<button data-m="${i}" class="${+i===uv.only?'sel':''}">${c?`<i style="background:${c}"></i>`:''}${esc(t)}</button>`).join('')}
const uvMaps=()=>{const have=[...document.querySelectorAll('#pbr button:not(:disabled)')].map(b=>b.dataset.ch);$('#uvmaps').innerHTML=PBR.filter(x=>have.includes(x[0])).map(([k,t,d])=>`<button data-ch="${k}" title="${d}" class="${k===uv.ch?'sel':''}">${t}</button>`).join('')}
$('#uvmaps').onclick=e=>{const b=e.target.closest('button');if(b){uv.ch=b.dataset.ch;$('#uvtex').checked=true;uvMaps();uvDraw()}}
$('#uvcard').onclick=()=>{uv.only=viewer.picked;uv.ch=viewer.channel||'BaseColor';uvMaps();$('#uvovl').hidden=!j?.qa?.overlap_cells?.length;$('#light').showModal();uvKeys();uvFit()}
$('#uvkeys').onclick=e=>{const b=e.target.closest('button');if(b){uv.only=+b.dataset.m;uvKeys();uvDraw()}}
for(const i of['uvtex','uvline','uvbad'])$('#'+i).onchange=uvDraw
$('#uvfit').onclick=uvFit;$('#uvclose').onclick=()=>$('#light').close();addEventListener('resize',()=>{if($('#light').open)uvFit()})
big.addEventListener('wheel',e=>{e.preventDefault();const r=big.getBoundingClientRect(),d=big.width/r.width,mx=(e.clientX-r.left)*d,my=(e.clientY-r.top)*d,k=Math.min(60000,Math.max(200,uv.s*Math.exp(-e.deltaY*.0015)))/uv.s;uv.x=mx-(mx-uv.x)*k;uv.y=my-(my-uv.y)*k;uv.s*=k;uvDraw()},{passive:false})
big.onpointerdown=e=>{big.setPointerCapture(e.pointerId);uv.drag=[e.clientX,e.clientY]};big.onpointerup=big.onpointercancel=()=>uv.drag=null
big.onpointermove=e=>{if(!uv.drag)return;const d=big.width/big.getBoundingClientRect().width;uv.x+=(e.clientX-uv.drag[0])*d;uv.y+=(e.clientY-uv.drag[1])*d;uv.drag=[e.clientX,e.clientY];uvDraw()}
for(const d of['#light','#modal'])$(d).addEventListener('click',e=>{if(e.target===$(d))$(d).close()})

// ---------------------------------------------------------------- team
function roster(){
 const active=j&&j.place.agent,busy=j&&['running','queued'].includes(j.place.state)
 $('#team').innerHTML=`<div class="title"><h2>ทีม AI 8 ตำแหน่ง</h2>${j?'<strong>'+j.p+'%</strong>':''}</div>${j?`<div class="bar"><b style="width:${j.p}%"></b></div>`:''}<div id="roster">${names.map((n,i)=>{const a=live?.agents[i]||{running:0,queued:0},mine=busy&&active===i;return `<div class="agent ${mine?'mine':''}"><img src="art/${faces[i]}_Front.png" alt=""><div><b>${n}</b><br><small>${mine?(j.place.state==='running'?'กำลังทำงานของคุณ':'งานของคุณรอคิวที่นี่'):roles[i]}</small></div><div class="n">${a.running?`<b>ทำ ${a.running} งาน</b>`:'ว่าง'}${a.queued?`<br>รอ ${a.queued}`:''}</div></div>`}).join('')}</div>${j?'<button class="secondary" onclick="steps()">ดูทุกขั้นตอนของงานนี้</button>':'<small>แต่ละตำแหน่งทำได้พร้อมกัน 2 งาน</small>'}`
}

// ---------------------------------------------------------------- brief form
function sample(){const s=STYLES.find(x=>x[0]===opt.style);model('styles/'+slug(s[0])+'.glb',s[0],'ตัวอย่างสไตล์',s[0]+' • '+s[1],false)}
function create(text=''){
 j=null;sig='';location.hash='';picture='';$('#turn').hidden=true;$('#stage').hidden=false;$('#wait').hidden=true;$('#inspect').hidden=true
 $('#form').innerHTML=`<div class="title"><h1>สร้างโมเดล 3D</h1></div><div id="next" class="queue calm"><div><p>กำลังเช็กคิว…</p></div></div>
 <div class="prompt"><textarea maxlength="1500" placeholder="เช่น แมวอัศวินสีส้ม ตาสีฟ้า ใส่เกราะสีเงิน ผ้าคลุมสีแดง ถือดาบ" id="brief" aria-label="บรีฟ"></textarea><div class="title"><button id="example">${icon('spark')} ลองบรีฟตัวอย่าง</button><small id="len">0 / 1500</small></div></div>
 <label class="upload" id="upload" for="ref">${icon('pic')} เพิ่มภาพอ้างอิงสี <small>PNG, JPG ≤ 3 MB</small></label><input type="file" id="ref" accept="image/jpeg,image/png,image/webp" hidden>
 <fieldset><legend>สไตล์</legend><div class="styles" id="styles">${STYLES.map(([s,t])=>`<button type="button" data-s="${s}" title="${t}"><img src="styles/${slug(s)}.png" alt="">${s}</button>`).join('')}</div></fieldset>
 <div class="row"><label>แพลตฟอร์ม<select id="platform"><option>PC</option><option>Console</option><option>Mobile</option></select></label><label>ประเภท<select id="role"><option value="hero_character">Hero</option><option value="npc_character">NPC</option><option value="prop">Prop</option></select></label><label>FPS<input id="fps" type="number" min="15" max="240" value="60"></label></div>
 <fieldset id="rigs"><legend>Rig</legend><div class="seg">${RIGS.map(([k,t])=>`<button type="button" data-r="${k}">${t}</button>`).join('')}</div><small id="rignote"></small></fieldset>
 <fieldset id="anims"><legend>Animation <small id="animnote"></small></legend><div class="chips">${ANIMS.map(([k,t])=>`<button type="button" data-a="${k}">${t}</button>`).join('')}</div></fieldset>
 <div class="cta"><button class="primary" id="submit">${icon('spark')} ส่งบรีฟให้ทีม ${icon('arrow')}</button><small>สร้างจริงด้วย Blender ในเครื่องนี้ บรีฟไม่ถูกส่งออกนอกเครื่อง</small></div>`
 const on=(b,v)=>{b.classList.toggle('sel',v);b.setAttribute('aria-pressed',v)}
 const paint=()=>{const prop=$('#role').value==='prop',rig=prop?'none':opt.rig;document.querySelectorAll('[data-s]').forEach(b=>on(b,b.dataset.s===opt.style));document.querySelectorAll('[data-r]').forEach(b=>{on(b,b.dataset.r===rig);b.disabled=prop});document.querySelectorAll('[data-a]').forEach(b=>{b.disabled=rig==='none';on(b,rig!=='none'&&opt.anims.includes(b.dataset.a))});$('#rignote').textContent=prop?'สิ่งของไม่ต้องใช้ Rig':RIGNOTE[rig];$('#animnote').textContent=rig==='none'?'ต้องเลือก Rig ก่อน':opt.anims.length?'เลือกได้หลายท่า':'ไม่ทำ Animation'}
 $('#styles').onclick=e=>{const b=e.target.closest('button');if(b){opt.style=b.dataset.s;paint();sample()}}
 $('#rigs').onclick=e=>{const b=e.target.closest('button');if(b){opt.rig=b.dataset.r;paint()}}
 $('#anims').onclick=e=>{const b=e.target.closest('button');if(b){const k=b.dataset.a;opt.anims=opt.anims.includes(k)?opt.anims.filter(x=>x!==k):[...opt.anims,k];paint()}}
 $('#role').onchange=paint;$('#brief').oninput=()=>$('#len').textContent=$('#brief').value.length+' / 1500';$('#brief').value=text;$('#brief').oninput()
 const ex=['แมวอัศวินสีส้ม ตาสีฟ้า ใส่ชุดเกราะสีเงิน ผ้าคลุมสีแดง ถือดาบ','ผู้จัดการสตูดิโอ ใส่แว่นกลมสีแดง ผมบ๊อบสีน้ำตาลเข้มปลายสีทอง สวมสูทกรมท่ากับเสื้อเชิ้ตสีฟ้า','น้องหมาสีน้ำตาล ใส่ชุดซานต้า ตาโต','แม่มดผมยาวสีม่วง ถือไม้เท้า','หุ่นยนต์สีขาวส้ม สะพายเป้สีเขียว'];let n=0
 $('#example').onclick=()=>{$('#brief').value=ex[n++%ex.length];$('#brief').oninput()}
 $('#ref').onchange=()=>{const f=$('#ref').files[0];if(!f)return;if(f.size>3145728||!['image/png','image/jpeg','image/webp'].includes(f.type))return toast('รองรับ PNG, JPG และ WebP ไม่เกิน 3 MB');const r=new FileReader();r.onload=()=>{picture=r.result;$('#upload').innerHTML='<img src="'+picture+'" alt=""> เปลี่ยนภาพอ้างอิง'};r.readAsDataURL(f)}
 $('#submit').onclick=async e=>{const prompt=$('#brief').value.trim();if(!prompt){$('#brief').focus();return toast('กรุณาระบุความต้องการก่อนส่งบรีฟ')}const rig=$('#role').value==='prop'?'none':opt.rig,btn=e.currentTarget;btn.disabled=true
  const v=await api('jobs',{client,prompt,image:picture,fps:+$('#fps').value,platform:$('#platform').value,style:opt.style,asset_role:$('#role').value,rig,anims:rig==='none'?[]:opt.anims});btn.disabled=false;if(v){show(v);beat()}}
 paint();roster();nextQueue();sample()
}

// ---------------------------------------------------------------- one job
async function act(action,note=''){const id=j?.id;if(!id)return;const say=$('#modal .say'),go=$('#modal[open] .primary'),label=go?.textContent;if(say)say.hidden=true;if(action==='revise'&&go)go.textContent='ทีมกำลังอ่านคำขอ…';const btns=[...document.querySelectorAll('#form button,#modal button')];btns.forEach(b=>b.disabled=true);const v=await api('feedback',{id,action,note:String(note)});btns.forEach(b=>b.disabled=false);if(go&&label)go.textContent=label;if(v&&j?.id===id){$('#modal').close();show(v);if(action==='revise')toast('รับคำขอแล้ว กำลังทำภาพ 3 มุมใหม่ให้ตรวจ');if(action==='rate')toast('บันทึกคะแนนแล้ว ขอบคุณครับ')}}
function revise(){popup('ต้องการปรับตรงไหน',`<textarea id="changes" maxlength="600" placeholder="เช่น เปลี่ยนผมเป็นสีแดง หัวเล็กลง เอาแว่นออก"></textarea><p class="say" role="alert" hidden></p><p>บอกส่วนและสีให้ชัด ระบบแก้ได้ทั้งสี เสื้อผ้า ทรงผม ของที่ถือ สัดส่วน และสไตล์ แก้ได้อีก ${3-j.revs} รอบ</p><button class="primary" onclick="act('revise',document.querySelector('#changes').value)">ส่งคำขอแก้ไข</button>`)}
const clock=t=>new Date(t).toLocaleTimeString('th',{hour:'2-digit',minute:'2-digit',second:'2-digit'}),STATUS={queued:'รอคิว',running:'กำลังทำ',done:'เสร็จ',failed:'ล้มเหลว',cancelled:'ยกเลิก'}
function steps(){popup('ทุกขั้นตอนของงาน',`<p>Task ID <span class="tid">${j.id}</span></p>`+j.steps.map(s=>`<div class="step"><i class="dot ${s.status}"></i><b>${names[s.a]}</b><time>${s.seconds!=null?s.seconds+' วิ':STATUS[s.status]}</time><code>${s.id.split('/')[1]}</code><small>${STATUS[s.status]} · ${esc(s.tool)} · เข้าคิว ${clock(s.q)}${s.error?'<br>'+esc(s.error):''}</small></div>`).join('')+'<h3 style="margin-top:18px">บทสนทนาของทีม</h3>'+j.log.map(x=>`<p><strong>${names[x.a]}</strong>${x.to!==x.a?' → '+names[x.to]:''} <small>${clock(x.t)}</small><br>${esc(x.th)}</p>`).join('')+`<a class="secondary" href="/api/v1/trace/${j.id}" download>ดาวน์โหลดบันทึกทุกขั้นตอน (.json)</a>`,true)}
function report(){popup('ผลตรวจ QA','<p>วัดจากไฟล์โมเดลของงานนี้ใน Blender แล้วตัดสินด้วยเกณฑ์ร่วมกับ ML (ML ฝึกจากข้อมูลสังเคราะห์)</p>'+j.history.map(q=>`<h3 style="margin-top:14px" class="${q.verdict==='PASS'?'qa':'bad'}">รอบ ${q.attempt} · ${q.verdict==='PASS'?'ผ่าน':'ไม่ผ่าน'} · ${q.readiness_score}/100</h3><small>${esc(q.request_id)} · P(FAIL) ${q.fail_probability}</small>`+q.metrics.map(m=>`<div class="measure ${m.ok?'':'bad'}"><span>${m.name}</span><b>${m.value.toLocaleString('en-US')}</b><span>${m.op} ${m.limit.toLocaleString('en-US')}</span></div>`).join('')).join(''),true)}
function checks(){const p=j.profile;popup('ผลตรวจไฟล์ส่งมอบ',(j.checks||[]).map(c=>`<div class="measure ${c.ok?'':'bad'}"><span>${esc(c.name)}</span><b>${esc(c.value.toLocaleString('en-US'))}</b><span>${c.ok?'✓':'✕'}</span></div>`).join('')+(p?'<h3 style="margin-top:16px">งบประสิทธิภาพ (คำนวณจากไฟล์)</h3>'+[['สามเหลี่ยม',p.tris.toLocaleString('en-US')+' / '+p.tri_budget.toLocaleString('en-US')],['Draw calls',p.draw_calls],['Texture (BC7'+(p.texture_sheets?' '+p.texture_sheets+' แผ่น':'')+')',p.texture_mb_bc7+' MB'],['เวลาต่อเฟรมที่เป้าหมาย',p.frame_ms+' ms'],['ขนาดไฟล์ GLB',p.file_mb+' MB']].map(([a,b])=>`<div class="measure"><span>${a}</span><b>${b}</b><span></span></div>`).join('')+'<p>เปิดไฟล์กลับมาตรวจใน Blender แล้ว ยังไม่ได้วัด FPS จริงในเกมเอนจิน</p>':''),true)}
function queueCard(){
 const p=j.place,n=names[p.agent]
 if(p.state==='queued')return `<div class="queue"><b>${p.pos}</b><div><strong>คิวที่ ${p.pos} จาก ${p.total} งาน</strong><p>รอ ${n} ว่าง${p.ahead?` มีอีก ${p.ahead} งานก่อนหน้า`:' คุณเป็นงานถัดไป'}</p></div></div>`
 if(p.state==='running')return `<div class="queue"><b>${p.pos}</b><div><strong>คิวที่ ${p.pos} จาก ${p.total} งาน • กำลังทำ</strong><p>${n} ทำมาแล้ว <span id="since">0</span> วินาที</p></div></div>`
 if(p.state==='paused')return '<div class="queue calm"><div><strong>พักงานอยู่</strong><p>กดทำงานต่อเพื่อกลับเข้าคิวเดิม</p></div></div>'
 return p.state==='waiting'&&j.stage!=='review'?'<div class="queue calm"><div><strong>รอคุณตัดสินใจ</strong><p>งานไม่กินคิวของทีมระหว่างรอ</p></div></div>':''
}
const SOURCE={rule:'อ่านจากคำว่า',llm:'โมเดลภาษาอ่านจาก',image:'สีจากภาพอ้างอิง'}
function show(v){
 j=v;location.hash=j.id;sig=mark(v);const s=j.stage,q=j.qa,f=j.files,btn=(t,fn,c='secondary')=>`<button class="${c}" onclick="${fn}">${t}</button>`,cmd=(t,a,c)=>btn(t,`act('${a}')`,c),fix=j.revs<3?btn('ขอแก้ไข','revise()'):''
 const concept=s==='approval';$('#stage').hidden=concept;$('#turn').hidden=!concept
 if(concept)$('#turn').innerHTML=`<span class="tag">CONCEPT เวอร์ชัน ${j.ver}</span><h2 style="margin-top:14px">ตรวจภาพแนวคิด 3 มุม</h2><div class="row">${['ด้านหน้า','ด้านข้าง','ด้านหลัง'].map((x,i)=>`<figure><img alt="${x}" src="${f.concept[i]}"><figcaption>${x}</figcaption></figure>`).join('')}</div><p>ภาพเรนเดอร์จากบรีฟของคุณ ทีมจะเริ่มทำโมเดลหลังจากคุณอนุมัติ</p>`
 else if(f.model){$('#wait').hidden=true;model(f.model,j.style,!f.texture?'MESH ก่อนลง UV':s==='complete'?'ส่งมอบแล้ว':'โมเดลของคุณ',j.title,true,f.maps)}
 else{const still=['info','review'].includes(s);model('styles/'+slug(j.style)+'.glb',j.style,'ตัวอย่างสไตล์',j.style,false);$('#inspect').hidden=true;$('#wait').hidden=false;$('#wait').innerHTML=(still?'':'<div class="spin"></div>')+`<h2>${j.line}</h2><p>${still?'':'ด้านหลังเป็นตัวอย่างสไตล์ '+esc(j.style)}</p>`}
 const reads=j.understood.length?`<details ${['approval','brief','concept'].includes(s)?'open':''}><summary>ทีมอ่านบรีฟได้ ${j.understood.length} จุด</summary><div class="reads">${j.understood.map(x=>`<span class="${x.from}" title="${SOURCE[x.from]||''} ${esc(x.words)}">${x.color?`<i style="background:${esc(x.color)}"></i>`:''}${esc(x.label)}: ${/^#/.test(x.value)?(x.from==='image'?'จากภาพ':'อัตโนมัติ'):esc(x.value)}</span>`).join('')}</div></details>`:''
 const main=concept?cmd('อนุมัติและเริ่มงาน 3D','approve','primary')+fix:s==='delivery'?cmd('ตรวจรับงาน','accept','primary')+fix+cmd('ผล QA ไม่ถูกต้อง','wrong_pass','muted')
  :s==='complete'?`<a class="primary" href="${f.downloads[0]}">ดาวน์โหลด GLB</a><div class="row" style="width:100%"><a class="secondary" href="${f.downloads[1]}">FBX</a><a class="secondary" href="${f.downloads[2]}">${/zip/.test(f.downloads[2])?'Texture PBR (ZIP)':'Texture'}</a></div><small>ให้คะแนนงานนี้</small><div class="row">${[1,2,3,4,5].map(n=>btn(n,`act('rate',${n})`)).join('')}</div>`
  :s==='review'?'<p>ทีมงานจะตรวจใน Studio Monitor แล้วส่งงานกลับมาที่นี่</p>':s==='info'?'':cmd(j.paused?'ทำงานต่อ':'พักงานชั่วคราว','pause')
 $('#form').innerHTML=`<div class="title"><h2>ติดตามงาน</h2><button onclick="create()">＋ งานใหม่</button></div><div><span class="tid" title="แจ้งรหัสนี้กับทีมงานได้">${j.id}</span></div>${queueCard()}
 <div class="block"><p class="clip" style="color:#f1f1f4;margin:0">${esc(j.b.prompt)}</p>${f.reference?`<img src="${f.reference}" alt="ภาพอ้างอิง" style="height:56px;border-radius:8px;margin-top:8px">`:''}<p>${esc(j.style)} · ${j.b.platform} ${j.b.fps} FPS<br>Rig ${j.rigName}${j.animNames.length?' · Animation '+j.animNames.join(', '):''}</p></div>
 <div><h3>${j.line}</h3>${s==='review'?`<p>${esc(j.why)}</p>`:''}${j.cannot?.length?`<p class="bad">ยังทำไม่ได้: ${esc(j.cannot.join(', '))}</p>`:''}</div>
 ${s==='info'?`<p>${j.need.need==='cannot'?'ทีมยังสร้างสิ่งนี้ไม่ได้':'ยังไม่รู้ว่าต้องสร้างอะไร'} สิ่งที่ทำได้ตอนนี้<br>${esc(j.catalog)}</p><textarea id="again" maxlength="1500" aria-label="บรีฟใหม่">${esc(j.b.prompt)}</textarea><button class="primary" onclick="act('brief',document.querySelector('#again').value)">ส่งบรีฟใหม่</button>`:''}${reads}
 ${q?`<div class="block"><div class="title"><b>QA รอบ ${q.attempt} • ${q.verdict==='PASS'?'ผ่าน':'ไม่ผ่าน'}</b><strong class="${q.verdict==='PASS'?'qa':'bad'}">${q.readiness_score} / 100</strong></div>${q.issues.slice(0,3).map(x=>`<p>${x.name} ${x.value} (เกณฑ์ ${x.op} ${x.limit})</p>`).join('')}${j.waived?'<p>TA ตรวจและรับผลนี้แล้ว</p>':''}${btn('ดูผลตรวจทุกรอบ','report()')}</div>`:''}${j.checks?btn('ผลตรวจไฟล์และประสิทธิภาพ','checks()'):''}
 <div class="cta">${main}${['approval','delivery'].includes(s)||j.place.state==='queued'?cmd('ขอให้ทีมงานช่วยตรวจ','help','muted'):''}</div>`
 tick();roster()
}
const tick=()=>{const e=$('#since');if(e&&j)e.textContent=Math.max(0,Math.round((Date.now()-j.place.since)/1000))}
const mark=v=>[v.id,v.stage,v.at,v.paused,v.model,v.steps.length,v.steps.at(-1)?.status,v.feedback.length,v.place.pos,v.place.total,v.place.ahead,v.place.state].join()
$('#studio').onclick=()=>create()
async function myJobs(){const a=await api('jobs?client='+client);if(!a)return;popup('งานของฉัน',`<form id="byid" class="row" style="margin-bottom:10px"><input id="tid" placeholder="ค้นด้วย Task ID เช่น A3-0012-7F3C" aria-label="Task ID" style="margin:0"><button class="secondary" style="flex:0 0 80px;margin:0">เปิด</button></form>`+(a.length?a.map(x=>x.legacy?`<p>${esc(x.prompt)}<br><small>${esc(x.id)} · ${esc(x.label)} · งานจากเดโมเวอร์ชันก่อน เปิดดูไม่ได้</small></p>`:`<button class="secondary" onclick="openJob('${x.id}')"><div>${esc(x.title)}<br><small>${x.id} · ${x.label}</small></div><strong>${x.p}%</strong></button>`).join(''):'<p>ยังไม่มีงาน</p>'));$('#byid').onsubmit=e=>{e.preventDefault();openJob($('#tid').value.trim().toUpperCase())}}
$('#jobs').onclick=myJobs
async function openJob(id){const v=await api('status/'+encodeURIComponent(id));if(v){if($('#modal').open)$('#modal').close();show(v)}else if(!j&&!$('#brief'))create()}
$('#guide').onclick=()=>popup('วิธีใช้ A3PS','<p>1. พิมพ์สิ่งที่ต้องการ เลือกสไตล์ Rig และ Animation แล้วส่งบรีฟ คิวของคุณแสดงด้านบนซ้าย</p><p>2. ตรวจภาพ 3 มุม อนุมัติหรือขอแก้ไข เช่น “เปลี่ยนผมเป็นสีแดง”</p><p>3. ระหว่างทำ คลิกแผ่น UV เพื่อขยายกลางจอ กดลูก PBR เพื่อดูทีละช่อง เช่น Roughness หรือ Normal และกดลูกตามชิ้นส่วนเพื่อดูว่าอยู่ตรงไหนของโมเดล กดพร้อมกันได้</p><p>4. ตรวจรับแล้วดาวน์โหลด GLB, FBX และ Texture PBR ครบทุกแผ่น</p><p>ทีมประกอบโมเดลจากชิ้นส่วนที่ระบบรู้จัก ยังปั้นรูปทรงอิสระไม่ได้ และใช้ภาพอ้างอิงเฉพาะเรื่องสี</p>')
async function refresh(){if(!j||['complete','tested'].includes(j.stage)||document.activeElement?.id==='again')return;const id=j.id,v=await api('status/'+id,null,true);if(v&&j?.id===id){if(mark(v)!==sig){show(v);beat()}else j.place=v.place}}
setInterval(refresh,900);setInterval(tick,1000);setInterval(beat,4000);addEventListener('pagehide',()=>navigator.sendBeacon('/api/v1/leave',client));addEventListener('pageshow',beat)
if(/^#A3-\d{4,}-[0-9A-F]{4}(-T\d+)?$/.test(location.hash))openJob(location.hash.slice(1));else create()
