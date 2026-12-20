(()=>{'use strict';
let deferred=null, installed=false, prompting=false, ready=false, timer;
const standalone=()=>matchMedia('(display-mode: standalone)').matches||navigator.standalone===true;
const ios=/iPad|iPhone|iPod/.test(navigator.userAgent)||(navigator.platform==='MacIntel'&&navigator.maxTouchPoints>1);
const inApp=/KAKAOTALK|FBAN|FBAV|Instagram|NAVER\(inapp/i.test(navigator.userAgent);
const b=()=>document.getElementById('gm-install'),h=()=>document.getElementById('gm-install-help');
function help(text){if(!h()||!b())return;h().textContent=text;h().hidden=false;b().setAttribute('aria-expanded','true')}
function render(){if(!ready||!b())return;if(installed||standalone()){b().hidden=true;h().hidden=true;return}b().hidden=false;b().disabled=prompting;if(prompting){b().textContent='설치 확인 중';return}if(deferred){b().textContent='＋ 홈 화면에 추가';h().hidden=true;b().setAttribute('aria-expanded','false')}else{b().textContent='홈 화면 추가 방법'}}
window.addEventListener('beforeinstallprompt',e=>{e.preventDefault();deferred=e;clearTimeout(timer);render()});
window.addEventListener('appinstalled',()=>{installed=true;deferred=null;render()});
if('serviceWorker' in navigator){navigator.serviceWorker.register('/magazine/sw.js',{scope:'/magazine/',updateViaCache:'none'}).catch(e=>console.warn('PWA registration',e))}
function init(){if(!b()||!h())return;ready=true;if(deferred||standalone())render();else timer=setTimeout(render,2200);
b().addEventListener('click',async()=>{if(prompting||installed||standalone())return;if(deferred){const p=deferred;deferred=null;prompting=true;render();try{await p.prompt();const result=await p.userChoice;if(result.outcome==='accepted'){installed=true;render()}else{render()}}catch(e){console.warn('Install prompt',e);render();help('브라우저에서 앱 설치를 다시 시도해 주세요.')}finally{prompting=false;render()}return}
if(ios){help('Safari에서 공유 → 홈 화면에 추가 → 추가를 선택하세요. 앱 내 브라우저에서는 Safari로 먼저 열어 주세요.')}else if(inApp){help('이 앱의 브라우저는 직접 설치를 지원하지 않습니다. 메뉴에서 Chrome으로 열기를 선택한 후 홈 화면에 추가 버튼을 누르세요.')}else{help('현재 브라우저에서 직접 설치창을 제공하지 않습니다. Chrome에서 다시 열거나 브라우저 메뉴의 앱 설치 또는 홈 화면에 추가를 선택하세요. 이미 설치된 경우 앱 목록을 확인하세요.')}})}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init);else init();
})();
// Shared by generated article pages and the query-based article renderer.
// The URL carries an identifier only; administrator authentication remains mandatory.
(()=>{
  const path=location.pathname,staticId=path.match(/^\/magazine\/articles\/(20\d{6}-[a-z0-9-]{1,110})\.html$/)?.[1];
  const id=staticId||(/^\/magazine\/(?:index\.html)?$/.test(path)?new URLSearchParams(location.search).get('article'):'');
  if(!id||!/^20\d{6}-[a-z0-9-]{1,110}$/.test(id))return;
  const href='/magazine/admin.html?tab=article&edit='+encodeURIComponent(id);
  function attach(){
    const article=document.querySelector('main article.article')||document.querySelector('article.article');
    if(!article)return false;
    const footer=document.querySelector('a.gm-admin-link');
    if(footer){footer.href=href;footer.textContent='관리자 수정'}
    if(!article.querySelector('.gm-admin-edit')){
      const a=document.createElement('a');a.href=href;a.className='gm-admin-edit';a.textContent='관리자 수정';
      a.style.cssText='display:inline-block;padding:8px 12px;border:1px solid #1764b0;border-radius:6px;color:inherit;text-decoration:none;font:inherit;box-sizing:border-box';
      a.setAttribute('aria-label','현재 기사 관리자 수정');
      const tools=article.querySelector('.article-share');
      if(tools)tools.append(a);else article.append(a);
    }
    return true;
  }
  function init(){if(attach())return;const main=document.querySelector('main');if(!main)return;const observer=new MutationObserver(()=>{if(attach())observer.disconnect()});observer.observe(main,{childList:true,subtree:true});setTimeout(()=>observer.disconnect(),30000)}
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init,{once:true});else init();
})();
