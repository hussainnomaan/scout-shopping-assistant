'use strict';

const $ = (s, root = document) => root.querySelector(s);
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const icon = (name, cls = '') => `<svg class="${cls}" aria-hidden="true"><use href="#i-${name}"/></svg>`;
const money = v => v == null ? 'Unknown' : new Intl.NumberFormat('en-US',{style:'currency',currency:'USD'}).format(Number(v));
const label = v => String(v || '').replaceAll('_',' ');
const state = {me:null,editingMemory:null,view:'shop',engine:'gemini',meta:{},offers:[],memories:[],graph:null,graphSource:null,run:null,memoryRun:null,shareRun:null,lastRun:null,busy:false,prompt:'',memoryDraft:'',useMemory:true,search:'',condition:'all',stock:'all',showHistory:false,selectedNode:'understand',dataSource:null,fault:'',threads:[],deals:{deals:[]},trace:null,traceThread:null,traceFilter:'all',traceLoading:false};
const pages = {shop:'Shopping assistant',catalog:'Product catalog',memory:'Memory',deals:'Shared deals',architecture:'Architecture',trace:'Trace'};
const myInitials = () => state.me?.initials || '··';
const AGENT_LABEL = {planner:'Planner',researcher:'Researcher',reviewer:'Reviewer',human:'You',memory:'Memory',system:'Graph'};
const FAULT_LABEL = {'':'No failure',provider_timeout:'Primary search provider times out',all_providers_down:'All search providers down',prompt_injection:'Page with a prompt injection',stale_results:'Stale prices on first search',bad_extraction:'Researcher misreads a price'};
const host = url => {try{return new URL(url).hostname.replace(/^www\./,'');}catch{return url;}};

// The session cookie identifies the account; no request carries a user ID.
async function api(path, body, method) {
  const response = await fetch(path, body === undefined && !method ? {} : {method:method||'POST',headers:{'Content-Type':'application/json'},body:body===undefined?undefined:JSON.stringify(body)});
  if (response.status === 401 && !path.startsWith('/api/auth/')) { location.replace('/login'); throw new Error('Log in to continue.'); }
  const data = await response.json();
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Check the request fields and try again.');
  return data;
}

function toast(message) {
  const el = $('#toast'); el.textContent = message; el.classList.add('show');
  clearTimeout(toast.timer); toast.timer = setTimeout(()=>el.classList.remove('show'),4200);
}

