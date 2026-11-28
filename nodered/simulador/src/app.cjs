const express = require('express');
const crypto = require('node:crypto');
const path = require('node:path');
const {defaultStore,NO_CHANGE} = require('./storage.cjs');
const D=require('./domain.cjs');
const M=require('./management.cjs');
const SCENARIOS = ['normal','aquecimento','lacuna','duplicado','vazio','atrasado','erro500','limite429'];
function fail(status,message) { throw Object.assign(new Error(message),{status}); }
function resource(db,collection,key,id) {
  if (typeof id !== 'string' || !/^[0-9a-f]{24}$/.test(id)) fail(400,'Identificador inválido');
  const row = db[collection].find(item=>item[key]===id);
  if (!row) fail(403,'Identificador desconhecido');
  return row;
}
function strip(row) { const {id,...rest}=row; return rest; }
function iso(value) {
  return typeof value==='string' && /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,3})?(?:Z|[+-]\d\d:\d\d)$/.test(value)
    && Number.isFinite(Date.parse(value));
}
function createApp(options={}) {
  const app = express();
  const username = options.username || process.env.SIM_USERNAME || 'aluno@simulador.local';
  const password = options.password || process.env.SIM_PASSWORD || 'senai-aula1';
  const secret = options.secret || process.env.SIM_JWT_SECRET || (process.env.NODE_ENV==='production' ? '' : 'somente-desenvolvimento-local');
  let store = options.store;
  const database = () => store ||= defaultStore();
  let ticking=false;
  const tick=async()=>{
    if(ticking)return {generated:0,pending:true};
    ticking=true;
    try{return await database().update(db=>D.due(db,Date.now())?D.generate(db,Date.now()):NO_CHANGE);}
    finally{ticking=false;}
  };
  app.locals.tick=tick;
  app.locals.close=()=>store?.backend.close?.();
  const route = fn => (req,res,next) => Promise.resolve().then(()=>fn(req,res,next)).catch(next);
  const sign = value => crypto.createHmac('sha256',secret).update(value).digest('base64url');
  const encode = value => Buffer.from(JSON.stringify(value)).toString('base64url');
  app.disable('x-powered-by');
  app.set('trust proxy', 1);
  const loginAttempts=new Map();
  app.use((req,res,next)=>{res.set({'Cache-Control':'no-store','X-Simulator':'SENAI-MFM'});next();});
  app.use(express.json({limit:'32kb'}));
  app.get('/docs',(req,res)=>res.redirect('/swagger.html'));
  app.use(express.static(path.join(__dirname,'../public')));
  app.get('/__sim/status',route(async(req,res)=>{
    await database().read();
    res.json({simulated:true,storage:database().backend.kind||'json-local',scenarios:SCENARIOS});
  }));
  app.post('/exchange/auth',route(async(req,res)=>{
    const now=Date.now(),ip=req.ip;
    for(const [key,value] of loginAttempts)if(now-value.since>60000)loginAttempts.delete(key);
    const attempt=loginAttempts.get(ip)||{count:0,since:now};attempt.count++;loginAttempts.set(ip,attempt);
    if(attempt.count>20){res.set('Retry-After','60');fail(429,'Muitas tentativas; aguarde um minuto');}
    if (!secret || (process.env.NODE_ENV==='production' && (!process.env.SIM_PASSWORD || !process.env.SIM_JWT_SECRET))) fail(503,'Configure SIM_PASSWORD e SIM_JWT_SECRET');
    if (req.body?.username!==username || req.body?.password!==password) fail(401,'Unauthorized');
    const {data}=await database().read();
    const header=encode({alg:'HS256',typ:'JWT'});
    const payload=encode({sub:username,exp:Math.floor(Date.now()/1000)+86400,v:data.tokenVersion});
    const unsigned=header+'.'+payload;
    res.json({token:unsigned+'.'+sign(unsigned)});
  }));
  app.use(['/exchange','/__sim'],route(async(req,res,next)=>{
    const apiKey=req.get('X-API-Key');
    if(apiKey){
      const {data}=await database().read();
      if(!(data.apiKeys||[]).some(k=>M.equal(k.hash,M.hash(apiKey))))fail(401,'API key inválida ou revogada');
      if(req.method!=='GET'||!req.originalUrl.startsWith('/exchange/'))fail(403,'API key permite somente consulta Exchange');
      req.db=data;return next();
    }
    const token = req.get('Authorization')?.match(/^Bearer (\S+)$/)?.[1];
    if (!token || !secret) fail(401,'Unauthorized');
    let claims;
    try {
      const parts=token.split('.');
      if (parts.length!==3 || !M.equal(parts[2],sign(parts[0]+'.'+parts[1]))) fail(401,'Unauthorized');
      claims=JSON.parse(Buffer.from(parts[1],'base64url'));
      if (!Number.isFinite(claims.exp) || claims.exp<=Date.now()/1000 || claims.sub!==username) fail(401,'Unauthorized');
    } catch { fail(401,'Unauthorized'); }
    const {data}=await database().read();
    if (claims.v!==data.tokenVersion) fail(401,'Unauthorized');
    req.db=data;
    next();
  }));
  app.get('/exchange/customers/sites',(req,res)=>res.json(req.db.sites.map(strip)));
  app.get('/exchange/sites/:siteId/plants',route((req,res)=>{
    resource(req.db,'sites','siteId',req.params.siteId);
    res.json(req.db.plants.filter(x=>x.siteId===req.params.siteId).map(({id,siteId,...row})=>row));
  }));
  app.get('/exchange/plants/:plantId/devices',route((req,res)=>{
    resource(req.db,'plants','plantId',req.params.plantId);
    const page=Number(req.query.page??0),perPage=Number(req.query.perPage??500);
    if (!Number.isInteger(page)||page<0||!Number.isInteger(perPage)||perPage<1||perPage>500) fail(400,'Paginação inválida');
    const belongs=x=>{let id=x.parentId;const seen=new Set();while(id&&!seen.has(id)){if(id===req.params.plantId)return true;seen.add(id);id=req.db.devices.find(d=>d.deviceId===id)?.parentId;}return false;};
    const devices=req.db.devices.filter(belongs).slice(page*perPage,(page+1)*perPage).map(strip);
    if (!devices.length) return res.status(204).end();
    res.json({devices,page,perPage});
  }));
  app.get('/exchange/devices/:deviceId',route((req,res)=>res.json(strip(resource(req.db,'devices','deviceId',req.params.deviceId)))));
  app.get('/exchange/devices/:deviceId/sensors',route((req,res)=>{
    resource(req.db,'devices','deviceId',req.params.deviceId);
    res.json(req.db.sensors.filter(x=>x.deviceId===req.params.deviceId && (!req.query.sensorId || x.sensorId===req.query.sensorId)).map(strip));
  }));
  app.get('/exchange/devices/:deviceId/events',route((req,res)=>{
    resource(req.db,'devices','deviceId',req.params.deviceId);
    res.json(req.db.events.filter(x=>x.deviceId===req.params.deviceId).map(strip));
  }));
  M.install(app,database,route,tick);
  app.post('/__sim/sensors',route(async(req,res)=>{
    const sensor=await database().update(db=>D.save(db,'sensors',req.body||{}));
    res.status(201).json(strip(sensor));
  }));
  app.post('/__sim/measurements',route(async(req,res)=>{
    const {sensorId,data,timestamp=new Date().toISOString()}=req.body||{};
    if (!iso(timestamp)) fail(400,'Use timestamp ISO 8601 com fuso');
    if (!data||typeof data!=='object'||Array.isArray(data)||!Object.keys(data).length) fail(400,'Informe data com ao menos um atributo');
    const instant=new Date(timestamp).toISOString();
    const record={id:crypto.randomUUID(),sensorId,timestamp:instant,data};
    if((await database().series(sensorId,instant,instant)).length)fail(409,'Já existe medição neste instante para este sensor');
    await database().update(db=>{
      const sensor=resource(db,'sensors','sensorId',sensorId);
      for (const [name,value] of Object.entries(data)) {
        const valid=name==='status'?typeof value==='boolean':name==='lastTimestamp'?iso(value):name==='gatewayId'?typeof value==='string'&&value.length<=80:Number.isFinite(value);
        if(!D.ATTRIBUTES.includes(name)||!valid)fail(400,'Atributo inválido: '+name);
        if(D.SIGNALS[name]&&(value<D.SIGNALS[name].min||value>D.SIGNALS[name].max))fail(400,'Valor fora da faixa: '+name);
        if(name==='operationTime'&&value<0)fail(400,'Horímetro negativo');
        if(database().backend.hasMeasurement && name===Object.keys(data)[0]){
          // SQLite executa esta verificação e a gravação no mesmo turno do event loop.
          if(database().backend.hasMeasurement(sensorId,instant))fail(409,'Já existe medição neste instante para este sensor');
        }
      }
      if (db.measurements.some(row=>row.sensorId===sensorId&&Date.parse(row.timestamp)===Date.parse(instant))) fail(409,'Já existe medição neste instante para este sensor');
      db.measurements.push(record);
    });
    res.status(201).json(strip(record));
  }));
  app.post('/__sim/scenario',route(async(req,res)=>{
    const {sensorId,scenario}=req.body||{};
    if (!SCENARIOS.includes(scenario)) fail(400,'Cenário inválido');
    await database().update(db=>{
      resource(db,'sensors','sensorId',sensorId);
      db.scenarios[sensorId]=scenario;
    });
    res.json({simulated:true,sensorId,scenario});
  }));
  app.post('/__sim/expire-tokens',route(async(req,res)=>{
    if (!process.env.SIM_ADMIN_KEY || req.get('X-Admin-Key')!==process.env.SIM_ADMIN_KEY) fail(403,'Chave administrativa exigida');
    await database().update(db=>{db.tokenVersion++;});
    res.json({simulated:true,revoked:true});
  }));
  app.get('/exchange/sensors/:sensorId/data',route(async(req,res)=>{
    const sensor=resource(req.db,'sensors','sensorId',req.params.sensorId);
    const {initial_timestamp:start,final_timestamp:end}=req.query;
    if ((start!==undefined&&!iso(start))||(end!==undefined&&!iso(end))||(start&&end&&Date.parse(start)>Date.parse(end))) fail(400,'Período inválido');
    const scenario=req.db.scenarios[sensor.sensorId]||'normal';
    if (scenario==='erro500') fail(500,'Falha simulada');
    if (scenario==='limite429') {res.set('Retry-After','60');fail(429,'Limite simulado');}
    let rows=structuredClone(await database().series(sensor.sensorId,start?new Date(start).toISOString():undefined,end?new Date(end).toISOString():undefined));
    rows.sort((a,b)=>Date.parse(a.timestamp)-Date.parse(b.timestamp));
    if (scenario==='aquecimento') rows.forEach((r,i)=>r.data.surfaceTemperature=45+i*3);
    if (scenario==='lacuna'&&rows[4]) rows[4].data.surfaceTemperature=null;
    if (scenario==='atrasado') rows=rows.slice(0,1);
    if (scenario==='duplicado'&&rows.length) rows.unshift(structuredClone(rows[0]));
    if (scenario==='vazio') rows=[];
    rows=rows.filter(r=>(!start||Date.parse(r.timestamp)>=Date.parse(start))&&(!end||Date.parse(r.timestamp)<=Date.parse(end)));
    res.json({sensorId:sensor.sensorId,deviceId:sensor.deviceId,data:rows.map(({timestamp,data})=>({timestamp,data}))});
  }));
  app.use('/__sim',(req,res)=>res.status(404).json({error:{message:'Endpoint não encontrado',type:'NotFound'}}));
  app.use('/exchange',(req,res)=>res.status(501).json({error:{message:'Operação fora do recorte didático',type:'NotImplemented'}}));
  app.use((error,req,res,next)=>{
    const status=error.status||503;
    const message=error.status ? error.message : 'Armazenamento indisponível. Confira a configuração no servidor.';
    if (!error.status) console.error('Falha de armazenamento:',error.name);
    res.status(status).json({error:{message,type:status===401?'Unauthorized':'SimulatorError'}});
  });
  return app;
}
module.exports = createApp();
module.exports.createApp = createApp;
