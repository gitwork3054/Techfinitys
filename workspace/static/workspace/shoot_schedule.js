/* Minimal shoot planning UI for social managers and assigned video editors. */
(function(){
'use strict';
const url='/api/shoot-schedule/';
const esc=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;','\'':'&#39;'}[c]));
const csrf=()=>decodeURIComponent((document.cookie.split('; ').find(p=>p.startsWith('csrftoken='))||'').split('=').slice(1).join('='));
const manager=()=>['admin','manager'].includes(window.state?.ctx?.role)||(window.state?.ctx?.role==='employee'&&(/social media manager/i.test(window.state.ctx.jobTitle||'')||(window.state.ctx.permissions||[]).includes('assign_creative_tasks')));
const editor=()=>window.state?.ctx?.role==='video_editor';
const fmt=stamp=>stamp?new Date(stamp).toLocaleString('en-IN',{day:'2-digit',month:'short',year:'numeric',hour:'numeric',minute:'2-digit'}):'—';
const local=stamp=>{
 if(!stamp)return'';
 const d=new Date(stamp);
 if(Number.isNaN(d.getTime()))return'';
 const pad=n=>String(n).padStart(2,'0');
 return d.getFullYear()+'-'+pad(d.getMonth()+1)+'-'+pad(d.getDate())+'T'+pad(d.getHours())+':'+pad(d.getMinutes());
};
const options=(arr,selected)=>arr.map(([id,name])=>'<option value="'+esc(id)+'"'+(String(id)===String(selected)?' selected':'')+'>'+esc(name)+'</option>').join('');
async function request(payload){
 const response=await fetch(url,{cache:'no-store',credentials:'same-origin',...(payload?{method:'POST',headers:{'Content-Type':'application/json','X-CSRFToken':csrf()},body:JSON.stringify(payload)}:{})});
 const data=await response.json().catch(()=>({error:'Unable to load shoot schedule'}));
 if(!response.ok)throw Error(data.error||'Could not save the shoot');
 return data;
}
function shell(title,sub,inner){
 if(!window.openModal)return;
 window.openModal('<section class="tf-shoot-shell"><div class="tf-shoot-intro"><span class="tf-overline">TECHFINITYS / SHOOT PLANNER</span><h2>'+esc(title)+'</h2><p>'+esc(sub)+'</p></div><p class="tf-shoot-feedback" id="tfShootFeedback" role="status"></p>'+inner+'</section>');
}
function notice(msg,bad=false){const n=document.getElementById('tfShootFeedback');if(n){n.textContent=msg;n.classList.toggle('error',bad)}}
let cached=[];
async function open(){
 if(!manager()&&!editor())return;
 shell(editor()?'My shoots':'Shoot schedule',editor()?'Your assigned shoots, location and briefing details.':'Manage upcoming shoots and editor assignments in one place.','<p class="tf-shoot-muted">Loading schedule…</p>');
 try{
  const result=await request();
  cached=result.shoots||[];
  const visible=cached.slice().sort((a,b)=>new Date(a.startAt)-new Date(b.startAt));
  const next=visible.filter(s=>s.status==='scheduled'&&new Date(s.endAt)>=new Date());
  const past=visible.filter(s=>!next.includes(s));
  const button=manager()?'<button type="button" class="tf-shoot-primary" onclick="TFShoots.form()">＋ Schedule shoot</button>':'';
  const item=s=>'<article class="tf-shoot-card"><div class="tf-shoot-meta"><span class="tf-shoot-chip '+(s.status==='cancelled'?'muted':'')+'">'+esc(s.status)+'</span><small>'+esc(s.clientName)+' · '+esc(s.projectName)+'</small></div>'+
   '<h3>'+esc(s.title.replace(/^Shoot · /,''))+'</h3>'+
   '<div class="tf-shoot-points"><span>📅 '+esc(fmt(s.startAt))+' – '+esc(fmt(s.endAt))+'</span><span>📍 '+esc(s.location)+'</span><span>🎬 '+esc(s.editorName)+'</span></div>'+
   (s.contact?'<p><strong>Contact:</strong> '+esc(s.contact)+'</p>':'')+
   (s.requirements?'<p class="tf-shoot-brief">'+esc(s.requirements)+'</p>':'')+
   '<div class="tf-shoot-actions"><button type="button" onclick="TFShoots.openTask('+JSON.stringify(s.taskId).replaceAll('"','&quot;')+')">Open task</button>'+
   (manager()&&s.status!=='cancelled'?'<button type="button" onclick="TFShoots.form('+JSON.stringify(s.id).replaceAll('"','&quot;')+')">Reschedule</button><button type="button" class="tf-shoot-cancel" onclick="TFShoots.cancel('+JSON.stringify(s.id).replaceAll('"','&quot;')+')">Cancel shoot</button>':'')+
   '</div></article>';
  shell(editor()?'My shoots':'Shoot schedule',
    editor()?'Your video shoots are visible here and on your Calendar.':'Choose an editor, assign shoot timings and prevent overlapping bookings.',
    '<div class="tf-shoot-head">'+button+'<span>'+next.length+' upcoming shoot'+(next.length===1?'':'s')+'</span></div>'+
    '<div class="tf-shoot-list">'+(next.length?next.map(item).join(''):'<p class="tf-shoot-empty">No upcoming shoots scheduled.</p>')+
    (past.length?'<details class="tf-shoot-history"><summary>Past & cancelled shoots ('+past.length+')</summary>'+past.map(item).join('')+'</details>':'')+'</div>');
 }catch(error){notice(error.message,true)}
}
function form(id=''){
 if(!manager())return;
 const booking=cached.find(x=>x.id===id);
 const projects=(window.state?.projects||[]).filter(p=>manager()&&(['admin','manager'].includes(window.state.ctx.role)||(window.state.ctx.clientIds||[]).includes(p.clientId)));
 const people=(window.state?.members||[]).filter(m=>m.role==='video_editor'&&m.active!==false);
 if(!projects.length||!people.length){return shell('Schedule shoot','Set up projects and video editor accounts first.','<p class="tf-shoot-empty">A project and at least one active Video Editor account are required.</p>')}
 const now=new Date();now.setMinutes(now.getMinutes()+60);
 const initial=local(now),finish=new Date(now.getTime()+2*3600000);
 const projectOpts=options(projects.map(x=>[x.id,x.clientName+' · '+x.title]),booking?.projectId);
 const editorOpts=options(people.map(x=>[x.id,x.name||x.user]),booking?.editorId);
 shell(booking?'Reschedule shoot':'Schedule a shoot','A task and calendar booking will be created for the chosen editor.',
  '<form id="tfShootForm" class="tf-shoot-form"><label>Client project<select name="projectId" required '+(booking?'disabled':'')+'>'+projectOpts+'</select></label>'+
  '<label>Shoot title<input name="title" maxlength="210" required placeholder="e.g. Restaurant product shoot" value="'+esc((booking?.title||'').replace(/^Shoot · /,''))+'"></label>'+
  '<label>Assign Video Editor<select name="editorId" required>'+editorOpts+'</select></label>'+
  '<div class="tf-shoot-pair"><label>Start date & time<input type="datetime-local" name="startAt" required value="'+esc(local(booking?.startAt)||initial)+'"></label>'+
  '<label>End date & time<input type="datetime-local" name="endAt" required value="'+esc(local(booking?.endAt)||local(finish))+'"></label></div>'+
  '<label>Shoot location<input name="location" maxlength="350" placeholder="Studio, client office, venue or address" required value="'+esc(booking?.location||'')+'"></label>'+
  '<label>On-site contact (optional)<input name="contact" maxlength="180" placeholder="Name and phone number" value="'+esc(booking?.contact||'')+'"></label>'+
  '<label>Brief and shot list<textarea name="requirements" rows="4" maxlength="4000" placeholder="Shots needed, equipment, client instructions and references">'+esc(booking?.requirements||'')+'</textarea></label>'+
  '<p class="tf-shoot-hint">The editor sees this in My Shoots, My Tasks and Calendar. Overlapping bookings for the same editor are blocked.</p>'+
  '<div class="tf-shoot-form-actions"><button type="button" onclick="TFShoots.open()">Back</button><button type="submit" class="tf-shoot-primary">'+(booking?'Save changes':'Assign & schedule')+'</button></div></form>');
 const f=document.getElementById('tfShootForm');
 if(!f)return;
 f.onsubmit=async e=>{
  e.preventDefault();const submit=f.querySelector('[type=submit]');submit.disabled=true;
  try{
   const data=Object.fromEntries(new FormData(f));
   data.action=booking?'reschedule':'schedule';
   if(booking)data.id=booking.id;
   await request(data);
   await window.load?.();
   await open();
   notice(booking?'Shoot rescheduled; editor notified.':'Shoot assigned; editor notified.');
  }catch(err){notice(err.message,true)}finally{if(submit.isConnected)submit.disabled=false}
 };
}
function openTask(id){
 window.closeModal?.();
 window.state.tab='tasks';
 window.render?.();
 if(window.TFPlus?.openTaskDrawer)window.TFPlus.openTaskDrawer(id);
}
async function cancel(id){
 if(!manager()||!confirm('Cancel this shoot? The task remains for audit history.'))return;
 try{
  await request({action:'cancel',id});
  await window.load?.();
  await open();notice('Shoot cancelled; the editor was notified.');
 }catch(error){notice(error.message,true)}
}
window.TFShoots={open,form,cancel,openTask};
})();