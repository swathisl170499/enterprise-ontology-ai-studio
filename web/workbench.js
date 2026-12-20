const sample={format:'json',records_path:'$.invoices',entity_type:'Invoice',
  source:JSON.stringify({invoices:[
    {id:'SRC-001',label:'Facilities services',amount:1240,order_variance:0.02,duplicate_count:1},
    {id:'SRC-002',label:'Cloud hosting',amount:8460,order_variance:0.14,duplicate_count:2},
    {id:'SRC-003',label:'Travel services',amount:920,order_variance:0.01,duplicate_count:1}]},null,2),mapping:{}};
const xmlSample={format:'xml',records_path:'Invoice',entity_type:'Invoice',
  source:'<Invoices>\n  <Invoice id="XML-001"><Label>Facilities services</Label><Amount>1240</Amount><OrderVariance>0.02</OrderVariance><DuplicateCount>1</DuplicateCount></Invoice>\n  <Invoice id="XML-002"><Label>Cloud hosting</Label><Amount>8460</Amount><OrderVariance>0.14</OrderVariance><DuplicateCount>2</DuplicateCount></Invoice>\n</Invoices>',
  mapping:{id:'@id',label:'Label',amount:'Amount',order_variance:'OrderVariance',duplicate_count:'DuplicateCount'}};
