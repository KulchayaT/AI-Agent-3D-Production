const {spawn}=require('node:child_process'),path=require('node:path')
const url='http://127.0.0.1:8532/'
async function start(){
 let running=false,old=false
 try{const r=await fetch(url+'api/v1/health',{signal:AbortSignal.timeout(1500)});const h=await r.json();running=h.demo===true;old=running&&!(h.version>=5)}catch{}
 if(old){console.error('An older A3PS is still running. Close its window (or press Ctrl+C in it), then open Start A3PS again.');process.exitCode=1;return}
 if(!running){require('./server');console.log('Keep this window open while using A3PS. Press Ctrl+C to stop.')}
 else console.log('A3PS is already online.')
 if(process.argv.includes('--check'))return
 spawn('explorer.exe',[url],{windowsHide:true,detached:true,stdio:'ignore'}).unref()
 if(!process.argv.includes('--web')){
 const folder=path.resolve(__dirname,'../Windows')
 spawn(path.join(folder,'A3PS.exe'),['-windowed','-ResX=1440','-ResY=810','-NoSplash'],{cwd:folder,detached:true,stdio:'ignore'}).unref()
 }
}
start().catch(e=>{console.error(e);process.exit(1)})

