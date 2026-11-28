const fs = require('node:fs/promises');
const path = require('node:path');
const seed = require('../seed.json');
const {normalize}=require('./domain.cjs');
const NO_CHANGE=Symbol('NO_CHANGE');

function initial() {
  return {...structuredClone(seed), scenarios: {}, tokenVersion: 0};
}

// Um arquivo JSON e controle de versão para evitar perda de gravações concorrentes.
class JsonStore {
  constructor(backend) { this.backend = backend; }
  async read() {
    for (let attempt = 0; attempt < 12; attempt++) {
      const current = await this.backend.read();
      if (current) { normalize(current.data); return current; }
      if (await this.backend.write(this.backend.initial ? await this.backend.initial(initial()) : initial(), null)) continue;
    }
    throw Object.assign(new Error('Armazenamento ocupado; tente novamente'), {status:503});
  }
  async series(sensorId,start,end) {
    if(this.backend.series)return this.backend.series(sensorId,start,end);
    const {data}=await this.read();
    return data.measurements.filter(m=>m.sensorId===sensorId&&(!start||Date.parse(m.timestamp)>=Date.parse(start))&&(!end||Date.parse(m.timestamp)<=Date.parse(end))).sort((a,b)=>Date.parse(a.timestamp)-Date.parse(b.timestamp));
  }
  async update(change) {
    for (let attempt = 0; attempt < 12; attempt++) {
      const {data, etag} = await this.read();
      const result = change(data);
      if(result===NO_CHANGE)return null;
      if (await this.backend.write(data, etag)) return result;
      await new Promise(resolve => setTimeout(resolve, 30 + Math.random()*100));
    }
    throw Object.assign(new Error('Gravações concorrentes; tente novamente'), {status:503});
  }
}

function blobBackend(sdk = require('@vercel/blob')) {
  const name = process.env.SIM_BLOB_PATH || 'mfm/db.json';
  return {
    async read() {
      const result = await sdk.get(name, {access:'private', useCache:false});
      if (!result) return null;
      return {data:await new Response(result.stream).json(), etag:result.blob.etag};
    },
    async write(data, etag) {
      try {
        await sdk.put(name, JSON.stringify(data), {
          access:'private', addRandomSuffix:false, contentType:'application/json',
          allowOverwrite:etag !== null, ...(etag === null ? {} : {ifMatch:etag})
        });
        return true;
      } catch (error) {
        if (error instanceof sdk.BlobPreconditionFailedError) return false;
        if (etag === null && await sdk.get(name, {access:'private', useCache:false})) return false;
        throw error;
      }
    }
  };
}

function localBackend(file = path.join(__dirname,'../data/db.json')) {
  const crypto = require('node:crypto');
  // Um processo local por arquivo; requisições são serializadas neste backend.
  let queue = Promise.resolve();
  async function read() {
    try {
      const raw = await fs.readFile(file,'utf8');
      return {data:JSON.parse(raw),etag:crypto.createHash('sha256').update(raw).digest('hex')};
    } catch (error) { if (error.code === 'ENOENT') return null; throw error; }
  }
  return {read, write(data,etag) {
    const job = queue.then(async () => {
      const current = await read();
      if ((current?.etag ?? null) !== etag) return false;
      await fs.mkdir(path.dirname(file),{recursive:true});
      await fs.writeFile(file+'.tmp',JSON.stringify(data,null,2));
      await fs.rename(file+'.tmp',file);
      return true;
    });
    queue = job.catch(()=>{});
    return job;
  }};
}
function defaultStore() {
  const {sqliteBackend}=require('./storage-sqlite.cjs');
  return new JsonStore(sqliteBackend());
}
module.exports = {JsonStore, blobBackend, localBackend, defaultStore, NO_CHANGE};
