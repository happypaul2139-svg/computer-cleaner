// Run with node tests/test_space.js. Uses the exact function served by the UI.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const src=fs.readFileSync(__dirname+'/../assets/app.js','utf8');
const context={window:{},location:{hash:''}};
vm.runInNewContext(src.slice(0,src.indexOf('async function locate')),context);
const estimate=context.estimate;
const a={private:73728,shared:[['123',2,48*2**30]]};
const b={private:0,shared:a.shared};
assert.match(estimate([a]),/72 KiB/);
assert.match(estimate([b]),/^0 B/);
assert.match(estimate([a,b]),/48 GiB/);
assert.match(estimate([a,b,{private:2**30}]),/49 GiB/);
assert.equal(estimate([a,{private:0,shared:[['123',2,123]]}]),'未知');
assert.equal(estimate([{unknown:true}]),'未知');
assert.equal(estimate([]),'0 B');
