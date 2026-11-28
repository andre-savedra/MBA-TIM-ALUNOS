const fs=require('node:fs');
const {sqliteBackend}=require('../src/storage-sqlite.cjs');
const {normalize}=require('../src/domain.cjs');
(async()=>{
 const file=process.argv[2];if(!file)throw Error('Uso: npm run import:json -- /caminho/db.json (pare o servidor; banco destino precisa estar vazio)');
 const data=JSON.parse(fs.readFileSync(file,'utf8'));
 for(const k of ['sites','plants','devices','sensors','measurements','events'])if(!Array.isArray(data[k]))throw Error('JSON completo inválido: '+k);
 data.tokenVersion??=0;normalize(data);
 // Programas antigos não devem começar a gerar automaticamente na migração.
 for(const p of Object.values(data.programs)){p.enabled=false;p.reason='Importado; reconfigure para iniciar';}
 const backend=sqliteBackend();
 try{if(await backend.read())throw Error('O banco destino já contém dados. Nenhum dado foi sobrescrito.');await backend.write(data,null);console.log('JSON importado para SQLite.');}finally{backend.close();}
})().catch(e=>{console.error(e.message);process.exitCode=1;});
