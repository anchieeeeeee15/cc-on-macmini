const fs=require('fs');const {chromium}=require('playwright');
const S=process.argv[2];
const page_html=fs.readFileSync(S+'/index.html','utf8');
const rows=JSON.parse(fs.readFileSync(S+'/boxes.json','utf8')).rows;
const stub=`<script>
window.__rows=${JSON.stringify(rows)};
const draws={},calcs={};
window.dash={colors:[],data(id){if(id==='boxes')return{status:'ok',data:__rows};if(calcs[id]){return{status:'ok',data:calcs[id].fn(__rows)}}return{status:'missing',data:[]}},
calc(id,o){calcs[id]=o},onData(f){f()},
draw(name,fn){if(fn){draws[name]=fn;return}run(name)},setLink(){},params(){return{}}};
function run(name){const f=draws[name];document.querySelectorAll('[data-draw="'+name+'"]').forEach(el=>{if(typeof f==='function')f(el);else{if(!el.__m){el.__m=f.mount(el)||true}f.update(el,el.__m)}})}
window.__runAll=()=>Object.keys(draws).forEach(run);
</script>`;
const doc=`<!doctype html><html lang="ja"><head><meta charset="utf-8"><style>
:root{--color-fg:#1a1a1a;--color-fg-muted:#6b6b6b;--color-bg:#fff;--color-panel:#f7f7f5;--color-border-line:#e3e3e0;--font-anthropic-sans:system-ui;}
body.dark{--color-fg:#ececec;--color-fg-muted:#9a9a9a;--color-bg:#1c1c1c;--color-panel:#252525;--color-border-line:#3a3a3a}
body{margin:0;background:var(--color-bg)}#dash-root{padding:24px}
</style></head><body><div id="dash-root">${stub}${page_html}</div><script>setTimeout(__runAll,50)</script></body></html>`;
(async()=>{const b=await chromium.launch();
for(const [w,dark,name,click] of [[1280,false,'wide',null],[1280,false,'open','T1'],[420,false,'narrow',null],[1280,true,'dark',null],[420,false,'nopen','V1']]){
 const p=await b.newPage({viewport:{width:w,height:900},deviceScaleFactor:1,reducedMotion:'reduce'});
 const errs=[];p.on('pageerror',e=>errs.push(e.message));p.on('console',m=>{if(m.type()==='error')errs.push(m.text())});
 await p.setContent(doc);if(dark)await p.evaluate(()=>document.body.classList.add('dark'));
 await p.waitForTimeout(400);await p.evaluate(()=>__runAll());await p.waitForTimeout(200);
 if(click){await p.click('[data-box="'+click+'"]');await p.waitForTimeout(300);}
 await p.screenshot({path:S+'/shot_'+name+'.png',fullPage:true});console.log(name,errs.join('|')||'no errors');await p.close()}
await b.close()})();
