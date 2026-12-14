// The player is deliberately independent of the director, the DOM and wall time.
export type SceneNode = {
  id: string; type: "circle" | "text" | "counter" | "rect" | "sprite";
  x: number; y: number; z: number; opacity: number; fill?: string; scale?: number; rotation?: number;
  r?: number; width?: number; height?: number; text?: string; size?: number;
  font?: string; value?: number; suffix?: string; decimals?: number; asset_id?: string;
};
export type Property = "x" | "y" | "opacity" | "scale" | "rotation" | "width" | "height" | "value";
export type Clip = {
  id:string; node:string; property:Property; start:number; end:number;
  from:number; to:number; ease:"linear" | "outQuad";
};
type Asset = { id:string; url:string; width:number; height:number; sha256:string };
export type Cue = { id:string; range:[number,number]; clip_ids:string[]; module_hint:string|null };
export interface SceneV1 {
  schema:"cde.scene/1"; profile:"core2d/1"; seed:number;
  canvas:{width:number;height:number;fps:number;frames:number;background:string};
  camera:{mode:"fixed"}; assets:Asset[]; nodes:SceneNode[]; clips:Clip[]; cues:Cue[]; preview_only?:boolean;
}

function check(condition: unknown, message: string): asserts condition {
  if (!condition) throw new Error("场景校验失败：" + message);
}
const id = (s:unknown) => typeof s === "string" && /^[A-Za-z_][A-Za-z0-9_-]{0,63}$/.test(s);
const hex = (s:unknown) => typeof s === "string" && /^#[a-fA-F0-9]{6}$/.test(s);
const num = (v:unknown, min:number, max:number) =>
  typeof v === "number" && Number.isFinite(v) && v >= min && v <= max;
