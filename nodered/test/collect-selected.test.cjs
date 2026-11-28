const {test}=require('node:test'),assert=require('node:assert/strict');
const collect=require('../src/collect.cjs');
const flows=require('../node-red/userdir/flows.json');
const a='400000000000000000000001',b='400000000000000000000002';
const stamp='2026-11-28T10:00:00.000Z',newStamp='2026-11-28T10:00:10.000Z';
function response(data,status=200,headers={}){return new Response(JSON.stringify(data),{status,headers:{'x-simulator':'SENAI-MFM',...headers}});}
function options(extra={}){return {base:'https://mfm.example/exchange',apiKey:'chave-teste',sensorIds:[a,b],getToken:()=>null,setToken:()=>{},since:()=>undefined,series:()=>{},warn:()=>{},...extra};}

test('consulta apenas os IDs selecionados, sem login/árvore; filtra por timestamp e mantém ordem',async t=>{
 const calls=[],out=[];t.mock.method(globalThis,'fetch',async(url,opts)=>{
  calls.push(url);assert.equal(opts.headers['X-API-Key'],'chave-teste');assert.equal(opts.headers.Authorization,undefined);
  const id=url.includes(a)?a:b;
  return response({sensorId:id,deviceId:'motor',data:[{timestamp:newStamp,data:{surfaceTemperature:50}},{timestamp:stamp,data:{surfaceTemperature:40}}]});
 });
 const total=await collect(options({sensorIds:[a,b,a],since:id=>id===a?stamp:undefined,series:p=>out.push(p)}));
 assert.equal(total,2);assert.equal(calls.length,2);assert.ok(calls[0].includes('initial_timestamp='+encodeURIComponent(stamp)));
 assert.ok(calls.every(u=>u.includes('/sensors/')&&u.includes('/data')));assert.equal(out[0].data.length,1);assert.equal(out[1].data[0].timestamp,stamp);
});

test('lista vazia/inválida não consulta todos; chave revogada não tenta login; 429 preserva espera',async t=>{
 let count=0;t.mock.method(globalThis,'fetch',async()=>{count++;return response({},401);});
 await assert.rejects(collect(options({sensorIds:[]})),/sensorId/);await assert.rejects(collect(options({sensorIds:['ID_ERRADO']})),/sensorId/);assert.equal(count,0);
 await assert.rejects(collect(options()),e=>e.status===401);assert.equal(count,1);
 globalThis.fetch=async()=>response({},429,{'retry-after':'35'});
 await assert.rejects(collect(options()),e=>e.status===429&&e.retryAfter===35);
});

test('sem API key preserva login Bearer e renova uma vez após 401',async t=>{
 let token='antigo',logins=0,reads=0;t.mock.method(globalThis,'fetch',async(url,opts)=>{
  if(url.endsWith('/auth')){logins++;return response({token:'novo'});}
  reads++;if(opts.headers.Authorization==='Bearer antigo')return response({},401);
  assert.equal(opts.headers.Authorization,'Bearer novo');return response({sensorId:a,deviceId:'motor',data:[]});
 });
 await collect(options({apiKey:'',sensorIds:[a],getToken:()=>token,setToken:t=>token=t}));assert.equal(logins,1);assert.equal(reads,2);
});

test('falha em um sensor não impede o próximo; envelope trocado não é publicado',async t=>{
 const warnings=[],out=[];t.mock.method(globalThis,'fetch',async url=>response({sensorId:b,deviceId:'motor',data:[{timestamp:stamp,data:{surfaceTemperature:40}}]}));
 await collect(options({warn:x=>warnings.push(x),series:p=>out.push(p)}));assert.equal(warnings.length,1);assert.equal(out.length,1);assert.equal(out[0].sensorId,b);
});

test('fluxo preserva pausa/manual, checkpoint por sensor e contrato MQTT',async()=>{
 const byName=name=>flows.find(n=>n.name===name);
 const map=new Map(),contextMap=new Map(),sent=[];
 const flow={get:k=>map.get(k),set:(k,v)=>map.set(k,v)},context={get:k=>contextMap.get(k),set:(k,v)=>contextMap.set(k,v)};
 const env={get:k=>({MFM_MODE:'simulado',MFM_BASE_URL:'https://mfm.example/exchange',MFM_API_KEY:'teste',MQTT_TEAM:'equipe01'})[k]};
 const node={send:m=>sent.push(m),warn:()=>{},status:()=>{}};let cycles=0;
 const global={get:()=>async options=>{cycles++;assert.deepEqual(options.sensorIds,[a,b]);assert.equal(options.apiKey,'teste');return 2;}};
 const AsyncFunction=Object.getPrototypeOf(async function(){}).constructor;
 const run=new AsyncFunction('msg','flow','context','env','node','global',byName('Coleta de novos dados').func);
 for(const topic of ['pausar','timer','manual','retomar','timer'])await run({topic},flow,context,env,node,global);
 assert.equal(cycles,3);
 const guard=new Function('msg','flow',byName('Guardar último instante do sensor').func);
 const mqtt=new Function('msg','env','node',byName('Preparar MQTT').func);
 const record=id=>({coleta:true,payload:{deviceId:'motor',sensorId:id,data:[{timestamp:stamp,data:{surfaceTemperature:42,velX:1.7,status:true}}]}});
 assert.ok(guard(record(a),flow));assert.equal(guard(record(a),flow),null);assert.ok(guard(record(b),flow));
 const msg=mqtt(record(a),env,node),payload=JSON.parse(msg.payload);
 assert.equal(msg.topic,'senai/tim2026/equipe01/medicoes/'+a);assert.deepEqual(payload,record(a).payload);
 assert.equal(flows.find(n=>n.id==='2f8ceafe78737427').wires[0][0],byName('Coleta de novos dados').id);
 assert.equal(flows.find(n=>n.id==='96e6b1db122954c2').repeat,'2');
});
