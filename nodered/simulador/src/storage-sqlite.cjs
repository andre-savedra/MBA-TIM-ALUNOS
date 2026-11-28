const fs=require('node:fs');
const path=require('node:path');
const {DatabaseSync}=require('node:sqlite');
function sqliteBackend(file=process.env.SIM_DB_PATH||path.join(__dirname,'../data/mfm.sqlite')){
 fs.mkdirSync(path.dirname(file),{recursive:true});
 const db=new DatabaseSync(file);
 db.exec('PRAGMA journal_mode=WAL; PRAGMA busy_timeout=5000; PRAGMA foreign_keys=ON; CREATE TABLE IF NOT EXISTS state(id INTEGER PRIMARY KEY CHECK(id=1), version INTEGER NOT NULL, data TEXT NOT NULL); CREATE TABLE IF NOT EXISTS measurements(sensor_id TEXT NOT NULL, timestamp TEXT NOT NULL, data TEXT NOT NULL, PRIMARY KEY(sensor_id,timestamp));');
 return {
  kind:'sqlite',close:()=>db.close(),
  async read(){const row=db.prepare('SELECT version,data FROM state WHERE id=1').get();return row?{data:{...JSON.parse(row.data),measurements:[]},etag:String(row.version)}:null;},
  async write(data,etag){
   db.exec('BEGIN IMMEDIATE');
   try {
    const row=db.prepare('SELECT version FROM state WHERE id=1').get();
    if((row?String(row.version):null)!==etag){db.exec('ROLLBACK');return false;}
    const {measurements=[],deletedSensorIds=[],...config}=data;
    db.prepare('INSERT INTO state(id,version,data) VALUES(1,?,?) ON CONFLICT(id) DO UPDATE SET version=excluded.version,data=excluded.data').run((row?.version||0)+1,JSON.stringify(config));
    const insert=db.prepare('INSERT OR IGNORE INTO measurements(sensor_id,timestamp,data) VALUES(?,?,?)');
    for(const m of measurements)insert.run(m.sensorId,new Date(m.timestamp).toISOString(),JSON.stringify(m.data));
    for(const id of deletedSensorIds)db.prepare('DELETE FROM measurements WHERE sensor_id=?').run(id);
    db.exec('COMMIT');return true;
   } catch(e){db.exec('ROLLBACK');throw e;}
  },
  async series(sensorId,start,end){return db.prepare('SELECT timestamp,data FROM measurements WHERE sensor_id=? AND (? IS NULL OR timestamp>=?) AND (? IS NULL OR timestamp<=?) ORDER BY timestamp').all(sensorId,start||null,start||null,end||null,end||null).map(r=>({sensorId,timestamp:r.timestamp,data:JSON.parse(r.data)}));},
  hasMeasurement(sensorId,timestamp){return !!db.prepare('SELECT 1 FROM measurements WHERE sensor_id=? AND timestamp=?').get(sensorId,timestamp);}
 };
}
module.exports={sqliteBackend};
