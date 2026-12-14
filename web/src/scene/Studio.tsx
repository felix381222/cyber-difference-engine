import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { ArrowDownToLine, ChevronLeft, ChevronRight, Pause, Play, RotateCcw, Upload } from "lucide-react";
import { describe, shotList, validateScene, type SceneV1 } from "./core";
import { dispose, download, draw, frameZip, textures, type Textures } from "./canvas";
import { Inspector } from "./Inspector";
import demo from "./arrival.json";
import "./studio.css";

const examples = [
  ["到站", "固定机位。蓝色圆点在 2 秒内由左向右移动，同时标题「到站」淡入。停 1 秒，再原路折返 1 秒。不要闪烁。"],
  ["卡片","卡片从下方滑入1秒，同时标题「新消息」淡入。停1秒，再卡片淡出0.5秒。"],
  ["条形图","柱状图 20、60、90 依次升起共3秒。"],
  ["流程","流程「输入」→「解析」→「输出」依次出现，停1秒。"],
  ["计数","数字从0增长到80%，持续2秒。"],
  ["贴图","齿轮贴图向右移动2秒，同时旋转360度2秒。"]
];
const themes=[["THEME_BRASS_ARCHIVE","黄铜档案"],["THEME_COLD_OSCILLOSCOPE","冷铁示波器"],["THEME_RED_TRIP","猩红过载"]];
const initial=validateScene(demo);
type Diagnostic={code:string;level:string;message:string;span?:[number,number];cue_id?:string;source_spans?:[number,number][]};
type Result={source?:string; scene:SceneV1|null; storyboard:string; diagnostics:Diagnostic[]; status:string; images:Textures};
const errText=(e:unknown)=>e instanceof Error?e.message:"未知错误";
const saveText=(name:string,content:string,type:string)=>download(name,new Blob([content],{type:type+";charset=utf-8"}));
const pad=(f:number)=>String(f).padStart(3,"0");

