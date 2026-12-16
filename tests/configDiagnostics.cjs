const assert = require('node:assert/strict');
const {configDiagnostics: check} = require('../panel_overrides/resources/scripts/components/server/files/configDiagnostics.ts');
for(const [path,good,bad] of [
 ['server.properties','server-port=25565\nonline-mode=true','server-port=0\nonline-mode=maybe'],
 ['test.json','{"a":2}','{"a":}'], ['config.yml','a: 1','a: ['],['test.toml','x=3','x=']
]) {
 assert.deepEqual(check(path,good),[]);
 assert.ok(check(path,bad)[0].line>=1);
}
assert.deepEqual(check('app.js','x='),[]);
console.log('configuration checks passed');
