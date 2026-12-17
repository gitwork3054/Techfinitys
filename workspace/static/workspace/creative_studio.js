/* Techfinitys Creative Studio: one compact workspace, no additional sidebar panels. */
(function(){
'use strict';
const API='/api/creative-studio/';
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const token=()=>decodeURIComponent((document.cookie.split('; ').find(x=>x.startsWith('csrftoken='))||'').split('=').slice(1).join('='));
const isManager=()=>['admin','manager'].includes(window.state?.ctx?.role)||
  (window.state?.ctx?.role==='employee'&&(/social media manager/i.test(window.state.ctx.jobTitle||'')||
  (window.state.ctx.permissions||[]).includes('assign_creative_tasks')));
let focusProject='',months=[];
async function api(data=null,query=''){
 const r=await fetch(API+query,{credentials:'same-origin',cache:'no-store',...(data?{method:'POST',headers:{'Content-Type':'application/json','X-CSRFToken':token()},body:JSON.stringify(data)}:{})});
 const x=await r.json().catch(()=>({error:'Could not load Creative Studio'}));
 if(!r.ok)throw Error(x.error||'Something went wrong');
 return x;
}
function msg(text,bad=false,where='tfStudioMessage'){
 const n=document.getElementById(where);if(n){n.textContent=text;n.classList.toggle('error',bad)}
}
function button(label,action,extra=''){return '<button type="button" class="tf-studio-btn '+extra+'" onclick="'+action.replaceAll('"','&quot;')+'">'+esc(label)+'</button>'}
function modal(title,content){
 window.openModal('<div class="tf-studio-shell"><div class="tf-studio-heading"><span class="tf-overline">TECHFINITYS / CREATIVE STUDIO</span><h2>'+esc(title)+'</h2><p>Focused tools for content delivery. Your existing tasks stay in one place.</p></div><p class="tf-studio-message" id="tfStudioMessage" role="status"></p>'+content+'</div>');
}
function options(rows,selected){
 return rows.map(([id,name])=>'<option value="'+esc(id)+'"'+(String(id)===String(selected)?' selected':'')+'>'+esc(name)+'</option>').join('');
}
async function open(){
 if(!isManager())return;
 modal('Creative Studio','<p class="tf-studio-muted">Loading packages and team capacity…</p>');
 try{
  const d=await api();
  const projects=window.state?.projects||[];
  const people=d.workload||[];
  if(!projects.length){document.querySelector('.tf-studio-shell').insertAdjacentHTML('beforeend','<p>No projects are available yet.</p>');return}
  const first=projects[0];
  const plan=d.plans.find(x=>x.projectId===first.id);
  const members=window.state?.members||[];
  const filtered=r=>members.filter(x=>x.role===r).map(x=>[x.id,x.name]);
  document.querySelector('.tf-studio-shell').innerHTML=
   '<div class="tf-studio-heading"><span class="tf-overline">CREATIVE STUDIO</span><h2>Content operations</h2><p>Recurring packages, balanced assignments and brief drafting.</p></div>'+
   '<div class="tf-studio-tabs"><button type="button" class="active" data-studiotab="packages">Monthly packages</button><button type="button" data-studiotab="team">Team capacity</button><button type="button" data-studiotab="brief">Brief assistant</button></div>'+
   '<p class="tf-studio-message" id="tfStudioMessage" role="status"></p>'+
   '<section class="tf-studio-panel" data-studiopanel="packages"><form id="tfStudioPackageForm" class="tf-studio-form">'+
    '<label>Project<select name="projectId" id="tfStudioProject">'+options(projects.map(x=>[x.id,x.clientName+' · '+x.title]),first.id)+'</select></label>'+
    '<div class="tf-studio-pair"><label>Posts per month<input name="posts" type="number" min="0" max="80" value="'+(plan?.posts??8)+'" required></label><label>Reels per month<input name="reels" type="number" min="0" max="80" value="'+(plan?.reels??6)+'" required></label></div>'+
    '<div class="tf-studio-pair"><label>Graphic Designer<select name="designerId"><option value="">Select designer</option>'+options(filtered('graphic_designer'),plan?.designerId)+'</select></label><label>Video Editor<select name="editorId"><option value="">Select editor</option>'+options(filtered('video_editor'),plan?.editorId)+'</select></label></div>'+
    '<label class="tf-studio-toggle"><input type="checkbox" name="enabled" '+(plan?.enabled===false?'':'checked')+'> Enable this monthly package</label>'+
    '<div class="tf-studio-actions"><button type="submit" class="primary">Save package</button><label class="tf-studio-month-label">Generate month <input id="tfStudioMonth" type="month" value="'+new Date().toISOString().slice(0,7)+'"></label>'+button('Create monthly tasks','TFCreativeStudio.generate()')+'</div>'+
    '<p class="tf-studio-hint">Monthly tasks are duplicate-safe. Enable a scheduled generator for unattended creation; until then use Create monthly tasks. Package changes affect future months.</p>'+
   '</form></section>'+
   '<section class="tf-studio-panel" data-studiopanel="team" hidden><div class="tf-studio-workload">'+
    people.map(x=>'<div class="tf-studio-person"><span><strong>'+esc(x.name)+'</strong><small>'+esc(x.role==='video_editor'?'Video Editor':'Graphic Designer')+'</small></span><b>'+x.openTasks+' open</b></div>').join('')+
    '</div><p class="tf-studio-hint">Lower open-task counts suggest more capacity. Check deadlines and skill fit before assigning.</p></section>'+
   '<section class="tf-studio-panel" data-studiopanel="brief" hidden><form id="tfStudioBriefForm" class="tf-studio-form">'+
    '<div class="tf-studio-pair"><label>Content type<select name="kind"><option value="post">Post</option><option value="reel">Reel</option></select></label><label>Objective<input name="objective" value="Brand awareness" maxlength="160"></label></div>'+
    '<label>Topic<input name="topic" placeholder="e.g. Why businesses need a mobile app" maxlength="150" required></label>'+
    '<button type="submit" class="primary">Generate editable brief</button><textarea id="tfStudioDraft" rows="9" placeholder="Draft brief will appear here…" aria-label="Draft creative brief"></textarea>'+
    button('Copy brief','TFCreativeStudio.copyBrief()')+button('Assign task from brief','TFCreativeStudio.useBrief()','primary')+'<p class="tf-studio-hint">'+(d.aiEnabled?'AI generation is enabled. Review every claim before using it.':'AI key not configured: the assistant will create a structured template, not AI-generated content.')+'</p></form></section>';
  const tabs=[...document.querySelectorAll('[data-studiotab]')];
  tabs.forEach(t=>t.onclick=()=>{tabs.forEach(x=>x.classList.toggle('active',x===t));document.querySelectorAll('[data-studiopanel]').forEach(x=>x.hidden=x.dataset.studiopanel!==t.dataset.studiotab)});
  const f=document.getElementById('tfStudioPackageForm');
  f.onsubmit=async e=>{e.preventDefault();try{
   const o=Object.fromEntries(new FormData(f));o.action='save_plan';o.enabled=f.elements.enabled.checked;
   await api(o);focusProject=o.projectId;msg('Monthly package saved. Generate a month to create its tasks.');
  }catch(err){msg(err.message,true)}};
  f.elements.projectId.onchange=e=>{
   const selected=d.plans.find(x=>x.projectId===e.target.value)||{};
   for(const k of ['posts','reels','designerId','editorId'])if(f.elements[k])f.elements[k].value=selected[k]??(k==='posts'?8:k==='reels'?6:'');
   f.elements.enabled.checked=selected.enabled!==false;
  };
  document.getElementById('tfStudioBriefForm').onsubmit=async e=>{
   e.preventDefault();const f=e.target,btn=f.querySelector('[type=submit]');btn.disabled=true;
   try{
    const data=await api({...Object.fromEntries(new FormData(f)),action:'brief'});
    document.getElementById('tfStudioDraft').value=
     'TITLE\n'+data.title+'\n\nBRIEF\n'+data.brief+'\n\nVISUAL DIRECTION\n'+data.visualDirection+
     '\n\nCAPTION DIRECTION\n'+data.caption+'\n\nCHECKLIST\n'+(data.checklist||[]).map(x=>'• '+x).join('\n');
    msg(data.mode==='ai'?'AI draft created; review it before assignment.':'Structured template ready. Set OPENAI_API_KEY for AI drafting.');
   }catch(ex){msg(ex.message,true)}finally{btn.disabled=false}
  };
  focusProject=first.id;
 }catch(e){msg(e.message,true)}
}
async function openClient(){
 modal('Creative approvals','<p class="tf-studio-muted">Loading creatives submitted for your review…</p>');
 try{
  const d=await api(null,'?mode=client_reviews');
  const shell=document.querySelector('.tf-studio-shell');
  const content=(d.reviews||[]).map(r=>{
    const files=(r.references||[]).map(ref=>{
      const name=esc(ref.label);
      const isImage=ref.type==='file'&&/\.(png|jpe?g|webp)$/i.test(ref.label||'');
      const isVideo=ref.type==='file'&&/\.(mp4|mov)$/i.test(ref.label||'');
      const url=esc(ref.url);
      if(isImage)return '<a href="'+url+'" target="_blank" rel="noopener noreferrer"><img class="tf-studio-client-thumb" src="'+url+'" alt="'+name+'" loading="lazy"></a>';
      if(isVideo)return '<video class="tf-studio-client-video" controls preload="metadata" src="'+url+'"></video>';
      return '<a class="tf-studio-filelink" href="'+url+'" target="_blank" rel="noopener noreferrer">'+name+' ↗</a>';
    }).join('');
    return '<div class="tf-studio-client-review"><strong>'+esc(r.title)+'</strong><small>'+esc(r.project)+(r.note?' · '+esc(r.note):'')+'</small>'+
      '<div class="tf-studio-client-assets">'+(files||'<span class="tf-studio-muted">No reference files uploaded yet.</span>')+'</div>'+
      '<div class="tf-studio-actions">'+button('Approve','TFCreativeStudio.clientDecision('+JSON.stringify(r.taskId)+',"client_approve")','primary')+
      button('Request changes','TFCreativeStudio.clientDecision('+JSON.stringify(r.taskId)+',"client_revision")')+'</div></div>';
  }).join('');
  shell.innerHTML='<div class="tf-studio-heading"><span class="tf-overline">CLIENT / CREATIVE REVIEW</span><h2>Awaiting your approval</h2><p>Review submitted content and request clear changes when needed.</p></div>'+
    '<p class="tf-studio-message" id="tfStudioMessage"></p>'+
    '<div class="tf-studio-workload">'+(content||'<p class="tf-studio-muted">No creatives are waiting for your approval.</p>')+'</div>';
 }catch(e){msg(e.message,true)}
}
async function clientDecision(taskId,action){
 let note=action==='client_revision'?prompt('What changes would you like?'):'';
 if(note===null)return;
 try{await api({taskId,action,note});await openClient()}
 catch(e){msg(e.message,true)}
}
async function generate(){
 const f=document.getElementById('tfStudioPackageForm');if(!f)return;
 const projectId=f.elements.projectId.value,month=document.getElementById('tfStudioMonth')?.value;
 if(!month)return msg('Choose a month first.',true);
 if(!confirm('Create this month’s tasks? This creates them only once per project and month.'))return;
 try{const d=await api({action:'generate_month',projectId,month});msg(d.alreadyGenerated?'This month was already generated. No duplicates created.':d.created+' tasks added to the project. Refresh Tasks to see them.');}
 catch(e){msg(e.message,true)}
}
function copyBrief(){const text=document.getElementById('tfStudioDraft')?.value||'';if(text)navigator.clipboard?.writeText(text).then(()=>msg('Brief copied.'))}
function useBrief(){
 const text=document.getElementById('tfStudioDraft')?.value||'';
 if(!text.trim())return msg('Create a brief first.',true);
 if(!window.TFPlus?.creativeTaskModal)return msg('Task assignment is unavailable.',true);
 window.TFPlus.creativeTaskModal();
 const area=document.querySelector('#tfModalForm textarea[name="description"]');
 if(area){area.value=text.slice(0,4000);area.focus()}
}
function approvalBadge(v){return ({draft:'Draft',manager_review:'Manager review',revision:'Revision requested',client_review:'Client review',approved:'Approved'})[v]||'Draft'}
async function renderTask(taskId){
 const host=document.getElementById('tfCreativeTaskArea');if(!host||host.dataset.taskId!==taskId)return;
 try{
  const data=await api(null,'?mode=task&taskId='+encodeURIComponent(taskId));
  const a=data.approval,feedback=data.feedback||[];
  const task=window.state?.tasks.find(x=>x.id===taskId);
  const refs=window.TFPlus?.getCreativeReferences?.()||[];
  const actions=[];
  if(data.canSubmit&&['draft','revision'].includes(a.stage))actions.push(button('Submit for review','TFCreativeStudio.change('+JSON.stringify(taskId)+',"submit")','primary'));
  if(data.canManage&&a.stage==='manager_review'){
    actions.push(button('Approve','TFCreativeStudio.change('+JSON.stringify(taskId)+',"approve")','primary'));
    actions.push(button('Request revision','TFCreativeStudio.change('+JSON.stringify(taskId)+',"request_revision")'));
    actions.push(button('Request client approval','TFCreativeStudio.change('+JSON.stringify(taskId)+',"send_client")'));
  }
  if(data.canClientReview&&a.stage==='client_review'){
    actions.push(button('Approve','TFCreativeStudio.change('+JSON.stringify(taskId)+',"client_approve")','primary'));
    actions.push(button('Request revision','TFCreativeStudio.change('+JSON.stringify(taskId)+',"client_revision")'));
  }
  host.innerHTML='<div class="tf-studio-review-head"><strong>Approval · '+esc(approvalBadge(a.stage))+'</strong><small>'+a.revisions+' revisions</small></div>'+
    (a.note?'<p class="tf-studio-hint">'+esc(a.note)+'</p>':'')+
    '<div class="tf-studio-actions">'+actions.join('')+'</div>'+
    '<hr class="tf-studio-divider"><h4>Visual feedback</h4><p class="tf-studio-hint">Choose an uploaded reference, click the image to pin a point, or enter a video timestamp.</p>'+
    '<form id="tfStudioFeedback" class="tf-studio-form"><label>Reference<select name="referenceId" id="tfStudioReference"><option value="">General feedback</option>'+
    refs.map(x=>'<option value="'+esc(x.id)+'">'+esc(x.label)+'</option>').join('')+'</select></label>'+
    '<div id="tfStudioPreview" class="tf-studio-image-wrap"></div>'+
    '<div class="tf-studio-pair"><label>Pin X (%)<input type="number" min="0" max="100" step=".1" name="x" placeholder="Optional"></label><label>Pin Y (%)<input type="number" min="0" max="100" step=".1" name="y" placeholder="Optional"></label></div>'+
    '<label>Video time (seconds)<input type="number" min="0" max="72000" name="videoSecond" placeholder="Optional"></label>'+
    '<label>Comment<textarea name="body" rows="3" maxlength="1500" required placeholder="Describe the change clearly…"></textarea></label>'+
    '<button type="submit" class="primary">Post feedback</button></form>'+
    '<div class="tf-studio-feedback-list">'+(feedback.length?feedback.map(x=>'<div class="tf-studio-feedback-item"><strong>'+esc(x.author)+'</strong><small>'+esc(x.referenceId?'On reference':'General')+(x.videoSecond!=null?' · '+x.videoSecond+'s':'')+(x.x!=null?' · ('+x.x+'%, '+x.y+'%)':'')+'</small><p>'+esc(x.body)+'</p></div>').join(''):'<p class="tf-studio-muted">No feedback yet.</p>')+'</div>'+
    '<p class="tf-studio-message" id="tfStudioTaskMessage" role="status"></p>';
  const select=document.getElementById('tfStudioReference'),preview=document.getElementById('tfStudioPreview'),form=document.getElementById('tfStudioFeedback');
  select.onchange=()=>{
   const ref=refs.find(x=>x.id===select.value);
   preview.replaceChildren();
   if(!ref||ref.type!=='file')return;
   if(/\.(mp4|mov)(\?|$)/i.test(ref.label||'')){
     const video=document.createElement('video');video.src=ref.downloadUrl+'?preview=1';
     video.controls=true;video.preload='metadata';video.className='tf-studio-video';
     preview.append(video);
     const time=document.createElement('button');time.type='button';time.className='tf-studio-btn';
     time.textContent='Use current video time';
     time.onclick=()=>{form.elements.videoSecond.value=Math.round(video.currentTime||0)};
     preview.append(time);
     return;
   }
   if(!/\.(png|jpe?g|webp)(\?|$)/i.test(ref.label||''))return;
   const img=document.createElement('img');img.src=ref.downloadUrl+'?preview=1';img.alt=ref.label;img.title='Click to pin feedback';preview.append(img);
   img.onclick=e=>{
    const b=img.getBoundingClientRect();
    form.elements.x.value=(((e.clientX-b.left)/b.width)*100).toFixed(1);
    form.elements.y.value=(((e.clientY-b.top)/b.height)*100).toFixed(1);
    let mark=preview.querySelector('.tf-studio-pin');
    if(!mark){mark=document.createElement('i');mark.className='tf-studio-pin';preview.append(mark)}
    mark.style.left=form.elements.x.value+'%';mark.style.top=form.elements.y.value+'%';
   };
  };
  form.onsubmit=async e=>{
   e.preventDefault();const data=Object.fromEntries(new FormData(form));
   try{await api({...data,action:'feedback',taskId});await renderTask(taskId)}catch(e){msg(e.message,true,'tfStudioTaskMessage')}
  };
 }catch(e){host.textContent=e.message}
}
async function change(taskId,action){
 const note=['request_revision','client_revision'].includes(action)?prompt('What should be changed?'): '';
 if(note===null)return;
 try{await api({action,taskId,note});await renderTask(taskId)}
 catch(e){msg(e.message,true,'tfStudioTaskMessage')}
}
window.TFCreativeStudio={open,openClient,clientDecision,generate,copyBrief,useBrief,renderTask,change};
})();