export function SceneStudio({active}:{active:boolean}) {
  const [text,setText]=useState(examples[0][1]);
  const [theme,setTheme]=useState(themes[0][0]);
  const [fps,setFps]=useState(30);
  const [assets,setAssets]=useState(true);
  const [locked,setLocked]=useState<Set<string>>(new Set());
  const [noflash,setNoFlash]=useState(true);
  const [result,setResult]=useState<Result>(()=>({scene:initial,storyboard:describe(initial),diagnostics:[],status:"demo",images:new Map()}));
  const {scene,images,status,diagnostics,storyboard}=result;
  const [frame,setFrame]=useState(0);
  const [playing,play]=useState(false);
  const [loading,setLoading]=useState(false);
  const [error,setError]=useState("");
  const [progress,setProgress]=useState<number|null>(null);
  const abort=useRef<AbortController|null>(null);
  const canvas=useRef<HTMLCanvasElement>(null);
  const file=useRef<HTMLInputElement>(null);
  const textarea=useRef<HTMLTextAreaElement>(null);
  const list=useMemo(()=>scene?shotList(scene):[],[scene]);
  const originals=useMemo(()=>{
    const map=new Map<string,string>();
    const chars=Array.from(result.source??"");
    for(const d of diagnostics) {
      if(d.cue_id && d.source_spans) map.set(d.cue_id,d.source_spans.map(([a,b])=>chars.slice(a,b).join("")).join("，"));
    }
    return map;
  },[result.source,diagnostics]);
  const cue=list.find(q=>q.range[0]<=frame && frame<q.range[1]);
  const busy=loading || progress!==null;
  const last=(scene?.canvas.frames??1)-1;
  const preview=scene?.preview_only || status==="preview_only";
  function seek(to:number){play(false);setFrame(Math.max(0,Math.min(last,to)))}
  useEffect(()=>()=>dispose(images),[images]);
  useEffect(()=>{if(!active) play(false)},[active]);
  useEffect(()=>()=>abort.current?.abort(),[]);
  useLayoutEffect(()=>{
    if(!active || !scene) return;
    const ctx=canvas.current?.getContext("2d");
    if(ctx) draw(ctx,scene,frame,images);
  },[scene,frame,active,images]);
  useEffect(()=>{
    if(!playing || !active || !scene) return;
    const start=performance.now(), origin=frame;
    let id=0;
    function tick(now:number){
      const next=origin+Math.max(0,Math.floor((now-start)*scene!.canvas.fps/1000));
      setFrame(Math.min(last,next));
      if(next>last) play(false);
      else id=requestAnimationFrame(tick);
    }
    id=requestAnimationFrame(tick);
    return ()=>cancelAnimationFrame(id);
  },[playing,active,scene,last]);

  async function load(from?:File) {
    if(locked.size || busy) return;
    setError("");play(false);setLoading(true);
    try {
      let status="imported", storyboard="", diagnostics:Diagnostic[]=[];
      let input:unknown;
      if(from) {
        if(from.size>2*1024*1024) throw Error("导入文件上限为 2 MiB");
        input=JSON.parse(await from.text());
      } else {
        const res=await fetch("/api/compose",{method:"POST",headers:{"Content-Type":"application/json"},
          body:JSON.stringify({text,theme_id:theme,fps,asset_ids:assets?undefined:[],seed:17,locks:{fixed_camera:true,no_flash:noflash}})});
        if(!res.headers.get("content-type")?.includes("application/json")) throw Error("导演服务未连接。仍可导入本地 JSON。");
        const data=await res.json();
        if(!["ok","preview_only","needs_input","blocked"].includes(data.status)) throw Error(data.error || "接口返回了未知状态");
        status=data.status;
        storyboard=typeof data.storyboard==="string"?data.storyboard:"";
        diagnostics=Array.isArray(data.diagnostics)?data.diagnostics:[];
        if(status==="blocked" || status==="needs_input"){
          setResult({source:text,status,storyboard,diagnostics,scene:null,images:new Map()});setFrame(0);return;
        }
        if(!res.ok) throw Error(data.error || "编译失败");
        input=data.scene;
      }
      const next=validateScene(input);
      const images=await textures(next);
      setResult({source:from?undefined:text,scene:next,images,status:next.preview_only?"preview_only":status,storyboard:storyboard || describe(next),diagnostics});
      setFrame(0);
    } catch(e) {
      setError((from?"未导入":"未编译")+"："+errText(e)+"。保留上次结果。");
    } finally { setLoading(false) }
  }
  async function exportFrames() {
    if(!scene || preview || busy) return;
    const controller=new AbortController();
    abort.current=controller;
    play(false);setProgress(0);setError("");
    try {
      const zip=await frameZip(scene,images,controller.signal,setProgress);
      download("cde-"+scene.canvas.frames+"f.zip",zip);
    } catch(e) {if(!controller.signal.aborted) setError(errText(e))}
    finally {setProgress(null);abort.current=null}
  }
  return <div className="scene-studio">
    <div className="scene-grid">
      <section className="scene-panel">
        <h2>01 / 动作脚本 <small>固定机位</small></h2>
        <div className="scene-pad">
          <div className="scene-row">{examples.map(([name,example])=>
            <button key={name} disabled={busy} aria-pressed={text===example} onClick={()=>setText(example)}>{name}</button>)}</div>
          <textarea ref={textarea} data-testid="scene-input" aria-label="场景描述" rows={6} value={text} disabled={busy} onChange={e=>setText(e.target.value)}/>
          <div className="scene-row">
            <select aria-label="场景主题" value={theme} disabled={busy} onChange={e=>setTheme(e.target.value)}>{themes.map(([id,name])=><option key={id} value={id}>{name}</option>)}</select>
            <select aria-label="帧率" value={fps} disabled={busy} onChange={e=>setFps(Number(e.target.value))}>{[12,24,25,30,60].map(rate=><option key={rate} value={rate}>{rate} FPS</option>)}</select>
            <label><input type="checkbox" checked={noflash} disabled={busy} onChange={e=>setNoFlash(e.target.checked)}/> 禁闪</label>
            <label><input type="checkbox" checked={assets} disabled={busy} onChange={e=>setAssets(e.target.checked)}/> 本地贴图</label>
          </div>
          {locked.size>0 && <button onClick={()=>setLocked(new Set())}>解锁全部（{locked.size}）以替换场景</button>}
          <button data-testid="scene-compose" className="scene-primary" disabled={busy||locked.size>0||!text.trim()} onClick={()=>load()}>{loading?"正在读取…":"编译分镜与场景"}</button>
          <input ref={file} data-testid="scene-import" type="file" hidden disabled={busy||locked.size>0} accept=".json,application/json" onChange={e=>{
            const f=e.target.files?.[0];e.target.value="";if(f)void load(f);
          }}/>
          <button disabled={busy||locked.size>0} onClick={()=>file.current?.click()}><Upload size={14}/>导入 JSON · 无需推理服务</button>
          <small>内置「到站」可直接播放。编辑后需重新编译；导入文件仅替换右侧场景。</small>
          {error && <p role="alert">{error}</p>}
        </div>
      </section>
      <section className="scene-panel">
        <h2>02 / 画面 <small data-testid="scene-status">{status==="demo"?"内置样例":status}{preview?" · 含占位，仅预览":""}</small></h2>
        {scene?<><canvas ref={canvas} data-testid="scene-canvas" data-frame={frame} aria-label="通用二维动画画面" width={scene.canvas.width} height={scene.canvas.height}/>
          <div className="scene-pad">
            <div className="scene-row">
              <button data-testid="scene-play" disabled={busy} onClick={()=>{if(!playing && frame===last)setFrame(0);play(!playing)}}>
                {playing?<Pause size={15}/>:<Play size={15}/>} {playing?"暂停":"播放"}
              </button>
              <button aria-label="回到首帧" onClick={()=>seek(0)}><RotateCcw size={14}/></button>
              <button aria-label="上一帧" onClick={()=>seek(frame-1)}><ChevronLeft size={14}/></button>
              <button aria-label="下一帧" onClick={()=>seek(frame+1)}><ChevronRight size={14}/></button>
              <output>F {pad(frame)} / {pad(last)} · {scene.canvas.fps} FPS · {(scene.canvas.frames/scene.canvas.fps).toFixed(2)} s</output>
            </div>
            <input type="range" min={0} max={last} step={1} value={frame} data-testid="scene-seek" aria-label="场景帧" onChange={e=>seek(Number(e.target.value))}/>
            <div className="scene-row">
              <button data-testid="scene-download" disabled={busy||preview} onClick={()=>saveText("director.scene.json",JSON.stringify(scene,null,2),"application/json")}><ArrowDownToLine size={14}/>场景 JSON</button>
              <button data-testid="scene-storyboard" disabled={busy||preview} onClick={()=>saveText("storyboard.md",storyboard,"text/markdown")}>分镜 MD</button>
              {progress===null?<button data-testid="scene-export" disabled={busy||preview} onClick={exportFrames}>逐帧 PNG · ZIP</button>
                :<button onClick={()=>abort.current?.abort()}>取消导出 · {progress}/{last+1}</button>}
            </div>
          </div></>:<p className="scene-pad">这次未生成可执行场景。请查看下方诊断后修改描述。</p>}
      </section>
    </div>
    <section className="scene-panel">
      <h2>03 / 分镜与动作 <small>{list.length} 段 · 点击定位</small></h2>
      <div className="scene-pad">
        <div className="scene-track">{list.map(q=>
          <button key={q.id} aria-pressed={q===cue} onClick={()=>seek(q.range[0])}>
            <b>{q.id} · F{q.range[0]}–{q.range[1]-1}</b>{originals.has(q.id) && <span>{originals.get(q.id)}</span>} {q.actions}</button>)}</div>
        {scene && !preview && <Inspector scene={scene} locked={locked} setLocked={setLocked} busy={busy} apply={next=>{
          play(false);setError("");
          setResult({...result,scene:next,status:"edited",storyboard:describe(next)});
        }}/>}
        {storyboard && <details><summary>导演剧本</summary><pre>{storyboard}</pre></details>}
        {diagnostics.length>0 && <details open={!scene || !!preview}><summary>原始诊断与匹配依据 · {diagnostics.length}</summary>
          {diagnostics.map((d,i)=><div key={i} className="scene-diag">
            <span>{d.code}</span> {d.message}
            {d.span && text===result.source && <button onClick={()=>{
              const e=textarea.current!;e.focus();
              const units=(p:number)=>Array.from(text).slice(0,p).join("").length;
              e.setSelectionRange(units(d.span![0]),units(d.span![1]));
            }}>定位原文</button>}
            <details><summary>详情</summary><pre>{JSON.stringify(d,null,2)}</pre></details>
          </div>)}
        </details>}
      </div>
    </section>
  </div>;
}
