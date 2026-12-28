import {createClient} from 'https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2.86.0/+esm';
// Keep an article edit intent across the existing OAuth callback without changing its allowlisted URL.
const adminQuery=new URLSearchParams(location.search),validEditId=id=>typeof id==='string'&&/^20\d{6}-[a-z0-9-]{1,110}$/.test(id);
const editIntentKey='gm-admin-edit-intent-v1';
let pendingEdit=validEditId(adminQuery.get('edit'))?adminQuery.get('edit'):'';
if(!pendingEdit&&adminQuery.has('code')){try{const saved=JSON.parse(sessionStorage.getItem(editIntentKey)||'null');if(saved&&validEditId(saved.id)&&Date.now()-saved.at>=0&&Date.now()-saved.at<30*60*1000)pendingEdit=saved.id}catch{}}
if(pendingEdit){const url=new URL(location.href);url.searchParams.set('tab','article');url.searchParams.set('edit',pendingEdit);history.replaceState(history.state,'',url)}
const db=createClient('https://gpjdqhphlvvlbchhpely.supabase.co','sb_publishable_9ixunQDbF0_iYFeBV_wIaw_ot4wsEgG',{auth:{flowType:'pkce',persistSession:true,autoRefreshToken:true,detectSessionInUrl:true,storageKey:'gimpo-voice-admin'}});
const $=id=>document.getElementById(id),msg=t=>{$('message').textContent=t};let offset=0,selected=null,working=false;
const names={pending:'신규 접수',reviewing:'검토 중',published:'공개',answered:'답변 완료',closed:'처리 종료'};
function clear(){selected=null;$('detail').hidden=true;$('title').textContent='';$('body').textContent='';$('meta').textContent='';$('response').value='';$('rows').replaceChildren();$('counts').textContent='';}
async function rpc(args){const {data,error}=await db.rpc('voice_admin',args);if(error)throw Error(error.code==='42501'?'관리자 권한이 없습니다.':'서버 요청 실패. 다시 시도하세요.');if(!data?.ok)throw Error(data?.message||'처리 실패');return data}
function select(p){selected=p;$('detail').hidden=false;$('title').textContent=p.title;$('meta').textContent=p.district+' · '+(p.visibility==='public'?'공개 요청':'비공개')+' · '+p.created_at;$('body').textContent=p.body;$('status').value=p.status;$('response').value=p.response;$('publish').checked=!!p.published_at;$('publish').disabled=p.visibility!=='public';$('detail').scrollIntoView({behavior:'smooth'})}
async function load(){const data=await rpc({p_action:'list',p_offset:offset});$('counts').textContent=Object.entries(data.counts).map(([k,v])=>names[k]+' '+v+'건').join(' / ');$('rows').replaceChildren();for(const p of data.posts){const b=document.createElement('button');b.type='button';b.className='board-row';for(const t of [p.district,p.title+(p.visibility==='private'?' [비공개]':''),new Date(p.created_at).toLocaleDateString('ko-KR'),names[p.status]]){const s=document.createElement('span');s.textContent=t;b.append(s)}b.onclick=()=>select(p);$('rows').append(b)}if(!data.posts.length)$('rows').textContent='접수된 민원이 없습니다.';$('prev').hidden=offset===0;$('more').hidden=!data.more}
async function init(){clear();$('dashboard').hidden=true;$('login').hidden=false;const {data,error}=await db.auth.getSession();if(error)throw error;if(!data.session){msg(pendingEdit?'로그인 후 해당 기사 편집 화면을 엽니다.':'');return}try{await load();$('dashboard').hidden=false;$('login').hidden=true;msg('관리자 인증 확인 완료')}catch(e){clear();msg(e.message);await db.auth.signOut({scope:'local'})}}
$('signin').onclick=async()=>{try{if(pendingEdit)sessionStorage.setItem(editIntentKey,JSON.stringify({id:pendingEdit,at:Date.now()}));else sessionStorage.removeItem(editIntentKey)}catch{if(pendingEdit){msg('기사 위치를 보존할 수 없습니다. 브라우저 저장소 허용 후 다시 시도하세요.');return}}const {error}=await db.auth.signInWithOAuth({provider:'google',options:{redirectTo:'https://gimpo-rebuilding.github.io/magazine/admin.html'}});if(error)msg('로그인 요청 실패')};
$('logout').onclick=async()=>{pendingEdit='';try{sessionStorage.removeItem(editIntentKey)}catch{}const url=new URL(location.href);url.searchParams.delete('edit');url.searchParams.delete('tab');history.replaceState(history.state,'',url);draftOwner='';articleData=[];draftAutoLoaded=false;homepageReady=false;homepageOptions('homepageCover','');homepageOptions('homepageIssue','');homepageControls();homepageStatus('');resetEditor();$('articleSelect').replaceChildren(new Option('새 기사',''));switchTab(false);clear();$('dashboard').hidden=true;$('login').hidden=false;await db.auth.signOut({scope:'local'});msg('로그아웃했습니다.')};
async function run(fn){if(working)return;working=true;try{await fn()}catch(e){msg(e.message)}finally{working=false}}
$('refresh').onclick=()=>run(async()=>{offset=0;clear();await load()});$('more').onclick=()=>run(async()=>{offset+=50;clear();await load()});$('prev').onclick=()=>run(async()=>{offset=Math.max(0,offset-50);clear();await load()});
$('edit').onsubmit=e=>{e.preventDefault();if(!selected)return;run(async()=>{await rpc({p_action:'update',p_id:selected.id,p_status:$('response').value.trim()&&$('status').value!=='closed'?'answered':$('status').value,p_response:$('response').value,p_publish:$('publish').checked});clear();await load();msg('저장 완료')})};
$('delete').onclick=()=>{if(!selected||!confirm('선택한 민원을 영구 삭제하시겠습니까?'))return;run(async()=>{await rpc({p_action:'delete',p_id:selected.id});clear();await load();msg('삭제 완료')})};
init().then(async()=>{if($('dashboard').hidden)return;if(pendingEdit){const id=pendingEdit;pendingEdit='';try{sessionStorage.removeItem(editIntentKey)}catch{}return openArticleTab(id)}const tab=new URLSearchParams(location.search).get('tab');if(tab==='views')return openViews();if(tab==='article')return openArticleTab()}).catch(()=>msg('인증 초기화 실패. 페이지를 새로고침하세요.'));


