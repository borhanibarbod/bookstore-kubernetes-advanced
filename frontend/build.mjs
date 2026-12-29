import {build} from 'esbuild';
import {mkdir,copyFile,readFile,readdir} from 'node:fs/promises';
import {createRequire} from 'node:module';
import {dirname,join} from 'node:path';
const require=createRequire(import.meta.url);
const dir=dirname(require.resolve('swagger-ui-dist/package.json'));
await mkdir('dist/swagger',{recursive:true});
await build({entryPoints:['src/App.jsx'],bundle:true,minify:true,format:'esm',target:'es2022',outfile:'dist/app.js',legalComments:'linked',jsx:'automatic'});
for(const file of ['index.html','docs.html','docs.js']) await copyFile('public/'+file,'dist/'+file);
for(const file of ['swagger-ui.css','swagger-ui-bundle.js','LICENSE','NOTICE','swagger-ui-bundle.js.LICENSE.txt'])await copyFile(join(dir,file),'dist/swagger/'+file);

// Retain license notices shipped by production packages whose code may be bundled.
const lock=JSON.parse(await readFile("package-lock.json","utf8"));
await mkdir("dist/licenses",{recursive:true});
for(const [path,entry] of Object.entries(lock.packages)){
  if(!path.startsWith("node_modules/")||entry.dev)continue;
  const files=await readdir(path).catch(()=>[]);
  for(const file of files){
    if(!/^(license|copying|notice)(\.[a-z0-9]+)?$/i.test(file))continue;
    const dest=path.slice("node_modules/".length).replace(/[^a-zA-Z0-9@._-]/g,"_");
    await copyFile(join(path,file),join("dist/licenses",dest+"-"+file));
  }
}
