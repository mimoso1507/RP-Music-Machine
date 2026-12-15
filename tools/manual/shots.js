// Pantallazos del manual: python3 tools/dev_server.py (puerto 8091) y luego  node tools/manual/shots.js
const {chromium}=require('playwright');const fs=require('fs');
const OUT=process.env.OUT||'midistudio/static/manual';
(async()=>{
 const b=await chromium.launch();
 const p=await b.newPage({viewport:{width:430,height:900},deviceScaleFactor:1});
 p.on('pageerror',e=>console.log('ERR',e.message));
 await p.goto('http://localhost:8091/');await p.waitForTimeout(1500);
 await p.screenshot({path:OUT+'/cabecera.png',clip:{x:0,y:0,width:430,height:110}});
 await p.addStyleTag({content:'header,nav,#tabs{position:static !important}'});
 const tabs=await p.$$eval('#tabs button',bs=>bs.map(b=>b.dataset.tab));
 const dump={};
 fs.mkdirSync(OUT,{recursive:true});
 for(const t of tabs){
  if(t==='mezcla'||t==='piano')await p.setViewportSize({width:900,height:460});await p.$eval(`#tabs button[data-tab="${t}"]`,b=>b.click());await p.waitForTimeout(900);
  const cards=await p.$$(`#${t} .card`);
  dump[t]=[];
  let i=0;
  for(const c of cards){
    i++;
    const title=await c.$eval('h2',h=>h.childNodes[0].textContent.trim()).catch(()=>'');
    const txt=await c.evaluate(e=>{
      const o=[];
      e.querySelectorAll('label,button,summary,h3,.hint,option,th,span.value').forEach(x=>{const s=x.innerText.trim().replace(/\s+/g,' ');if(s&&s.length<300)o.push(x.tagName.toLowerCase()+': '+s)});
      return o});
    const f=`${t}-${i}.png`;
    await c.screenshot({path:`${OUT}/${f}`,timeout:8000}).catch(e=>console.log('SKIP',f,e.message.split('\n')[0]));
    dump[t].push({title,file:f,items:[...new Set(txt)]});
  }
  if(t==='mezcla'||t==='piano')await p.setViewportSize({width:430,height:900});
 }
 fs.writeFileSync(OUT+'/dump.json',JSON.stringify(dump,null,1));
 console.log(Object.entries(dump).map(([k,v])=>k+':'+v.length).join(' '));
 await b.close()})()
