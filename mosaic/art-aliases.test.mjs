import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import test from 'node:test';

const aliases=JSON.parse(await readFile(new URL('./art-aliases.json',import.meta.url),'utf8'));
for(const [id,{route,target}] of Object.entries(aliases)){
  test(`the former duplicate ${id} keeps its permanent link`,async()=>{
    const html=await readFile(new URL(`./art/${route}/index.html`,import.meta.url),'utf8');
    assert.ok(html.includes(`target.searchParams.set('work','${target}')`));
    assert.ok(!html.includes(`target.searchParams.set('work','${id}')`));
  });
}