let articleData=[],draftOwner='',articleImages=[],thumbImage='',articleBusy=false,draftAutoLoaded=false;const articleMsg=t=>$('articleMessage').textContent=t;const today=()=>new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Seoul'}).format(new Date());
const safeImage=u=>/^data:image\/(png|jpeg|webp);base64,[A-Za-z0-9+/=]+$/.test(u||'')?u:/^(assets\/|https:\/\/)/.test(u||'')?u:'';
function switchTab(article){viewRequest++;$('viewsPanel').hidden=true;$('viewStats').replaceChildren();$('tabViews').setAttribute('aria-pressed','false');$('voicePanel').hidden=article;$('articlePanel').hidden=!article;$('tabVoice').setAttribute('aria-pressed',String(!article));$('tabArticle').setAttribute('aria-pressed',String(article))}
async function getArticles(){const [r,m]=await Promise.all([fetch('content/articles.json',{cache:'no-store'}),db.from('magazine_publications').select('id,article')]);if(!r.ok||m.error)throw Error(m.error?.message||'기사 목록 조회 실패');const map=new Map((await r.json()).articles.map(a=>[a.id,a]));for(const row of m.data)map.set(row.id,row.article);return [...map.values()].sort((a,b)=>b.date.localeCompare(a.date))}
function fillList(id=''){const s=$('articleSelect');s.replaceChildren(new Option('새 기사',''));for(const a of articleData)s.add(new Option(a.date+' · '+a.title,a.id));s.value=id}
let homepageBusy=false,homepageReady=false;
const homepageStatus=t=>{$('homepageStatus').textContent=t};
function homepageControls(){for(const id of ['homepageCover','homepageIssue','homepageSave'])$(id).disabled=homepageBusy||!homepageReady;$('homepageRefresh').disabled=homepageBusy}
function homepageOptions(id,selected){const s=$(id);s.replaceChildren(new Option('기사 선택',''));for(const a of articleData)s.add(new Option(a.date+' · '+a.title,a.id));s.value=selected||''}
async function loadHomepage(){
  if(homepageBusy||!draftOwner)return;homepageBusy=true;homepageReady=false;homepageControls();homepageStatus('대표기사 불러오는 중…');
  try{const {data,error}=await db.from('magazine_homepage').select('cover_article_id,today_issue_id').eq('id',1).single();if(error||!data)throw Error('대표기사 설정 조회 실패');
    homepageOptions('homepageCover',data.cover_article_id);homepageOptions('homepageIssue',data.today_issue_id);homepageReady=true;homepageStatus('현재 대표기사 설정을 불러왔습니다.');
  }catch(e){homepageStatus(e.message+' · 다시 불러오기를 눌러주세요.')}finally{homepageBusy=false;homepageControls()}
}
$('homepageRefresh').onclick=()=>loadHomepage();
$('homepageSave').onclick=async()=>{
  if(homepageBusy||!homepageReady||!draftOwner)return;const cover=$('homepageCover').value,issue=$('homepageIssue').value;
  if(!cover||!issue||!articleData.some(a=>a.id===cover)||!articleData.some(a=>a.id===issue)){homepageStatus('두 대표기사를 선택하세요.');return}
  if(cover===issue){homepageStatus('커버스토리와 투데이이슈에는 서로 다른 기사를 지정하세요.');return}
  homepageBusy=true;homepageControls();homepageStatus('대표기사 저장 중…');
  try{const {error}=await db.from('magazine_homepage').update({cover_article_id:cover,today_issue_id:issue,updated_at:new Date().toISOString()}).eq('id',1);if(error)throw Error('대표기사 저장 실패. 관리자 권한과 연결을 확인하세요.');
    const {data,error:check}=await db.from('magazine_homepage').select('cover_article_id,today_issue_id').eq('id',1).single();if(check||data?.cover_article_id!==cover||data?.today_issue_id!==issue)throw Error('대표기사 저장 결과 확인 실패');
    homepageStatus('대표기사 지정 완료. 홈페이지에 바로 반영됩니다.');const l=document.createElement('a');l.href='./';l.target='_blank';l.rel='noopener';l.textContent=' · 홈페이지 확인';$('homepageStatus').append(l)
  }catch(e){homepageStatus(e.message)}finally{homepageBusy=false;homepageControls()}
};