const int = (v:unknown, min:number, max:number) => Number.isInteger(v) && num(v,min,max);
function keys(obj:unknown, names:string, label:string) {
  check(obj && typeof obj === "object" && !Array.isArray(obj), label+" 不是对象");
  const allowed = names.split(" ");
  for (const key of Object.keys(obj)) check(allowed.includes(key),label+" 未知字段 "+key);
}
function list(arr:unknown, max:number, label:string, min=0) {
  check(Array.isArray(arr) && arr.length >= min && arr.length <= max, label+" 数量错误");
}
function unique(items:{id:string}[], label:string) {
  const seen=new Set<string>();
  for(const item of items) {
    check(id(item?.id) && !seen.has(item.id), label+" ID 非法或重复");
    seen.add(item.id);
  }
  return seen;
}
const base = "id type x y z opacity fill scale rotation";
const fields:Record<SceneNode["type"],string> = {
  circle:"r", rect:"width height", sprite:"width height asset_id",
  text:"text size font", counter:"value suffix size font decimals"
};
const ranges:Record<Property,[number,number]> = {
  x:[-10000,10000],y:[-10000,10000],opacity:[0,1],scale:[0,10],
  rotation:[-3600,3600],width:[0,4096],height:[0,4096],value:[-1e12,1e12]
};
function initial(n: SceneNode, p:Property): number {
  return n[p] ?? (p === "scale" ? 1 : 0);
}
export function validateScene(raw:unknown):SceneV1 {
  keys(raw,"schema profile seed canvas camera assets nodes clips cues preview_only","scene");
  const s=raw as SceneV1;
  check(s.schema==="cde.scene/1" && s.profile==="core2d/1","不支持的脚本版本");
  check(int(s.seed,0,2147483647) && (s.preview_only===undefined || typeof s.preview_only==="boolean"),"seed 或 preview_only");
  keys(s.camera,"mode","camera");
  check(s.camera.mode==="fixed","仅支持固定机位");
  keys(s.canvas,"width height fps frames background","canvas");
  const {width,height,fps,frames,background}=s.canvas;
  check(width===1280 && height===720 && int(fps,1,60) && int(frames,1,120*fps) && hex(background),"画布或帧数超出范围");
  list(s.assets,32,"资源");list(s.nodes,64,"节点",1);list(s.clips,512,"动作");list(s.cues,128,"分镜",1);
  const assets=unique(s.assets,"资源");
  unique(s.nodes,"节点");unique(s.clips,"动作");unique(s.cues,"分镜");
  let pixels=0;
  for(const a of s.assets) {
    keys(a,"id url width height sha256","asset");
    check(a.url==="/prefabs/"+a.id+".png" && typeof a.sha256==="string" && /^[0-9a-f]{64}$/.test(a.sha256)
      && int(a.width,1,8192) && int(a.height,1,8192),"资源路径、摘要或尺寸非法");
    pixels+=a.width*a.height;
  }
  check(pixels<=64*1024*1024,"贴图总面积过大");
  for(const n of s.nodes) {
    check(typeof n.type==="string" && Object.hasOwn(fields,n.type),"未知节点类型");
    keys(n,base+" "+fields[n.type],n.id);
    check(int(n.z,-10000,10000) && num(n.x,...ranges.x) && num(n.y,...ranges.y)
      && num(n.opacity,...ranges.opacity) && (n.scale===undefined || num(n.scale,...ranges.scale))
      && (n.rotation===undefined || num(n.rotation,...ranges.rotation)),n.id+" 变换参数错误");
    check((n.type==="sprite" && n.fill===undefined) || hex(n.fill),n.id+" 颜色错误");
    if(n.type==="circle") check(num(n.r,0.01,4096),n.id+" 半径错误");
    if(n.type==="rect" || n.type==="sprite") check(num(n.width,...ranges.width) && num(n.height,...ranges.height),n.id+" 尺寸错误");
    if(n.type==="sprite") check(typeof n.asset_id==="string" && assets.has(n.asset_id),n.id+" 缺少贴图引用");
    if(n.type==="text" || n.type==="counter") {
      check((n.font===undefined || n.font==="sans-serif") && num(n.size,1,300),n.id+" 字体或字号错误");
      if(n.type==="text") check(typeof n.text==="string" && [...n.text].length<=128,n.id+" 文本过长");
      else check(num(n.value,...ranges.value) && (n.decimals===undefined || int(n.decimals,0,6)) &&
        (n.suffix===undefined || (typeof n.suffix==="string" && [...n.suffix].length<=32)),n.id+" 计数参数错误");
    }
  }
  const nodes=new Map(s.nodes.map(n=>[n.id,n]));
  const last=new Map<string,Clip>();
  for(const c of [...s.clips].sort((a,b)=>a.start-b.start)) {
    keys(c,"id node property start end from to ease",c.id);
    const n=nodes.get(c.node);
    check(n && typeof c.property==="string" && Object.hasOwn(ranges,c.property),c.id+" 对象或属性错误");
    if(c.property==="width" || c.property==="height") check(n.type==="rect",c.id+" 仅矩形可改宽高");
    if(c.property==="value") check(n.type==="counter",c.id+" 仅计数器可改数字");
    check(int(c.start,0,frames-1) && int(c.end,c.start+1,frames) && ["linear","outQuad"].includes(c.ease),c.id+" 帧区间或缓动非法");
    const limits=ranges[c.property];
    check(num(c.from,...limits) && num(c.to,...limits),c.id+" 属性值超限");
    const key=c.node+":"+c.property, prev=last.get(key);
    check(!prev || prev.end<=c.start,c.id+" 属性写入冲突");
    check(Math.abs(c.from-(prev?.to ?? initial(n,c.property)))<1e-6,c.id+" 属性起点不连续");
    last.set(key,c);
  }
  let boundary=0;
  const remaining=new Map(s.clips.map(c=>[c.id,c]));
  for(const q of s.cues) {
    keys(q,"id range module_hint clip_ids",q.id);
    list(q.range,2,q.id,2);
    check(q.range[0]===boundary && int(q.range[1],boundary+1,frames),q.id+" 分镜不连续");
    boundary=q.range[1];
    check(q.module_hint===null || id(q.module_hint),q.id+" 提示错误");
    list(q.clip_ids,512,q.id);
    for(const ref of q.clip_ids) {
      const clip=remaining.get(ref);
      check(clip && clip.start>=q.range[0] && clip.end<=boundary,q.id+" 动作引用重复、越界或缺失");
      remaining.delete(ref);
    }
  }
  check(!remaining.size && boundary===frames,"分镜未完整覆盖时间线");
  return s;
}

