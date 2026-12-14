import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { validateScene, sample, recompile, shotList } from "../src/scene/core.ts";

const fixture = readFileSync(new URL("../src/scene/arrival.json", import.meta.url),"utf8");
const load = () => validateScene(JSON.parse(fixture));

test("arrival: both endpoints, hold, reverse and fade are exact after random seeks", () => {
  const scene = load();
  const before = JSON.stringify(scene);
  for (const [frame,x] of [[119,160],[59,1120],[0,160],[60,1120],[90,1120],[89,1120],[119,160]]) {
    assert.equal(sample(scene,frame)[0].x,x);
  }
  assert.equal(sample(scene,0)[1].opacity,0);
  assert.equal(sample(scene,11)[1].opacity,1);
  assert.equal(sample(scene,6)[1].opacity,1-(1-6/11)**2);
  assert.equal(sample(scene,30)[0].x,160+960*30/59);
  assert.equal(JSON.stringify(scene),before);
  assert.throws(()=>sample(scene,120));
  assert.throws(()=>sample(scene,-1));
  assert.throws(()=>sample(scene,0.5));
});

test("single-frame segment immediately lands at its end; gaps hold the latest value", () => {
  const s=load();
  s.clips[0].start=23;
  s.clips[0].end=24;
  validateScene(s);
  assert.equal(sample(s,22)[0].x,160);
  assert.equal(sample(s,23)[0].x,1120);
  assert.equal(sample(s,24)[0].x,1120);
  assert.match(shotList(s)[1].actions,/保持/);
});

test("sampling is independent of node and clip insertion order", () => {
  const s=load();
  const reordered=load();
  reordered.nodes.reverse();
  reordered.clips.reverse();
  validateScene(reordered);
  for(let i=0;i<120;i++) assert.deepEqual(sample(reordered,i),sample(s,i));
});

test("local recompilation updates only the selected track and preserves locks",()=>{
  const s=load();
  const patch={id:"dot1",shape:"rect",clip:{id:"go",to:920,ease:"outQuad"}};
  const next=recompile(s,patch,new Set(["title1"]));
  assert.deepEqual(next.nodes[1],s.nodes[1]);
  assert.equal(next.nodes[0].width,72);
  assert.equal(next.clips[2].from,920);
  assert.equal(sample(next,90)[0].x,920);
  assert.equal(sample(next,119)[0].x,160);
  assert.deepEqual(s,load());
  assert.throws(()=>recompile(s,patch,new Set(["dot1"])));
  assert.throws(()=>recompile(s,{...patch,id:"title1"},new Set()));
  assert.throws(()=>recompile(s,{...patch,clip:{...patch.clip,to:Infinity}},new Set()));
});

test("imports are declarative: no unknown code, URLs, dangling refs, invalid ranges or conflicts",()=>{
  for(const corrupt of [
    s=>s.schema="cde.scene/2", s=>s.profile="unknown", s=>s.clips[0].op="code",
    s=>s.camera.mode="pan", s=>s.nodes[0].type="constructor", s=>s.nodes[0].x=Infinity,
    s=>s.nodes[0].src="file:///example", s=>s.nodes[0].fill="red", s=>s.nodes[0].id="title1",
    s=>s.nodes[1].font="url(https://example.invalid)", s=>s.canvas.frames=100000,
    s=>s.clips[0].node="unknown", s=>s.clips[0].property="__proto__", s=>s.clips[0].ease="eval",
    s=>s.clips[1].start=-1, s=>s.clips[2].start=59, s=>s.clips[2].from=42,
    s=>s.cues[0].clip_ids.push("go"), s=>s.cues[1].range[1]--,s=>s.cues[0].clip_ids.pop(),
    s=>s.assets.push({id:"sprite",url:"https://example.invalid/x.png",width:1,height:1,sha256:"0".repeat(64)}),
    s=>s.nodes.push({...s.nodes[0],type:"sprite",id:"ghost",width:1,height:1,asset_id:"missing"}),
  ]) {
    const s=load();corrupt(s);
    assert.throws(()=>validateScene(s),/场景校验失败/,corrupt.toString());
  }
});
