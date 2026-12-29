// Run with node tests/test_space.js. Uses the exact function served by the UI.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const src=fs.readFileSync(__dirname+'/../assets/app.js','utf8');
const context={window:{},location:{hash:''}};
vm.runInNewContext(src.slice(0,src.indexOf('async function locate')),context);
const estimate=context.estimate;
const a={private:73728,shared:[['123',2,48*2**30]]};
const b={private:0,shared:a.shared};
assert.match(estimate([a]),/不足 1 MB/);
assert.match(estimate([b]),/^0 B/);
assert.match(estimate([a,b]),/51.54 GB/);
assert.match(estimate([a,b,{private:2**30}]),/52.61 GB/);
assert.equal(estimate([a,{private:0,shared:[['123',2,123]]}]),'暂时无法估算');
assert.equal(estimate([{unknown:true}]),'暂时无法估算');
assert.equal(estimate([]),'0 B');
const hint=rows=>context.advice('微信聊天记录备份',rows).join('');
assert.match(hint([a,b]),/只删一套几乎腾不出空间/);
assert.doesNotMatch(hint([a]),/只删一套/);
assert.doesNotMatch(hint([a,{private:0,shared:[['456',2,48*2**30]]}]),/共用同一批/);
assert.equal(context.nameOf({kind:'崩溃日志'}),context.nameOf({kind:'崩溃转储'}));

vm.runInNewContext(src.slice(src.indexOf('function duration('),src.indexOf('function paintProgress('))+
 src.slice(src.indexOf('function scanMeter('),src.indexOf('async function load(')),context);
const meter=context.scanMeter;
const sample={estimate:1000,count:400,homeDirs:100,elapsed:20,idle:0};
assert.equal(meter(sample).pct,50);
assert.match(meter(sample).info,/20 秒$/);
assert.equal(meter({...sample,previous:1000}).pct,40);
assert.equal(meter({...sample,estimate:0}).pct,null);
assert.equal(meter({...sample,count:1500}).pct,null);
assert.match(meter({...sample,idle:10}).info,/暂时无法估时/);
assert.equal(meter({...sample,phase:'核对重复文件',checked:1,checkTotal:4,phaseElapsed:5}).pct,25);
