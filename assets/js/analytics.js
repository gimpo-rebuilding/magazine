// One increment per visible public document. No reader ID, search term or referrer.
(()=>{
  if(location.hostname!=='gimpo-rebuilding.github.io'||navigator.webdriver||window.__gmCounter)return;
  window.__gmCounter=true;
  const path=location.pathname, q=new URLSearchParams(location.search);
  const staticId=path.match(/^\/magazine\/articles\/(20\d{6}-[a-z0-9-]{1,110})\.html$/)?.[1];
  const index=/^\/magazine\/(index\.html)?$/.test(path);
  const page=staticId||(index?(q.has('article')?q.get('article'):q.has('search')?'search':q.has('section')?'section':'home'):
    ({'/magazine/greeting.html':'greeting','/magazine/citizen.html':'citizen'})[path]);
  if(!page || (index&&q.has('article')&&!/^20\d{6}-[a-z0-9-]{1,110}$/.test(page)))return;
  function ready(){
    const selector=page.startsWith('20')?'main article.article':index?(page==='home'?'.greeting-teaser':'main .pagination'):null;
    let sent=false;
    const observer=new MutationObserver(check);
    function check(){
      if(sent||document.visibilityState!=='visible'||(selector&&!document.querySelector(selector)))return;
      sent=true; observer.disconnect();document.removeEventListener('visibilitychange',check);
      fetch('https://gpjdqhphlvvlbchhpely.supabase.co/rest/v1/rpc/magazine_count_view',{
        method:'POST',credentials:'omit',referrerPolicy:'no-referrer',keepalive:true,
        headers:{apikey:'sb_publishable_9ixunQDbF0_iYFeBV_wIaw_ot4wsEgG','Content-Type':'application/json'},
        body:JSON.stringify({p_page:page})
      }).catch(()=>{});
    }
    observer.observe(document.body,{childList:true,subtree:true});
    document.addEventListener('visibilitychange',check);
    check();
  }
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',ready,{once:true});else ready();
})();
(()=>{'use strict';
const key='gimpo-analytics-consent-v1',id='G-3MEC23LVCP';let started=false;
function get(){try{return localStorage.getItem(key)}catch{return null}}
function set(v){try{localStorage.setItem(key,v)}catch{}}
function start(){if(started)return;started=true;window.dataLayer=window.dataLayer||[];window.gtag=function(){window.dataLayer.push(arguments)};
const q=new URLSearchParams(location.search),base=location.origin+'/magazine/';let page=base;
if(q.has('article')||location.pathname.includes('/articles/'))page=base+'article';else if(location.pathname.endsWith('/greeting.html'))page=base+'greeting.html';else if(q.has('search'))page=base+'search';else if(q.has('section'))page=base+'section';
let ref='';try{if(document.referrer)ref=new URL(document.referrer).origin+'/'}catch{}
gtag('consent','default',{analytics_storage:'granted',ad_storage:'denied',ad_user_data:'denied',ad_personalization:'denied'});
gtag('js',new Date());gtag('config',id,{allow_google_signals:false,allow_ad_personalization_signals:false,send_page_view:false,page_location:page,page_title:'GIMPO MAGAZINE',page_referrer:ref});
gtag('event','page_view',{page_location:page,page_title:'GIMPO MAGAZINE',page_referrer:ref});
const s=document.createElement('script');s.async=true;s.src='https://www.googletagmanager.com/gtag/js?id='+id;s.referrerPolicy='no-referrer';document.head.append(s)}
function ui(){const footer=document.querySelector('footer')||document.body;const box=document.createElement('div');box.style.cssText='font-size:13px;line-height:1.6;margin:12px 0';const info=document.createElement('p');info.textContent='자체 조회수는 동의 선택과 별개로 날짜와 페이지별 횟수만 합산합니다. 집계표에는 IP 주소나 개인 식별자를 저장하지 않습니다. Google Analytics는 동의한 경우에만 방문 및 페이지 유형별 조회 통계를 측정합니다. Google 통계에는 쿠키와 온라인 식별자가 사용될 수 있으며 Google에서 데이터를 처리합니다. 광고 개인화는 사용하지 않습니다. 거부해도 모든 기사를 읽을 수 있습니다.';const privacy=document.createElement('a');privacy.href='https://policies.google.com/technologies/partner-sites?hl=ko';privacy.textContent='Google 데이터 처리 안내';privacy.target='_blank';privacy.rel='noopener noreferrer';const yes=document.createElement('button'),no=document.createElement('button');yes.textContent='Google 통계 동의';no.textContent='Google 통계 거부 / 철회';for(const b of [yes,no]){b.type='button';b.style.cssText='margin:4px 8px 4px 0;padding:6px 10px;cursor:pointer'}const state=document.createElement('span');state.setAttribute('aria-live','polite');function show(){state.textContent=get()==='yes'?'현재: 동의':get()==='no'?'현재: 거부':'현재: 미선택'}yes.onclick=()=>{set('yes');start();show()};no.onclick=()=>{set('no');window['ga-disable-'+id]=true;if(window.gtag)gtag('consent','update',{analytics_storage:'denied'});for(const c of document.cookie.split(';')){const n=c.split('=')[0].trim();if(/^_ga(?:_|$)/.test(n)){for(const path of ['/','/magazine','/magazine/'])document.cookie=n+'=; Max-Age=0; path='+path}}show();if(started)location.reload()};box.append(info,privacy,document.createElement('br'),yes,no,state);footer.append(box);show();if(get()==='yes')start()}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',ui);else ui();
})();