$('tabVoice').onclick=()=>switchTab(false);async function openArticleTab(editId=''){try{await rpc({p_action:'list',p_offset:0});const {data:{user}}=await db.auth.getUser();if(!user)throw Error('로그인 필요');draftOwner=user.id;articleData=await getArticles();fillList(editId||$('articleSelect').value);if(!$('articleDate').value)$('articleDate').value=today();switchTab(true);void loadHomepage();articleMsg('기사 '+articleData.length+'건');if(editId){draftAutoLoaded=true;const target=articleData.find(a=>a.id===editId);if(!target){fillList();resetEditor();articleMsg('요청한 기사를 찾을 수 없습니다. 기사 목록에서 선택하세요.');return}resetEditor(target);articleMsg('기사 편집: '+target.title+(target.type==='특별기획'?' (특별기획은 정적 표·레이아웃 보존을 위해 별도 수동 수정 경로 확인 필요)':''));$('articlePanel').scrollIntoView({block:'start'});return}if(!draftAutoLoaded&&!$('articleTitle').value&&!$('articleBody').textContent.trim()){draftAutoLoaded=true;await restoreSavedDraft(true)}}catch(e){articleMsg(e.message);msg(e.message)}}$('tabArticle').onclick=()=>openArticleTab();
function showThumb(){const u=safeImage(thumbImage);$('articleThumbView').hidden=!u;if(u)$('articleThumbView').src=u;else $('articleThumbView').removeAttribute('src')}
function legacyRenderFigures(){const d=$('articleFigures');d.replaceChildren();articleImages.forEach((f,i)=>{const p=document.createElement('p'),im=document.createElement('img'),b=document.createElement('button');p.textContent=(f.after+1)+'번 문단 뒤 · '+(f.caption||'이미지')+' ';im.src=safeImage(f.image);im.width=100;im.alt=f.alt||'';b.textContent='삭제';b.onclick=()=>{articleImages.splice(i,1);renderFigures()};p.append(im,b);d.append(p)})}
function resetEditor(a){$('articleTitle').value=a?.title||'';$('articleCategory').value=a?.category||'news';$('articleDate').value=a?.date||today();$('articleSummary').value=a?.summary||'';$('articleSources').value=(a?.sources||[]).map(s=>s.label+' | '+s.url).join('\n');thumbImage=a?.image||'';articleImages=(a?.figures||[]).map(f=>({...f}));$('articleThumb').value='';$('articleFigure').value='';$('articlePreview').hidden=true;showThumb();loadRich(a?.body||[],articleImages,a?.headings,a?.videos||[])}
$('articleSelect').onchange=()=>{const id=$('articleSelect').value,url=new URL(location.href);if(validEditId(id)){url.searchParams.set('tab','article');url.searchParams.set('edit',id)}else url.searchParams.delete('edit');history.replaceState(history.state,'',url);resetEditor(articleData.find(x=>x.id===id))};
function readImage(f){return new Promise((resolve,reject)=>{if(!f||!['image/png','image/jpeg','image/webp'].includes(f.type)||f.size>4*1024*1024)return reject(Error('PNG/JPEG/WebP 4MB 이하 이미지 필요'));const r=new FileReader();r.onload=()=>resolve(r.result);r.onerror=()=>reject(Error('이미지 읽기 실패'));r.readAsDataURL(f)})}
$('articleThumb').onchange=async()=>{try{thumbImage=await readImage($('articleThumb').files[0]);showThumb()}catch(e){articleMsg(e.message)}};

