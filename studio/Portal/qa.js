const model=require('./demo-model.json')
const fields=['uv_overlap_pct','uv_stretch','texel_density_cv','islands_per_1k_tris','seam_ratio','uv_coverage','tri_count','texture_res','non_manifold_edges','material_slots','quad_ratio']
const labels=['UV ซ้อนกัน (%)','การยืดของ UV','ความต่างความหนาแน่น Texel','UV Island ต่อ 1,000 หน้า','สัดส่วน Seam','พื้นที่ใช้งาน UV','จำนวนสามเหลี่ยม','ขนาด Texture (px)','ขอบ Non-manifold','Material slots','สัดส่วน Quad']
function assess({features:f,context:c,attempt=1,request_id}){
 const mobile=c?.platform==='Mobile'
 if(!['PC','Console','Mobile'].includes(c?.platform)||!['hero_character','npc_character','prop'].includes(c?.asset_role)||!Number.isInteger(attempt)||attempt<1||attempt>3||!fields.every(k=>Number.isFinite(f?.[k])&&f[k]>=0)||f.uv_coverage>1||f.quad_ratio>1||!f.tri_count)throw Error('ข้อมูล QA ไม่ครบหรืออยู่นอกช่วง')
 // A light mesh in one piece has more border per face whatever the layout, so the two limits counted per face widen below 3,000 triangles
 const few=c.small?Math.max(1,Math.sqrt(3000/f.tri_count)):1
 const limits=[1,.15,.25,8*few,.15*few,.5,Math.max((mobile?20000:50000)*({hero_character:1,npc_character:.6,prop:.4}[c.asset_role]),2.2*(c.quads||0)),mobile?2048:4096,0,mobile?4:8,.3]
 if(c.small){limits[3]=+Math.max(limits[3],8000/f.tri_count).toFixed(2);limits[4]=+Math.min(1,limits[4]).toFixed(3)}
 const ratios=fields.map((k,i)=>[5,10].includes(i)?limits[i]/Math.max(.001,f[k]):i===8?f[k]*2:f[k]/limits[i])
 const metrics=ratios.map((r,i)=>({feature:fields[i],name:labels[i],value:f[fields[i]],op:[5,10].includes(i)?'≥':'≤',limit:limits[i],ratio:+r.toFixed(3),ok:r<=1,agent:[6,8,10].includes(i)?3:4}))
 const issues=metrics.filter(x=>!x.ok)
 let z=model.base
 for(let n of model.trees){while(Array.isArray(n))n=ratios[n[0]]<=n[1]?n[2]:n[3];z+=n}
 const p=1/(1+Math.exp(-z)),fail=p>=.24,review=(fail!==!!issues.length)||(p>=.35&&p<=.65)||(attempt>=3&&fail)
 return {request_id,attempt,model_version:'A3PS-synthetic-GBT-1',status:review?'needs_review':'ok',verdict:fail||issues.length?'FAIL':'PASS',fail_probability:+p.toFixed(4),readiness_score:Math.round(100*(1-p)),metrics,issues,threshold:.24,next_action:{recommended_action:review?'prompt':fail?'automate':'annotate'}}
}
module.exports={assess,fields}

