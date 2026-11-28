const crypto = require('node:crypto');
const fail=(status,message)=>{throw Object.assign(new Error(message),{status});};
const SIGNALS = {
 surfaceTemperature:{label:'Temperatura de superfície',unit:'°C',min:-40,max:135,range:[40,55],period:600},
 velX:{label:'Velocidade RMS · axial X',unit:'mm/s',min:0,max:100,range:[1,3],period:3600},
 velY:{label:'Velocidade RMS · radial Y',unit:'mm/s',min:0,max:100,range:[1,3],period:3600},
 velZ:{label:'Velocidade RMS · radial Z',unit:'mm/s',min:0,max:100,range:[1,3],period:3600},
 accelerationX:{label:'Aceleração RMS · axial X',unit:'g',min:0,max:16,range:[0.1,0.5],period:3600},
 accelerationY:{label:'Aceleração RMS · radial Y',unit:'g',min:0,max:16,range:[0.1,0.5],period:3600},
 accelerationZ:{label:'Aceleração RMS · radial Z',unit:'g',min:0,max:16,range:[0.1,0.5],period:3600},
 speed:{label:'Rotação estimada',unit:'rpm',min:0,max:12000,range:[1750,1790],period:3600},
 fundamentalFrequency:{label:'Frequência fundamental',unit:'Hz',min:0,max:400,range:[60,60],period:600}
};
const ATTRIBUTES=[...Object.keys(SIGNALS),'operationTime','status','lastTimestamp','gatewayId'];
const TYPES=['motor','pump','compressor','fan','gearbox','group','other'];
const SPECS={customers:['customerId'],sites:['siteId','customerId','customers'],plants:['plantId','siteId','sites'],devices:['deviceId','parentId','plants'],sensors:['sensorId','deviceId','devices']};
function normalize(db){
 db.customers ||= [{id:'000000000000000000000001',customerId:'000000000000000000000001',name:'SENAI · Demonstração',description:''}];
 for(const site of db.sites)site.customerId ||= db.customers[0]?.customerId;
 db.programs ||= {};db.apiKeys ||= [];db.scenarios ||= {};db.measurements ||= [];
 for(const d of db.devices)d.assetType ||= 'motor';
 for(const s of db.sensors){s.model ||= 'WEG Motor Scan';s.serialNumber ||= '';}
 return db;
}
function item(db,kind,id){
 if(!SPECS[kind])fail(404,'Coleção desconhecida');
 const row=db[kind].find(x=>x[SPECS[kind][0]]===id);
 if(!row)fail(404,'Cadastro não encontrado');return row;
}
function text(value,label,max=120){if(typeof value!=='string'||!value.trim()||value.length>max)fail(400,`${label}: informe de 1 a ${max} caracteres`);return value.trim();}
function save(db,kind,input,id){
 normalize(db);if(!SPECS[kind])fail(404,'Coleção desconhecida');
 const [key,parent,collection]=SPECS[kind];
 const prior=id?item(db,kind,id):{};
 const row={...prior,...input};
 row.name=text(row.name,'Nome');row.description=String(row.description||'').slice(0,1000);
 if(parent){
  if(kind==='devices'){
   const p=db.plants.find(x=>x.plantId===row.parentId)||db.devices.find(x=>x.deviceId===row.parentId&&x.assetType==='group');
   if(!p)fail(400,'Selecione uma planta ou agrupador válido');
   let cur=row.parentId;const seen=new Set([id]);
   while(cur){if(seen.has(cur))fail(400,'A hierarquia não pode ter ciclos');seen.add(cur);cur=db.devices.find(x=>x.deviceId===cur)?.parentId;}
  }else item(db,collection,row[parent]);
 }
 const clean={id:id||crypto.randomBytes(12).toString('hex'),name:row.name,description:row.description};clean[key]=clean.id;
 if(parent)clean[parent]=row[parent];
 if(kind==='plants')clean.geolocation=String(row.geolocation||'').slice(0,100);
 if(kind==='devices'){
  clean.assetType=row.assetType||'motor';if(!TYPES.includes(clean.assetType))fail(400,'Tipo de ativo inválido');
  if(id && clean.assetType==='group' && db.sensors.some(x=>x.deviceId===id))fail(409,'Ativo com sensores não pode virar agrupador');
  if(id && clean.assetType!=='group' && db.devices.some(x=>x.parentId===id))fail(409,'Agrupador com filhos não pode mudar de tipo');
  clean.tags=[{key:'DeviceRecipe',value:'group_'+clean.assetType},{key:'hierarchy',value:'device'}];clean.connectionInfo={connected:true};
 }
 if(kind==='sensors'){
  if(item(db,'devices',row.deviceId).assetType==='group')fail(400,'Vincule o sensor a um ativo, não a um agrupador');
  clean.model='WEG Motor Scan';clean.serialNumber=String(row.serialNumber||'').trim().slice(0,80);
  if(clean.serialNumber&&db.sensors.some(x=>x.sensorId!==id&&x.serialNumber===clean.serialNumber))fail(409,'Número de série já cadastrado');
  clean.attributes=ATTRIBUTES;
 }
 if(id)db[kind][db[kind].indexOf(prior)]=clean;else db[kind].push(clean);
 return clean;
}
function remove(db,kind,id){
 normalize(db);item(db,kind,id);
 const children={customers:['sites','customerId'],sites:['plants','siteId'],plants:['devices','parentId'],devices:['sensors','deviceId']};
 const child=children[kind];
 if((child&&db[child[0]].some(x=>x[child[1]]===id))||(kind==='devices'&&db.devices.some(x=>x.parentId===id)))fail(409,'Remova ou mova os cadastros filhos primeiro');
 if(kind==='sensors'){
  delete db.programs[id];delete db.scenarios[id];db.measurements=db.measurements.filter(x=>x.sensorId!==id);
  db.deletedSensorIds=[...(db.deletedSensorIds||[]),id];
 }
 db[kind]=db[kind].filter(x=>x[SPECS[kind][0]]!==id);
}
function program(input,now=Date.now()){
 const mode=input.mode||'accelerated',intervalSeconds=Number(input.intervalSeconds??60),durationHours=Number(input.durationHours??3);
 if(!['native','accelerated'].includes(mode))fail(400,'Modo inválido');
 if(!Number.isInteger(intervalSeconds)||intervalSeconds<5||intervalSeconds>86400)fail(400,'Intervalo: inteiro entre 5 e 86400 segundos');
 if(!Number.isFinite(durationHours)||durationHours<0||durationHours>720)fail(400,'Duração: zero (contínuo) ou até 720 horas');
 const ranges={};
 for(const [k,def] of Object.entries(SIGNALS)){
  const range=input.ranges?.[k]??def.range;
  if(!Array.isArray(range)||range.length!==2||!range.every(Number.isFinite)||range[0]>range[1]||range[0]<def.min||range[1]>def.max)fail(400,'Faixa inválida: '+k);
  ranges[k]=range;
 }
 if(input.ranges&&Object.keys(input.ranges).some(k=>!SIGNALS[k]))fail(400,'Grandeza não suportada pelo perfil Motor Scan');
 const operationTime=Number(input.operationTime??0);
 if(!Number.isFinite(operationTime)||operationTime<0)fail(400,'Horímetro inicial inválido');
 return {enabled:true,mode,intervalSeconds,durationHours,ranges,operationTime,gatewayId:String(input.gatewayId||'gateway-simulado').slice(0,80),startedAt:now,endAt:durationHours===0?null:now+durationHours*3600000,nextAt:now,seed:crypto.randomBytes(16).toString('hex'),generated:0};
}
function due(db,now){return Object.values(db.programs||{}).some(p=>p.enabled&&p.nextAt<=Math.min(now,p.endAt??Infinity));}
function generate(db,now=Date.now(),budget=1000){
 normalize(db);let count=0;
 for(const [sensorId,p] of Object.entries(db.programs)){
  if(!p.enabled)continue;
  while(p.nextAt<=Math.min(now,p.endAt??Infinity)&&count<budget){
   const at=p.nextAt,seconds=(at-p.startedAt)/1000,step=p.mode==='native'?600:p.intervalSeconds;
   const timestamp=new Date(at).toISOString(),data={};
   for(const [key,def] of Object.entries(SIGNALS)){
    if(p.mode==='native'&&seconds%def.period!==0)continue;
    const u=crypto.createHash('sha256').update(`${p.seed}:${at}:${key}`).digest().readUInt32BE(0)/4294967296;
    const [lo,hi]=p.ranges[key];data[key]=Math.max(lo,Math.min(hi,Number((lo+(hi-lo)*u).toFixed(3))));
   }
   data.operationTime=Number((p.operationTime+seconds/3600).toFixed(5));data.status=true;
   data.lastTimestamp=timestamp;data.gatewayId=p.gatewayId;
   if(!db.measurements.some(m=>m.sensorId===sensorId&&m.timestamp===timestamp)){
    db.measurements.push({id:`${sensorId}:${at}`,sensorId,timestamp,data});count++;p.generated++;
   }
   p.nextAt+=step*1000;
  }
  if(p.endAt!==null&&p.nextAt>p.endAt){p.enabled=false;p.reason='Duração concluída';}
 }
 return {generated:count,pending:due(db,now)};
}
module.exports={SIGNALS,ATTRIBUTES,SPECS,TYPES,normalize,item,save,remove,program,due,generate,fail};
