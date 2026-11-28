const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const flows=JSON.parse(fs.readFileSync(path.join(__dirname,'../node-red/userdir/flows.json')));
const input=JSON.parse(fs.readFileSync(path.join(__dirname,'../../EdgeComputing/dados/mfm_sensor_ativo_v2.json')));
input.deviceId='300000000000000000000002';
const state={};
const flow={get:k=>state[k],set:(k,v)=>state[k]=v};
const node={error:e=>{throw Error(e)},warn:e=>{throw Error(e)},status:()=>{}};
const env={get:k=>({MFM_MODE:'simulado',MQTT_TEAM:'professor'})[k]};
const run=(name,msg)=>new Function('msg','flow','node','env',flows.find(n=>n.name===name).func)(msg,flow,node,env);
const original=structuredClone(input);
const batch=run('Adaptar',{payload:input,isSimulator:true,coleta:true});
assert.equal(batch.payload.length,input.data.length);
for (let i=0;i<batch.payload.length;i++) {
 const msg=run('Guardar último instante do sensor',{payload:batch.payload[i],coleta:true});
 const output=run('Preparar MQTT',msg);
 assert.equal(output.topic,'senai/tim2026/professor/medicoes/'+input.sensorId);
 assert.deepEqual(JSON.parse(output.payload),{...input,data:[input.data[i]]});
 assert.equal(run('Guardar último instante do sensor',{payload:batch.payload[i],coleta:true}),null);
}
assert.deepEqual(input,original);
console.log('OK: '+input.data.length+' envelopes MFM preservados, tópico por sensor e deduplicação');
