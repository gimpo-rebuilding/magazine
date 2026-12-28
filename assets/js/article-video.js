/* Article video: canonical URLs, cursor anchors, and safe DOM rendering. */
(function(g){
'use strict';
const MAX=30*1024*1024,TOTAL=50*1024*1024,ID=/^[A-Za-z0-9_-]{11}$/,PATH=/^assets\/videos\/[a-z0-9-]+\.mp4$/;
function external(raw){
 const u=new URL(raw.trim());if(u.protocol!=='https:'||u.username||u.password||u.port)throw Error('HTTPS 영상 주소만 지원합니다');
 const host=u.hostname,parts=u.pathname.split('/').filter(Boolean);let id,short=false;
 if(host==='youtu.be'){id=parts[0]}else if(['youtube.com','www.youtube.com','m.youtube.com'].includes(host)){if(parts[0]==='watch')id=u.searchParams.get('v');else if(['shorts','embed','live'].includes(parts[0])){id=parts[1];short=parts[0]==='shorts'}}
 if(id&&ID.test(id))return {provider:'youtube',youtubeId:id,ratio:short?'9:16':'16:9'};
 if(['facebook.com','www.facebook.com','m.facebook.com'].includes(host)&&((parts[0]==='reel'&&/^\d+$/.test(parts[1]||''))||(parts[0]==='watch'&&/^\d+$/.test(u.searchParams.get('v')||''))||parts.some((p,i)=>p==='videos'&&/^\d+$/.test(parts[i+1]||''))||(parts[0]==='share'&&['r','v'].includes(parts[1])&&/^[A-Za-z0-9]+$/.test(parts[2]||'')))){
 const reel=parts[0]==='reel'||parts[1]==='r';const clean=new URL('https://www.facebook.com'+u.pathname);if(parts[0]==='watch')clean.searchParams.set('v',u.searchParams.get('v'));return {provider:'facebook',url:clean.href,ratio:reel?'9:16':'16:9'}
 }throw Error('유튜브·페이스북 영상의 공개 원본 주소를 확인하세요');
}
function normalize(v){
 if(!v||typeof v!=='object')throw Error('영상 데이터 오류');
 const ratio=v.ratio==='9:16'?'9:16':'16:9';
 if((!v.provider||v.provider==='youtube')&&ID.test(v.youtubeId||''))return {provider:'youtube',youtubeId:v.youtubeId,ratio:v.ratio?ratio:(!v.provider?'9:16':'16:9')};
 if(v.provider==='facebook'){const x=external(v.url);if(x.provider==='facebook')return x}
 if(v.provider==='upload'&&((PATH.test(v.path||'')&&Number.isInteger(v.size))||v.file instanceof Blob)&&Number.isInteger(v.size)&&v.size>0&&v.size<=MAX)return {provider:'upload',path:v.path,size:v.size,ratio,...(v.file?{file:v.file}:{})};
 throw Error('영상 데이터 오류');
}
function limits(vs){const uploads=vs.filter(v=>v.provider==='upload');if(uploads.length>3||uploads.some(v=>!Number.isInteger(v.size)||v.size<=0||v.size>MAX)||uploads.reduce((n,v)=>n+v.size,0)>TOTAL)throw Error('MP4 1개 30MB, 기사당 3개·50MB 이하');}
function segments(p,vs){const chars=Array.from(p),out=[];let pos=0;const ordered=vs.map((v,i)=>({v,i,at:Number.isInteger(v.offset)?v.offset:chars.length})).filter(x=>x.at>=0&&x.at<=chars.length).sort((a,b)=>a.at-b.at||a.i-b.i);for(const x of ordered){if(x.at>pos)out.push(chars.slice(pos,x.at).join(''));out.push(x.v);pos=x.at}if(pos<chars.length)out.push(chars.slice(pos).join(''));return out}
function player(raw,base,localUrl){
 let v;try{v=normalize(raw)}catch{return null}
 const fig=document.createElement('figure');fig.style.cssText='margin:18px auto;max-width:100%;text-align:center';let el,original;
 if(v.provider==='upload'){el=document.createElement('video');el.src=localUrl||new URL(v.path,base).href;el.controls=true;el.playsInline=true;el.preload='metadata';el.style.cssText='display:block;width:100%;max-height:70vh;background:#111;object-fit:contain';original=el.src;}
 else{el=document.createElement('iframe');el.loading='lazy';el.title=v.provider==='youtube'?'YouTube 영상':'Facebook 영상';el.allowFullscreen=true;el.allow='encrypted-media; picture-in-picture; fullscreen';el.referrerPolicy='strict-origin-when-cross-origin';el.style.cssText='display:block;width:100%;aspect-ratio:'+v.ratio.replace(':',' / ')+';border:0;margin:auto;'+(v.ratio==='9:16'?'max-width:360px;':'');if(v.provider==='youtube'){el.src='https://www.youtube-nocookie.com/embed/'+v.youtubeId;original='https://www.youtube.com/'+(v.ratio==='9:16'?'shorts/'+v.youtubeId:'watch?v='+v.youtubeId)}else{el.src='https://www.facebook.com/plugins/video.php?show_text=false&href='+encodeURIComponent(v.url);original=v.url}}
 fig.append(el);const a=document.createElement('a');a.href=original;a.target='_blank';a.rel='noopener noreferrer';a.textContent=v.provider==='upload'?'영상 파일 열기':'원본 영상 보기';a.style.cssText='display:block;font-size:.85rem;margin-top:6px';fig.append(a);return fig;
}
function encodeBody(body,vs,map){return body.map((p,i)=>segments(p,vs.filter(v=>v.after===i)).map(x=>{if(typeof x==='string')return x;const k=crypto.randomUUID();map.set(k,normalize(x));return '[[영상:'+k+']]'}).join('')).join('\n\n')}
const MARK=/\[\[영상:([a-f0-9-]{36})\]\]/g;
function parseBody(raw,map){const body=[],videos=[],seen=new Set();let pending=[];
 for(const line of raw.split(/\n+/)){let clean='',last=0,marks=[];for(const m of line.matchAll(MARK)){clean+=line.slice(last,m.index);if(!map.has(m[1])||seen.has(m[1]))throw Error('영상 표시가 손상되거나 중복되었습니다');seen.add(m[1]);marks.push({v:map.get(m[1]),at:clean.length});last=m.index+m[0].length}clean+=line.slice(last);if(/\[\[영상:/.test(clean))throw Error('영상 표시가 손상되었습니다');const p=clean.trim();if(!p){if(marks.length){if(body.length){for(const m of marks)videos.push({...m.v,after:body.length-1,offset:Array.from(body[body.length-1]).length})}else pending.push(...marks.map(m=>m.v))}continue}
 const i=body.length,leading=clean.length-clean.trimStart().length;for(const v of pending)videos.push({...v,after:i,offset:0});pending=[];for(const m of marks){const n=Math.max(0,Math.min(p.length,m.at-leading));videos.push({...m.v,after:i,offset:Array.from(p.slice(0,n)).length})}body.push(p)}
 if(pending.length)throw Error('영상과 함께 본문을 입력하세요');limits(videos);return {body,videos,seen}}
 g.GMVideo={MAX,TOTAL,external,normalize,limits,segments,player,encodeBody,parseBody,MARK};
})(globalThis);