function initial(){return {...sample,mapping:Object.fromEntries(['id','label','amount','order_variance','duplicate_count'].map(k=>[k,'$.'+k]))}}
let draft=initial(), report=null, published=null, evalResult=null, graphFocus=null, graphDataset=null, evalHistory=[];
const targets=(state,type)=>['id','label',...Object.keys(state.ontology.types[type]||{})];
const opt=(values,current,esc)=>values.map(v=>`<option value="${esc(v)}" ${v===current?'selected':''}>${esc(v)}</option>`).join('');
const action=(id,label,cls='secondary')=>`<button type="button" class="${cls}" id="${id}">${label}</button>`;
const card=(title,sub,body)=>`<section class="card section-gap"><div class="card-head"><div><h2>${title}</h2><p>${sub}</p></div></div>${body}</section>`;
function mappingView({state,esc,head}){
  if(!state.ontology.types[draft.entity_type])draft.entity_type=Object.keys(state.ontology.types)[0];
  return head('Source to ontology','Mapping workbench','Test source paths, inspect coverage and publish validated records.')+
    `<div class="stage-strip"><span>1 · Source</span><span>2 · Mapping</span><span>3 · Validation</span><span>4 · Publish</span></div>
    <div class="detail-grid section-gap"><section class="card"><h2>Source document</h2>
    <div class="stack section-gap"><div class="toolbar">${action('json-example','Load JSON example')}${action('xml-example','Load XML example')}</div>
    <label>Format<select id="source-format">${opt(['json','xml'],draft.format,esc)}</select></label>
    <label>Upload JSON or XML<input id="source-file" type="file" accept=".json,.xml"></label>
    <label>Record path<input id="record-path" value="${esc(draft.records_path)}"></label>
    <p class="sub">JSON: select an array with $.invoices or $ for a root array. XML: use relative element names, such as Invoice.</p>
    <label>Source content<textarea id="source-text" rows="13" spellcheck="false">${esc(draft.source)}</textarea></label></div></section>
    <section class="card"><h2>Target mapping</h2><div class="stack section-gap">
    <label>Ontology type<select id="map-type">${opt(Object.keys(state.ontology.types),draft.entity_type,esc)}</select></label>
    <p class="sub">Field paths are relative to each record. JSON uses $.field. XML uses child names or @attribute.</p>
    <div id="map-fields" class="stack">${fields(state,esc)}</div>
    ${action('suggest-paths','Suggest matching field names')}
    ${state.capabilities.llm_drafting?action('ai-paths','Suggest with AI'):''}
    <label>Import mapping sheet (target, path)<input id="mapping-sheet" type="file" accept=".csv,.xlsx"></label>
    ${action('validate-map','Validate mapping','primary')}</div></section></div>
    <div id="validation-result">${reportView(esc)}</div>
    ${report?.can_publish?`<section class="card section-gap"><h2>Publish dataset</h2><div class="stack section-gap">
      <label>Dataset ID<input id="publish-id" placeholder="invoice-import-001"></label>
      <label>Dataset name<input id="publish-name" placeholder="Invoice import"></label>
      ${action('publish-map','Publish validated dataset','primary')}</div></section>`:''}
    ${published?`<section class="card section-gap"><h2>Published</h2><p>${esc(published)}</p>${action('open-lineage','Inspect lineage','primary')}</section>`:''}`;
}
function fields(state,esc){return targets(state,draft.entity_type).map(k=>`<label>${esc(k)} ← source path<input data-target="${esc(k)}" value="${esc(draft.mapping[k]||'')}" placeholder="${esc(draft.format==='json'?'$.field':'Field')}"></label>`).join('')}
function reportView(esc){
  if(!report)return '';
  return card('Validation results','Checks cover every record. Preview shows up to 20 rows.',
    `<div class="stage-strip"><span>${report.total} total</span><span>${report.valid} valid</span><span>${report.rejected} rejected</span></div>
    <h3 class="section-gap">Source coverage</h3>${Object.entries(report.coverage).map(([k,v])=>`<div class="kv"><span>${esc(k)}</span><b>${v} / ${report.total}</b></div>`).join('')}
    <h3 class="section-gap">Source to target preview</h3><div class="table-scroll"><table><thead><tr><th>Row</th><th>Mapped values</th><th>Issues</th></tr></thead><tbody>
    ${report.samples.map(s=>`<tr><td>${s.row}</td><td><code>${esc(JSON.stringify(s.values))}</code></td><td>${esc(s.issues.join('; ')||'Passed')}</td></tr>`).join('')}</tbody></table></div>
    ${report.errors.length?`<h3>Rejected rows</h3>${report.errors.map(e=>`<p>Row ${e.row} · ${esc(e.issues.join('; '))}</p>`).join('')}`:''}
    <p class="sub">Source fingerprint · ${esc(report.source_sha256)}</p>`);
}
function graphHTML(g,esc){
  const nodes=g.nodes.map(n=>`<button class="graph-chip ${n.id===g.focus?'chosen':''}" data-graph-node="${esc(n.id)}"><small>${esc(n.type)}</small><strong>${esc(n.label)}</strong><small>${esc(n.id)}</small></button>`).join('');
  const edges=g.edges.map(e=>`<div class="graph-edge"><button data-graph-node="${esc(e.source)}" class="row-action">${esc(e.source)}</button><span>— ${esc(e.relation)} →</span><button data-graph-node="${esc(e.target)}" class="row-action">${esc(e.target)}</button></div>`).join('');
  return `<div class="graph-chips">${nodes}</div><div class="section-gap">${edges||'<p class="sub">No recorded relationships for this entity.</p>'}</div>`;
}
async function lineageView({state,api,esc,head}){
  if(!state.datasets.some(d=>d.id===graphDataset)){graphDataset=state.dataset;graphFocus=null}
  let lineage=null;
  try{lineage=await api('/mapping/lineage/'+encodeURIComponent(graphDataset))}catch(e){if(!e.message.includes('No mapping lineage'))throw e}
  const graph=await api('/datasets/'+encodeURIComponent(graphDataset)+'/graph'+(graphFocus?'?focus='+encodeURIComponent(graphFocus):''));
  const entity=graph.nodes.find(n=>n.id===graph.focus);
  return head('Traceability','Lineage graph','Inspect connected records and recorded source mappings.')+
    card('Dataset','Choose a dataset to inspect its lineage.',
      `<select id="graph-dataset">${state.datasets.map(d=>`<option value="${esc(d.id)}" ${d.id===graphDataset?'selected':''}>${esc(d.name)}</option>`).join('')}</select>`)+
    card('Source mapping',lineage?'Published mapping snapshot':'No source mapping snapshot for this dataset.',
      lineage?`<p>Record path <code>${esc(lineage.records_path)}</code> · ${esc(lineage.format)}</p>
      ${Object.entries(lineage.mapping).map(([k,v])=>`<div class="kv"><span>${esc(k)}</span><code>${esc(v)}</code></div>`).join('')}
      <p class="sub">Source fingerprint · ${esc(lineage.source_sha256)}</p>`:'<p class="sub">Publish through the mapping workbench to record source paths.</p>')+
    card('Entity relationships','Select a node to explore its immediate connections.',graphHTML(graph,esc))+
    card('Selected entity','Mapped attributes and source paths where available.',
      entity?`<h3>${esc(entity.label)}</h3>${Object.entries(entity.attributes).map(([k,v])=>`<div class="kv"><span>${esc(k)} ${lineage?.mapping[k]?'← '+esc(lineage.mapping[k]):''}</span><b>${esc(v)}</b></div>`).join('')}`:'');
}
function evaluationView({state,esc,head}){
  const metrics=(m)=>m?`<div class="kv"><span>Precision</span><b>${pct(m.precision)}</b></div>
    <div class="kv"><span>Recall</span><b>${pct(m.recall)}</b></div><div class="kv"><span>False positive rate</span><b>${pct(m.false_positive_rate)}</b></div>
    <div class="kv"><span>TP / FP / TN / FN</span><b>${m.tp} / ${m.fp} / ${m.tn} / ${m.fn}</b></div>`:'<p class="sub">Model unavailable</p>';
  return head('Score validation','Model evaluation','Compare model flags and business rules against independently reviewed labels.')+
    card('Evaluate a scenario','Provide true for confirmed anomalies and false for reviewed normal records.',
      `<div class="stack"><label>Dataset<select id="eval-dataset">${opt(state.datasets.map(d=>d.id),state.dataset,esc)}</select></label>
      <label>Scenario<select id="eval-scenario">${opt(state.scenarios.map(s=>s.id),state.scenario,esc)}</select></label>
      <label>Label source<input id="label-source" value="Synthetic injected invoice labels"></label>
      ${action('load-labels','Load synthetic invoice labels')}
      <label>Labels JSON<textarea id="eval-labels" rows="6" placeholder='{"INV-0001":true,"INV-0002":false}'></textarea></label>
      ${action('run-eval','Evaluate scores','primary')}</div><p class="sub">Synthetic labels are a demonstration only. Use independent reviewed labels for real performance estimates.</p>`)+
    `<div id="eval-output">${evalResult?card('Evaluation result',esc(evalResult.model_version),
      `<p>${esc(evalResult.warning)}</p><p>Label coverage · ${pct(evalResult.coverage)} (${evalResult.label_count}/${evalResult.population})</p>
      <div class="detail-grid section-gap"><div><h3>Model</h3>${metrics(evalResult.model)}<div class="kv"><span>Average precision</span><b>${pct(evalResult.average_precision)}</b></div></div>
      <div><h3>Business rules</h3>${metrics(evalResult.rules)}</div></div>`):''}</div>`+
    card('Evaluation history','Saved evaluation records',evalHistory.map(e=>`<div class="kv"><span>${esc(e.scenario_id)} · ${esc(e.label_source)}</span><span>${e.label_count} labels</span></div>`).join('')||'<p class="sub">No evaluations yet.</p>');
}
function pct(v){return v==null?'Unavailable':(v*100).toFixed(1)+'%'}
async function pipelineView({state,api,esc,head,stat}){
  const p=await api('/pipeline/'+encodeURIComponent(state.dataset));
  const stages=[['Source mapping',p.mapping?'Published':'No mapping snapshot'],
    ['Validation',p.mapping?'Passed at publish':'Dataset imported or seeded'],
    ['Ontology graph',p.entities+' entities · '+p.relations+' relationships'],
    ['Scoring',p.latest_run?p.latest_run.status:'Not run'],
    ['Review',p.review_events+' review events']];
  return head('Operational visibility','Processing dashboard','Trace the selected dataset from mapping to review.')+
    card('Dataset','Select a dataset to inspect its processing status.',
      `<select id="pipeline-dataset">${state.datasets.map(d=>`<option value="${esc(d.id)}" ${d.id===state.dataset?'selected':''}>${esc(d.name)}</option>`).join('')}</select>`)+
    `<div class="stats section-gap">${stat('Entities',p.entities,'Published records','database')}
    ${stat('Relationships',p.relations,'Graph edges','graph','teal')}
    ${stat('Scanned',p.scanned??'—','Latest run','check')}
    ${stat('Findings',p.findings??'—','Latest run','alert','amber')}</div>`+
    card('Processing stages','Status for this dataset',
      stages.map(([name,status])=>`<div class="kv"><strong>${esc(name)}</strong><span>${esc(status)}</span></div>`).join('')+
      `<div class="toolbar section-gap">${action('pipeline-map','Open mapping workbench')}
      ${action('pipeline-graph','Open lineage graph')}${p.latest_run?`<button class="secondary" data-open-run="${esc(p.latest_run.id)}">Inspect latest run</button>`:''}</div>`)+
    (p.model_version?card('Scoring version','Model used for the latest completed run.',`<p>${esc(p.model_version)}</p>`):'');
}
function checksView({esc,head}){
  return head('Verification','Acceptance tests','Run deterministic fixtures against mapping validation and business rules.')+
    card('Test suite','Checks use synthetic fixtures and do not certify real-world model accuracy.',
      action('run-checks','Run acceptance tests','primary')+'<div id="check-result" class="section-gap"></div>');
}
function bind(view,c){
  const {state,api,post,esc,toast,fail,refresh,navigate,render}=c;
  const el=id=>document.getElementById(id);
  const on=(id,fn)=>{if(el(id))el(id).onclick=async()=>{try{await fn()}catch(e){fail(e)}}};
  const rerender=()=>render();
  if(view==='pipeline'){
    el('pipeline-dataset').onchange=async e=>{state.dataset=e.target.value;state.focus=null;try{await refresh();await rerender()}catch(err){fail(err)}};
    on('pipeline-map',()=>navigate('mapping'));
    on('pipeline-graph',()=>{graphDataset=state.dataset;graphFocus=null;navigate('lineage')});
    on('pipeline-run',()=>navigate('runs'));
  }
  if(view==='mapping'){
    const invalidate=()=>{report=null;published=null;
      for(const id of ['validation-result','publish-map']){const n=el(id);if(n){if(id==='publish-map')n.closest('section')?.remove();else n.innerHTML=''}}};
    el('source-text').oninput=e=>{draft.source=e.target.value;invalidate()};
    el('record-path').oninput=e=>{draft.records_path=e.target.value;invalidate()};
    el('source-format').onchange=e=>{draft.format=e.target.value;draft.records_path=draft.format==='json'?'$':'.';draft.mapping={};report=null;published=null;rerender()};
    el('map-type').onchange=e=>{draft.entity_type=e.target.value;draft.mapping={};report=null;published=null;rerender()};
    el('map-fields').oninput=e=>{if(e.target.dataset.target){draft.mapping[e.target.dataset.target]=e.target.value;invalidate()}};
    el('source-file').onchange=async e=>{try{
      const f=e.target.files[0];if(!f)return;if(f.size>2_000_000)throw Error('Source exceeds 2 MB');
      draft.source=await f.text();draft.format=f.name.toLowerCase().endsWith('.xml')?'xml':'json';report=null;published=null;await rerender();
    }catch(err){fail(err)}};
    on('json-example',async()=>{draft=initial();report=null;published=null;await rerender()});
    on('xml-example',async()=>{draft={...xmlSample,mapping:{...xmlSample.mapping}};report=null;published=null;await rerender()});
    on('suggest-paths',async()=>{
      const candidates=await post('/mapping/suggestions',draft);
      for(const [k,paths] of Object.entries(candidates))if(paths.length===1)draft.mapping[k]=paths[0];
      report=null;published=null;await rerender();toast('Matching names suggested. Review each path.');
    });
    on('ai-paths',async()=>{
      const proposed=await post('/mapping/ai-suggestions',draft);
      if(!confirm('Apply these proposed paths for review?\n'+JSON.stringify(proposed,null,2)))return;
      Object.assign(draft.mapping,proposed);report=null;published=null;await rerender();
      toast('AI suggestions applied. Validate before publishing.');
    });
    el('mapping-sheet').onchange=async e=>{try{
      const f=e.target.files[0];if(!f)return;if(f.size>5*1024*1024)throw Error('Sheet exceeds 5 MiB');
      const bytes=new Uint8Array(await f.arrayBuffer());let s='';
      for(let i=0;i<bytes.length;i+=8192)s+=String.fromCharCode(...bytes.subarray(i,i+8192));
      const result=await post('/mapping/sheet',{format:f.name.toLowerCase().endsWith('.xlsx')?'xlsx':'csv',content_base64:btoa(s)});
      for(const k of targets(state,draft.entity_type))if(result[k])draft.mapping[k]=result[k];
      report=null;published=null;await rerender();toast('Mapping sheet imported');
    }catch(err){fail(err)}};
    on('validate-map',async()=>{report=await post('/mapping/preview',draft);published=null;await rerender()});
    on('publish-map',async()=>{
      const id=el('publish-id').value.trim(),name=el('publish-name').value.trim();
      if(!id||!name)throw Error('Enter a dataset ID and name');
      const r=await post('/mapping/publish',{spec:draft,dataset_id:id,name});
      published=r.id;graphDataset=r.id;graphFocus=null;state.dataset=r.id;state.focus=null;await refresh();await rerender();toast('Dataset published');
    });
    on('open-lineage',()=>navigate('lineage'));
  }
  if(view==='lineage'){
    el('graph-dataset').onchange=e=>{graphDataset=e.target.value;graphFocus=null;rerender().catch(fail)};
    document.querySelectorAll('[data-graph-node]').forEach(b=>b.onclick=()=>{graphFocus=b.dataset.graphNode;rerender().catch(fail)});
  }
  if(view==='evaluation'){
    on('load-labels',()=>{
      el('eval-dataset').value='marsh-synthetic';el('eval-scenario').value='invoice-control';
      el('label-source').value='Synthetic injected invoice labels';
      el('eval-labels').value=JSON.stringify(Object.fromEntries(Array.from({length:180},(_,i)=>['INV-'+String(i+1).padStart(4,'0'),i%23===0])),null,2);
    });
    on('run-eval',async()=>{
      evalResult=await post('/model-evaluations',{dataset_id:el('eval-dataset').value,scenario_id:el('eval-scenario').value,
        label_source:el('label-source').value,labels:JSON.parse(el('eval-labels').value)});
      evalHistory=await api('/model-evaluations');await rerender();toast('Evaluation saved');
    });
  }
  if(view==='checks')on('run-checks',async()=>{
    const r=await post('/acceptance-checks',{});
    el('check-result').innerHTML=`<h3>${r.passed} / ${r.total} passed</h3>`+
      r.checks.map(x=>`<div class="kv"><span>${esc(x.name)}</span><b>${x.passed?'PASS':'FAIL'}</b></div>`).join('');
  });
}
export const workbench={views:['pipeline','mapping','lineage','evaluation','checks'],
  async render(view,c){
    if(view==='pipeline')return pipelineView(c);
    if(view==='mapping')return mappingView(c);
    if(view==='lineage')return lineageView(c);
    if(view==='evaluation'){evalHistory=await c.api('/model-evaluations');return evaluationView(c)}
    return checksView(c);
  },bind};
