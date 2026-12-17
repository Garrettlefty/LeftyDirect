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
 let now=epoch, next=1;
 function elem(id){return elements[id]??=( { textContent:'',innerHTML:'',addEventListener:(event,fn)=>events[id+':'+event]=fn } );}
 const document={hidden:false,getElementById:elem,querySelectorAll:()=>[],addEventListener:(event,fn)=>events[event]=fn};
 vm.runInNewContext(code,{document,window:{addEventListener:(event,fn)=>events[event]=fn},URL, Date:class extends Date {static now(){return now;}},fetch:async()=>({ok:!error,json:async()=>invalid?{}:{products}}),setTimeout:(fn,ms)=>{ assert(ms>=0&&ms<=2147483647);timers.set(next,[now+ms,fn]);return next++;},clearTimeout:id=>timers.delete(id)});
 await new Promise(setImmediate);
 return {document,events,elem,timers,count:()=>elem('result-count').textContent, grid:()=>elem('productGrid').innerHTML,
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
 restored.advance(1500);restored.events.pageshow();assert.equal(restored.count(),'0 clubs found');
 const far=await load('index.html',[club('Far',true,{expires_at:expires(2147485647)})]);
 far.advance(2147483647,true);assert.equal(far.count(),'1 club found');assert.equal(far.timers.size,1);
 far.advance(2000,true);assert.equal(far.count(),'0 clubs found');
 for(const opts of [{error:true},{invalid:true}]) assert.match((await load('index.html',[],opts)).count(),/temporarily unavailable/);
 console.log('PASS: 18 fixture records, search and labels, timed removal, throttled timers + visibility resume, pageshow, long expiry delay, and invalid/unavailable feeds.');
})().catch(e=>{console.error(e);process.exitCode=1;});
