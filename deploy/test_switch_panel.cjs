/* Run `node deploy/test_switch_panel.cjs` when TypeScript is installed. */
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {execSync} = require('node:child_process');
let ts;
try { ts = require('typescript'); }
catch (_) {
  try { ts = require(path.join(execSync('npm root -g',{encoding:'utf8'}).trim(),'typescript')); }
  catch (_) { console.log('SKIP: TypeScript unavailable'); process.exit(77); }
}
const dir=fs.mkdtempSync(path.join(os.tmpdir(),'scriptbot-panel-'));
process.env.SCRIPTBOT_DATA=dir;
try {
 const text=fs.readFileSync(path.join(__dirname,'bridge-panel-route.ts'),'utf8');
 const js=ts.transpileModule(text,{compilerOptions:{module:ts.ModuleKind.CommonJS,
                          target:ts.ScriptTarget.ES2022,esModuleInterop:true}}).outputText;
 const mod={exports:{}};
 new Function('require','module','exports','process',js)(require,mod,mod.exports,process);
 const GET=mod.exports.GET;
 const panel=async()=>{
  let p;
  await GET({}, {writeHead(code,headers){assert.equal(code,200);
         assert.match(headers['Cache-Control'],/no-store/);},
         end(body){p=JSON.parse(body);}});
  return p;
 };
 const write=(filename,obj)=>fs.writeFileSync(path.join(dir,filename),JSON.stringify(obj));
 (async()=>{
  assert.equal((await panel()).ok,false,'must never select stale session implicitly');
  write('selected-game.json',{placeId:101,requestId:'A',game:'First'});
  assert.equal((await panel()).placeId,101);
  write('game-presence.json',{placeId:101,requestId:'A',connected:true,
                             observedAt:new Date().toISOString()});
  assert.equal((await panel()).reason,'already-connected');
  write('selected-game.json',{placeId:202,requestId:'B',game:'Second'});
  assert.equal((await panel()).placeId,202,'must switch to latest selection');
  write('game-presence.json',{placeId:202,requestId:'B',connected:true,
                             observedAt:'2020-01-01T00:00:00Z'});
  assert.equal((await panel()).placeId,202,'stale ack must not block switch');
  write('game-presence.json',{placeId:202,requestId:'B',connected:true,
                             observedAt:new Date().toISOString()});
  assert.equal((await panel()).reason,'already-connected');
  console.log('PANEL SWITCH TESTS: PASS');
 })().catch(e=>{console.error(e);process.exitCode=1;}).finally(()=>{
   fs.rmSync(dir,{recursive:true,force:true});});
} catch(e){fs.rmSync(dir,{recursive:true,force:true});throw e;}
