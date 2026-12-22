const assert = require('node:assert/strict'), fs = require('node:fs'), vm = require('node:vm');
const path = require('node:path');
const repo = path.resolve(__dirname, '..');
const epoch = Date.parse('2026-12-17T22:00Z');
function expires(ms){ return new Date(epoch+ms).toISOString(); }
function club(name, paid=true, extra={}){
 return {name,brand:'Test',retailer:'Fixture',hand:'left',category:'driver',stock_status:'in_stock',expires_at:expires(3600000),[paid?'affiliate_url':'retailer_url']:'https://retailer.example/item',...extra};
}
async function load(html,products,{error=false, invalid=false}={}){
 const code=fs.readFileSync(path.join(repo, html),'utf8').match(/<script>([\s\S]*?)<\/script>/)[1];
 const events={}, elements={}, timers=new Map();
 let now=epoch, next=1, calls=0, nextResponse;
 let response={ok:!error,json:async()=>invalid?{}:{products}};
 const flush=()=>new Promise(setImmediate);
 function elem(id){return elements[id]??=( { textContent:'',innerHTML:'',addEventListener:(event,fn)=>events[id+':'+event]=fn } );}
 const document={hidden:false,getElementById:elem,querySelectorAll:()=>[],addEventListener:(event,fn)=>events[event]=fn};
 vm.runInNewContext(code,{document,window:{addEventListener:(event,fn)=>events[event]=fn},URL, Date:class extends Date {static now(){return now;}},fetch:async(_url,opts)=>{assert.equal(opts.cache,'no-store');calls++;const pending=nextResponse;nextResponse=undefined;return pending??response;},setTimeout:(fn,ms)=>{ assert(ms>=0&&ms<=2147483647);timers.set(next,[now+ms,fn]);return next++;},clearTimeout:id=>timers.delete(id)});
 await flush();
 return {document,events,elem,timers,flush,calls:()=>calls,
 respond:(value)=>{response=value;}, delayNext:()=>{let complete;nextResponse=new Promise(resolve=>{complete=resolve;});return complete;},count:()=>elem('result-count').textContent, grid:()=>elem('productGrid').innerHTML,
 advance:(delta,run=false)=>{now+=delta;if(run){for(const [id,[due,fn]] of [...timers])if(due<=now&&timers.delete(id))fn();}}};
}
(async()=>{
 const cases=[club('Paid'),club('Unpaid',false),club('Sold',true,{stock_status:'sold'}),club('Unknown',true,{stock_status:'unknown'}),
 club('Expired',true,{expires_at:expires(-1)}),club('Boundary',true,{expires_at:expires(0)}),
 club('Invalid',true,{expires_at:'nope'}),club('No expiry',true,{expires_at:undefined}),club('No stock',true,{stock_status:undefined}),
 club('Right',true,{hand:'right'}),club('Bad cat',true,{category:'constructor'}),club('Both',true,{retailer_url:'https://other.example'}),
 club('Null direct',true,{retailer_url:null}),club('No link',true,{affiliate_url:undefined}),
 club('HTTP',true,{affiliate_url:'http://unsafe.example'}),club('Sold direct',false,{stock_status:'sold'}),
 club('Expired direct',false,{expires_at:expires(-1)}),null];
 const fixed=await load('index.html',cases);
 assert.equal(fixed.count(),'2 clubs found');assert.equal(fixed.elem('stat-count').textContent,2);
 assert.equal(fixed.elem('stat-retailers').textContent,1);
 assert.match(fixed.grid(),/Test Paid[\s\S]*?Paid link[\s\S]*?nofollow sponsored noopener/);
 assert.match(fixed.grid(),/Test Unpaid[\s\S]*?Non-affiliate link/);
 fixed.events['searchBox:input']({target:{value:'Unpaid'}});assert.equal(fixed.count(),'1 club found');
 const timed=await load('index.html',[club('Short Paid',true,{expires_at:expires(1000)}),club('Short Direct',false,{expires_at:expires(2000)})]);
 assert.equal(timed.timers.size,1);
 timed.advance(1000,true);assert.equal(timed.count(),'1 club found');assert(timed.grid().includes('Short Direct'));
 timed.advance(1000,true);assert.equal(timed.count(),'0 clubs found');assert.equal(timed.elem('stat-retailers').textContent,0);
 const paused=await load('index.html',[club('Resume',true,{expires_at:expires(1000)}),club('Resume Direct',false,{expires_at:expires(1000)})]);
 paused.document.hidden=true;paused.advance(1000);paused.events.visibilitychange();assert.equal(paused.count(),'2 clubs found');
 paused.document.hidden=false;paused.events.visibilitychange();assert.equal(paused.count(),'0 clubs found');assert.equal(paused.timers.size,0);
 const restored=await load('index.html',[club('Cached',true,{expires_at:expires(1000)})]);
 restored.advance(1500);restored.events.pageshow({persisted:true});assert.equal(restored.count(),'0 clubs found');await restored.flush();assert.equal(restored.count(),'0 clubs found');
 const far=await load('index.html',[club('Far',true,{expires_at:expires(2147485647)})]);
 far.advance(2147483647,true);assert.equal(far.count(),'1 club found');assert.equal(far.timers.size,1);
 far.advance(2000,true);assert.equal(far.count(),'0 clubs found');
 for(const opts of [{error:true},{invalid:true}]) assert.match((await load('index.html',[],opts)).count(),/temporarily unavailable/);
 const ret=await load('index.html',[club('Before return'),club('Remaining',false)]);
 ret.events.pageshow({persisted:false});assert.equal(ret.calls(),1);
 ret.document.hidden=true;ret.events.visibilitychange();assert.equal(ret.calls(),1);
 ret.respond({ok:true,json:async()=>({products:[club('Before return',true,{stock_status:'sold'}),club('Remaining',false)]})});
 ret.document.hidden=false;ret.events.visibilitychange();
 ret.events.pageshow({persisted:true});await ret.flush();assert.equal(ret.calls(),2);
 assert.equal(ret.count(),'1 club found');assert(!ret.grid().includes('Before return'));assert.match(ret.grid(),/Remaining/);
 assert.equal(ret.elem('stat-count').textContent,1);
 // Persisted restoration may arrive before visibilitychange; coalesce both.
 ret.events.pagehide({persisted:true});ret.respond({ok:true,json:async()=>({products:[]})});
 ret.events.pageshow({persisted:true});await ret.flush();ret.events.visibilitychange();await ret.flush();
 assert.equal(ret.calls(),3);assert.equal(ret.count(),'0 clubs found');assert.equal(ret.elem('stat-count').textContent,0);
 assert.equal(ret.timers.size,0);
 // A failed or malformed refresh cannot resurrect a removed listing or extend expiry.
 ret.events.pagehide({persisted:true});ret.respond({ok:false});ret.events.pageshow({persisted:true});await ret.flush();
 assert.equal(ret.count(),'0 clubs found');
 ret.events.pagehide({persisted:true});ret.respond({ok:true,json:async()=>({})});ret.events.pageshow({persisted:true});await ret.flush();
 assert.equal(ret.count(),'0 clubs found');
 const offline=await load('index.html',[club('Offline soon',true,{expires_at:expires(1000)})]);
 offline.document.hidden=true;offline.events.visibilitychange();offline.advance(500);
 offline.respond({ok:false});offline.document.hidden=false;offline.events.visibilitychange();await offline.flush();
 assert.equal(offline.count(),'1 club found');offline.advance(500,true);assert.equal(offline.count(),'0 clubs found');
 // Older requests resolving late must not replace the latest successful snapshot.
 const race=await load('index.html',[club('Old')]);race.document.hidden=true;race.events.visibilitychange();
 const finishOld=race.delayNext();race.document.hidden=false;race.events.visibilitychange();
 race.document.hidden=true;race.events.visibilitychange();race.respond({ok:true,json:async()=>({products:[]})});
 race.document.hidden=false;race.events.visibilitychange();await race.flush();assert.equal(race.count(),'0 clubs found');
 finishOld({ok:true,json:async()=>({products:[club('Old')]})});await race.flush();
 assert.equal(race.count(),'0 clubs found');assert.equal(race.calls(),3);
 console.log('PASS: 18 fixture records, search and labels, timed removal, throttled timers + visibility resume, pageshow, long expiry delay, invalid/unavailable feeds, authoritative return refresh, coalescing, offline expiry, and response ordering.');
})().catch(e=>{console.error(e);process.exitCode=1;});
