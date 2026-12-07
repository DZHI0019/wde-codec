// Reproducible static-site build, Node.js 22+, no npm packages or network.
import {readFile, writeFile, mkdir, rm, copyFile} from "node:fs/promises";
import {resolve,join} from "node:path";
import {fileURLToPath} from "node:url";
const root=resolve(fileURLToPath(new URL("..",import.meta.url)));
const src=join(root,"src","wde","player"), out=join(root,"dist","web");
const assets=["app.js","decoder.js","encoder.js","style.css","tokens.css",
  "fonts/Poppins-Regular.ttf","fonts/Poppins-SemiBold.ttf","fonts/Righteous-Regular.ttf",
  "fonts/Poppins-OFL.txt","fonts/Righteous-OFL.txt","fonts/SHA256SUMS.txt"];
const policy="default-src 'self'; script-src 'self'; style-src 'self'; font-src 'self'; "+
  "img-src 'self' data:; media-src 'self' blob:; connect-src 'none'; "+
  "object-src 'none'; base-uri 'none'; form-action 'none'";
await rm(out,{recursive:true,force:true}); // only the generated, fixed dist/web directory
await mkdir(join(out,"fonts"),{recursive:true});
for(const file of assets)await copyFile(join(src,file),join(out,file));
const html=await readFile(join(src,"index.html"),"utf8");
if(!html.includes("<head>"))throw Error("Invalid entry page");
await writeFile(join(out,"index.html"),html.replace("<head>",
  '<head>\n    <meta http-equiv="Content-Security-Policy" content="'+policy+'" />\n    <meta name="referrer" content="no-referrer" />'));
await writeFile(join(out,".nojekyll"),"");
console.log("Static deployment ready: dist/web/index.html");
