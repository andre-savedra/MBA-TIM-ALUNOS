const fs=require('node:fs'),path=require('node:path');
const dest=path.join(__dirname,'../public/swagger-assets');
fs.mkdirSync(dest,{recursive:true});
for(const name of ['swagger-ui.css','swagger-ui-bundle.js']){
  fs.copyFileSync(path.join(require('swagger-ui-dist').getAbsoluteFSPath(),name),path.join(dest,name));
}