// Interpolation includes both endpoints, including when the final frame is paused.
// Use the latest applicable clip, not the state left behind by an earlier sample.
export function sample(scene:SceneV1, frame:number):SceneNode[] {
  check(int(frame,0,scene.canvas.frames-1),"帧号越界");
  const nodes=new Map(scene.nodes.map(n=>[n.id,{...n}]));
  const applied=new Map<string,number>();
  for(const clip of scene.clips) {
    const key=clip.node+":"+clip.property;
    if(frame<clip.start || (applied.get(key)??-1)>clip.start) continue;
    const t=frame>=clip.end-1 ? 1 : (frame-clip.start)/(clip.end-clip.start-1);
    const u=clip.ease==="linear"?t:1-(1-t)**2;
    nodes.get(clip.node)![clip.property]=t===1 ? clip.to : clip.from+(clip.to-clip.from)*u;
    applied.set(key,clip.start);
  }
  return [...nodes.values()].sort((a,b)=>a.z-b.z || (a.id<b.id?-1:a.id>b.id?1:0));
}

export function shotList(s:SceneV1) {
  const clips=new Map(s.clips.map(c=>[c.id,c]));
  return s.cues.map(q=>({
    ...q,
    actions:q.clip_ids.map(id=>{
      const c=clips.get(id)!;
      return c.node+"."+c.property+" "+c.from+" → "+c.to+" ["+c.start+", "+c.end+")";
    }).join("；") || "保持当前姿态"
  }));
}
export function describe(s: SceneV1) {
  const {fps,frames}=s.canvas;
  const actors=s.nodes.map(n=>"    "+n.id+" · "+n.type+" · "+(n.fill??"")+" · ("+n.x+", "+n.y+") "+
    (n.text!==undefined ? JSON.stringify(n.text) : n.asset_id??""));
  return ["# 2D 导演分镜", "", "固定机位 · "+fps+" FPS · "+frames+" 帧 · "+(frames/fps).toFixed(3)+" 秒",
    "", "## 画面对象", "", ...actors, "", "## 动作（结束帧不含）", "",
    ...shotList(s).map(q=>"- "+q.id+" ["+q.range.join(", ")+") 帧："+q.actions)
  ].join("\n");
}

export interface LocalEdit {
  id: string;
  shape?: "circle" | "rect";
  text?: string;
  fill?: string;
  clip?: Pick<Clip,"id"|"to"|"ease">;
}

// Compile just the edited track; preserve identity and timing. A later clip on
// the same track inherits the new endpoint through any intervening holds.
export function recompile(scene:SceneV1, edit:LocalEdit, locked:ReadonlySet<string>): SceneV1 {
  check(!locked.has(edit.id),"该对象已锁定");
  const next=structuredClone(scene);
  const n=next.nodes.find(n=>n.id===edit.id);
  check(n,"对象不存在");
  if(edit.shape && n.type!==edit.shape) {
    if(n.type==="circle" && edit.shape==="rect") {
      n.type="rect";
      n.width=n.height=2*n.r!;
      delete n.r;
    } else {
      check(n.type==="rect" && edit.shape==="circle","不能替换当前控件");
      n.type="circle";
      n.r=Math.min(n.width!,n.height!)/2;
      delete n.width;
      delete n.height;
    }
  }
  if(edit.text!==undefined) n.text=edit.text;
  if(edit.fill!==undefined) n.fill=edit.fill;
  if(edit.clip) {
    const clip=next.clips.find(c=>c.id===edit.clip!.id && c.node===n.id);
    check(clip,"动作不属于该对象");
    clip.to=edit.clip.to;
    clip.ease=edit.clip.ease;
    const following=next.clips.filter(c=>c.node===n.id && c.property===clip.property && c.start>=clip.end)
      .sort((a,b)=>a.start-b.start)[0];
    if(following) following.from=clip.to;
  }
  return validateScene(next);
}
