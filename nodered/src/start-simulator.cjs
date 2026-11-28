// O mesmo backend da versão Azure, com o .env já usado pelo Node-RED.
require('./env.cjs');
process.env.PORT=process.env.SIM_PORT || '3000';
process.env.HOST='127.0.0.1';
// Assets locais: funciona sem CDN/internet depois de npm install.
require('../simulador/scripts/assets.cjs');
require('../simulador/src/local.cjs');
