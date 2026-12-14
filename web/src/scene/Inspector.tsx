import { useState } from "react";
import { recompile, type SceneV1 } from "./core";

type Props={
  scene:SceneV1; busy:boolean; locked:Set<string>; setLocked:(next:Set<string>)=>void;
  apply:(next:SceneV1)=>void;
};

export function Inspector({scene,busy,locked,setLocked,apply}:Props) {
  const [nodeId,selectNode]=useState("");
  const [clipId,selectClip]=useState("");
  const [message,setMessage]=useState("");
  const node=scene.nodes.find(n=>n.id===nodeId)??scene.nodes[0];
  const clips=scene.clips.filter(c=>c.node===node.id);
  const clip=clips.find(c=>c.id===clipId)??clips[0];
  const frozen=locked.has(node.id);
  const canConvert=(node.type==="circle" || node.type==="rect") &&
    !clips.some(c=>["width","height"].includes(c.property));
  return <details>
    <summary>局部重编 · 替换与锁定控件{locked.size>0?" · 已锁定 "+locked.size+" 个":""}</summary>
    <div className="scene-row">
      <select aria-label="选择控件" value={node.id} onChange={e=>{selectNode(e.target.value);setMessage("")}}>
        {scene.nodes.map(n=><option key={n.id} value={n.id}>{locked.has(n.id)?"🔒 ":""}{n.id} · {n.type}</option>)}
      </select>
      <label><input type="checkbox" disabled={busy} checked={frozen} onChange={e=>{
        const next=new Set(locked);
        if(e.target.checked) next.add(node.id);
        else next.delete(node.id);
        setLocked(next);
      }}/> 锁定对象</label>
    </div>
    <form key={node.id} onSubmit={e=>{
      e.preventDefault();
      const values=new FormData(e.currentTarget);
      if(busy||frozen)return;
      try{
        const next=recompile(scene,{
          id:node.id,
          shape:canConvert?values.get("shape") as "circle"|"rect":undefined,
          fill:node.type!=="sprite"?String(values.get("fill")):undefined,
          text:node.type==="text"?String(values.get("text")):undefined,
          clip:clip?{id:clip.id,to:Number(values.get("to")),ease:values.get("ease")==="linear"?"linear":"outQuad"}:undefined,
        },locked);
        apply(next);
        setMessage("已重编 "+node.id+"，分镜与场景已同步。");
      }catch(error){setMessage(error instanceof Error?error.message:"修改未应用")}
    }}>
      <fieldset className="scene-row" disabled={busy || frozen}>
        {canConvert && <label>形状 <select name="shape" defaultValue={node.type}>
          <option value="circle">圆形</option><option value="rect">矩形</option>
        </select></label>}
        {node.type!=="sprite" && <label>颜色 <input type="color" name="fill" defaultValue={node.fill}/></label>}
        {node.type==="text" && <label>文字 <input type="text" name="text" defaultValue={node.text}/></label>}
        {clip && <>
          <select aria-label="选择动作" value={clip.id} onChange={e=>{selectClip(e.target.value);setMessage("")}}>
            {clips.map(c=><option key={c.id} value={c.id}>{c.property} · F{c.start}–{c.end-1}</option>)}
          </select>
          <label key={clip.id+"to"}>终值 <input required name="to" type="number" step="any" defaultValue={clip.to}/></label>
          <select key={clip.id} name="ease" aria-label="缓动" defaultValue={clip.ease}>
            <option value="linear">线性</option><option value="outQuad">减速</option>
          </select>
        </>}
        <button data-testid="scene-apply" type="submit">应用局部修改</button>
      </fieldset>
    </form>
    <small>对象外观全程生效。修改一个动作的终值，会衔接同一属性的下一动作；不改变时长。锁定只在本页有效。</small>
    {message && <p role="status">{message}</p>}
  </details>;
}
