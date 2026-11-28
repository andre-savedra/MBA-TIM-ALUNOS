const {test}=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs/promises'),os=require('node:os'),path=require('node:path');
const {spawn}=require('node:child_process'),net=require('node:net');
const wait=ms=>new Promise(r=>setTimeout(r,ms));
test('npm start launcher: SQLite temporário, painel, Swagger e geração contínua',{timeout:20000},async t=>{
 const dir=await fs.mkdtemp(path.join(os.tmpdir(),'mfm-launch-'));
 const port=await new Promise(resolve=>{const s=net.createServer().listen(0,'127.0.0.1',()=>{const p=s.address().port;s.close(()=>resolve(p));});});
 const root=path.resolve(__dirname,'../..');
 const child=spawn(process.execPath,['src/start-simulator.cjs'],{cwd:root,env:{...process.env,NODE_ENV:'test',SIM_PORT:String(port),SIM_DB_PATH:path.join(dir,'db.sqlite'),SIM_USERNAME:'test-local',SIM_PASSWORD:'test-local',SIM_JWT_SECRET:'test-local'},stdio:'ignore'});
 t.after(async()=>{if(child.exitCode===null)await new Promise(r=>{child.once('exit',r);child.kill('SIGTERM');setTimeout(()=>{child.kill('SIGKILL');r()},2000).unref()});await fs.rm(dir,{recursive:true,force:true});});
 const base='http://127.0.0.1:'+port;
 let ready=false;
 for(let i=0;i<50;i++){try{if((await fetch(base+'/__sim/status')).ok){ready=true;break}}catch{}await wait(100)}
 assert.ok(ready,'Launcher não iniciou');
 assert.equal((await fetch(base+'/docs')).status,200);
 assert.equal((await fetch(base+'/swagger-assets/swagger-ui-bundle.js')).status,200);
 const login=await fetch(base+'/exchange/auth',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username:'test-local',password:'test-local'})});
 const {token}=await login.json();assert.ok(token);
 const sid='0cdf340984cbae93dcc4d193',headers={'Content-Type':'application/json',Authorization:'Bearer '+token};
 assert.equal((await fetch(base+'/__sim/sensors/'+sid+'/program',{method:'PUT',headers,body:JSON.stringify({intervalSeconds:5,durationHours:0})})).status,200);
 await wait(6500);
 const data=await (await fetch(base+'/exchange/sensors/'+sid+'/data',{headers})).json();
 assert.ok(data.data.length>=196,'Timer deve ter gerado novas medições sem navegador');
 assert.ok('velX' in data.data.at(-1).data);
});