const editor=$('articleBody');let savedRange=null;
function rememberSelection(){const s=getSelection();if(s.rangeCount&&editor.contains(s.anchorNode)&&editor.contains(s.focusNode))savedRange=s.getRangeAt(0).cloneRange()}
document.addEventListener('selectionchange',rememberSelection);
function focusRange(){editor.focus();if(savedRange&&editor.contains(savedRange.startContainer)){const s=getSelection();s.removeAllRanges();s.addRange(savedRange)}}
function figureNode(f){const fig=document.createElement('figure');fig.contentEditable='false';fig.className='editor-figure';const im=document.createElement('img');im.src=safeImage(f.image);im.alt=f.alt||'';const cap=document.createElement('figcaption');cap.textContent=f.caption||'';const tools=document.createElement('div');tools.className='editor-image-tools';for(const [label,action] of [['위로',()=>{const p=fig.previousElementSibling;if(p)editor.insertBefore(fig,p)}],['아래로',()=>{const n=fig.nextElementSibling;if(n)editor.insertBefore(n,fig)}],['설명 수정',()=>{const v=prompt('이미지 설명',cap.textContent);if(v!==null){cap.textContent=v;im.alt=v||'본문 이미지'}}],['삭제',()=>fig.remove()]]){const b=document.createElement('button');b.type='button';b.textContent=label;b.onclick=action;tools.append(b)}fig.append(im,cap,tools);return fig}
function videoNode(raw){
 const v=GMVideo.normalize(raw),n=document.createElement('span');n.contentEditable='false';n.className='editor-video';
 n.dataset.video=JSON.stringify({...v,...(typeof raw.title==='string'?{title:raw.title}:{})});
 const label=document.createElement('span');label.textContent=(v.provider==='youtube'?'YouTube':'Facebook')+(v.ratio==='9:16'?' · 세로 영상':' · 영상');
 const remove=document.createElement('button');remove.type='button';remove.textContent='삭제';remove.setAttribute('aria-label','영상 링크 삭제');remove.onclick=()=>{n.remove();savedRange=null};
 n.append(label,remove);return n;
}
function paragraphWithVideos(s,vs,preview=false){
 const block=formatLine(s);if(!vs.length)return [block];
 if(preview){return GMVideo.segments(s,vs).map(x=>typeof x==='string'?formatLine(x):GMVideo.player(x)).filter(Boolean)}
 block.replaceChildren();for(const x of GMVideo.segments(s,vs)){if(typeof x==='string'){const part=formatLine(x);block.append(...part.childNodes)}else block.append(videoNode(x))}return [block];
}
function loadRich(body,figures,headings,videos=[]){savedRange=null;editor.replaceChildren();body.forEach((s,i)=>{if(headings?.[i]){const h=document.createElement('h2');h.textContent=headings[i];editor.append(h)}editor.append(...paragraphWithVideos(s,videos.filter(v=>v.after===i)));for(const f of figures.filter(x=>x.after===i))editor.append(figureNode(f))});if(!editor.children.length)editor.append(document.createElement('p'))}
function inline(n,map){
 if(n.nodeType===3)return n.nodeValue||'';if(n.nodeType!==1)return '';if(n.tagName==='BR')return '\n';
 if(n.matches('span.editor-video')){const raw=JSON.parse(n.dataset.video||'null'),v=GMVideo.normalize(raw),key=crypto.randomUUID();map.set(key,{...v,...(typeof raw.title==='string'?{title:raw.title}:{})});return '[[영상:'+key+']]'}
 const v=[...n.childNodes].map(x=>inline(x,map)).join('');const bold=n.matches('b,strong')||/^(bold|[6-9]00)$/.test(n.style.fontWeight),ital=n.matches('i,em')||n.style.fontStyle==='italic',under=n.matches('u')||n.style.textDecoration.includes('underline');if(!v.trim())return v;const mark=bold&&ital?'***':bold?'**':ital?'*':under?'__':'';
 if(!mark)return v;
 return v.split(/(\[\[영상:[a-f0-9-]{36}\]\])/g).map(t=>!t.trim()||/^\[\[영상:/.test(t)?t:(bold||ital)&&under?'__'+mark+t+mark+'__':mark+t+mark).join('');
}
function serializeRich(){
 // Keep the original text/image serialization untouched for articles without videos.
 if(!editor.querySelector('span.editor-video')){
  const body=[],figures=[],map=new Map();function pushText(s){for(const line of s.split(/\n+/)){if(line.trim())body.push(line.trim())}}
  for(const n of editor.childNodes){if(n.nodeType===1&&n.matches('figure.editor-figure')){const im=n.querySelector('img'),cap=n.querySelector('figcaption');if(!body.length)body.push(' ');figures.push({after:body.length-1,image:im.getAttribute('src'),alt:im.alt,caption:cap.textContent});continue}if(n.nodeType===1&&n.matches('ul,ol')){for(const li of n.children)pushText('- '+inline(li,map));continue}let s=inline(n,map);if(n.nodeType===1&&n.matches('h1,h2,h3'))s='## '+s;else if(n.nodeType===1&&n.matches('blockquote'))s='> '+s;pushText(s)}return {body,figures,videos:[]}
 }
 const raw=[],figures=[],map=new Map();
 function pushText(s){for(const line of s.split(/\n+/)){if(line.trim())raw.push(line.trim())}}
 const cleanCount=()=>raw.filter(v=>v.replace(GMVideo.MARK,'').trim()).length;
 for(const n of editor.childNodes){
  if(n.nodeType===1&&n.matches('figure.editor-figure')){const im=n.querySelector('img'),cap=n.querySelector('figcaption');figures.push({after:Math.max(0,cleanCount()-1),image:im.getAttribute('src'),alt:im.alt,caption:cap.textContent});continue}
  if(n.nodeType===1&&n.matches('ul,ol')){for(const li of n.children)pushText('- '+inline(li,map));continue}
  let s=inline(n,map);if(n.nodeType===1&&n.matches('h1,h2,h3'))s='## '+s;else if(n.nodeType===1&&n.matches('blockquote'))s='> '+s;pushText(s)
 }
 const parsed=GMVideo.parseBody(raw.join('\n'),map);
 return {body:parsed.body,figures,videos:parsed.videos};
}
$('addArticleVideo').onmousedown=e=>e.preventDefault();
$('addArticleVideo').onclick=()=>{try{
 const link=prompt('YouTube·Shorts 또는 Facebook·Reels 공개 영상 주소');if(!link)return;const node=videoNode(GMVideo.external(link));
 focusRange();const selection=getSelection();let range=selection.rangeCount&&editor.contains(selection.getRangeAt(0).startContainer)?selection.getRangeAt(0).cloneRange():null;
 if(!range){range=document.createRange();range.selectNodeContents(editor);range.collapse(false)}
 const existingChip=(range.startContainer.nodeType===1?range.startContainer:range.startContainer.parentElement)?.closest('span.editor-video');if(existingChip)range.setStartAfter(existingChip);range.collapse(false);range.insertNode(node);range.setStartAfter(node);range.collapse(true);selection.removeAllRanges();selection.addRange(range);rememberSelection();articleMsg('현재 위치에 영상 링크 삽입 완료')
 }catch(e){articleMsg(e.message)}};
$('addArticleFigure').onclick=async()=>{try{const image=await readImage($('articleFigure').files[0]);const f=figureNode({image,caption:$('articleCaption').value,alt:$('articleCaption').value||'본문 이미지'});let n=savedRange?.startContainer;if(n?.nodeType===3)n=n.parentElement;while(n&&n.parentElement!==editor)n=n.parentElement;if(n&&n.parentElement===editor)editor.insertBefore(f,n.nextSibling);else editor.append(f);if(!f.nextSibling)editor.append(document.createElement('p'));$('articleFigure').value='';$('articleCaption').value='';savedRange=null;articleMsg('본문 이미지 삽입 완료')}catch(e){articleMsg(e.message)}};
for(const b of $('formatTools').querySelectorAll('button')){b.onmousedown=e=>e.preventDefault();b.onclick=()=>{focusRange();const c=b.dataset.command;if(c==='formatBlock')document.execCommand(c,false,b.dataset.value);else document.execCommand(c,false,null);rememberSelection()}}
editor.addEventListener('paste',e=>{e.preventDefault();document.execCommand('insertText',false,e.clipboardData.getData('text/plain'))});
editor.addEventListener('drop',e=>e.preventDefault());
const fields=['articleSelect','articleTitle','articleCategory','articleDate','articleSummary','articleSources'];function draft(){const rich=serializeRich();return {fields:{...Object.fromEntries(fields.map(k=>[k,$(k).value])),articleBody:rich.body.join('\n\n')},thumbImage,articleImages:rich.figures,articleVideos:rich.videos}}
async function guard(fn){if(articleBusy||!draftOwner)return;articleBusy=true;try{await rpc({p_action:'list',p_offset:0});await fn()}catch(e){articleMsg(e.message)}finally{articleBusy=false}}
$('saveDraft').onclick=()=>guard(async()=>{const {error}=await db.from('magazine_drafts').upsert({id:'editor',draft:draft(),updated_at:new Date().toISOString()});if(error)throw error;articleMsg('서버 임시저장 완료 (이미지 포함)')});
async function restoreSavedDraft(quiet=false){const {data,error}=await db.from('magazine_drafts').select('draft').eq('id','editor').maybeSingle();if(error)throw error;if(!data){if(quiet)return;throw Error('임시저장 없음')}const d=data.draft;for(const k of fields)$(k).value=d.fields[k]||'';thumbImage=d.thumbImage||'';articleImages=d.articleImages||[];showThumb();loadRich((d.fields.articleBody||'').split(/\n+/).filter(x=>x.trim()),articleImages,undefined,d.articleVideos||articleData.find(x=>x.id===d.fields.articleSelect)?.videos||[]);articleMsg('임시저장 복원 완료 · 본문 및 이미지 확인 후 발행하세요.')} $('restoreDraft').onclick=()=>guard(()=>restoreSavedDraft());
function parseSourceLine(line){const m=/^(.*?)\s*\|\s*(https?:\/\/[^\s/|?#]+\S*)\s*$/i.exec(line.trim());if(!m)throw Error('출처 주소 확인 (이름 | https://주소)');return {label:m[1].trim(),url:m[2]}}
function build(){const old=articleData.find(x=>x.id===$('articleSelect').value),title=$('articleTitle').value.trim(),date=$('articleDate').value,rich=serializeRich(),body=rich.body;articleImages=rich.figures;if(!title||!date||!body.length)throw Error('제목, 발행일, 본문 필수');if(!safeImage(thumbImage))throw Error('썸네일 필요');if(articleImages.some(f=>f.after>=body.length))throw Error('본문 이미지 문단 번호 확인');const sources=$('articleSources').value.split('\n').filter(s=>s.trim()).map(parseSourceLine);return {...old,headings:{},id:old?.id||date.replace(/-/g,'')+'-manual-'+crypto.randomUUID().slice(0,8),title,date,updated:today(),category:$('articleCategory').value,type:$('articleCategory').value==='column'?'위원장 칼럼':old?.type||'뉴스',summary:$('articleSummary').value.trim(),body,sources,image:thumbImage,imageAlt:old?.image===thumbImage?old.imageAlt:title,thumbnailType:old?.image===thumbImage?old.thumbnailType:'photo',imagePlacement:old?.imagePlacement||'thumbnail-only',figures:articleImages,videos:rich.videos,priority:old?.priority??80,formatted:true}}
function formatLine(s){const e=document.createElement(s.startsWith('## ')?'h2':s.startsWith('> ')?'blockquote':'p');if(s.startsWith('- '))e.append(document.createTextNode('• '));s=s.replace(/^(## |> |- )/,'');for(const t of s.split(/(\*\*\*[^*]+\*\*\*|\*\*[^*]+\*\*|__[^_]+__|\*[^*]+\*)/g)){const m=/^(\*\*\*|\*\*|__|\*)(.+)\1$/.exec(t);if(m){const n=document.createElement(m[1]==='***'||m[1]==='**'?'strong':m[1]==='__'?'u':'em');if(m[1]==='***'){const i=document.createElement('em');i.textContent=m[2];n.append(i)}else n.textContent=m[2];e.append(n)}else e.append(document.createTextNode(t))}return e}
$('previewArticle').onclick=()=>{try{const a=build(),p=$('articlePreview');p.replaceChildren();const h=document.createElement('h2');h.textContent=a.title;p.append(h);a.body.forEach((s,i)=>{p.append(...paragraphWithVideos(s,a.videos.filter(v=>v.after===i),true));for(const f of a.figures.filter(x=>x.after===i)){const im=document.createElement('img');im.src=safeImage(f.image);im.width=280;im.alt=f.alt||'';p.append(im)}});p.hidden=false;p.scrollIntoView()}catch(e){articleMsg(e.message)}};
$('publishArticle').onclick=()=>guard(async()=>{const a=build();if(!confirm('이 기사를 공개 발행하시겠습니까?'))return;const {error}=await db.from('magazine_publications').upsert({id:a.id,article:a,updated_at:new Date().toISOString()});if(error)throw error;const {data,error:check}=await db.from('magazine_publications').select('id').eq('id',a.id).single();if(check||data.id!==a.id)throw Error('저장 확인 실패');articleData=await getArticles();fillList(a.id);void loadHomepage();articleMsg('발행 데이터 저장 확인 완료');const link=document.createElement('a');link.href='./?article='+encodeURIComponent(a.id);link.target='_blank';link.rel='noopener';link.textContent=' · 공개 기사 확인';$('articleMessage').append(link)});

function viewSums({today,days}){
  const daily={},monthly={},pages={},articles={},start='2026-12-12';
  const ago=n=>new Date(Date.parse(today+'T00:00:00Z')-86400000*n).toISOString().slice(0,10);
  let total=0;
  const add=(o,k,n)=>o[k]=(o[k]||0)+n;
  for(const [day,key,n] of days){
    total+=n;add(daily,day,n);add(monthly,day.slice(0,7),n);
    if(key.startsWith('20')){add(articles,key,n);add(pages,'article',n)}
    else add(pages,key,n);
  }
  for(let i=0;i<30&&ago(i)>=start;i++){daily[ago(i)]??=0;monthly[ago(i).slice(0,7)]??=0}
  return {daily,monthly,pages,articles,total,now:daily[today]||0,yesterday:ago(1)<start?null:daily[ago(1)]||0};
}
let viewRequest=0;
async function openViews(){
  switchTab(false);
  $('voicePanel').hidden=true;$('tabVoice').setAttribute('aria-pressed','false');
  $('viewsPanel').hidden=false;$('tabViews').setAttribute('aria-pressed','true');
  const req=++viewRequest,root=$('viewStats'),status=$('viewsStatus');
  root.replaceChildren();status.textContent='통계 조회 중…';
  try{
    const [{data,error},list]=await Promise.all([db.rpc('magazine_view_report'),getArticles().catch(()=>null)]);
    if(req!==viewRequest)return;
    if(error||!data)throw Error();
    const {daily,monthly,pages,articles,total,now,yesterday}=viewSums(data);
    const node=(tag,t)=>{const el=document.createElement(tag);if(t!==undefined)el.textContent=t;return el};
    const fmt=n=>n===null?'집계 전':n.toLocaleString('ko-KR')+'회';
    const cards=node('div');cards.className='numbers';
    for(const [k,n] of [['오늘',now],['어제',yesterday],['누적',total],['기사 누적',pages.article||0]]){
      const card=node('div',k);card.append(node('strong',fmt(n)));cards.append(card)
    }
    root.append(cards);
    function table(title,rows,bar=false){
      const t=node('table'),head=t.createTHead().insertRow(),body=t.createTBody();
      head.append(node('th',title));if(bar)head.append(node('th','추이'));head.append(node('th','조회수'));
      const max=rows.reduce((m,[,n])=>Math.max(m,n),1);
      for(const [label,n] of rows){
        const tr=body.insertRow();tr.insertCell().append(label);
        if(bar){const meter=node('meter');meter.max=max;meter.value=n;meter.setAttribute('aria-label',label);tr.insertCell().append(meter)}
        tr.insertCell().textContent=fmt(n)
      }
      return t;
    }
    const titles=new Map((list||[]).map(a=>[a.id,a.title]));
    const rank=[...new Set([...titles.keys(),...Object.keys(articles)])].map(id=>[id,articles[id]||0]).sort((a,b)=>b[1]-a[1]);
    const articleRows=rows=>rows.map(([id,n])=>{const link=node('a',titles.get(id)||id);link.href='./?article='+encodeURIComponent(id);link.target='_blank';link.rel='noopener';return [link,n]});
    const top=rank.filter(([,n])=>n>0).slice(0,10);
    root.append(node('h3','인기 기사 TOP 10 · 누적'),top.length?table('기사',articleRows(top)):node('p','아직 집계된 기사 조회가 없습니다.'));
    const all=node('details');all.append(node('summary','전체 기사별 누적 조회수 ('+rank.length+'건)'),table('기사',articleRows(rank)));root.append(all);
    const desc=o=>Object.entries(o).sort(([a],[b])=>b.localeCompare(a));
    root.append(node('h3','일별 조회수 · 최근 30일'),table('날짜',desc(daily).slice(0,30),true),node('h3','월별 조회수'),table('월',desc(monthly),true));
    const labels={home:'홈',article:'기사',section:'섹션 목록',search:'검색',greeting:'인사말',citizen:'시민안내'};
    root.append(node('h3','페이지 유형별 누적'),table('유형',Object.entries(labels).map(([k,v])=>[v,pages[k]||0])));
    status.textContent=list?'조회 완료 · '+new Date().toLocaleTimeString('ko-KR',{timeZone:'Asia/Seoul'}):'기사 목록을 읽지 못해 조회된 기사 ID만 표시합니다.';
  }catch{if(req===viewRequest)status.textContent='통계를 불러오지 못했습니다. 관리자 권한과 연결을 확인하세요.'}
}
$('tabViews').onclick=openViews;
$('refreshViews').onclick=openViews;
