const {dedupeEvents}=require("../trader/dashboard.js");
const assert=require("node:assert/strict");
const repeated=[{id:"one",title:"A"},{id:"two",title:"B"},{id:"one",title:"A updated"},{title:"invalid"}];
assert.deepEqual(dedupeEvents(repeated),[{id:"one",title:"A updated"},{id:"two",title:"B"}]);
assert.deepEqual(dedupeEvents(dedupeEvents(repeated)),dedupeEvents(repeated));
console.log("Frontend stable-ID dedupe passed");
