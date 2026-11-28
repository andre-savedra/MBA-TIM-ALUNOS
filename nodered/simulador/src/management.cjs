const crypto=require('node:crypto');
const D=require('./domain.cjs');
const {NO_CHANGE}=require('./storage.cjs');
const hash=v=>crypto.createHash('sha256').update(v).digest('hex');
function equal(a,b){return typeof a==='string'&&typeof b==='string'&&a.length===b.length&&crypto.timingSafeEqual(Buffer.from(a),Buffer.from(b));}
function install(app,database,route,tick){
 app.get('/__sim/catalog',(req,res)=>res.json({signals:D.SIGNALS,attributes:D.ATTRIBUTES,assetTypes:D.TYPES}));
 app.get('/__sim/tree',route(async(req,res)=>{
  const {data}=await database().read();D.normalize(data);
  res.json({customers:data.customers,sites:data.sites,plants:data.plants,devices:data.devices,sensors:data.sensors,programs:data.programs});
 }));
 for(const kind of Object.keys(D.SPECS)){
  if(kind!=='sensors')app.post('/__sim/'+kind,route(async(req,res)=>{
   const row=await database().update(db=>D.save(db,kind,req.body||{}));res.status(201).json(row);
  }));
  app.patch('/__sim/'+kind+'/:id',route(async(req,res)=>res.json(await database().update(db=>D.save(db,kind,req.body||{},req.params.id)))));
  app.delete('/__sim/'+kind+'/:id',route(async(req,res)=>{
   await database().update(db=>D.remove(db,kind,req.params.id));res.status(204).end();
  }));
 }
 app.put('/__sim/sensors/:id/program',route(async(req,res)=>{
  const config=D.program(req.body||{});
  await database().update(db=>{
   const sensor=D.item(db,'sensors',req.params.id);D.normalize(db);
   if(db.programs[req.params.id]?.enabled)D.fail(409,'Pause o programa antes de reconfigurar');
   sensor.attributes=D.ATTRIBUTES;db.programs[req.params.id]=config;
  });res.json(config);
 }));
 app.post('/__sim/sensors/:id/program/pause',route(async(req,res)=>{
  // Pausar não descarta a fila silenciosamente: primeiro drena o período devido.
  const result=await tick();if(result?.pending)D.fail(409,'Recuperando medições pendentes. Tente pausar novamente em instantes');
  await database().update(db=>{D.item(db,'sensors',req.params.id);const p=db.programs[req.params.id];if(p){p.enabled=false;p.reason='Pausado pelo professor';}});
  res.json({paused:true});
 }));
 app.post('/__sim/tick',route(async(req,res)=>res.json(await tick()||{generated:0,pending:false})));
 app.get('/__sim/sensors/:id/export',route(async(req,res)=>{
  D.item(req.db,'sensors',req.params.id);
  res.attachment('medicoes-'+req.params.id+'.json').json({sensorId:req.params.id,data:(await database().series(req.params.id)).map(({timestamp,data})=>({timestamp,data}))});
 }));
 app.get('/__sim/keys',(req,res)=>res.json((req.db.apiKeys||[]).map(({hash,...key})=>key)));
 app.post('/__sim/keys',route(async(req,res)=>{
  const label=String(req.body?.label||'').trim();if(!label||label.length>120)D.fail(400,'Nome da chave obrigatório (até 120 caracteres)');
  const token='mfm_'+crypto.randomBytes(32).toString('base64url');
  const key={id:crypto.randomBytes(12).toString('hex'),label,hash:hash(token),createdAt:new Date().toISOString()};
  await database().update(db=>{D.normalize(db);db.apiKeys.push(key);});
  res.status(201).json({id:key.id,label,apiKey:token});
 }));
 app.delete('/__sim/keys/:id',route(async(req,res)=>{
  await database().update(db=>{db.apiKeys=(db.apiKeys||[]).filter(k=>k.id!==req.params.id);});res.status(204).end();
 }));
}
module.exports={install,hash,equal};
