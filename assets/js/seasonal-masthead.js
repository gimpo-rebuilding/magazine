/* Seasonal masthead: homepage-only, KST Jan 1–7 2027. No article/admin changes. */
(function () {
  'use strict';
  const query = new URLSearchParams(location.search);
  if (['article', 'section', 'search'].some(key => query.has(key))) return;
  const dayKst = new Date(Date.now() + 9 * 60 * 60 * 1000).toISOString().slice(0, 10);
  if (dayKst < '2027-01-01' || dayKst > '2027-01-07') return;
  const brand = document.querySelector('header > .brand');
  const tagline = document.querySelector('header > .tagline');
  if (!brand || !tagline || document.querySelector('.gm-newyear')) return;
  const style = document.createElement('style');
  style.textContent = `
    .gm-newyear{position:relative;isolation:isolate;overflow:hidden;text-align:center;margin:9px 0 14px;padding:18px 12px 23px;border:1px solid #c9d8e5;background:linear-gradient(150deg,#e4eff8 0%,#faf6ee 44%,#fff2d9 72%,#dceaf7 100%);border-radius:3px}
    .gm-newyear .gm-ny-art{position:absolute;inset:auto 0 0;width:100%;height:100%;z-index:-1;pointer-events:none;overflow:visible}
    .gm-newyear .gm-ny-label{display:inline-block;color:#85521c;font:700 11px/1.4 Arial,"Noto Sans KR",sans-serif;letter-spacing:.16em;border-block:1px solid #b48c52;padding:4px 8px;background:#fff8eaad}
    .gm-newyear .brand{color:#103a78;font-size:clamp(36px,5.25vw,67px);line-height:1.03;margin:10px auto 6px;letter-spacing:-.045em;max-width:80%;text-wrap:balance;text-shadow:0 1px 0 #fff}
    .gm-newyear .gm-ny-greeting{color:#173d68;font-size:clamp(15px,2vw,21px);letter-spacing:.015em;font-weight:700;line-height:1.45;margin:8px 0 3px}
    .gm-newyear .tagline{color:#3d556b;font-size:12px;line-height:1.4;margin:0}
    @media(max-width:680px){
      .gm-newyear{padding:14px 6px 17px;margin:8px 0 12px}
      .gm-newyear .gm-ny-label{font-size:10px;letter-spacing:.1em}
      .gm-newyear .brand{font-size:clamp(21px,6.25vw,39px);max-width:100%;margin:10px 0 6px;line-height:1.12}
      .gm-newyear .gm-ny-greeting{font-size:14px;margin:6px 0 3px;word-break:keep-all}
      .gm-newyear .tagline{font-size:11px}
      .gm-newyear .gm-ny-art{opacity:.84}
    }
  `;
  document.head.append(style);
  const panel = document.createElement('div');
  panel.className = 'gm-newyear';
  /* Original vector illustration: sun rising over stylized river and city silhouettes. */
  panel.insertAdjacentHTML('afterbegin', `<svg class="gm-ny-art" aria-hidden="true" viewBox="0 0 1096 178" preserveAspectRatio="xMidYMax meet" xmlns="http://www.w3.org/2000/svg">
  <defs><linearGradient id="gm-ny-sun" x2="0" y2="1"><stop stop-color="#fbe0a5"/><stop offset="1" stop-color="#e6a54e"/></linearGradient><linearGradient id="gm-ny-river" x2="1" y2="0"><stop stop-color="#89aaca"/><stop offset=".48" stop-color="#dce8ed"/><stop offset="1" stop-color="#91b4cc"/></linearGradient></defs>
  <circle cx="113" cy="91" r="51" fill="#f4c878" opacity=".23"/><circle cx="113" cy="91" r="37" fill="url(#gm-ny-sun)"/>
  <g fill="none" stroke="#c8a060" stroke-width="1.2" opacity=".8"><path d="M113 23V13M54 49l-8-8m126 8 8-8M40 90H28m158 0h12"/><path d="M946 36v36m-18-18h36m-30-12 24 24m0-24-24 24"/><path d="M1019 18v22m-11-11h22m-18-7 14 14m0-14-14 14"/></g>
  <g fill="#bc985d" opacity=".85"><circle cx="988" cy="83" r="2"/><circle cx="910" cy="26" r="2"/><circle cx="1050" cy="67" r="2.5"/><circle cx="1001" cy="48" r="1.6"/></g>
  <path d="M0 113Q45 99 92 111T186 111Q227 113 282 142L0 156Z" fill="#83a7bc" opacity=".72"/>
  <path d="M0 128Q67 119 116 132T238 148L0 164Z" fill="#486e91" opacity=".72"/>
  <g fill="#6688a6" opacity=".84"><path d="M1096 112h-18V88h-11v-9h-12v37h-10V97h-25v26h-12V81h-12v-6h-10v48h-13v-21h-17v25h-10V90h-23v38h-13v-17h-21v29h-24v-20h-15v38h246z"/></g>
  <g fill="#fff6df" opacity=".8"><path d="M994 88h4v4h-4zm0 9h4v4h-4zm0 9h4v4h-4zm-66-9h4v4h-4zm0 8h4v4h-4zm8-8h4v4h-4zm0 8h4v4h-4zm128-6h4v4h-4z"/></g>
  <path d="M0 148Q138 134 288 156T548 165Q720 164 847 147T1096 143V178H0Z" fill="url(#gm-ny-river)" opacity=".72"/>
  <path d="M0 160Q135 147 281 169M0 172Q125 158 225 174M871 165q100-16 225-9M936 174q84-9 160-5" stroke="#f9f5e7" stroke-width="1.8" opacity=".94" fill="none"/>
  <path d="M67 149h92m-77 6h60m-52 6h49" stroke="#f3d08c" stroke-width="2" stroke-linecap="round" opacity=".87"/>
  </svg>`);
  const label = document.createElement('span');
  label.className = 'gm-ny-label';
  label.textContent = '2027 · 신년호';
  const greeting = document.createElement('p');
  greeting.className = 'gm-ny-greeting';
  greeting.textContent = '새해 복 많이 받으세요!';
  brand.before(panel);
  panel.append(label, brand, greeting, tagline);
})();
