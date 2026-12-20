import {initAuth,accessToken} from './auth.js';
import {workbench} from './workbench.js';
const main = document.querySelector('#main');
const state = {view:'overview', scenarios:[], datasets:[], ontology:{types:{},relations:{}},
  dataset:'marsh-synthetic', scenario:'claims-review', overview:null, graph:null, latest:null, capabilities:null,
  type:'Claim', focus:null, run:null, offset:0};
const esc = v => String(v ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const icon = name => `<svg aria-hidden="true"><use href="#i-${name}"/></svg>`;
const names = {pipeline:'Processing dashboard',mapping:'Mapping workbench',lineage:'Lineage graph',evaluation:'Model evaluation',checks:'Acceptance tests',overview:'Overview',ontology:'Ontology explorer',scenarios:'Scenario studio',runs:'Run history',knowledge:'Knowledge library',detail:'Run details'};
let toastTimer;
function toast(message) {
  const el=document.querySelector('#toast');el.textContent=message;el.classList.add('visible');
  clearTimeout(toastTimer);toastTimer=setTimeout(()=>el.classList.remove('visible'),3500);
}
async function api(path, options={}) {
  const token=accessToken();
  const response=await fetch('/api/v1'+path,{...options,headers:{'Content-Type':'application/json',...(token?{Authorization:'Bearer '+token}:{}),...options.headers}});
  if(response.status===401){sessionStorage.removeItem('studio.access');const auth=document.querySelector('#auth-action');if(auth)auth.textContent='Sign in';throw Error('Sign in to continue, or sign in again if your session expired.')} 
  const data=await response.json();
  if(!response.ok) throw Error(typeof data.detail==='string'?data.detail:JSON.stringify(data.detail));
  return data;
}
const post=(path,body)=>api(path,{method:'POST',body:JSON.stringify(body)});
const fail=e=>{toast(e.message);console.error(e)};
const scenario=()=>state.scenarios.find(s=>s.id===state.scenario)||state.scenarios[0];
const head=(k,title,sub,action='')=>`<div class="page-head"><div><div class="eyebrow">${esc(k)}</div><h1>${esc(title)}</h1><p class="sub">${esc(sub)}</p></div>${action}</div>`;
const button=(label,action,kind='primary',ico='play')=>`<button class="${kind}" data-action="${action}">${icon(ico)} ${esc(label)}</button>`;
const pill=(text,kind='')=>`<span class="pill ${kind}">${esc(text)}</span>`;
function navigate(view) {
  state.view=view;
  document.querySelector('#crumb').textContent=names[view];
  document.querySelectorAll('[data-view]').forEach(b=>b.classList.toggle('active',b.dataset.view===view||(view==='detail'&&b.dataset.view==='runs')));
  render().catch(fail);
}
async function refresh() {
  const [datasets,scenarios,ontology,capabilities]=await Promise.all([
    api('/datasets'),api('/scenarios'),api('/ontology'),api('/capabilities')]);
  Object.assign(state,{datasets,scenarios,ontology,capabilities});
  if(!datasets.length){state.empty=true;return}
  state.empty=false;
  if(!datasets.some(d=>d.id===state.dataset))state.dataset=datasets[0].id;
  if(!scenarios.some(s=>s.id===state.scenario))state.scenario=scenarios[0]?.id;
  const [overview,graph]=await Promise.all([
    api('/overview?dataset_id='+encodeURIComponent(state.dataset)),api('/datasets/'+state.dataset+'/schema-graph')]);
  Object.assign(state,{overview,graph});
  state.latest=overview.latest_run?await api('/runs/'+overview.latest_run.id):null;
}
const positions={Policy:[18,36],Claim:[265,36],BusinessUnit:[555,36],Invoice:[265,139],
  Project:[265,242],System:[18,242]};
const colors={Policy:'#e8e4ff',Claim:'#ded9ff',BusinessUnit:'#d7f2e9',Invoice:'#ffead5',Project:'#e5e3ff',System:'#d7f2e9'};
function schemaGraph() {
  if(!state.graph) return '';
  const layout={...positions};
  const nodes=state.graph.nodes;
  let extra=0;
  for(const node of nodes)if(!layout[node.type]){
    layout[node.type]=[18+(extra%3)*270,345+Math.floor(extra/3)*85];extra++;
  }
  const height=extra?350+Math.ceil(extra/3)*85:330;
  let edges='';
  for(const e of state.graph.edges) {
    if(!layout[e.source]||!layout[e.target])continue;
    const [sx,sy]=layout[e.source], [tx,ty]=layout[e.target];
    let x1,y1,x2,y2;
    if(sy===ty) {x1=sx<tx?sx+160:sx;y1=sy+29;x2=sx<tx?tx:tx+160;y2=ty+29}
    else {x1=sx+160;y1=sy+29;x2=tx+80;y2=ty+58}
    let path,labelX,labelY;
    if(sy===ty){path=`M ${x1} ${y1} L ${x2} ${y2}`;labelX=(x1+x2)/2;labelY=y1-7}
    else {const bend=Math.max(x1+22,x2);path=`M ${x1} ${y1} C ${bend} ${y1}, ${x2} ${y1+18}, ${x2} ${y2}`;labelX=(x1+x2)/2+8;labelY=y1-7}
    edges+=`<path class="edge" d="${path}" marker-end="url(#arrowhead)"/><text class="edge-label" text-anchor="middle" x="${labelX}" y="${labelY}">${esc(e.relation)}</text>`;
  }
  const glyphs={Policy:'shield',Claim:'alert',BusinessUnit:'grid',Invoice:'layers',Project:'cube',System:'database'};
  const boxes=nodes.map(n=>{
    const [x,y]=layout[n.type];
    return `<g class="graph-node" data-type="${esc(n.type)}" role="button" tabindex="0" aria-label="Explore ${esc(n.type)}">
      <rect class="node-bg" x="${x}" y="${y}" width="160" height="58" rx="11"/>
      <rect x="${x+9}" y="${y+12}" width="33" height="33" rx="9" fill="${colors[n.type]||'#e5e3ff'}"/>
      <svg x="${x+16}" y="${y+19}" width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="#5045a8" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><use href="#i-${glyphs[n.type]||'cube'}"/></svg>
      <text class="node-title" x="${x+49}" y="${y+25}">${esc(n.type)}</text>
      <text class="node-count" x="${x+49}" y="${y+42}">${n.count} entities</text></g>`
  }).join('');
  return `<div class="graph-wrap"><svg class="schema-graph" viewBox="0 0 735 ${height}" aria-label="Ontology type relationships">
    <defs><marker id="arrowhead" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0 0L8 4L0 8Z" fill="#a5a1c9"/></marker></defs>${edges}${boxes}</svg></div>`;
}
function stat(label,value,note,ico,kind='') {
  return `<div class="stat"><div class="stat-icon ${kind}">${icon(ico)}</div><div class="stat-label">${esc(label)}</div>
    <div class="stat-value">${esc(value)}</div><div class="stat-note">${esc(note)}</div></div>`;
}
function scenarioPanel() {
  const s=scenario(); if(!s)return '';
  return `<section class="card scenario-card"><div class="card-head"><div><h2>Scenario runner</h2><p>Execute a configured use case</p></div>${pill('Ready','good')}</div>
    <label class="label" for="runner-dataset">Dataset</label>
    <select id="runner-dataset">${state.datasets.map(d=>`<option value="${esc(d.id)}" ${d.id===state.dataset?'selected':''}>${esc(d.name)}</option>`).join('')}</select>
    <label class="label" for="scenario-select">Scenario</label>
    <select id="scenario-select">${state.scenarios.map(x=>`<option value="${esc(x.id)}" ${x.id===s.id?'selected':''}>${esc(x.name)}</option>`).join('')}</select>
    <div class="scenario-name">${esc(s.name)}</div><p class="muted">${esc(s.description)}</p><hr class="divider">
    <div class="label">Validation rules</div><div class="rule-list">${s.rules.map(r=>`<div class="rule">${icon('check')}<span>${esc(r.description)}</span></div>`).join('')}</div>
    ${button('Run scenario','run','primary full')}</section>`;
}
function findingTable(findings,runId,limit=5) {
  const rows=(findings||[]).slice(0,limit);
  if(!rows.length)return '<div class="empty">No findings in this run.</div>';
  return `<div class="table-scroll"><table><thead><tr><th>Entity</th><th>Signal</th><th>Priority</th><th>Model score</th><th></th></tr></thead><tbody>
    ${rows.map(f=>`<tr><td><strong>${esc(f.label)}</strong><div class="entity-id">${esc(f.entity_id)} · ${esc(f.type)}</div></td>
    <td>${esc(f.rules[0]?.description||'ML anomaly')}</td><td>${pill(f.priority,f.priority==='High'?'high':'')}</td>
    <td>${Number(f.model_score).toFixed(3)}</td><td><button class="row-action" data-review="${esc(f.entity_id)}" data-run="${esc(runId)}">Review →</button></td></tr>`).join('')}
    </tbody></table></div>`;
}
function overview() {
  const o=state.overview, latest=state.latest;
  return head('Enterprise intelligence','Ontology workspace','Explore connected business data and run governed intelligence scenarios.',
    button('Explore ontology','explore','secondary','graph'))+
    `<div class="stats">${stat('Mapped entities',o.entity_count.toLocaleString(),'Records in selected dataset','database')}
    ${stat('Entity types',o.type_count,'Connected business concepts','cube','teal')}
    ${stat('Scenarios',o.scenario_count,'Configured use cases','layers')}
    ${stat('Latest findings',o.latest_run?.findings??'—','From the latest completed run','alert','amber')}</div>
    <div class="layout"><section class="card"><div class="card-head"><div><h2>Ontology map</h2><p>Entity types and relationships · Select a node to explore</p></div>${pill('Schema view')}</div>
    ${schemaGraph()}<div class="legend"><span><i></i>Entity type</span><span><i class="line"></i>Relationship</span></div></section>${scenarioPanel()}</div>
    <section class="card table-card"><div class="card-head"><div><h2>Recent findings</h2><p>${latest?esc(state.scenarios.find(s=>s.id===latest.scenario_id)?.name||latest.scenario_id):'No completed run'}</p></div>
    ${latest?`<button class="small-btn" data-open-run="${esc(latest.id)}">View run ${icon('arrow')}</button>`:''}</div>
    ${findingTable(latest?.result?.findings,latest?.id)}</section>`;
}
async function explorer() {
  const list=await api('/datasets/'+state.dataset+'/entities?type='+encodeURIComponent(state.type)+'&offset='+state.offset+'&limit=20');
  const focus=state.focus||list.items[0]?.id;
  const graph=focus?await api('/datasets/'+state.dataset+'/graph?focus='+encodeURIComponent(focus)):null;
  const entity=graph?.nodes.find(n=>n.id===focus);
  const neighbors=graph?.edges.filter(e=>e.source===focus||e.target===focus)||[];
  return head('Semantic registry','Ontology explorer','Inspect entity attributes and traverse their source relationships.',
    `<div class="toolbar">${button('Extend ontology','ontology-create','secondary','plus')}
    ${button('Import CSV / Excel','tabular','secondary','database')}
    <label class="secondary"> ${icon('plus')} Import dataset<input id="dataset-file" type="file" accept=".json,application/json" hidden></label></div>`)+
    `<div class="card"><div class="toolbar"><label class="label">Dataset</label><select id="dataset-select">
    ${state.datasets.map(d=>`<option value="${esc(d.id)}" ${d.id===state.dataset?'selected':''}>${esc(d.name)}</option>`).join('')}</select>
    <label class="label">Entity type</label><select id="type-select">${Object.keys(state.ontology.types).map(t=>`<option ${t===state.type?'selected':''}>${esc(t)}</option>`).join('')}</select></div></div>
    <div class="toolbar section-gap"><a class="small-btn" href="/api/v1/ontology/turtle" target="_blank" rel="noreferrer">OWL export ↗</a>
    <a class="small-btn" href="/api/v1/ontology/shapes" target="_blank" rel="noreferrer">SHACL shapes ↗</a>
    <a class="small-btn" href="/api/v1/datasets/${encodeURIComponent(state.dataset)}/turtle" target="_blank" rel="noreferrer">RDF data ↗</a></div>
    <div class="detail-grid section-gap"><section class="card"><div class="card-head"><div><h2>Entities</h2><p>${list.total} matching records</p></div></div>
    ${list.items.map(e=>`<div class="kv"><button class="row-action" data-focus="${esc(e.id)}">${esc(e.label)}</button><span>${esc(e.id)}</span></div>`).join('')}
    <div class="toolbar section-gap"><button class="small-btn" data-page="-1" ${state.offset===0?'disabled':''}>Previous</button>
    <span class="muted">${list.total?state.offset+1:0}–${Math.min(state.offset+20,list.total)}</span>
    <button class="small-btn" data-page="1" ${state.offset+20>=list.total?'disabled':''}>Next</button></div></section>
    <section class="card"><div class="card-head"><div><h2>Entity details</h2><p>Selected record</p></div>${entity?pill(entity.type):''}</div>
    ${entity?`<h3>${esc(entity.label)}</h3><div class="kv"><span>ID</span><span>${esc(entity.id)}</span></div>
    ${Object.entries(entity.attributes).map(([k,v])=>`<div class="kv"><span>${esc(k)}</span><span>${esc(v)}</span></div>`).join('')}
    <hr class="divider"><div class="label">Relationships</div>
    ${neighbors.map(e=>{const id=e.source===focus?e.target:e.source;return `<div class="kv"><span>${esc(e.relation)}</span><button class="row-action" data-neighbor="${esc(id)}">${esc(id)}</button></div>`}).join('')||'<p class="sub">No relationships.</p>'}`:'<p class="sub">No entities available.</p>'}</section></div>`;
}
function scenarios() {
  return head('Configuration','Scenario studio','Configure reusable rules and model features for each business use case.',
    `<div class="toolbar">${button('Find template','search','secondary','spark')}${state.capabilities.llm_drafting?button('Draft with AI','draft','secondary','spark'):''}${button('Create scenario','create','primary','plus')}</div>`)+
    `<div class="tiles">${state.scenarios.map(s=>`<section class="card tile"><div class="panel-icon">${icon('layers')}</div>
    ${pill(s.entity_type)}<h2 class="section-gap">${esc(s.name)}</h2><p class="sub">${esc(s.description)}</p><hr class="divider">
    <div class="label">Model features</div><p class="muted">${esc(s.feature_fields.join(', '))}</p>
    <div class="rule-list">${s.rules.map(r=>`<div class="rule">${icon('check')}${esc(r.description)}</div>`).join('')}</div>
    <button class="secondary" data-select-scenario="${esc(s.id)}">${icon('play')} Select & run</button>
    <button class="small-btn" data-clone="${esc(s.id)}">Duplicate & edit</button></section>`).join('')}</div>
    <section class="card section-gap"><div class="card-head"><div><h2>Execution capabilities</h2><p>Registered services and review workflow</p></div>${pill('Registry')}</div>
    ${state.capabilities.workflows.map(w=>`<div class="toolbar">${w.steps.map(step=>pill(step)).join(' → ')}</div>`).join('')}
    <p class="sub">Model: ${esc(state.capabilities.ml_models[0].kind)} · AI service: ${esc(state.capabilities.ai_services[0].kind)}</p></section>`;
}
async function runs() {
  const list=await api('/runs');
  return head('Execution log','Run history','Inspect scenario executions and their review results.')+
    `<section class="card table-card"><div class="card-head"><h2>Recent runs</h2></div><div class="table-scroll"><table><thead><tr><th>Scenario</th><th>Dataset</th><th>Status</th><th>Created</th><th></th></tr></thead><tbody>
    ${list.map(r=>`<tr><td>${esc(state.scenarios.find(s=>s.id===r.scenario_id)?.name||r.scenario_id)}</td><td>${esc(r.dataset_id)}</td>
    <td>${pill(r.status,r.status==='completed'?'good':r.status==='failed'?'high':'')}</td><td>${esc(new Date(r.created).toLocaleString())}</td>
    <td><button class="row-action" data-open-run="${esc(r.id)}">Inspect →</button></td></tr>`).join('')}</tbody></table></div></section>`;
}
function knowledgeView(){
  return head('Evidence retrieval','Knowledge library','Search tenant-scoped text and PDF evidence with source citations.')+
    `<div class="detail-grid"><section class="card"><h2>Search evidence</h2>
    <form id="knowledge-search" class="stack section-gap"><input name="query" type="text" required minlength="3" placeholder="Search policy or process text">
    <button class="primary">Search</button>
    ${state.capabilities.llm_drafting?'<button type="button" class="secondary" id="knowledge-answer">Ask configured AI</button>':''}</form><div id="knowledge-results" class="stack section-gap"></div></section>
    <section class="card"><h2>Add a document</h2><form id="knowledge-add" class="stack section-gap">
    <input name="id" type="text" required placeholder="Document ID, e.g. policy-1">
    <input name="title" type="text" required placeholder="Document title">
    <input name="source" type="text" required placeholder="Source reference">
    <input name="file" type="file" accept=".txt,.pdf" required><button class="secondary">Ingest document</button></form></section></div>`;
}
function runDetail() {
  const r=state.run;
  if(!r)return '<div class="empty">Run unavailable.</div>';
  return head('Execution evidence',state.scenarios.find(s=>s.id===r.scenario_id)?.name||'Scenario run',
    r.id+' · '+r.dataset_id,button('Run history','history','secondary','clock'))+
    `<div class="stats">${stat('Status',r.status,'Execution state','check','teal')}
    ${stat('Scanned',r.result?.scanned??'—','Entities evaluated','database')}
    ${stat('Findings',r.result?.findings?.length??'—','Rules or model signals','alert','amber')}
    ${stat('Reviews',r.reviews.length,'Recorded decisions','shield','teal')}</div>
    <section class="card table-card"><div class="card-head"><h2>Findings</h2>${pill(r.result?.model_version||r.status)}</div>
    ${r.status==='failed'?'<p class="empty">Execution failed. Check server logs.</p>':findingTable(r.result?.findings,r.id,200)}</section>`;
}
async function render() {
  const view=state.view;
  if(state.empty){
    main.innerHTML=head('Workspace setup','Initialize your workspace','An administrator can load synthetic examples to explore the studio.',
      button('Load sample workspace','bootstrap','primary','plus'));
    return;
  }
  let html;
  if(workbench.views.includes(view))html=await workbench.render(view,{state,api,post,esc,head,stat,pill});
  else if(view==='overview')html=overview();
  else if(view==='ontology')html=await explorer();
  else if(view==='scenarios')html=scenarios();
  else if(view==='runs')html=await runs();
  else if(view==='knowledge')html=knowledgeView();
  else html=runDetail();
  if(state.view===view){
    main.innerHTML=html;
    if(workbench.views.includes(view))workbench.bind(view,{state,api,post,esc,toast,fail,refresh,navigate,render});
    const search=main.querySelector('#knowledge-search'), add=main.querySelector('#knowledge-add');
    if(search)search.onsubmit=async e=>{
      e.preventDefault();try{
        const result=await post('/knowledge/search',{query:new FormData(search).get('query'),limit:5});
        main.querySelector('#knowledge-results').innerHTML=result.map(r=>`<article class="card">
          <h3>${esc(r.title)}</h3><p class="sub">${esc(r.citation)} · ${esc(r.source)} · ${r.score}</p>
          <p>${esc(r.text)}</p></article>`).join('')||'<p class="sub">No matching evidence.</p>';
      }catch(err){fail(err)}
    };
    const answer=main.querySelector('#knowledge-answer');
    if(answer)answer.onclick=async()=>{
      if(!search.reportValidity())return;
      answer.disabled=true;
      try{
        const result=await post('/knowledge/answer',{query:new FormData(search).get('query'),limit:5});
        main.querySelector('#knowledge-results').innerHTML=`<article class="card"><h3>AI answer</h3>
          <p>${esc(result.answer)}</p><p class="sub">Citations: ${esc(result.citations.join(', '))}</p>
          ${(result.sources||[]).map(source=>`<details><summary>${esc(source.title)} · ${esc(source.citation)}</summary>
          <p>${esc(source.text)}</p></details>`).join('')}</article>`;
      }catch(err){fail(err)}finally{answer.disabled=false}
    };
    if(add)add.onsubmit=async e=>{
      e.preventDefault();const d=new FormData(add), file=d.get('file');
      if(file.size>5*1024*1024)return toast('File exceeds 5 MiB');
      try{
        const pdf=file.name.toLowerCase().endsWith('.pdf');let content;
        if(pdf){const bytes=new Uint8Array(await file.arrayBuffer());let binary='';
          for(let i=0;i<bytes.length;i+=8192)binary+=String.fromCharCode(...bytes.subarray(i,i+8192));content=btoa(binary)}
        else content=await file.text();
        await post('/knowledge/documents',{id:d.get('id'),title:d.get('title'),source:d.get('source'),
          format:pdf?'pdf':'text',content});add.reset();toast('Document indexed');
      }catch(err){fail(err)}
    };
  }
}
async function openRun(id,reviewId) {
  state.run=await api('/runs/'+id);navigate('detail');
  if(reviewId)reviewModal(reviewId);
}
function modal(html) {
  document.querySelector('.modal-back')?.remove();
  const back=document.createElement('div');back.className='modal-back';
  back.innerHTML=`<section class="modal" role="dialog" aria-modal="true">${html}</section>`;
  document.body.append(back);
  back.addEventListener('click',e=>{if(e.target===back||e.target.closest('[data-close]'))back.remove()});
  back.querySelector('input,textarea,select,button')?.focus();
  return back;
}
function reviewModal(id) {
  const r=state.run, f=r?.result?.findings.find(x=>x.entity_id===id);if(!f)return;
  const back=modal(`<div class="eyebrow">Evidence review</div><h2>${esc(f.label)}</h2><p class="sub">${esc(f.entity_id)} · ${esc(f.type)}</p>
    <div class="rule-list">${f.rules.map(x=>`<div class="rule">${icon('alert')}${esc(x.description)} (${esc(x.actual)})</div>`).join('')||'<p>Model-only anomaly signal.</p>'}</div>
    <div class="label">Source attributes</div>
    ${Object.entries(f.attributes).map(([k,v])=>`<div class="kv"><span>${esc(k)}</span><span>${esc(v)}</span></div>`).join('')}
    <p class="sub">Model score ${esc(f.model_score)} · ${r.result.model_version==='rules-only-insufficient-samples'?'Rules only':f.model_flag?'Flagged':'Within baseline'}</p>
    ${r.reviews.filter(x=>x.entity_id===id).map(x=>`<p class="sub">${esc(x.decision)} · ${esc(x.reason)}</p>`).join('')}
    <form id="review-form"><label class="label">Decision</label><select name="decision"><option>investigate</option><option>confirmed</option><option>dismissed</option></select>
    <label class="label">Reason</label><textarea name="reason" required maxlength="1000"></textarea>
    <div class="modal-actions"><button type="button" class="secondary" data-close>Cancel</button><button class="primary">Save review</button></div></form>`);
  back.querySelector('form').onsubmit=async e=>{
    e.preventDefault();const form=new FormData(e.target);
    try{await api('/runs/'+r.id+'/reviews/'+encodeURIComponent(id),{method:'PUT',body:JSON.stringify(Object.fromEntries(form))});
      back.remove();toast('Review saved');if(state.view==='detail')await openRun(r.id);}
    catch(err){fail(err)}
  };
}
function importModal(){
  const types=Object.keys(state.ontology.types);
  const back=modal(`<div class="eyebrow">Source mapping</div><h2>Import tabular data</h2>
    <form><label class="label">Dataset ID</label><input name="id" type="text" required placeholder="claims-apac">
    <label class="label">Dataset name</label><input name="name" type="text" required>
    <label class="label">Entity type</label><select name="type">${types.map(t=>`<option>${esc(t)}</option>`).join('')}</select>
    <label class="label">CSV or Excel file</label><input name="file" type="file" accept=".csv,.xlsx" required>
    <label class="label">Source ID column</label><input name="idColumn" type="text" required value="id">
    <label class="label">Source label column</label><input name="labelColumn" type="text" required value="label">
    <label class="label">Field mappings</label><div id="mappings"></div>
    <div class="modal-actions"><button type="button" class="secondary" data-close>Cancel</button><button class="primary">Import</button></div></form>`);
  const form=back.querySelector('form'), target=back.querySelector('#mappings');
  function draw(){target.innerHTML=Object.keys(state.ontology.types[form.type.value]).map(f=>
    `<label class="label">${esc(f)} ← source column</label><input type="text" name="map-${esc(f)}" value="${esc(f)}" required>`).join('')}
  form.type.onchange=draw;draw();
  form.onsubmit=async e=>{
    e.preventDefault();const d=new FormData(form), file=d.get('file');
    if(file.size>5*1024*1024)return toast('File exceeds 5 MiB');
    const format=file.name.toLowerCase().endsWith('.xlsx')?'xlsx':'csv';
    const bytes=new Uint8Array(await file.arrayBuffer());
    let binary='';for(let i=0;i<bytes.length;i+=8192)binary+=String.fromCharCode(...bytes.subarray(i,i+8192));
    const mapping=Object.fromEntries(Object.keys(state.ontology.types[d.get('type')]).map(f=>[f,d.get('map-'+f)]));
    try{
      await post('/imports/tabular',{id:d.get('id'),name:d.get('name'),format,content_base64:btoa(binary),
        entity_type:d.get('type'),id_column:d.get('idColumn'),label_column:d.get('labelColumn'),mapping});
      state.dataset=d.get('id');state.focus=null;state.offset=0;back.remove();await refresh();await render();toast('Dataset imported');
    }catch(err){fail(err)}
  };
}
function draftModal(){
  const back=modal(`<div class="eyebrow">AI-assisted drafting</div><h2>Draft a scenario</h2>
    <p class="sub">Send a business requirement to the configured model. Review the draft before saving.</p>
    <form><label class="label">Requirement</label><textarea name="requirement" minlength="10" maxlength="2000" required></textarea>
    <label class="label">Proposed configuration</label><textarea name="draft" rows="10" placeholder="Generate a draft first"></textarea>
    <div class="modal-actions"><button type="button" class="secondary" id="generate-draft">Generate</button>
    <button class="primary">Save reviewed draft</button></div></form>`);
  const form=back.querySelector('form');
  back.querySelector('#generate-draft').onclick=async e=>{
    e.target.disabled=true;
    try{const result=await post('/scenario-proposals',{requirement:form.requirement.value});
      form.draft.value=JSON.stringify(result,null,2)}
    catch(err){fail(err)}finally{e.target.disabled=false}
  };
  form.onsubmit=async e=>{
    e.preventDefault();try{await post('/scenarios',JSON.parse(form.draft.value));back.remove();await refresh();navigate('scenarios');toast('Scenario saved')}
    catch(err){fail(err)}
  };
}
function ontologyModal() {
  const types=Object.keys(state.ontology.types);
  const back=modal(`<div class="eyebrow">Registry extension</div><h2>Extend ontology</h2>
    <form><label class="label">Definition</label><select name="kind"><option value="type">Entity type</option>
    <option value="relation">Relationship</option></select><div id="ontology-fields"></div>
    <div class="modal-actions"><button type="button" class="secondary" data-close>Cancel</button>
    <button class="primary">Register</button></div></form>`);
  const form=back.querySelector('form'), fields=back.querySelector('#ontology-fields');
  const options=types.map(t=>`<option>${esc(t)}</option>`).join('');
  function draw(){
    fields.innerHTML=form.kind.value==='type'?
      `<label class="label">Type name (PascalCase)</label><input name="name" type="text" required placeholder="RiskEvent">
       <label class="label">Numeric fields, comma-separated</label><input name="numbers" type="text" required placeholder="severity, exposure">
       <label class="label">Text fields, comma-separated</label><input name="strings" type="text" placeholder="region">`:
      `<label class="label">Relationship name</label><input name="name" type="text" required placeholder="affects">
       <label class="label">Source type</label><select name="source">${options}</select>
       <label class="label">Target type</label><select name="target">${options}</select>`;
  }
  form.kind.onchange=draw;draw();
  form.onsubmit=async e=>{
    e.preventDefault();const data=new FormData(form), kind=data.get('kind');
    let body;
    if(kind==='type'){
      const split=x=>(x||'').split(',').map(v=>v.trim()).filter(Boolean);
      body={name:data.get('name'),fields:Object.fromEntries([
        ...split(data.get('numbers')).map(f=>[f,'number']),...split(data.get('strings')).map(f=>[f,'string'])])};
    }else body={name:data.get('name'),source:data.get('source'),target:data.get('target')};
    try{await post('/ontology/'+(kind==='type'?'types':'relations'),body);back.remove();await refresh();await render();toast('Ontology updated')}
    catch(err){fail(err)}
  };
}
function newScenarioModal() {
  const types=Object.entries(state.ontology.types).filter(([t,f])=>Object.values(f).includes('number'));
  const back=modal(`<div class="eyebrow">Scenario configuration</div><h2>New scenario</h2>
    <form><label class="label">Name</label><input type="text" name="name" required maxlength="80">
    <label class="label">Entity type</label><select name="type">${types.map(([t])=>`<option>${esc(t)}</option>`).join('')}</select>
    <div id="numeric-fields"></div><label class="label">Description</label><input type="text" name="description" maxlength="250" required>
    <div class="modal-actions"><button type="button" class="secondary" data-close>Cancel</button><button class="primary">Save scenario</button></div></form>`);
  const form=back.querySelector('form'), target=back.querySelector('#numeric-fields');
  const fields=()=>Object.entries(state.ontology.types[form.type.value]).filter(([,kind])=>kind==='number').map(([f])=>f);
  const draw=()=>{target.innerHTML=`<label class="label">Rule field</label><select name="field">${fields().map(f=>`<option>${esc(f)}</option>`).join('')}</select>
    <label class="label">Operator</label><select name="operator"><option value="gt">Greater than</option><option value="gte">At least</option>
    <option value="lt">Less than</option><option value="eq">Equal to</option></select>
    <label class="label">Threshold</label><input type="text" name="threshold" inputmode="decimal" required>`};
  form.type.onchange=draw;draw();
  form.onsubmit=async e=>{
    e.preventDefault();const d=new FormData(form), threshold=Number(d.get('threshold'));
    if(!Number.isFinite(threshold))return toast('Enter a numeric threshold');
    const body={id:'custom-'+Date.now().toString(36),name:d.get('name'),description:d.get('description'),
      entity_type:d.get('type'),feature_fields:fields().slice(0,12),version:1,
      rules:[{field:d.get('field'),operator:d.get('operator'),threshold,description:d.get('field')+' '+d.get('operator')+' '+threshold}]};
    try{await post('/scenarios',body);back.remove();await refresh();navigate('scenarios');toast('Scenario created')}
    catch(err){fail(err)}
  };
}
function searchModal() {
  const back=modal(`<div class="eyebrow">AI template retrieval</div><h2>Find a scenario</h2>
    <p class="sub">Describe a business problem to rank existing templates.</p>
    <form><label class="label">Business requirement</label><textarea name="text" required minlength="3" maxlength="500"
    placeholder="Find invoices with purchase order differences"></textarea><div class="modal-actions">
    <button class="primary">Search templates</button></div></form><div id="matches" class="stack section-gap"></div>`);
  back.querySelector('form').onsubmit=async e=>{
    e.preventDefault();
    try {
      const results=await post('/scenario-suggestions',{text:new FormData(e.target).get('text')});
      const target=back.querySelector('#matches');
      target.innerHTML=results.map(r=>`<button class="secondary" data-match="${esc(r.id)}">${esc(r.name)} · ${r.similarity.toFixed(2)}</button>`).join('')||'<p class="sub">No matching templates.</p>';
      target.querySelectorAll('[data-match]').forEach(b=>b.onclick=()=>scenarioModal(b.dataset.match));
    } catch(err){fail(err)}
  };
}
function scenarioModal(id) {
  const s=state.scenarios.find(x=>x.id===id)||state.scenarios[0];
  const back=modal(`<div class="eyebrow">Scenario configuration</div><h2>Create from template</h2>
    <form id="scenario-form"><label class="label">Template</label><select name="template">
    ${state.scenarios.map(x=>`<option value="${esc(x.id)}" ${x.id===s.id?'selected':''}>${esc(x.name)}</option>`).join('')}</select>
    <label class="label">Scenario name</label><input type="text" name="name" required maxlength="80" value="${esc(s.name+' custom')}">
    <div id="rule-fields"></div><div class="modal-actions"><button type="button" class="secondary" data-close>Cancel</button>
    <button class="primary">Save scenario</button></div></form>`);
  const form=back.querySelector('form');
  const fields=()=>{
    const base=state.scenarios.find(x=>x.id===form.template.value);
    back.querySelector('#rule-fields').innerHTML=base.rules.map((r,i)=>`<label class="label">${esc(r.description)}</label>
      <input type="text" name="threshold-${i}" required value="${r.threshold}" inputmode="decimal">`).join('');
  };
  form.template.onchange=fields;fields();
  form.onsubmit=async e=>{
    e.preventDefault();const base=state.scenarios.find(x=>x.id===form.template.value), data=new FormData(form);
    const rules=base.rules.map((r,i)=>({...r,threshold:Number(data.get('threshold-'+i)),
      description:r.field+' '+r.operator+' '+data.get('threshold-'+i)}));
    const body={...base,id:'custom-'+Date.now().toString(36),name:data.get('name'),rules,version:1};
    try{await post('/scenarios',body);back.remove();await refresh();navigate('scenarios');toast('Scenario created')}
    catch(err){fail(err)}
  };
}
async function runScenario() {
  const s=scenario();const job=await post('/runs',{scenario_id:s.id,dataset_id:state.dataset});
  toast('Scenario queued');
  for(let i=0;i<120;i++){
    await new Promise(resolve=>setTimeout(resolve,700));
    const r=await api('/runs/'+job.id);
    if(r.status==='completed'){await refresh();await openRun(r.id);toast('Scenario completed');return}
    if(r.status==='failed')throw Error(r.error||'Run failed');
  }
  toast('Run still processing. Check run history.');
}
document.addEventListener('click',async e=>{
  const b=e.target.closest('[data-view],[data-action],[data-type],[data-focus],[data-neighbor],[data-page],[data-open-run],[data-review],[data-clone],[data-select-scenario]');
  if(!b)return;
  try{
    if(b.dataset.view)return navigate(b.dataset.view);
    if(b.dataset.type){state.type=b.dataset.type;state.focus=null;state.offset=0;return navigate('ontology')}
    if(b.dataset.focus){state.focus=b.dataset.focus;return await render()}
    if(b.dataset.neighbor){const g=await api('/datasets/'+state.dataset+'/graph?focus='+encodeURIComponent(b.dataset.neighbor));
      const n=g.nodes.find(x=>x.id===g.focus);state.type=n.type;state.focus=n.id;state.offset=0;return await render()}
    if(b.dataset.page){state.offset=Math.max(0,state.offset+Number(b.dataset.page)*20);state.focus=null;return await render()}
    if(b.dataset.openRun)return await openRun(b.dataset.openRun);
    if(b.dataset.review)return await openRun(b.dataset.run,b.dataset.review);
    if(b.dataset.clone)return scenarioModal(b.dataset.clone);
    if(b.dataset.selectScenario){state.scenario=b.dataset.selectScenario;return navigate('overview')}
    if(b.dataset.action==='explore')return navigate('ontology');
    if(b.dataset.action==='history')return navigate('runs');
    if(b.dataset.action==='bootstrap'){
      b.disabled=true;try{await post('/workspace/bootstrap',{});await refresh();navigate('overview');toast('Sample workspace initialized')}
      finally{b.disabled=false}return;
    }
    if(b.dataset.action==='tabular')return importModal();
    if(b.dataset.action==='draft')return draftModal();
    if(b.dataset.action==='ontology-create')return ontologyModal();
    if(b.dataset.action==='search')return searchModal();
    if(b.dataset.action==='create')return newScenarioModal();
    if(b.dataset.action==='run'){b.disabled=true;try{await runScenario()}finally{b.disabled=false}}
  }catch(err){fail(err)}
});
document.addEventListener('change',async e=>{
  try{
    if(e.target.id==='runner-dataset'){state.dataset=e.target.value;state.focus=null;state.offset=0;await refresh();await render()}
    if(e.target.id==='scenario-select'){state.scenario=e.target.value;await render()}
    if(e.target.id==='type-select'){state.type=e.target.value;state.focus=null;state.offset=0;await render()}
    if(e.target.id==='dataset-select'){state.dataset=e.target.value;state.focus=null;state.offset=0;await refresh();await render()}
    if(e.target.id==='dataset-file'&&e.target.files[0]){
      const data=JSON.parse(await e.target.files[0].text());await post('/datasets',data);
      state.dataset=data.id;state.focus=null;state.offset=0;await refresh();await render();toast('Dataset imported');
    }
  }catch(err){fail(err)}
});
document.addEventListener('keydown',e=>{
  if(e.key==='Escape')document.querySelector('.modal-back')?.remove();
  if((e.key==='Enter'||e.key===' ')&&e.target.matches('.graph-node')){e.preventDefault();e.target.dispatchEvent(new MouseEvent('click',{bubbles:true}))}
});
initAuth().then(refresh).then(render).catch(e=>{main.innerHTML='<div class="empty">Sign in to access your workspace.</div>';fail(e)});