const productImages = {
  "AURA-ONE-BLK": "aura-one",
  "FORM-STUDIO-WHT": "form-studio",
  "ECHO-AIR-GRN": "echo-air",
  "PULSE-LITE-BLU": "pulse-lite",
  "AURA-PRO-BLK": "aura-pro",
  "FORM-OPEN-SND": "form-open",
  "AURA-ARC-BLK": "aura-arc",
  "AURA-TRAVEL-SND": "aura-travel",
  "AURA-COMPACT-BLU": "aura-compact",
  "AURA-MAX-WHT": "aura-max",
  "AURA-BEAM-GRN": "aura-beam",
  "FORM-FOCUS-BLK": "form-focus",
  "FORM-LOFT-WHT": "form-loft",
  "FORM-FOLD-SND": "form-fold",
  "FORM-CALM-GRN": "form-calm",
  "FORM-BUDS-WHT": "form-buds",
  "ECHO-MINI-GRN": "echo-mini",
  "ECHO-PLUS-BLK": "echo-plus",
  "ECHO-SPORT-BLU": "echo-sport",
  "ECHO-FLOW-SND": "echo-flow",
  "ECHO-NIGHT-BLK": "echo-night",
  "PULSE-GO-BLU": "pulse-go",
  "PULSE-MOVE-GRN": "pulse-move",
  "PULSE-FOCUS-BLK": "pulse-focus",
  "PULSE-CLOUD-WHT": "pulse-cloud",
  "PULSE-SPRINT-BLK": "pulse-sprint",
  "VALE-STUDIO-SND": "vale-studio",
  "VALE-AIR-WHT": "vale-air",
  "VALE-POCKET-GRN": "vale-pocket",
  "VALE-COMMUTE-BLK": "vale-commute",
  "VALE-DRIFT-BLU": "vale-drift",
  "ORBIT-CORE-BLK": "orbit-core",
  "ORBIT-MINI-WHT": "orbit-mini",
  "ORBIT-LONGPLAY-SND": "orbit-longplay",
  "ORBIT-FLEX-BLU": "orbit-flex",
  "ORBIT-QUIET-GRN": "orbit-quiet"
};
const isWeb = o => !!o?.source_type && o.source_type!=='catalog';
const priceLabel = o => isWeb(o)?'item price':'delivered';
function art(p) { if(isWeb(p)&&/^https:\/\//.test(p.image||''))return `<img class="product-art web-photo" src="${esc(p.image)}" alt="${esc(p.product_name||'Headphones')} — photo from ${esc(host(p.source))}" loading="lazy" referrerpolicy="no-referrer">`; if(!productImages[p.product_id])return `<div class="product-art art-placeholder" role="img" aria-label="${esc(p.product_name||'Headphones')} — no image available">${icon('headphones')}</div>`; return `<img class="product-art" src="/static/images/${productImages[p.product_id]}.webp" alt="${esc(p.product_name||'Black wireless headphones')} — illustrative product image" loading="lazy" width="1024" height="1024">`; }
function sourceLine(o){
  if(!o.source_type||o.source_type==='catalog')return '';
  const where=o.source_type==='web'?`<a class="source-link" href="${esc(o.source)}" target="_blank" rel="noopener noreferrer">${esc(host(o.source))} ${icon('arrow')}</a>`:`<span class="source-link">${esc(host(o.source))} · recorded page</span>`;
  return `<div class="offer-source">${where}${o.evidence?`<span class="evidence" title="Quoted from the source page">“${esc(o.evidence)}”</span>`:''}</div>`;
}
// What the recommendation is based on: the page URL for web picks, the catalog specs for sample-catalog picks.
function groundingLine(o){
  if(!o)return '';
  if(isWeb(o))return `<div class="grounding"><strong>Based on:</strong> ${o.source_type==='web'?`<a class="source-link" href="${esc(o.source)}" target="_blank" rel="noopener noreferrer">${esc(o.source)}</a>`:`${esc(o.source)} (recorded demo page)`}${o.evidence?` <span class="evidence">“${esc(o.evidence)}”</span>`:''}</div>`;
  const specs=[['Product ID',o.product_id],['Brand',o.brand],['Model',o.model],['Retailer',o.retailer],['Fit',o.form_factor],['Noise cancelling',o.noise_cancelling==null?null:o.noise_cancelling?'Yes':'No'],['Battery',o.battery_hours!=null?o.battery_hours+' hours':null],['Condition',o.condition],['Color',o.color],['Price',o.price!=null?money(o.price):null],['Shipping',o.shipping_cost!=null?money(o.shipping_cost):null],['Total',money(o.total_price)],['In stock',o.in_stock==null?null:o.in_stock?'Yes':'No']].filter(([,v])=>v!=null&&v!=='');
  return `<div class="grounding"><strong>Based on the sample catalog (headphones.csv):</strong><ul class="grounding-specs">${specs.map(([k,v])=>`<li><span>${esc(k)}</span> ${esc(v)}</li>`).join('')}</ul></div>`;
}

function groupedCatalog(filtered=true) {
  const groups=new Map();
  for(const o of state.offers){
    if(filtered && state.condition!=='all' && o.condition!==state.condition)continue;
    if(filtered && state.stock==='available' && !o.in_stock)continue;
    if(filtered && state.search && !`${o.product_name} ${o.retailer} ${o.model}`.toLowerCase().includes(state.search.toLowerCase()))continue;
    if(!groups.has(o.product_id))groups.set(o.product_id,[]);
    groups.get(o.product_id).push(o);
  }
  return [...groups.values()].map(offers=>{
    const sorted=[...offers].sort((a,b)=>Number(a.total_price??Infinity)-Number(b.total_price??Infinity));
    const best=sorted.find(o=>o.in_stock&&o.total_price!=null)||sorted.find(o=>o.in_stock)||sorted[0];
    return {...best,offer_count:offers.length,group:true};
  });
}
function productCard(o,{recommended=false,group=false,insight=null,tax=null}={}){
  const web=o.source_type&&o.source_type!=='catalog';
  const badges=[o.community_lead&&`<span class="pill green">${icon('check')}Shared deal · re-checked</span>`,insight&&`<span class="pill">${icon('clock')}${esc(insight.label)}</span>`,...(o.review_notes||[]).map(n=>`<span class="pill amber">${esc(n)}</span>`)].filter(Boolean).join('');
  const action=group?`<button class="offer-detail" data-product="${esc(o.product_id)}">Compare offers ${icon('arrow')}</button>`:web?'':`<button class="offer-detail" data-product="${esc(o.product_id)}">${esc(o.retailer)} ${icon('arrow')}</button>`;
  return `<article class="product-card ${recommended?'recommended':''}"><div class="product-image ${esc(o.color)}">${recommended?`<span class="pick-label">${icon('spark')}Scout’s pick</span>`:''}${art(o)}</div><div class="product-info"><span class="product-brand">${esc(o.brand)} / ${esc(o.form_factor||'fit not listed')}</span><h3>${esc(o.product_name)}</h3><div class="product-features"><span>${o.noise_cancelling?'Noise cancelling':o.noise_cancelling===false?'Open to your world':'ANC not listed'}</span><span>${o.battery_hours!=null?o.battery_hours+'h battery':'Battery not listed'} · ${group?o.offer_count+' offers':esc(o.condition||'condition not listed')}</span></div><div class="product-price"><strong>${money(o.total_price)}</strong><span>${group?'from, delivered':priceLabel(o)}${tax?.supported?` · ~${money(tax.total_with_tax)} with est. tax`:''}</span></div>${badges?`<div class="card-badges">${badges}</div>`:''}${group?'':sourceLine(o)}${action}</div></article>`;
}
const shoppingSteps=[['understand','Understand','planner','Turn your request into requirements'],['retrieve_memory','Recall','planner','Your preferences + shared deal leads'],['learn_preferences','Learn','planner','Remember what you say you prefer'],['plan_search','Plan','planner','Set a bounded search strategy'],['researcher','Research','researcher','Search the web or the sample catalog'],['reviewer','Review','reviewer','Verify sources, prices, and freshness'],['compare_offers','Compare','planner','Compare verified options'],['recommend','Recommend','planner','Choose one and explain why'],['approve_purchase','Your call','human','Wait for your explicit approval']];
function inspector(run=state.run){
  const done=new Set((run?.audit_log||[]).map(e=>e.node));const pending=new Set(run?.pending?run.next:[]);
  return `<aside class="run-aside"><div class="inspector"><div class="inspector-title"><h2>The thinking trail</h2>${icon('flow')}</div><p class="inspector-description">A clear path to a thoughtful choice.</p><div class="workflow-steps">${shoppingSteps.map(([key,title,agent,desc],i)=>`<div class="workflow-step ${pending.has(key)?'waiting':done.has(key)?'done':''}"><span class="step-number">${done.has(key)&&!pending.has(key)?icon('check'):String(i+1).padStart(2,'0')}</span><div class="step-copy"><strong>${title} <span class="agent-chip ${agent}">${AGENT_LABEL[agent]}</span></strong><span>${desc}</span></div>${pending.has(key)?'<span class="waiting-dot"></span>':''}</div>`).join('')}</div><div class="inspector-bottom"><div class="inspector-stat"><span>Source</span><strong>${esc(run?.source_label||state.meta.data_sources?.[state.dataSource]||'')}</strong></div><div class="inspector-stat"><span>Preferences applied</span><strong>${run?.selected_memories?.filter(m=>m.applied).length||0}</strong></div><div class="inspector-stat"><span>Shared deal leads</span><strong>${run?.community_leads?.length||0}</strong></div><div class="inspector-stat"><span>Engine</span><strong>${esc(run?.engine_label||(state.engine==='gemini'?'Gemini':'Sample rules · no LLM'))}</strong></div>${run?'<button class="secondary-button" data-inspect>Inspect saved state '+icon('arrow')+'</button>':''}<button class="text-button" data-view="architecture">See the full workflow ${icon('arrow')}</button></div></div><div class="tips-card">${icon('shield','tips-icon')}<h3>You’re in the loop.</h3><p>Purchases and shared deals need your approval. Scout learns your preferences from each search by itself, shows what it saved, and lets you undo it.</p></div>${threadsCard()}</aside>`;
}
function soundwave(){return `<svg class="soundwave" viewBox="0 0 600 380" fill="none" aria-hidden="true">${Array.from({length:12},(_,i)=>`<path d="M -40 ${125+i*13} C 70 ${40+i*14},130 ${305-i*9},225 ${178+i*4} S 380 ${30+i*17},640 ${135+i*12}"/>`).join('')}</svg>`;}
function composer(home=false){
  return `<div class="composer-wrap ${home?'home-composer':''}"><form id="shop-form" class="composer-card"><div class="composer-top">${icon('spark')}A GOOD FIND STARTS WITH YOU</div><label class="screen-reader" for="prompt">Your shopping request</label><textarea id="prompt" maxlength="2000" placeholder="I’m looking for wireless headphones under $150 for studying…" ${state.busy?'disabled':''}>${esc(state.prompt)}</textarea><div class="source-row"><label class="inline-select">${icon('search')}<span>Search</span><select id="data-source" aria-label="Where Scout searches" ${state.busy?'disabled':''}>${Object.entries(state.meta.data_sources||{}).map(([k,v])=>`<option value="${k}" ${state.dataSource===k?'selected':''}>${esc(v)}${k==='web'&&!(state.meta.search?.tavily||state.meta.search?.parallel)?' — add a key':''}</option>`).join('')}</select></label>${state.dataSource==='web_demo'?`<label class="inline-select fault">${icon('info')}<span>Failure lab</span><select id="fault" aria-label="Simulate a failure" ${state.busy?'disabled':''}>${Object.entries(FAULT_LABEL).map(([k,v])=>`<option value="${k}" ${state.fault===k?'selected':''}>${esc(v)}</option>`).join('')}</select></label>`:''}</div><div class="composer-bottom"><label class="memory-toggle"><input type="checkbox" id="use-memory" ${state.useMemory?'checked':''}>${icon('memory')}Use my preferences</label><button class="primary-button" type="submit" ${state.busy?'disabled':''}>${state.busy?'<span class="spinner"></span>':'Find my headphones '+icon('arrow')}</button></div></form><div class="prompt-chips">${[['Focused studying','Find new over-ear headphones under $150 for studying with noise cancellation.'],['On a budget','Find the cheapest wireless headphones under $90.'],['Long battery life','Find over-ear headphones under $150. Prioritize battery life.']].map(([title,prompt])=>`<button class="prompt-chip" data-prompt="${esc(prompt)}">${title} ${icon('plus')}</button>`).join('')}</div></div>`;
}
function constraintsRow(run){const c=run?.effective_constraints||{};return `<div class="constraints-row">${[c.brands?.length&&`Brand: ${c.brands.join(' or ')}`,c.preferred_brands?.length&&`Prefers ${c.preferred_brands.join(' or ')}`,c.exact_model&&`Model: ${c.exact_model}`,c.budget&&`Under ${money(c.budget)}`,c.form_factor,c.condition&&`${c.condition==='any'?'New or refurbished':c.condition}`,c.noise_cancelling===true&&'Noise cancelling',c.min_battery_hours&&`Battery ≥ ${c.min_battery_hours}h`,c.priority&&`Priority: ${label(c.priority)}`,c.zip_code&&`Ship to ${c.zip_code}`].filter(Boolean).map(v=>`<span class="pill">${esc(v)}</span>`).join('')}</div>`;}
function comparisonNotes(comparison){
  const analysis=comparison.analysis;
  if(!analysis)return '';
  const offers=new Map((comparison.shortlist||[]).map(o=>[o.offer_id,o]));
  return `<section class="model-comparison" aria-label="Product comparison"><div class="comparison-heading"><div><span class="mini-label">THE COMPARISON</span><h3>The options, side by side.</h3></div>${icon('grid')}</div><div class="comparison-entries">${analysis.offers.map(entry=>{const o=offers.get(entry.offer_id);if(!o)return '';return `<article class="comparison-item"><h4>${esc(o.product_name)}</h4><p class="comparison-offer">${esc(o.retailer)} · ${money(o.total_price)} ${priceLabel(o)}</p><ul class="comparison-bullets">${entry.bullets.map(point=>`<li>${esc(point)}</li>`).join('')}</ul></article>`;}).join('')}</div><ul class="comparison-takeaways">${analysis.takeaways.map(point=>`<li>${esc(point)}</li>`).join('')}</ul></section>`;
}
function runResult(run){
  if(!run)return '';
  const c=run.comparison||{};
  let html=`<div class="request-bubble"><span class="avatar">${esc(myInitials())}</span><p>${esc(run.request)}</p><span class="pill">Your request</span></div>${constraintsRow(run)}${memoryUpdatesCard(run)}${researchNotice(run)}`;
  html+=comparisonNotes(c);
  if(run.error)return html+`<div class="error-box"><h3>This step couldn’t finish.</h3><p>${esc(run.error)}</p><button class="secondary-button" data-settings>Connection settings</button></div>`;
  if(state.busy&&!run.pending&&!run.recommendation)return html+`<div class="loading-card"><span class="spinner"></span><div><h3>Connecting the dots…</h3><p>${esc(run.audit_log?.at(-1)?.detail||'Interpreting your request…')}</p></div></div>`;
  if(run.recommendation){const r=run.recommendation;
    html+=`<div class="answer-intro"><span class="assistant-avatar">${icon('spark')}</span><p>${esc(r.summary)}</p></div>`;
    const mem=(run.selected_memories||[]).filter(m=>m.applied);
    if(mem.length)html+=`<div class="memory-used">${icon('memory')}Made a little more you: ${mem.map(m=>`${esc(label(m.key))}: ${esc(m.value)}`).join(' · ')}</div>`;
    html+=`<div class="results-grid" data-count="${(c.shortlist||[]).length}">${(c.shortlist||[]).map(o=>productCard(o,{recommended:o.offer_id===r.offer_id,insight:run.review?.price_insights?.[o.offer_id],tax:run.review?.tax?.[o.offer_id]})).join('')}</div><p class="offer-footnote">${run.research?.source_type&&run.research.source_type!=='catalog'?'Item prices only; shipping is not compared':'Verified shipping included'} · Before tax unless shown as an estimate · ${run.research?.source_type==='web'?'Live web prices, verified against their pages':run.research?.source_type==='web_demo'?'Recorded demo pages, fictional prices':'Fictional sample offers'}</p><div class="recommendation-notes"><h3>Why Scout chose this one</h3>${r.explanation?`<p class="recommendation-explanation">${esc(r.explanation)}</p>`:''}${groundingLine((c.shortlist||[]).find(o=>o.offer_id===r.offer_id)||run.proposed_action?.offer)}<ul class="reason-list">${(r.reasons||[]).map(v=>`<li>${esc(v)}</li>`).join('')}</ul>${r.tradeoffs?.length?`<p class="tradeoff">${r.tradeoffs.map(esc).join(' ')}</p>`:''}</div>`;
  }
  if(run.pending?.kind==='clarification')html+=`<div class="approval-card"><span class="mini-label">ONE QUICK DETAIL</span><h3>Let’s narrow it down.</h3><p>${esc(run.pending.question)}</p><form id="clarify-form" class="inline-clarify"><input class="text-input" id="clarification" placeholder="My budget is $150 including shipping" aria-label="Budget clarification" required maxlength="1000"><button class="primary-button" ${state.busy?'disabled':''}>Continue ${icon('arrow')}</button></form></div>`;
  if(run.pending?.kind==='purchase_approval'){const o=run.pending.offer;html+=`<div class="approval-card"><div class="approval-header"><span class="approval-icon">${icon('shield')}</span><div><span class="mini-label">YOUR CALL</span><h3>A good fit. Ready for your okay.</h3><p>${esc(o.product_name)} · ${esc(o.retailer)} · <strong>${money(o.total_price)}</strong> ${priceLabel(o)}, before tax.</p>${run.pending.tax?.supported?`<p class="tax-line">Estimated ${esc(run.pending.tax.state)} sales tax ${money(run.pending.tax.tax)} (${esc(run.pending.tax.rate_percent)}%) → about <strong>${money(run.pending.tax.total_with_tax)}</strong>. ${esc(run.pending.tax.basis)}.</p>`:''}${o.source_type&&o.source_type!=='catalog'?`<p class="tax-line">Source: ${esc(host(o.source))} · checked ${esc(new Date(o.fetched_at).toLocaleString())}</p>`:''}<small>This is a simulation. No real order, payment, or checkout.</small></div></div><div class="approval-actions"><button class="primary-button" data-resume="true" ${state.busy?'disabled':''}>${icon('check')}Confirm simulation</button><button class="secondary-button" data-resume="false" ${state.busy?'disabled':''}>Reject purchase</button></div></div>`;}
  if(['SIMULATED_CONFIRMED','CANCELLED'].includes(run.status))html+=`<div class="outcome-card ${run.confirmed?'':'cancelled'}">${icon(run.confirmed?'check':'close')}<p>${esc(run.response)}</p>${run.confirmed&&!state.shareRun?`<button class="secondary-button" data-share ${state.busy?'disabled':''}>${icon('spark')}Share this deal with other shoppers</button>`:''}</div>`;
  if(state.shareRun&&state.shareRun.share_source?.thread_id===run.thread_id)html+=shareResult(state.shareRun);
  html+=rememberCard(run);
  if(['NO_MATCHES','UNSUPPORTED','NEEDS_INFORMATION'].includes(run.status))html+=`<div class="empty-state">${icon('search')}<h3>${run.status==='NO_MATCHES'?'No fit within these limits.':'Let’s adjust the request.'}</h3><p>${esc(run.response)}</p></div>`;
  if(run.plan)html+=`<details class="details-panel"><summary>The search plan <span>${esc(run.plan.query)}</span></summary><ol class="reason-list">${(run.plan.steps||[]).map(s=>`<li>${esc(s)}</li>`).join('')}</ol><p class="muted-small">Ranking: ${esc(label(run.plan.sort_by))}</p></details>`;
  if(c.excluded?.length||c.uncertain?.length)html+=`<details class="details-panel"><summary>Why other offers didn’t make the cut <span>${(c.excluded?.length||0)+(c.uncertain?.length||0)} offers</span></summary>${[...(c.excluded||[]),...(c.uncertain||[])].map(o=>`<div class="detail-row"><strong>${esc(o.product_name)} · ${esc(o.retailer)} · ${esc(o.offer_id)}</strong><span>${esc(o.reasons.join('; '))}</span></div>`).join('')}</details>`;
  html+=agentLog(run);
  return html+`<div class="run-meta"><span>${esc(run.engine_label)} · ${esc(run.source_label||'')} · Thread ${esc(run.thread_id?.slice(0,8))}</span><span class="run-meta-actions"><button class="subtle-link" data-trace-thread="${esc(run.thread_id)}">${icon('flow')}Full trace</button><button class="subtle-link" data-export>${icon('download')}Export run</button></span></div>`;
}
function prefPhrase(m){
 const v=String(m.value);
 if(m.key==='brands')return `prefers ${v.split(', ').join(' or ')}`;
 if(m.key==='form_factor')return `prefers ${v} headphones`;
 if(m.key==='condition')return v==='any'?'new or refurbished is fine':`buys ${v} only`;
 if(m.key==='noise_cancelling')return v==='true'?'wants noise cancelling':'noise cancelling is optional';
 if(m.key==='min_battery_hours')return `wants at least ${v} hours of battery`;
 if(m.key==='priority')return `prioritizes ${label(v)}`;
 if(m.key==='budget_range'){const [lo,hi]=v.split('-');return lo==='0'?`usually spends up to $${hi}`:`usually spends $${lo}–$${hi}`;}
 return `${label(m.key)}: ${v}`;
}
function memoryUpdatesCard(run){
  const updates=run.memory_updates||[];if(!updates.length)return '';
  const live=new Map(state.memories.map(m=>[m.memory_id,m]));
  const rows=updates.map(u=>{
    if(u.action==='saved'){const m=live.get(u.memory_id);const active=m?.status==='active';
      const head=!m?'Remembered':m.status==='undone'?'Undone':m.status==='active'?'Remembered':'Remembered, since changed';
      return `<div class="remembered-line">${icon(active?'check':'memory')}<span><strong>${head}:</strong> ${esc(prefPhrase(u))}${u.source==='inferred'?' <span class="pill amber">inferred</span>':''}${u.replaces?` <span class="muted-small">(replaced ${esc(u.replaces)})</span>`:''}${u.reason&&u.source==='inferred'?` <span class="muted-small">${esc(u.reason)}</span>`:''}</span>${active&&m.how==='auto'?`<button class="text-button" data-undo-memory="${esc(u.memory_id)}" ${state.busy?'disabled':''}>Undo</button>`:''}</div>`;}
    if(u.action==='needs_approval')return `<div class="remembered-line ask">${icon('info')}<span><strong>Remember that you ${esc(prefPhrase(u))}?</strong> ${esc(u.reason)} Nothing is saved unless you approve.</span><button class="secondary-button" data-review-pref="${esc(u.key)}" ${state.busy?'disabled':''}>Review</button></div>`;
    if(u.action==='skipped')return `<div class="remembered-line muted">${icon('info')}<span><strong>Not remembered:</strong> ${esc(prefPhrase(u))}. ${esc(u.reason)}</span></div>`;
    return `<div class="remembered-line muted">${icon('check')}<span><strong>${u.source==='inferred'&&u.reason&&u.reason!=='Already remembered.'?'Kept your stated preference':'Already remembered'}:</strong> ${esc(u.reason&&u.reason!=='Already remembered.'?u.reason:prefPhrase(u))}</span></div>`;
  }).join('');
  return `<div class="remembered-card" aria-label="Preferences remembered from this search">${rows}</div>`;
}
async function undoMemory(id){
  if(state.busy)return;
  try{const r=await api(`/api/memories/${encodeURIComponent(id)}/undo`,{});state.memories=r.records;toast('Undone. Scout will not use that preference.');}
  catch(error){toast(error.message);}
  render();
}
async function reviewPreference(key){
  if(state.busy||!state.run)return;
  state.busy=true;state.memoryRun=null;navigate('memory');
  try{await runJob(await api(`/api/runs/${state.run.thread_id}/review-preference`,{key}),'remember');}
  catch(error){toast(error.message);}
  finally{state.busy=false;render();document.querySelector('.memory-proposal')?.scrollIntoView({block:'center'});}
}
function rememberCard(run){
  const r=run.remember_suggestion;
  if(!r||state.busy||run.pending?.kind==='clarification')return '';
  const prefs=Object.entries(r.preferences).map(([k,v])=>`<span class="pill">${esc(label(k))}: ${esc(v)}</span>`).join('');
  return `<div class="remember-card">${icon('memory')}<div><span class="mini-label">REUSE THIS NEXT TIME?</span><p>${esc(r.statement)}</p><div class="card-badges">${prefs}</div></div><button class="secondary-button" data-remember-pref ${state.busy?'disabled':''}>${icon('plus')}Remember this preference</button></div>`;
}
function shopView(){
 if(!state.run&&!state.busy)return `<section class="home-hero"><div class="hero-copy"><div class="page-eyebrow"><span class="tiny-star">✳</span> LESS SCROLLING. MORE LISTENING.</div><h1>Find your kind<br> of <em>sound.</em></h1><p class="hero-description">Tell us what matters. Scout brings the options,<br class="desktop-break"> the comparisons, and a little clarity.</p>${composer(true)}</div><div class="hero-visual"><img class="hero-photo" src="/static/images/hero-editorial.webp" width="1536" height="1024" alt="Black headphones above a softly lit sage stone pedestal">${soundwave()}<div class="hero-caption"><span></span> A thoughtful way to find your next favorite.</div></div></section><section class="starting-points"><div class="section-heading"><div><span class="mini-label">A LITTLE INSPIRATION</span><h2>A few good starting points.</h2></div><button class="text-button" data-view="catalog">Explore the catalog ${icon('arrow')}</button></div><div class="home-products">${groupedCatalog(false).slice(0,3).map(o=>productCard(o,{group:true})).join('')}</div><div class="home-trust"><span>${icon('grid')}${state.meta.products??groupedCatalog(false).length} products · ${state.meta.catalog_offers??state.offers.length} sample offers</span><span>${icon('memory')}Preferences with your permission</span><span>${icon('flow')}Every step, in the open</span></div></section>`;
 return `<div class="page-heading"><div><div class="page-eyebrow">LESS GUESSWORK. MORE GOOD CHOICES.</div><h1>A clearer <em>choice.</em></h1><p>All the details that matter, brought together.</p></div><button class="secondary-button" id="new-search" ${state.busy?'disabled':''}>${icon('plus')}New thread</button></div><div class="workbench"><section class="shop-main">${state.run?runResult(state.run):'<div class="loading-card"><span class="spinner"></span><div><h3>A little thinking goes a long way.</h3><p>Starting the LangGraph workflow…</p></div></div>'}${composer()}</section>${inspector()}</div>`;
}
function catalogView(){return `<div class="page-heading"><div><div class="page-eyebrow">FIND YOUR NEXT FAVORITE</div><h1>Meet the <em>contenders.</em></h1><p>A considered selection. Every offer, ready to compare.</p></div><div class="catalog-stats"><strong>${state.meta.products??groupedCatalog(false).length}<span>products</span></strong><strong>${state.meta.catalog_offers??state.offers.length}<span>sample offers</span></strong><strong>${state.meta.retailers||3}<span>retailers</span></strong></div></div><div class="toolbar"><label class="search-field">${icon('search')}<input id="catalog-search" placeholder="Find a product or retailer…" aria-label="Search catalog" value="${esc(state.search)}"></label><div class="filters"><select id="condition-filter" aria-label="Product condition"><option value="all">All conditions</option><option value="new" ${state.condition==='new'?'selected':''}>New only</option><option value="refurbished" ${state.condition==='refurbished'?'selected':''}>Refurbished only</option></select><select id="stock-filter" aria-label="Stock availability"><option value="all">All availability</option><option value="available" ${state.stock==='available'?'selected':''}>In stock only</option></select></div><span class="source-label">${icon('box')}headphones.csv</span></div><div class="catalog-grid" id="catalog-grid">${catalogGrid()}</div><div class="feature-note">${icon('info')}Sample products, illustrative images, and fictional prices. “From” includes known shipping on available offers, before tax.</div>`;}
function catalogGrid(){const p=groupedCatalog();return p.length?p.map(o=>productCard(o,{group:true})).join(''):'<div class="empty-results">No products match these filters. Try another search.</div>';}
function memoryHeadline(m){
 const v=String(m.value);
 if(m.key==='form_factor')return `I prefer ${v} headphones.`;
 if(m.key==='condition')return v==='any'?'New or refurbished works for me.':`I prefer ${v} products.`;
 if(m.key==='noise_cancelling')return v==='true'?'I look for noise cancellation.':'Noise cancellation is optional.';
 if(m.key==='min_battery_hours')return `At least ${v} hours of battery life.`;
 if(m.key==='priority')return `I prioritize ${label(v)}.`;
 if(m.key==='brands')return `I prefer ${v.split(', ').join(' or ')} headphones.`;
 if(m.key==='budget_range'){const [lo,hi]=v.split('-');return lo==='0'?`I usually spend up to $${hi}.`:`I usually spend $${lo}–$${hi}.`;}
 return m.text;
}
function memoryView(){
 const active=state.memories.filter(m=>m.status==='active');const visible=state.showHistory?[...state.memories].reverse():active;
 const statusPill={active:'green',superseded:'gray',deleted:'gray',undone:'gray'};
 const howText={auto:'Saved automatically',approved:'Approved by you',edited:'Edited by you'};
 const card=m=>{const on=m.status==='active';const thread=state.threads.find(t=>t.thread_id===m.source_thread);
  const when=m.saved_at||m.approved_at||m.observed_at;
  const from=m.source_request?`From “${esc(m.source_request)}”`:`From thread ${esc((m.source_thread||'').slice(0,8))}`;
  return `<article class="memory-card ${on?'':'superseded'}"><span class="memory-card-icon">${icon(m.key==='form_factor'?'headphones':m.key==='condition'?'box':m.key==='min_battery_hours'?'clock':'spark')}</span><div class="memory-card-copy"><div class="badge-row"><span class="mini-label">${esc(label(m.key))}</span><span class="pill ${m.source==='inferred'?'amber':'green'}" title="${m.source==='inferred'?'Inferred from purchases you approved':'You said this'}">${esc(m.source||'stated')}</span><span class="pill ${statusPill[m.status]||'gray'}">${icon(on?'check':'clock')}${esc(m.status)}</span></div><h3>${esc(memoryHeadline(m))}</h3><div class="memory-meta"><span>${esc(howText[m.how]||'Saved')} · ${esc(new Date(when).toLocaleString(undefined,{day:'numeric',month:'short',year:'numeric',hour:'numeric',minute:'2-digit'}))}</span>${m.importance!=null?`<span>Importance ${esc(m.importance)}</span>`:''}</div><div class="memory-provenance">${icon('chat')}${thread?`<button class="text-button" data-thread="${esc(thread.thread_id)}" data-mode="${esc(thread.mode)}">${from}</button>`:`<span>${from}</span>`}${m.superseded_by?`<span>· Replaced by a newer record</span>`:''}</div>${on?(state.editingMemory===m.memory_id?memoryEditForm(m):`<div class="memory-actions"><button class="text-button" data-edit-memory="${esc(m.memory_id)}" ${state.busy?'disabled':''}>Edit</button><button class="text-button" data-delete-memory="${esc(m.memory_id)}" ${state.busy?'disabled':''}>Delete</button>${m.how==='auto'?`<button class="text-button" data-undo-memory="${esc(m.memory_id)}" ${state.busy?'disabled':''}>Undo</button>`:''}</div>`):''}</div></article>`;};
 return `<div class="page-heading memory-heading"><div><div class="page-eyebrow">A LITTLE CONTEXT GOES A LONG WAY</div><h1>A little memory.<br> A better <em>match.</em></h1><p>Scout learns from every search, by itself. You can undo, edit, or delete anything it remembers.</p></div><div class="memory-sculpture" aria-hidden="true"><span class="memory-tile back">${icon('headphones')}</span><span class="memory-tile front">${icon('memory')}<i></i><i></i><i></i></span><span class="sculpture-star">✳</span></div></div><div class="memory-layout"><section><div class="section-heading"><h2>Your preferences <span class="count-badge">${active.length}</span></h2><div class="memory-heading-actions"><label class="history-toggle"><input id="history-toggle" type="checkbox" ${state.showHistory?'checked':''}>Show history</label>${state.memories.length?`<button class="text-button danger" id="forget-all" ${state.busy?'disabled':''}>Forget everything</button>`:''}</div></div>${visible.length?visible.map(card).join(''):`<div class="empty-state memory-empty">${icon('memory')}<h3>A fresh start, with room for you.</h3><p>Just search: Scout remembers the brands, fit, features, and budget you look for. Or teach it a preference here.</p></div>`}<div class="memory-warning">${icon('info')}Every search teaches Scout automatically: what you search for is saved as <em>inferred</em>, and what you say you prefer (“Sony preferred”) as <em>stated</em>, which always wins. Newer preferences replace older ones; each save shows on the result with Undo. Only searches mentioning health, sensitive details, or other people ask first, and one-off details (“this time”, “for a gift”) are not saved. ${state.meta.persistent?'Saved in SQLite: they survive restarts.':'Memory-only mode: they clear when the server restarts.'} Private to your account.</div></section><aside><form class="memory-form-panel" id="memory-form"><span class="form-symbol">${icon('plus')}</span><h2>Teach Scout a preference.</h2><p>Optional: you never need this form. Scout already learns from your searches.</p><label class="field-label" for="memory-statement">What should Scout know?</label><textarea id="memory-statement" maxlength="1000" placeholder="I generally prefer over-ear headphones." ${state.busy?'disabled':''}>${esc(state.memoryDraft)}</textarea><button class="primary-button" ${state.busy?'disabled':''}>${state.busy?'<span class="spinner"></span>':'Propose a memory '+icon('arrow')}</button><div class="memory-examples"><span class="mini-label">A FEW IDEAS TO GET STARTED</span>${['I prefer Sony over-ear headphones.','I generally buy new products only.','I usually spend $100 to $250 on headphones.','From now on, refurbished products are acceptable.','Refurbished is acceptable for this purchase.'].map(v=>`<button type="button" data-memory-example="${esc(v)}">${esc(v)} ${icon('plus')}</button>`).join('')}</div></form>${state.memoryRun?memoryResult(state.memoryRun):''}<div class="memory-promise">${icon('shield')}You review every proposal made here before it’s saved.</div></aside></div>`;
}
const MEMORY_CHOICES={form_factor:['over-ear','on-ear','in-ear'],condition:['new','refurbished','any'],noise_cancelling:['true','false'],priority:['balanced','price','battery','noise_cancelling']};
function memoryEditForm(m){
 const choices=MEMORY_CHOICES[m.key];
 const field=choices?`<select name="value" aria-label="New value">${choices.map(c=>`<option value="${c}" ${c===m.value?'selected':''}>${esc(label(c))}</option>`).join('')}</select>`:`<input name="value" value="${esc(m.value)}" maxlength="60" aria-label="New value" placeholder="${m.key==='brands'?'Sony, Bose':m.key==='budget_range'?'100-250':'30'}">`;
 return `<form class="memory-edit" data-memory-edit-form="${esc(m.memory_id)}">${field}<button class="primary-button">Save</button><button type="button" class="text-button" data-cancel-edit>Cancel</button></form>`;
}
async function memoryAction(path,body,method,message){
 if(state.busy)return;
 try{const r=await api(path,body,method);state.memories=r.records;state.editingMemory=null;if(message)toast(message);}
 catch(error){toast(error.message);}
 render();
}
function confirmForget(){
 openModal(`<div class="modal-header"><h2>Forget everything?</h2><button class="icon-button" data-close aria-label="Close">${icon('close')}</button></div><p class="modal-intro">This permanently erases every preference Scout remembers for your account, with its history, and the purchase record used for inferred preferences. Your searches and shared deals are not affected.</p><div class="approval-actions"><button class="primary-button" id="confirm-forget">Forget everything</button><button class="secondary-button" data-close>Keep my preferences</button></div>`);
 $('#confirm-forget').addEventListener('click',async()=>{$('#modal').close();await memoryAction('/api/memories/forget',{confirm:true},'POST','Scout forgot every preference for your account.');});
}
function memoryResult(run){
 if(run.error)return `<div class="error-box">${esc(run.error)}<button class="secondary-button" data-settings>Connection settings</button></div>`;
 if(!run.proposal)return state.busy?'<div class="loading-card"><span class="spinner"></span><p>Considering this preference…</p></div>':'';
 const p=run.proposal;
 return `<div class="memory-proposal"><div class="badge-row"><span class="mini-label">REVIEW YOUR PROPOSAL</span><span class="pill ${p.decision==='STORE'?'green':'amber'}">${esc(p.decision)}</span></div><h3>${p.text?esc(p.text):'No reusable preference proposed'}</h3><p>${esc(p.reason)}</p>${run.previous_memories?.length?`<div class="previous-memory"><span class="mini-label">PREVIOUSLY APPROVED</span><p>${run.previous_memories.map(m=>esc(m.value)).join(', ')}</p><small>Replaced only if you approve this proposal.</small></div>`:''}${run.pending?.kind==='memory_approval'?`<div class="approval-actions"><button class="primary-button" data-memory-resume="true" ${state.busy?'disabled':''}>${icon('check')}Approve memory</button><button class="secondary-button" data-memory-resume="false" ${state.busy?'disabled':''}>Reject memory</button></div>`:`<p class="memory-outcome">${icon(run.status==='MEMORY_SAVED'?'check':'info')}${esc(run.response||label(run.status))}</p>`}<button class="text-button" data-inspect-memory>Inspect this workflow ${icon('arrow')}</button><small class="muted-small">${esc(run.engine_label)} · ${esc(run.thread_id.slice(0,8))}</small></div>`;
}

const nodeInfo = {
  __start__:['START','Entry point','Graph execution begins here.'],
  intake:['01','Start a thread','Initialize a fresh execution state and route shopping or memory input.'],
  understand:['02','Understand request','Gemini extracts typed constraints from explicit request text. A sample engine uses labeled rules.'],
  retrieve_memory:['03','Retrieve memory','Read this account’s active records. Rank by relevance, importance (stated 0.8, inferred 0.5), and recency. Current explicit constraints take precedence. A remembered brand ranks matching offers first but never filters; a typical budget fills a missing budget.'],
  learn_preferences:['03b','Learn preferences','The Planner learns from every search with no manual step. What you searched for (brand, fit, features, condition, battery, priority, budget) is saved as inferred; preferences you state (Gemini with a strict schema, re-validated in Python; labeled rules offline) are saved as stated and always win. Newer values replace older ones, with Undo and full history. Only health, sensitive, or third-party context waits for approval; one-off context is not saved.'],
  infer_preferences:['+','Infer from purchases','After a purchase you approve, a brand or fit you bought at least twice is saved as an inferred preference with lower importance. A stated preference always wins.'],
  clarify:['?','Clarify budget','interrupt() pauses for the missing budget. Command(resume=…) supplies the answer to the same thread.'],
  plan_search:['04','Plan the search','Gemini writes the search strategy. Python binds the exact validated filters, ranking, and result limit.'],
  researcher:['05','Researcher agent','A separate LangGraph subgraph. It receives only the plan, data source, reviewer feedback, and shared deal leads — never your identity or private memory. It writes store-style web queries with the brand and model, searches US retailer and brand-store pages first through Tavily then Parallel (failover), retries once on the wider web if those have no matching offer, withholds pages that contain prompt injections, and extracts offers with a verbatim price quote. If every provider fails it falls back to the labeled sample CSV.'],
  reviewer:['06','Reviewer agent','A separate subgraph that cannot approve anything. It checks every web offer against its page (URL returned by search, quote present, price in quote, page fresh, no instructions aimed at agents), rejects quarantined pages, filters by brand and model, ranks web offers on item price with deterministic rules, records shared price history, and estimates tax. If nothing passes it sends feedback for one more search.'],
  compare_offers:['07','Compare offers','The Planner sends your request, applied preferences, research results, and the Reviewer-verified shortlist to Gemini, which writes comparative bullet points and takeaways for every shortlisted offer.'],
  recommend:['08','Recommend','Gemini receives the comparison, your request, applied preferences, and offer facts. It chooses one eligible offer and writes a paragraph explaining why it wins over the alternatives. Python checks the selected ID before preparing an action.'],
  approve_purchase:['09','Human approval','interrupt() checkpoints the exact proposed offer. A strict boolean resume value selects confirmation or cancellation.'],
  confirm_purchase:['✓','Confirm simulation','A separate node verifies approval and records a simulated confirmation. No real order or payment occurs.'],
  cancel_purchase:['×','Cancel purchase','The rejection branch finishes without a purchase confirmation.'],
  no_matches:['!','No suitable offers','Explain why no verified offer meets every requirement. Never silently increase the budget or relax a requirement.'],
  unsupported:['!','Outside catalog','Stop unsupported categories before executing the CSV tool.'],
  insufficient:['!','Need information','Stop after two unsuccessful budget clarification attempts.'],
  form_memory:['M1','Form a memory','Semantic judgment proposes STORE, TEMPORARY, or HUMAN_REVIEW. Deterministic guards screen sensitive or temporary input.'],
  approve_memory:['M2','Approve memory','Show the exact canonical record and any previous value. Memory consent is independent of purchase approval.'],
  save_memory:['M3','Save preference','Write only after approval. Deduplicate equal values and supersede corrections while retaining history and provenance.'],
  finish_memory:['M4','Finish without write','Temporary input, uncertain candidates, and rejected proposals do not enter the reusable store.'],
  prepare_share:['S1','Prepare shared deal','Reviewer checks: only a confirmed, recently verified offer with a known price can be shared. The record holds product, retailer, price, and source — nothing about you.'],
  approve_share:['S2','Approve sharing','interrupt() shows the exact deal record. Sharing consent is separate from purchase approval.'],
  publish_deal:['S3','Publish to deal board','Writes to the shared ("shared", "deals") namespace through a store wrapper that cannot reach private namespaces.'],
  finish_share:['S4','Finish without sharing','Rejected or blocked shares write nothing.'],
  __end__:['END','End this run','The graph has reached a terminal branch. Ending is not equivalent to approval.']
};
function graphStatus(key){const r=state.lastRun;if(!r)return 'idle';if(r.error&&r.next?.includes(key))return 'error';if(r.pending&&r.next?.includes(key))return 'pending';if(state.busy&&!r.pending&&!r.error&&r.next?.includes(key))return 'running';if((r.audit_log||[]).some(e=>e.node===key)||key==='__start__')return 'visited';if(key==='__end__'&&!r.pending&&!r.error&&!state.busy&&!r.next?.length)return 'visited';return 'idle';}
function nativeGraphMatches(){return !!state.graphSource && state.graphSource.mermaid===state.graph?.mermaid;}
function graphSvg(){
 if(!nativeGraphMatches())return '<div class="empty-state"><h3>The diagram needs an update.</h3><p>Regenerate the native graph assets with <code>python tools/build_architecture.py --render</code>.</p></div>';
 const diagram=state.graphSource.diagram,[x,y,w,h]=diagram.view_box;
 const nodes=state.graph.nodes.map(key=>{const b=diagram.bounds[key];return `<g id="native-node-${esc(key)}" class="native-node ${state.selectedNode===key?'selected':''}" data-node="${esc(key)}" role="button" tabindex="0" aria-pressed="${state.selectedNode===key}" aria-label="${esc(key)} — view Python code"><title>${esc(key)} · Click to see its Python code</title><rect x="${b.x}" y="${b.y}" width="${b.width}" height="${b.height}" rx="${b.radius}"/></g>`;}).join('');
 return `<svg class="native-langgraph" viewBox="${x} ${y} ${w} ${h}" xmlns="http://www.w3.org/2000/svg" role="group" aria-label="Scout’s native LangGraph diagram, with all ${state.graph.nodes.length} clickable nodes"><image href="${esc(diagram.image)}" x="${x}" y="${y}" width="${w}" height="${h}" preserveAspectRatio="none" aria-hidden="true"/>${nodes}</svg>`;
}
function highlightPython(source){
 const pattern=/(?:[rbufRBUF]{0,2})(?:"""[\s\S]*?"""|'''[\s\S]*?'''|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')|#[^\n]*|\b(?:def|class|return|if|elif|else|for|in|is|not|and|or|from|import|as|raise|with|try|except|finally|pass|lambda|yield)\b|\b(?:True|False|None)\b|\b\d+(?:\.\d+)?\b/g;
 let html='',end=0;
 for(const match of source.matchAll(pattern)){
  html+=esc(source.slice(end,match.index));const value=match[0];
  const kind=value.startsWith('#')?'comment':/^[rbufRBUF]*["']/.test(value)?'string':/^\d/.test(value)?'number':'keyword';
  html+=`<span class="py-${kind}">${esc(value)}</span>`;end=match.index+value.length;
 }
 return html+esc(source.slice(end));
}
function sourceCodeCard(record,copyId,heading='Node function'){
 return `<section class="python-source"><div class="source-heading"><span>${esc(heading)}</span><button class="subtle-link" data-copy-source="${esc(copyId)}">Copy code</button></div><div class="source-location">${esc(record.file)}:${record.line}${record.end_line!==record.line?'–'+record.end_line:''}</div><pre class="python-code" tabindex="0" aria-label="${esc(record.name)} Python source"><code>${highlightPython(record.code)}</code></pre></section>`;
}
function sourceRecord(id){
 const source=state.graphSource;if(!source)return null;
 if(id==='construction')return source.construction;
 if(id==='state-schema')return source.state_schema;
 const [node,type,index]=id.split(':');const detail=source.node_details[node];
 return type==='helper'?detail?.helpers?.[Number(index)]:type==='route'?detail?.routing?.[Number(index)]:detail;
}
async function copySource(id){
 const record=sourceRecord(id);if(!record)return;
 try{await navigator.clipboard.writeText(record.code);toast('Python code copied.');}
 catch{toast('Select the code in the panel to copy it.');}
}
function openGraphConstruction(){
 if(!state.graphSource)return;
 openModal(`<div class="modal-header"><div><span class="mini-label">THE SAME BUILDER USED BY THE AGENT</span><h2>Graph construction</h2></div><button class="icon-button" data-close aria-label="Close graph construction">${icon('close')}</button></div><p class="modal-intro">The actual node registry, edges, conditional branches, and compile call from <code>build_graph()</code>. Drawing this graph makes no LLM calls.</p>${sourceCodeCard(state.graphSource.construction,'construction','StateGraph builder')}<details class="source-support"><summary>ShoppingState · the shared state schema</summary>${sourceCodeCard(state.graphSource.state_schema,'state-schema','TypedDict state')}</details>`);
 $('#modal-content').querySelectorAll('[data-copy-source]').forEach(button=>button.addEventListener('click',()=>copySource(button.dataset.copySource)));
}
function selectGraphNode(key){
 if(!state.graph?.nodes.includes(key))return;
 state.selectedNode=key;render();
 document.getElementById(`native-node-${key}`)?.focus({preventScroll:true});
 if(matchMedia('(max-width: 900px)').matches)$('#node-inspector')?.scrollIntoView({block:'start',behavior:matchMedia('(prefers-reduced-motion:reduce)').matches?'instant':'smooth'});
}
function architectureView(){
 const run=state.lastRun,key=state.selectedNode,info=nodeInfo[key]||[key,key,''],status=graphStatus(key);
 const detail=state.graphSource?.node_details?.[key];
 const event=run?.audit_log?.findLast(e=>e.node===key);
 const routes=(state.graph?.edges||[]).filter(e=>e.source===key);
 const code=detail?`${detail.kind==='builtin'?'<div class="builtin-note">LangGraph provides this marker. The code below shows its actual graph wiring; it has no custom node function.</div>':''}${sourceCodeCard(detail,`${key}:node`,detail.kind==='builtin'?'Graph wiring':'Actual node function')}${detail.reads.length||detail.writes.length?`<div class="node-state-fields">${[['Reads state directly',detail.reads],['Returns state fields',detail.writes]].map(([label,fields])=>`<div><span>${label}</span><div>${fields.length?fields.map(field=>`<code>${esc(field)}</code>`).join(''):'<span>None</span>'}</div></div>`).join('')}</div>`:''}${detail.routing?.map((r,i)=>`<details class="source-support"><summary>${esc(r.name)}</summary>${sourceCodeCard(r,`${key}:route:${i}`,'Actual graph edge')}</details>`).join('')||''}${detail.helpers.length?`<div class="support-heading">Supporting code <span>${detail.helpers.length}</span></div>${detail.helpers.map((r,i)=>`<details class="source-support"><summary>${esc(r.name)}</summary>${sourceCodeCard(r,`${key}:helper:${i}`,'Called by this node')}</details>`).join('')}`:''}`:'<p class="node-hint">Node source is unavailable. Regenerate the architecture assets.</p>';
 return `<div class="page-heading"><div><div class="page-eyebrow">BUILT TO BE UNDERSTOOD</div><h1>Every step, in the <em>open.</em></h1><p>The original LangGraph diagram. Click any node to read its Python code.</p></div><div class="architecture-actions"><button class="secondary-button" data-graph-source>${icon('flow')}Graph construction</button><button class="secondary-button" id="download-graph">${icon('download')}Export Mermaid</button></div></div><div class="architecture-layout native-architecture"><section class="graph-panel native-panel" aria-label="Native LangGraph diagram"><div class="graph-toolbar"><div><h2>Scout’s LangGraph</h2><span>${state.graph?.nodes.length||20} nodes · Native LangGraph rendering${run?' · '+esc(run.thread_id.slice(0,8)):''}</span></div><span class="native-diagram-badge">${icon('info')}Click a node to explore</span></div><div class="graph-canvas native-graph-canvas" data-zoom="${state.graphZoom||'fit'}">${graphSvg()}</div><div class="graph-bottom"><span>Original image · Native node positions · Actual Python source</span><button class="subtle-link" id="graph-zoom">${icon('search')}${state.graphZoom==='detail'?'Fit diagram':'Enlarge diagram'}</button></div></section><aside class="node-inspector native-inspector" id="node-inspector" aria-label="Selected node code and explanation"><div class="inspector-eyebrow">${icon('flow')}NODE EXPLORER<button class="subtle-link node-back" data-graph-back>Back to graph ↑</button></div><div class="node-explanation" aria-live="polite"><code class="node-id">${esc(key)}</code><div class="node-title-row"><h2>${esc(info[1])}</h2><span class="pill ${status==='pending'?'amber':status==='visited'?'green':''}">${status==='idle'?'Not executed':status==='visited'?'Executed':status==='pending'?'Waiting for you':label(status)}</span></div><p>${esc(info[2])}</p></div>${code}<div class="node-routes"><span class="mini-label">NEXT POSSIBLE STEPS</span>${routes.length?routes.map(e=>`<button data-node="${esc(e.target)}">${esc(e.target)} <span>${esc(e.label||'next')} ${icon('arrow')}</span></button>`).join(''):'<p>This branch has ended.</p>'}</div>${event?`<div class="node-event"><span class="mini-label">LATEST ACTUAL EVENT</span><p>${esc(event.detail)}</p></div>`:''}${run?'<button class="secondary-button" data-inspect-last>Inspect saved state '+icon('arrow')+'</button>':''}</aside></div><div class="architecture-principles"><article><span class="principle-icon">${icon('chat')}</span><div><h3>State follows the thread.</h3><p>${state.meta.persistent?'SqliteSaver':'InMemorySaver'} checkpoints the request, plan, research, review, and approval. An interrupt resumes that same execution${state.meta.persistent?', even after a restart':''}.</p></div><span class="pill">thread_id</span></article><article><span class="principle-icon">${icon('memory')}</span><div><h3>Memory follows you. Deals are shared.</h3><p>Private preferences live under ("users", account id, "shopping"); the account comes from your login session, and only the Planner reads them. The shared namespace holds approved deals and price history for every account, with nothing about who shared them.</p></div><span class="pill">account · shared</span></article></div>${agentsTable()}<div class="architecture-bottom"><details class="details-panel"><summary>Exact graph from LangGraph <span>Mermaid source</span></summary><pre class="code-block">${esc(state.graph?.mermaid||'Loading…')}</pre></details>${Object.entries(state.graph?.agents||{}).map(([name,mmd])=>`<details class="details-panel"><summary>${esc(AGENT_LABEL[name])} subgraph <span>Diagram and Mermaid source</span></summary><img class="subgraph-image" src="/static/architecture/${esc(name)}-subgraph.png" alt="${esc(AGENT_LABEL[name])} agent subgraph rendered from LangGraph" loading="lazy"><pre class="code-block">${esc(mmd)}</pre></details>`).join('')}<details class="details-panel"><summary>Latest execution trace <span>${run?esc(run.status):'No run yet'}</span></summary>${run?(run.audit_log||[]).map(e=>`<div class="detail-row"><strong><span class="agent-chip ${esc(e.agent)}">${esc(AGENT_LABEL[e.agent]||e.agent)}</span> ${esc(e.node)}</strong><span>${esc(e.detail)}</span></div>`).join(''):'<p>Start a request to inspect its node events.</p>'}</details></div><p class="diagram-notice">The diagram is rendered from app.get_graph() of the compiled supervisor graph. The Researcher and Reviewer are separate compiled subgraphs invoked by their nodes. Source snippets are extracted from shopping_assistant.py.</p>`;
}

function render() {
  const previousCanvas=$('.native-graph-canvas');
  const diagramScroll=previousCanvas?{left:previousCanvas.scrollLeft,top:previousCanvas.scrollTop}:null;
  document.title = `Scout — ${pages[state.view]}`;
  $('#engine-label').textContent=state.engine==='gemini'?(state.meta.connected?'Gemini connected':'Connect Gemini'):'Sample · no LLM';
  $('#profile-button').textContent=myInitials();
  $('#profile-button').title=state.me?`Signed in as ${state.me.display_name}`:'Account';
  $('#account-name').textContent=state.me?.display_name||'';
  $('#account-username').textContent=state.me?.username||'';
  document.querySelectorAll('.nav-item').forEach(el=>{el.classList.toggle('active',el.dataset.view===state.view);el.setAttribute('aria-current',el.dataset.view===state.view?'page':'false');});
  $('#memory-count').textContent=state.memories.filter(r=>r.status==='active').length;
  $('#deal-count').textContent=state.deals.deals.length;
  $('#connection-dot').classList.toggle('connected',state.meta.connected&&state.engine==='gemini');
  $('#engine-select').value=state.engine;
  $('#engine-select').disabled=state.busy;
  $('#content').innerHTML=(state.runError?`<div class="error-box" role="alert">${esc(state.runError)}</div>`:'')+({shop:shopView,catalog:catalogView,memory:memoryView,deals:dealsView,architecture:architectureView,trace:traceView}[state.view])();
  bind();
  if(diagramScroll){const canvas=$('.native-graph-canvas');if(canvas){canvas.scrollLeft=diagramScroll.left;canvas.scrollTop=diagramScroll.top;}}
}
function navigate(view) {state.view=view;render();window.scrollTo({top:0,behavior:'instant'});if(view==='trace')refreshThreads().then(()=>loadTrace(state.traceThread||state.lastRun?.thread_id||state.threads[0]?.thread_id));}

async function refreshMemories(){ const r=await api('/api/memories');state.memories=r.records; }

async function runJob(job,mode) {
  try { await pollJob(job,mode); }
  finally { await Promise.all([refreshMemories(),refreshThreads(),refreshDeals()]).catch(()=>{}); }
}
async function pollJob(job,mode) {
  let first=job.state?job:null;  // a deployed (serverless) server returns the finished step directly
  while(true) {
    const data=first||await api(`/api/jobs/${job.job_id}`);first=null;
    if(data.result) {
      const slot=mode==='remember'?'memoryRun':mode==='share'?'shareRun':'run';const prior=state[slot];
      if(data.result.pending && !prior?.pending)state.selectedNode=data.result.next?.[0]||'intake';
      if(!data.result.pending && prior?.pending)state.selectedNode=data.result.audit_log?.at(-1)?.node||'intake';
      state[slot]=data.result;
      state.lastRun=data.result;
    }
    if(data.state==='error') throw new Error(data.error);
    if(data.state==='complete') break;
    render();
    await new Promise(resolve=>setTimeout(resolve,650));
  }
}

async function startRun(request,mode='shop') {
  if(state.busy)return toast('Wait for the current step to finish.');
  if(!request.trim())return toast('Add a request first.');
  state.runError='';
  state.lastRun=null;
  state.selectedNode='intake';
  state.busy=true;
  state[mode==='remember'?'memoryRun':'run']=null;
  if(mode==='shop')state.prompt='';
  render();
  try {
    if(mode==='shop')state.shareRun=null;
    const job=await api('/api/runs',{request,mode,engine:state.engine,use_memory:state.useMemory,data_source:state.dataSource,faults:state.dataSource==='web_demo'&&state.fault?[state.fault]:[]});
    await runJob(job,mode);
  }catch(error){state.runError=error.message;toast(error.message);if((!state.meta.connected&&state.engine==='gemini')||/Tavily|Parallel/.test(error.message))openSettings();}
  finally{state.busy=false;render();if(mode==='remember'&&state.view==='memory'&&state.memoryRun?.pending)document.querySelector('.memory-proposal')?.scrollIntoView({block:'center',behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'});}
}

async function resumeRun(value,mode='shop') {
  const run=state[mode==='remember'?'memoryRun':mode==='share'?'shareRun':'run'];
  if(state.busy||!run)return;
  state.busy=true;render();
  try {await runJob(await api(`/api/runs/${run.thread_id}/resume`,{value}),mode);}
  catch(error){toast(error.message);}
  finally{state.busy=false;render();}
}

function inspect(run) {
  if(!run)return;
  openModal(`<div class="modal-header"><h2>Saved workflow state</h2><button class="icon-button" data-close aria-label="Close state">${icon('close')}</button></div><p class="modal-intro">Thread ${esc(run.thread_id)} · ${esc(run.engine_label)}<br>Next node: ${esc(run.next?.join(', ')||'END')} · Status: ${esc(run.status)}</p><pre class="code-block">${esc(JSON.stringify(run,null,2))}</pre>`);
}
function download(name,content,type='application/json') {
  const url=URL.createObjectURL(new Blob([content],{type}));const a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function openModal(html) {$('#modal-content').innerHTML=html;const heading=$('#modal-content h2');if(heading){heading.id='modal-title';$('#modal').setAttribute('aria-labelledby','modal-title');}$('#modal-content').querySelectorAll('[data-close]').forEach(b=>b.addEventListener('click',()=>$('#modal').close()));if(!$('#modal').open)$('#modal').showModal();}

function openSettings() {
  openModal(`<div class="modal-header"><h2>Connect Gemini</h2><button class="icon-button" data-close aria-label="Close settings">${icon('close')}</button></div><p class="modal-intro">Use a live Gemini model for the full assistant. The key is held only in this Python server's memory and is never included in a run export.</p><form class="settings-form" id="settings-form"><div><label class="field-label" for="api-key">Google API key</label><input id="api-key" class="text-input" type="password" autocomplete="off" placeholder="Paste your API key" required></div><div><label class="field-label" for="model-name">Gemini model</label><input id="model-name" class="text-input" value="${esc(state.meta.model||'gemini-3.1-flash-lite')}" required></div><p>Connecting performs a small validation call. Alternatively, choose “Sample engine · no LLM” in the header to explore the same graph with limited local rules.</p><div id="settings-error" role="status"></div><button class="primary-button" type="submit">Test and connect ${icon('arrow')}</button></form><form class="settings-form search-keys" id="search-form"><h3>Web search</h3><p>Scout’s Researcher tries Tavily first and Parallel as backup. Keys stay in server memory only. Status: Tavily ${state.meta.search?.tavily?'connected':'not set'} · Parallel ${state.meta.search?.parallel?'connected':'not set'}.</p><div><label class="field-label" for="tavily-key">Tavily API key</label><input id="tavily-key" class="text-input" type="password" autocomplete="off" placeholder="tvly-…"></div><div><label class="field-label" for="parallel-key">Parallel API key (optional backup)</label><input id="parallel-key" class="text-input" type="password" autocomplete="off" placeholder="Paste your key"></div><div id="search-error" role="status"></div><button class="secondary-button" type="submit">Save search keys ${icon('arrow')}</button></form>`);
  $('#search-form').addEventListener('submit',async event=>{
    event.preventDefault();const body={};if($('#tavily-key').value)body.tavily_key=$('#tavily-key').value;if($('#parallel-key').value)body.parallel_key=$('#parallel-key').value;
    if(!Object.keys(body).length){$('#search-error').textContent='Paste at least one key.';return;}
    try{const r=await api('/api/search-settings',body);$('#tavily-key').value='';$('#parallel-key').value='';state.meta.search=r.search;state.dataSource='web';$('#modal').close();render();toast('Search keys saved. Live web search is selected.');}
    catch(error){$('#search-error').textContent=error.message;}
  });
  $('#settings-form').addEventListener('submit',async event=>{
    event.preventDefault();const button=$('#settings-form button[type=submit]');button.disabled=true;button.textContent='Testing connection…';
    try{const r=await api('/api/settings',{api_key:$('#api-key').value,model:$('#model-name').value});$('#api-key').value='';state.meta={...state.meta,...r};state.engine='gemini';$('#modal').close();render();toast('Gemini connected. The key stays in server memory.');}
    catch(error){$('#settings-error').textContent=error.message;}
    finally{button.disabled=false;button.textContent='Test and connect';}
  });
}

function productDetails(id) {
  const offers=state.offers.filter(o=>o.product_id===id);if(!offers.length)return;
  const p=offers[0];
  const knownTotals=offers.filter(o=>o.in_stock&&o.total_price!=null).map(o=>Number(o.total_price));
  const suggestedBudget=knownTotals.length?Math.ceil(Math.max(...knownTotals)/50)*50:150;
  openModal(`<div class="modal-header"><h2>Compare retailer offers</h2><button class="icon-button" data-close aria-label="Close product details">${icon('close')}</button></div><div class="modal-product">${art(p)}<div><div class="product-brand">${esc(p.brand)} · ${esc(p.form_factor)}</div><h3>${esc(p.product_name)}</h3><p>${p.noise_cancelling?'Noise cancelling':'Standard audio'} · ${p.battery_hours}h battery · ${esc(p.color)}</p><span class="pill purple">Fictional product · Sample prices</span></div></div><div class="table-wrap"><table class="offer-table"><thead><tr><th>Retailer</th><th>Condition</th><th>Item</th><th>Shipping</th><th>Total</th><th>Stock</th></tr></thead><tbody>${offers.map(o=>`<tr><td>${esc(o.retailer)}</td><td>${esc(o.condition)}</td><td>${money(o.price)}</td><td>${o.shipping_cost==='0.00'?'Free':money(o.shipping_cost)}</td><td><strong>${money(o.total_price)}</strong></td><td><span class="pill ${o.in_stock?'green':'gray'}">${o.in_stock?'In stock':'Unavailable'}</span></td></tr>`).join('')}</tbody></table></div><p class="offer-footnote">Exact model ${esc(p.product_id)}. Totals exclude tax. Unknown shipping is not counted as free.</p><button class="primary-button" id="ask-product">Ask Scout about this product ${icon('arrow')}</button>`);
  $('#ask-product').addEventListener('click',()=>{$('#modal').close();state.prompt=`Compare ${p.product_name} offers under $${suggestedBudget}. Find the best delivered price.`;state.run=null;navigate('shop');$('#prompt').focus();});
}

function bind() {
  $('#content').querySelectorAll('[data-view]').forEach(b=>b.addEventListener('click',()=>navigate(b.dataset.view)));
  $('#content').querySelectorAll('[data-product]').forEach(b=>b.addEventListener('click',()=>productDetails(b.dataset.product)));
  $('#content').querySelectorAll('[data-prompt]').forEach(b=>b.addEventListener('click',()=>{state.prompt=b.dataset.prompt;$('#prompt').value=state.prompt;$('#prompt').focus();}));
  $('#content').querySelectorAll('[data-settings]').forEach(b=>b.addEventListener('click',openSettings));
  $('#shop-form')?.addEventListener('submit',e=>{e.preventDefault();startRun($('#prompt').value);});
  $('#prompt')?.addEventListener('input',e=>state.prompt=e.target.value);
  $('#prompt')?.addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();$('#shop-form').requestSubmit();}});
  $('#use-memory')?.addEventListener('change',e=>state.useMemory=e.target.checked);
  $('#data-source')?.addEventListener('change',e=>{state.dataSource=e.target.value;if(state.dataSource!=='web_demo')state.fault='';render();});
  $('#fault')?.addEventListener('change',e=>{state.fault=e.target.value;});
  $('[data-share]')?.addEventListener('click',shareDeal);
  $('[data-remember-pref]')?.addEventListener('click',()=>{const r=state.run?.remember_suggestion;if(!r)return;state.memoryDraft=r.statement;navigate('memory');startRun(r.statement,'remember');});
  $('#content').querySelectorAll('[data-share-resume]').forEach(b=>b.addEventListener('click',()=>resumeRun(b.dataset.shareResume==='true','share')));
  $('#content').querySelectorAll('[data-thread]').forEach(b=>b.addEventListener('click',()=>openThread(b.dataset.thread,b.dataset.mode)));
  $('#new-search')?.addEventListener('click',()=>{if(state.busy)return toast('Wait for the current step to finish.');state.run=null;state.prompt='';render();$('#prompt').focus();});
  $('#clarify-form')?.addEventListener('submit',e=>{e.preventDefault();resumeRun({text:$('#clarification').value});});
  $('#content').querySelectorAll('[data-resume]').forEach(b=>b.addEventListener('click',()=>resumeRun(b.dataset.resume==='true')));
  $('#content').querySelectorAll('[data-memory-resume]').forEach(b=>b.addEventListener('click',()=>resumeRun(b.dataset.memoryResume==='true','remember')));
  $('[data-inspect]')?.addEventListener('click',()=>inspect(state.run));
  $('[data-inspect-memory]')?.addEventListener('click',()=>inspect(state.memoryRun));
  $('[data-inspect-last]')?.addEventListener('click',()=>inspect(state.lastRun));
  $('#trace-thread')?.addEventListener('change',e=>loadTrace(e.target.value));
  $('#trace-filter')?.addEventListener('change',e=>{state.traceFilter=e.target.value;render();});
  $('#trace-refresh')?.addEventListener('click',()=>refreshThreads().then(()=>loadTrace(state.traceThread)));
  $('#trace-export')?.addEventListener('click',()=>download(`scout-trace-${state.traceThread.slice(0,8)}.json`,JSON.stringify(state.trace,null,2)));
  $('#content').querySelectorAll('[data-trace-thread]').forEach(b=>b.addEventListener('click',()=>{state.traceThread=b.dataset.traceThread;navigate('trace');}));
  $('[data-export]')?.addEventListener('click',()=>download(`scout-run-${state.run.thread_id.slice(0,8)}.json`,JSON.stringify(state.run,null,2)));
  $('#memory-form')?.addEventListener('submit',e=>{e.preventDefault();state.memoryDraft=$('#memory-statement').value;startRun(state.memoryDraft,'remember');});
  $('#memory-statement')?.addEventListener('input',e=>state.memoryDraft=e.target.value);
  $('#content').querySelectorAll('[data-memory-example]').forEach(b=>b.addEventListener('click',()=>{state.memoryDraft=b.dataset.memoryExample;$('#memory-statement').value=state.memoryDraft;$('#memory-statement').focus();}));
  $('#history-toggle')?.addEventListener('change',e=>{state.showHistory=e.target.checked;render();});
  $('#content').querySelectorAll('[data-undo-memory]').forEach(b=>b.addEventListener('click',()=>undoMemory(b.dataset.undoMemory)));
  $('#content').querySelectorAll('[data-review-pref]').forEach(b=>b.addEventListener('click',()=>reviewPreference(b.dataset.reviewPref)));
  $('#content').querySelectorAll('[data-edit-memory]').forEach(b=>b.addEventListener('click',()=>{state.editingMemory=b.dataset.editMemory;render();$('.memory-edit [name=value]')?.focus();}));
  $('#content').querySelectorAll('[data-cancel-edit]').forEach(b=>b.addEventListener('click',()=>{state.editingMemory=null;render();}));
  $('#content').querySelectorAll('[data-memory-edit-form]').forEach(f=>f.addEventListener('submit',e=>{e.preventDefault();memoryAction(`/api/memories/${encodeURIComponent(f.dataset.memoryEditForm)}/edit`,{value:f.elements.value.value},'POST','Preference updated.');}));
  $('#content').querySelectorAll('[data-delete-memory]').forEach(b=>b.addEventListener('click',()=>memoryAction(`/api/memories/${encodeURIComponent(b.dataset.deleteMemory)}`,undefined,'DELETE','Preference deleted. It stays in history.')));
  $('#forget-all')?.addEventListener('click',confirmForget);
  $('#catalog-search')?.addEventListener('input',e=>{state.search=e.target.value;$('#catalog-grid').innerHTML=catalogGrid();$('#catalog-grid').querySelectorAll('[data-product]').forEach(b=>b.addEventListener('click',()=>productDetails(b.dataset.product)));});
  $('#condition-filter')?.addEventListener('change',e=>{state.condition=e.target.value;render();});
  $('#stock-filter')?.addEventListener('change',e=>{state.stock=e.target.value;render();});
  $('#content').querySelectorAll('[data-copy-source]').forEach(button=>button.addEventListener('click',()=>copySource(button.dataset.copySource)));
  $('[data-graph-source]')?.addEventListener('click',openGraphConstruction);
  $('[data-graph-back]')?.addEventListener('click',()=>document.getElementById(`native-node-${state.selectedNode}`)?.scrollIntoView({block:'center',inline:'center',behavior:matchMedia('(prefers-reduced-motion:reduce)').matches?'instant':'smooth'}));
  $('#graph-zoom')?.addEventListener('click',()=>{state.graphZoom=state.graphZoom==='detail'?'fit':'detail';render();});
  $('#download-graph')?.addEventListener('click',()=>download('scout-langgraph.mmd',state.graph.mermaid,'text/plain'));
  $('#content').querySelectorAll('[data-node]').forEach(node=>{const choose=()=>selectGraphNode(node.dataset.node);node.addEventListener('click',choose);node.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();choose();}});});
}

$('#content').addEventListener('error',e=>{const img=e.target;if(img?.classList?.contains('web-photo')){const div=document.createElement('div');div.className='product-art art-placeholder';div.setAttribute('role','img');div.setAttribute('aria-label',img.alt);div.innerHTML=icon('headphones');img.replaceWith(div);}},true);
document.querySelectorAll('.site-header [data-view]').forEach(b=>b.addEventListener('click',()=>navigate(b.dataset.view)));
$('#profile-button').addEventListener('click',e=>{e.stopPropagation();toggleAccountMenu();});
$('#account-menu').addEventListener('click',e=>{const item=e.target.closest('[data-account]');if(!item)return;toggleAccountMenu(false);if(item.dataset.account==='logout')logout();else navigate('memory');});
document.addEventListener('click',e=>{if(!e.target.closest('.account'))toggleAccountMenu(false);});
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!$('#account-menu').hidden){toggleAccountMenu(false);$('#profile-button').focus();}});
$('#footer-architecture').addEventListener('click',()=>navigate('architecture'));
$('#top-settings').addEventListener('click',openSettings);
$('#engine-select').addEventListener('change',e=>{if(state.busy){e.target.value=state.engine;return toast('Wait for this run to finish before changing engines.');}state.engine=e.target.value;render();toast(state.engine==='sample'?'Sample engine selected: local rules, no LLM calls.':'Gemini selected: live model calls.');});
$('#modal').addEventListener('click',e=>{if(e.target===$('#modal')){const r=$('#modal').getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)$('#modal').close();}});

