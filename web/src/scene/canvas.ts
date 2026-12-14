import { Zip, ZipPassThrough, strToU8 } from "fflate";
import { sample, type SceneV1 } from "./core";

export type Textures = Map<string,{image:ImageBitmap;blend:GlobalCompositeOperation}>;
export const dispose = (bank:Textures) => bank.forEach(({image})=>image.close());

// Some legacy .png paths actually serve baseline JPEG. Check the header before
// allocating decoded pixels, then check the resulting ImageBitmap as well.
function imageType(head:DataView,width:number,height:number) {
  if(head.byteLength<24)return "";
  if(head.getUint32(0)===0x89504e47 && head.getUint32(4)===0x0d0a1a0a &&
    head.getUint32(12)===0x49484452 && head.getUint32(16)===width && head.getUint32(20)===height) return "image/png";
  if(head.getUint16(0)!==0xffd8)return "";
  let offset=2;
  while(offset+9<head.byteLength && head.getUint8(offset)===0xff) {
    const marker=head.getUint8(offset+1), length=head.getUint16(offset+2);
    if(length<2 || offset+length+2>head.byteLength)break;
    if([0xc0,0xc1,0xc2].includes(marker)) {
      if(length>=8 && head.getUint16(offset+5)===height && head.getUint16(offset+7)===width) return "image/jpeg";
      break;
    }
    offset+=length+2;
  }
  return "";
}

export async function textures(scene:SceneV1):Promise<Textures> {
  const bank:Textures=new Map();
  try {
    if(scene.assets.length===0) return bank;
    const options={mode:"same-origin",redirect:"error",credentials:"omit"} as const;
    const manifest=await fetch("/prefabs/manifest.json",options);
    if(!manifest.ok) throw Error("无法读取本地素材清单");
    const local=(await manifest.json()).assets as {id:string;url:string;blend_mode?:string}[];
    for(const a of scene.assets) {
      if(!local.some(row=>row.id===a.id && row.url===a.url)) throw Error("未注册素材："+a.id);
    }
    // validateScene has already required /prefabs/<id>.png. Do not follow redirects.
    for(const a of scene.assets) {
      const r=await fetch("/prefabs/"+a.id+".png",options);
      if(!r.ok || Number(r.headers.get("Content-Length"))>16*1024*1024) throw Error("贴图不可用："+a.id);
      const bytes=await r.arrayBuffer();
      const type=imageType(new DataView(bytes),a.width,a.height);
      if(!type || bytes.byteLength>16*1024*1024) throw Error("贴图格式或尺寸不符："+a.id);
      if(!globalThis.crypto?.subtle) throw Error("请在 localhost 或 HTTPS 打开工作台以校验贴图");
      const hash=await crypto.subtle.digest("SHA-256",bytes);
      const hex=Array.from(new Uint8Array(hash),n=>n.toString(16).padStart(2,"0")).join("");
      if(hex!==a.sha256) throw Error("贴图已改变，请重新编译："+a.id);
      const image=await createImageBitmap(new Blob([bytes],{type}));
      const mode=local.find(row=>row.id===a.id)?.blend_mode;
      bank.set(a.id,{image,blend:mode==="screen" || mode==="lighten"?mode:"source-over"});
      if(image.width!==a.width || image.height!==a.height) throw Error("解码尺寸不符："+a.id);
    }
    return bank;
  } catch(error) {
    dispose(bank);
    throw error;
  }
}

export function draw(ctx:CanvasRenderingContext2D, scene:SceneV1, frame:number, images:Textures) {
  const {width,height,background}=scene.canvas;
  ctx.setTransform(1,0,0,1,0,0);
  ctx.fillStyle=background;
  ctx.fillRect(0,0,width,height);
  for(const n of sample(scene,frame)) {
    if(n.opacity===0 || n.scale===0) continue;
    ctx.save();
    ctx.translate(n.x,n.y);
    ctx.rotate((n.rotation??0)*Math.PI/180);
    ctx.scale(n.scale??1,n.scale??1);
    ctx.globalAlpha=n.opacity;
    ctx.fillStyle=n.fill??"#ffffff";
    if(n.type==="circle") {
      ctx.beginPath();
      ctx.arc(0,0,n.r!,0,2*Math.PI);
      ctx.fill();
    } else if(n.type==="rect") {
      ctx.fillRect(-n.width!/2,-n.height!/2,n.width!,n.height!);
    } else if(n.type==="sprite") {
      const tex=images.get(n.asset_id!);
      if(!tex) throw Error("缺少已校验的本地贴图");
      ctx.globalCompositeOperation=tex.blend;
      ctx.drawImage(tex.image,-n.width!/2,-n.height!/2,n.width!,n.height!);
    } else {
      const str=n.type==="counter" ? n.value!.toFixed(n.decimals??0)+(n.suffix??"") : n.text!;
      ctx.font=n.size+"px sans-serif";
      ctx.textAlign="center";
      ctx.textBaseline="middle";
      const lines=str.split("\n");
      lines.forEach((line,i)=>ctx.fillText(line,0,(i-(lines.length-1)/2)*n.size!*1.2,width*0.94));
    }
    ctx.restore();
  }
}

export function download(name:string, blob:Blob) {
  const link=document.createElement("a");
  const url=URL.createObjectURL(blob);
  link.href=url;
  link.download=name;
  link.click();
  setTimeout(()=>URL.revokeObjectURL(url),30000);
}

// PNG is already compressed. Store each frame once. Fail closed instead of silently
// dropping frames if the in-memory download exceeds the browser's safety budget.
export async function frameZip(scene:SceneV1, images:Textures, signal:AbortSignal, onFrame:(f:number)=>void) {
  if(scene.preview_only) throw Error("仅可预览，不能导出");
  const {width,height,frames,fps}=scene.canvas;
  const target=document.createElement("canvas");
  target.width=width;
  target.height=height;
  const ctx=target.getContext("2d");
  if(!ctx) throw Error("Canvas 2D 不可用");
  const chunks:BlobPart[]=[];
  let size=0;
  const archive=new Zip((err,data)=>{
    if(err) throw err;
    size+=data.byteLength;
    if(size>160*1024*1024) throw Error("ZIP 超过 160 MiB，已停止。请缩短分镜或降低帧率。");
    chunks.push(data as Uint8Array<ArrayBuffer>);
  });
  function add(path:string,bytes:Uint8Array) {
    const entry=new ZipPassThrough(path);
    archive.add(entry);
    entry.push(bytes,true);
  }
  try {
    add("scene.json",strToU8(JSON.stringify(scene,null,2)));
    add("manifest.json",strToU8(JSON.stringify({width,height,fps,frames,first:0,last:frames-1,duration_s:frames/fps},null,2)));
    add("encode.txt",strToU8("ffmpeg -framerate "+fps+" -start_number 0 -i frames/%06d.png -frames:v "+frames+" -c:v libx264 -pix_fmt yuv420p -movflags +faststart scene.mp4\n"));
    for(let f=0;f<frames;f++) {
      signal.throwIfAborted();
      draw(ctx,scene,f,images);
      const png=await new Promise<Blob>((resolve,reject)=>target.toBlob(b=>b?resolve(b):reject(Error("PNG 编码失败")),"image/png"));
      add("frames/"+String(f).padStart(6,"0")+".png",new Uint8Array(await png.arrayBuffer()));
      onFrame(f+1);
    }
    signal.throwIfAborted();
    archive.end();
    return new Blob(chunks,{type:"application/zip"});
  } finally {archive.terminate()}
}
