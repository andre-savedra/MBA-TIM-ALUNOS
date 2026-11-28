const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs/promises');
const os=require('node:os'),path=require('node:path');
const {once}=require('node:events');
const {createApp}=require('../src/app.cjs');
const {JsonStore,localBackend,blobBackend}=require('../src/storage.cjs');

test('API independente: alunos, persistência, token entre instâncias, cenários e duplicatas',async t=>{
 const dir=await fs.mkdtemp(path.join(os.tmpdir(),'mfm-json-'));
 t.after(()=>fs.rm(dir,{recursive:true,force:true}));
 const store=new JsonStore(localBackend(path.join(dir,'db.json')));
 const servers=[];
 t.after(async()=>{for(const s of servers){s.closeAllConnections();await new Promise(r=>s.close(r));}});
 async function boot(){
  const s=createApp({store,secret:'segredo-estavel'}).listen(0,'127.0.0.1');servers.push(s);await once(s,'listening');return 'http://127.0.0.1:'+s.address().port;
 }
 let base=await boot(),token;
 const post=async(url,body)=>fetch(base+url,{method:'POST',headers:{'Content-Type':'application/json',...(token?{Authorization:'Bearer '+token}:{})},body:JSON.stringify(body)});
 const get=url=>fetch(base+url,{headers:{Authorization:'Bearer '+token}});
 assert.equal((await post('/__sim/sensors',{})).status,401);
 const login=await post('/exchange/auth',{username:'aluno@simulador.local',password:'senai-aula1'});token=(await login.json()).token;
 assert.equal((await get('/docs')).status,200);
 assert.equal((await get('/swagger-assets/swagger-ui.css')).status,200);
 const sensors=await Promise.all(Array.from({length:8},(_,i)=>post('/__sim/sensors',{deviceId:'300000000000000000000001',name:'Equipe '+i}).then(async r=>{assert.equal(r.status,201);return r.json();})));
 assert.equal(new Set(sensors.map(s=>s.sensorId)).size,8);
 const sensorId=sensors[0].sensorId;
 const reading={sensorId,timestamp:'2026-11-14T12:00:00Z',data:{surfaceTemperature:46}};
 const results=await Promise.all([post('/__sim/measurements',reading),post('/__sim/measurements',reading)]);
 assert.deepEqual(results.map(r=>r.status).sort(),[201,409]);
 base=await boot();
 const restored=await get('/exchange/sensors/'+sensorId+'/data');
 assert.equal(restored.status,200);assert.equal((await restored.json()).data[0].data.surfaceTemperature,46);
 await post('/__sim/scenario',{sensorId,scenario:'erro500'});
 assert.equal((await get('/exchange/sensors/'+sensorId+'/data')).status,500);
 assert.equal((await get('/exchange/sensors/'+sensors[1].sensorId+'/data')).status,200);
 const list=await get('/exchange/devices/300000000000000000000001/sensors?sensorId='+sensorId);
 assert.equal((await list.json()).length,1);
 const freshStore=new JsonStore(localBackend(path.join(dir,'db.json')));
 assert.equal((await freshStore.read()).data.sensors.filter(s=>s.name.startsWith('Equipe')).length,8);
 assert.equal((await post('/__sim/expire-tokens',{})).status,403);
 const spec=await (await get('/openapi.json')).json();
 assert.ok(spec.paths['/exchange/sensors/{sensorId}/data']);
 assert.ok(spec.paths['/__sim/sensors/{id}/program']);
});

test('Blob: primeira criação e atualizações concorrentes usam ETag e leitura consistente',async()=>{
 let saved=null,version=0;
 class Conflict extends Error{}
 const sdk={
  BlobPreconditionFailedError:Conflict,
  async get(name,options){
   assert.equal(options.useCache,false);
   if(!saved)return null;
   const copy=saved,etag=String(version);
   return {stream:new Response(copy).body,blob:{etag}};
  },
  async put(name,value,options){
   assert.equal(options.access,'private');assert.equal(options.addRandomSuffix,false);
   await new Promise(r=>setTimeout(r,2));
   if(saved && (!options.allowOverwrite||options.ifMatch!==String(version)))throw new Conflict();
   saved=value;version++;
  }
 };
 const a=new JsonStore(blobBackend(sdk)),b=new JsonStore(blobBackend(sdk));
 await Promise.all([a.read(),b.read()]);
 await Promise.all([a.update(s=>{s.tokenVersion++;}),b.update(s=>{s.tokenVersion++;})]);
 assert.equal((await a.read()).data.tokenVersion,2);
});