async function initialize() {
  try{
    state.me=(await api('/api/auth/me')).user;
    const [meta,catalog,graph,graphSource]=await Promise.all([api('/api/meta'),api('/api/catalog'),api('/api/architecture'),api('/static/architecture/scout-native.json').catch(()=>null)]);
    state.meta=meta;state.offers=catalog.offers;state.graph=graph;state.graphSource=graphSource;
    state.dataSource=(meta.search?.tavily||meta.search?.parallel)?'web':'web_demo';
    await Promise.all([refreshMemories(),refreshThreads(),refreshDeals()]);render();
  }catch(error){$('#content').innerHTML=`<div class="error-box">${esc(error.message)} Refresh the page after starting the Python server.</div>`;}
}
function researchNotice(run){
  const r=run.research;if(!r)return '';
  const items=[...(r.notices||[])];
  if(run.revision_count)items.push('The Reviewer rejected the first results and asked the Researcher to search again.');
  if(r.quarantined?.length)items.push(`${r.quarantined.length} page(s) contained instructions aimed at AI agents and were withheld from extraction.`);
  const providers=[...new Set((r.attempts||[]).filter(a=>a.ok).map(a=>a.provider))];
  const head=r.source_type==='catalog'?(r.fallback?'Fallback: sample catalog':'Searched the sample catalog'):`Searched ${r.hits?.length||0} pages via ${providers.join(', ')||'—'}`;
  return `<div class="notice-box ${items.length?'warn':''}">${icon(items.length?'info':'search')}<div><strong>${esc(head)}</strong>${(r.queries||[]).length?`<span class="muted-small">Queries: ${r.queries.map(esc).join(' · ')}</span>`:''}${items.map(i=>`<p>${esc(i)}</p>`).join('')}</div></div>`;
}
function agentLog(run){
  const log=run.audit_log||[];if(!log.length)return '';
  return `<details class="details-panel"><summary>How the agents worked together <span>${log.length} steps</span></summary>${log.map(e=>`<div class="detail-row"><strong><span class="agent-chip ${esc(e.agent)}">${esc(AGENT_LABEL[e.agent]||e.agent)}</span> ${esc(e.node)}</strong><span>${esc(e.detail)}</span></div>`).join('')}</details>`;
}
function shareResult(run){
  if(run.error)return `<div class="error-box">${esc(run.error)}</div>`;
  if(run.pending?.kind==='share_approval'){const d=run.pending.deal;return `<div class="approval-card share-card"><div class="approval-header"><span class="approval-icon">${icon('spark')}</span><div><span class="mini-label">SHARE WITH OTHER SHOPPERS?</span><h3>Post this deal to the board.</h3><p>${esc(d.product_name)} · ${esc(d.retailer)} · <strong>${money(d.total_price)}</strong> ${priceLabel(d)} · ${esc(d.condition||'')}</p><small>${esc(run.pending.question)}</small></div></div><div class="approval-actions"><button class="primary-button" data-share-resume="true" ${state.busy?'disabled':''}>${icon('check')}Share deal</button><button class="secondary-button" data-share-resume="false" ${state.busy?'disabled':''}>Don’t share</button></div></div>`;}
  if(run.status)return `<div class="outcome-card ${run.status==='DEAL_SHARED'?'':'cancelled'}">${icon(run.status==='DEAL_SHARED'?'check':'info')}<p>${esc(run.response||label(run.status))}</p></div>`;
  return state.busy?'<div class="loading-card"><span class="spinner"></span><p>Reviewer is checking the deal…</p></div>':'';
}
async function shareDeal(){
  if(state.busy||!state.run)return;
  state.busy=true;state.shareRun={share_source:{thread_id:state.run.thread_id}};render();
  try{await runJob(await api(`/api/runs/${state.run.thread_id}/share`,{}),'share');}
  catch(error){toast(error.message);state.shareRun=null;}
  finally{state.busy=false;render();}
}
function threadsCard(){
  if(!state.threads.length)return '';
  const tag={shop:'Shopping',remember:'Memory',share:'Share'};
  return `<div class="threads-card"><div class="inspector-title"><h2>Your threads</h2>${icon('chat')}</div><p class="inspector-description">${state.meta.persistent?'Saved in SQLite — they survive restarts.':'Kept until the server restarts.'}</p><div class="thread-list">${state.threads.slice(0,8).map(t=>`<button class="thread-item ${state.run?.thread_id===t.thread_id?'active':''}" data-thread="${esc(t.thread_id)}" data-mode="${esc(t.mode)}"><span>${esc(tag[t.mode]||t.mode)} · ${esc(label(t.status).toLowerCase())}</span><strong>${esc(t.request)}</strong></button>`).join('')}</div></div>`;
}
async function openThread(id,mode){
  if(state.busy)return toast('Wait for the current step to finish.');
  try{
    const run=await api(`/api/runs/${id}`);
    state.lastRun=run;
    if(mode==='remember'){state.memoryRun=run;navigate('memory');return;}
    if(mode==='share'){const source=run.share_source?.thread_id;if(source){state.run=await api(`/api/runs/${source}`);}state.shareRun=run;navigate('shop');return;}
    state.run=run;state.shareRun=null;navigate('shop');
  }catch(error){toast(error.message);}
}
async function refreshThreads(){try{state.threads=(await api('/api/threads')).threads;}catch{state.threads=[];}}
async function refreshDeals(){try{state.deals=await api('/api/deals');}catch{state.deals={deals:[]};}}
function agentsTable(){
  const roles=state.meta.agents||{};
  return `<div class="agents-table">${Object.entries(roles).map(([k,a])=>`<article><span class="agent-chip ${k}">${esc(a.label)}</span><p><strong>Memory:</strong> ${esc(a.memory)}</p><p><strong>Tools:</strong> ${esc(a.tools.join(', ')||'none (reasons over results)')}</p><p><strong>Reads state:</strong> ${a.reads_state.map(f=>`<code>${esc(f)}</code>`).join(' ')}</p><p><strong>Can approve:</strong> no</p></article>`).join('')}</div>`;
}
function dealsView(){
  const deals=state.deals.deals||[];
  return `<div class="page-heading"><div><div class="page-eyebrow">SHARED MEMORY, WITH CONSENT</div><h1>Good finds, <em>passed on.</em></h1><p>Deals other shoppers chose to share. Your Planner treats them as leads; the Researcher re-checks them before any can be recommended.</p></div><div class="catalog-stats"><strong>${deals.length}<span>shared deals</span></strong><strong>${state.deals.tracked_products||0}<span>products tracked</span></strong><strong>${state.deals.price_observations||0}<span>price checks</span></strong></div></div><div class="deal-grid">${deals.length?deals.map(d=>`<article class="deal-card"><div class="deal-art">${art(d)}</div><div><span class="product-brand">${esc(d.brand||'')} / ${esc(d.form_factor||'fit not listed')} · ${esc(d.condition||'')}</span><h3>${esc(d.product_name)}</h3><p>${esc(d.source_type==='catalog'?d.retailer:host(d.source))} · ${money(d.total_price)} ${priceLabel(d)}</p><div class="card-badges"><span class="pill green">${icon('check')}Verified ${esc(new Date(d.verified_at).toLocaleDateString())}</span>${d.confirmations>1?`<span class="pill">${d.confirmations} shoppers</span>`:''}<span class="pill">${esc(d.source_type==='web'?'Live web':d.source_type==='web_demo'?'Web demo':'Sample catalog')}</span></div></div></article>`).join(''):`<div class="empty-state">${icon('spark')}<h3>No shared deals yet.</h3><p>Confirm a simulated purchase, then choose “Share this deal.” Only product, retailer, price, and source are shared — never who you are.</p></div>`}</div><div class="feature-note">${icon('shield')}Shared namespace <code>("shared", "deals")</code>. Agents reach it through a store wrapper that cannot open private namespaces. Price history in <code>("shared", "price_history", …)</code> is written by the Reviewer from verified offers only.</div>`;
}
// Trace tab: the thread's full step-by-step record, as stored by the server.
const TRACE_KIND={run:'Request',node:'Step',llm:'Model call',llm_error:'Model error',rules:'Sample rules',human:'Your decision',end:'Outcome',error:'Error'};
const TRACE_FILTERS={all:'Everything',model:'Model calls',node:'Graph steps',human:'Your decisions',error:'Errors'};
function traceMatches(e){const f=state.traceFilter;if(f==='all')return true;if(f==='model')return ['llm','llm_error','rules'].includes(e.kind);if(f==='error')return e.kind==='llm_error'||e.kind==='error'||e.status==='failed';if(f==='human')return e.kind==='human'||e.status==='paused';return e.kind===f;}
function traceBlock(title,value){return value===undefined?'':`<div class="trace-block"><span class="mini-label">${title}</span><pre class="code-block">${esc(typeof value==='string'?value:JSON.stringify(value,null,2))}</pre></div>`;}
function traceEntry(e){
  const d=e.data||{};const ms=e.ms??d.ms;
  const body=e.kind==='llm'||e.kind==='llm_error'?`<p class="trace-meta">Model <code>${esc(d.model)}</code> · schema <code>${esc(d.schema)}</code> · attempt ${esc(d.attempt)}</p>${traceBlock('SYSTEM PROMPT',d.system)}${traceBlock('INPUT SENT TO THE MODEL',d.input)}${d.error?traceBlock('ERROR',d.error):traceBlock('MODEL RESPONSE (VALIDATED)',d.output)}`
    :e.kind==='rules'?`${traceBlock('INPUT',d.input)}${traceBlock('OUTPUT',d.output)}`
    :e.kind==='node'?(d.update?traceBlock('STATE UPDATE RETURNED BY THIS STEP',d.update):d.asked?traceBlock('QUESTION ASKED OF YOU',d.asked):d.error?traceBlock('ERROR',d.error):'<p class="trace-meta">No details recorded.</p>')
    :traceBlock('DETAILS',d);
  const time=new Date(e.at).toLocaleTimeString(undefined,{hour:'2-digit',minute:'2-digit',second:'2-digit'});
  return `<details class="trace-entry kind-${esc(e.kind)} ${e.status?'status-'+esc(e.status):''} depth-${Math.min(Number(e.depth)||0,4)}"><summary><span class="trace-seq">${esc(e.seq)}</span><span class="trace-time">${esc(time)}</span><span class="agent-chip ${esc(e.agent)}">${esc(AGENT_LABEL[e.agent]||e.agent)}</span><span class="pill trace-kind">${esc(TRACE_KIND[e.kind]||e.kind)}</span><strong>${esc(e.title)}</strong>${e.status&&e.status!=='done'?`<span class="pill ${e.status==='failed'?'trace-bad':'amber'}">${esc(e.status)}</span>`:''}${ms!=null?`<span class="trace-ms">${esc(ms)} ms</span>`:''}</summary>${body}</details>`;
}
function traceView(){
  const entries=state.trace?.entries||[],shown=entries.filter(traceMatches);
  const calls=entries.filter(e=>e.kind==='llm'||e.kind==='rules'),errors=entries.filter(e=>e.kind==='llm_error'||e.kind==='error'||e.status==='failed');
  const callMs=calls.reduce((sum,e)=>sum+(Number(e.data?.ms)||0),0);
  const tag={shop:'Shopping',remember:'Memory',share:'Share'};
  const list=state.traceLoading?'<div class="loading-card"><span class="spinner"></span><p>Loading the trace…</p></div>'
    :!state.traceThread?`<div class="empty-state">${icon('flow')}<h3>Nothing to trace yet.</h3><p>Start a search, and every step Scout takes will be recorded here.</p></div>`
    :!entries.length?`<div class="empty-state">${icon('flow')}<h3>No trace for this thread.</h3><p>Threads that ran before tracing was added only have the short agent log on the Shopping page.</p></div>`
    :`<p class="trace-summary">${shown.length} of ${entries.length} entries · ${callMs} ms in model and rule calls · thread ${esc(state.traceThread.slice(0,8))}</p><div class="trace-list">${shown.map(traceEntry).join('')||'<p class="trace-summary">No entries match this filter.</p>'}</div>`;
  return `<div class="page-heading"><div><div class="page-eyebrow">TRACEABILITY</div><h1>Every step, <em>recorded.</em></h1><p>Each graph step, model call with its prompt and response, pause, and decision for one thread, in the order it happened.</p></div><div class="catalog-stats"><strong>${entries.length}<span>entries</span></strong><strong>${calls.length}<span>model calls</span></strong><strong>${errors.length}<span>errors</span></strong></div></div><div class="toolbar trace-toolbar"><label class="inline-select">${icon('chat')}<span>Thread</span><select id="trace-thread" aria-label="Thread to trace">${state.threads.length?state.threads.map(t=>`<option value="${esc(t.thread_id)}" ${t.thread_id===state.traceThread?'selected':''}>${esc(tag[t.mode]||t.mode)} · ${esc(t.request.slice(0,70))}</option>`).join(''):'<option value="">No threads yet</option>'}</select></label><label class="inline-select">${icon('search')}<span>Show</span><select id="trace-filter" aria-label="Which entries to show">${Object.entries(TRACE_FILTERS).map(([k,v])=>`<option value="${k}" ${state.traceFilter===k?'selected':''}>${v}</option>`).join('')}</select></label><button class="secondary-button" id="trace-refresh">Refresh</button><button class="secondary-button" id="trace-export" ${entries.length?'':'disabled'}>${icon('download')}Export JSON</button></div>${list}<div class="feature-note">${icon('shield')}Only you can see your threads’ traces. API keys are never recorded; long text and long lists are shortened, with a note of how much was cut.</div>`;
}
async function loadTrace(id){
  state.traceThread=id||null;state.trace=null;
  if(!id){render();return;}
  state.traceLoading=true;render();
  try{state.trace=await api(`/api/runs/${encodeURIComponent(id)}/trace`);}catch(error){toast(error.message);}
  finally{state.traceLoading=false;if(state.view==='trace')render();}
}
function toggleAccountMenu(open){
  const menu=$('#account-menu');const show=open??menu.hidden;
  menu.hidden=!show;$('#profile-button').setAttribute('aria-expanded',String(show));
  if(show)menu.querySelector('[role=menuitem]')?.focus();
}
async function logout(){
  try{await api('/api/auth/logout',{});}catch{}
  location.replace('/login');
}
initialize();
