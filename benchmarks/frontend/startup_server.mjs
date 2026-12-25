// Pre-compress before starting the clock. Only serve files listed in the verified manifest.
import {createServer} from 'node:http';
import {readFileSync, writeFileSync, appendFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {gzipSync,brotliCompressSync,constants} from 'node:zlib';
const files=new Map(), sizes={};
const types={html:'text/html; charset=utf-8',js:'text/javascript',mjs:'text/javascript',json:'application/json'};
const hash=buf=>createHash('sha256').update(buf).digest('hex');
for(const [key,manifest] of Object.entries(JSON.parse(readFileSync('manifest.json')))){
  sizes[key]={};
  for(const [name,expected] of Object.entries(manifest)){
    const buf=readFileSync('public/'+key+'/'+name);
    if(hash(buf)!==expected) throw Error('changed '+key);
    const entries={identity:buf,gzip:gzipSync(buf,{level:9}),br:brotliCompressSync(buf,{params:{[constants.BROTLI_PARAM_QUALITY]:11}})};
    files.set(key+'/'+name,entries);
    sizes[key][name]=Object.fromEntries(Object.entries(entries).map(([k,b])=>[k,b.length]));
  }
}
writeFileSync('sizes.json',JSON.stringify(sizes,null,2));
const server=createServer((req,res)=>{
  const [,run,enc,...parts]=req.url.split('/');
  const path=parts.join('/');
  const buf=files.get(path)?.[enc];
  if(!Buffer.isBuffer(buf)||req.method!=='GET'){res.writeHead(404);res.end();return}
  res.setHeader('Content-Type',types[path.split('.').pop()]);
  res.setHeader('Cache-Control','private,max-age=3600');
  if(enc!=='identity')res.setHeader('Content-Encoding',enc);
  res.setHeader('Content-Length',buf.length);
  res.end(buf);
  appendFileSync('requests.jsonl',JSON.stringify({run,enc,path,bytes:buf.length})+'\n');
});
server.listen(0,'127.0.0.1',()=>console.log(server.address().port));
