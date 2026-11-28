const {createApp}=require('./app.cjs');
if(process.env.NODE_ENV==='production'&&(!process.env.SIM_PASSWORD||!process.env.SIM_JWT_SECRET))throw new Error('Configure SIM_PASSWORD e SIM_JWT_SECRET');
const app=createApp();
const server=app.listen(Number(process.env.PORT||3000),process.env.HOST||'127.0.0.1',()=>console.log('Simulador MFM disponível na porta '+(process.env.PORT||3000)));
let lastError=0;
async function run(){try{await app.locals.tick();}catch(e){if(Date.now()-lastError>30000){console.error('Programador indisponível:',e.name);lastError=Date.now();}}}
const timer=setInterval(run,1000);run();
for(const signal of ['SIGINT','SIGTERM'])process.on(signal,()=>{clearInterval(timer);server.close(()=>{app.locals.close();process.exit(0);});});
