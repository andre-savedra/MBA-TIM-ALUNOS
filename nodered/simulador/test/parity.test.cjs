const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),crypto=require('node:crypto');
const path=require('node:path');
const spec=require('../public/openapi.json');
test('Swagger completo, servidor relativo e sensor da Aula4 no banco inicial',()=>{
 assert.equal(Object.keys(spec.paths).length,30);
 assert.equal(spec.servers[0].url,'/');
 assert.ok(spec.paths['/__sim/keys']);
 assert.ok(spec.paths['/__sim/sensors/{id}/program']);
 assert.ok(spec.paths['/exchange/sensors/{sensorId}/data']);
 const seed=require('../seed.json');
 const sid='0cdf340984cbae93dcc4d193';
 assert.ok(seed.sensors.some(s=>s.sensorId===sid&&s.deviceId==='300000000000000000000002'));
 assert.equal(seed.measurements.filter(m=>m.sensorId===sid).length,194);
});
