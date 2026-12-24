/* Native, low-visual-noise drag/drop for task status, calendar scheduling and reference uploads. */
(() => {
  let active=null,hover=null,busy=false,ignoreClickUntil=0;
  const token=()=>decodeURIComponent((document.cookie.split('; ').find(x=>x.startsWith('csrftoken='))||'').split('=').slice(1).join('='));
  const clearHover=()=>{if(hover){hover.classList.remove('tf-drag-hover');hover=null}};
  const clear=()=>{clearHover();document.querySelectorAll('.tf-is-dragging').forEach(x=>x.classList.remove('tf-is-dragging'));active=null};
  function notify(message){
    const n=document.createElement('div');
    n.className='tf-drag-toast';n.setAttribute('role','status');n.textContent=message;
    document.body.append(n);
    setTimeout(()=>n.remove(),4500);
  }
  async function send(path,data){
    const response=await fetch(path,{method:'POST',credentials:'same-origin',
      headers:{'Content-Type':'application/json','X-CSRFToken':token()},body:JSON.stringify(data)});
    const result=await response.json().catch(()=>({error:'Unable to save this change'}));
    if(!response.ok)throw Error(result.error||'Unable to save this change');
    return result;
  }
  function targetFor(el){
    if(!active)return null;
    if(active.kind==='task-status')return el.closest('[data-drop-kind="status"]');
    if(['task-date','event-date'].includes(active.kind))return el.closest('[data-drop-kind="calendar-date"]');
    return null;
  }
  document.addEventListener('dragstart',e=>{
    if(busy||!e.dataTransfer)return;
    const source=e.target.closest?.('[data-drag-kind]');
    if(!source||source.getAttribute('draggable')!=='true')return;
    const kind=source.dataset.dragKind,id=source.dataset.dragId||source.dataset.taskId;
    if(!id||!['task-status','task-date','event-date'].includes(kind))return;
    active={kind,id,from:source.dataset.currentStatus||source.closest('[data-drop-status]')?.dataset.dropStatus||''};
    e.dataTransfer.effectAllowed='move';
    e.dataTransfer.setData('text/plain',kind+':'+id);
    source.classList.add('tf-is-dragging');
  });
  document.addEventListener('dragover',e=>{
    if(active){
      const target=targetFor(e.target);
      clearHover();
      if(target){e.preventDefault();e.dataTransfer.dropEffect='move';target.classList.add('tf-drag-hover');hover=target}
      return;
    }
    // A dropped file is useful in the existing Reference tab; no separate upload module.
    const form=e.target.closest?.('.tf-reference-form');
    if(form && e.dataTransfer && Array.from(e.dataTransfer.types||[]).includes('Files')){
      e.preventDefault();clearHover();hover=form;form.classList.add('tf-drag-hover');e.dataTransfer.dropEffect='copy';
    }
  });
  document.addEventListener('dragleave',e=>{
    if(hover&&!hover.contains(e.relatedTarget))clearHover();
  });
  document.addEventListener('drop',async e=>{
    if(!active){
      const form=e.target.closest?.('.tf-reference-form');
      if(form&&e.dataTransfer?.files?.length){
        e.preventDefault();clearHover();
        const input=form.querySelector('input[type="file"]');
        if(input){
          try{input.files=e.dataTransfer.files}catch(_){}
          const label=form.querySelector('.tf-reference-file-drop-note');
          if(label)label.textContent=input.files?.[0]?.name||'File selected';
        }
      }
      return;
    }
    const target=targetFor(e.target),drag=active;
    e.preventDefault();ignoreClickUntil=Date.now()+350;clear();
    if(!target||busy)return;
    try{
      busy=true;target.classList.add('tf-drag-saving');
      if(drag.kind==='task-status'){
        const status=target.dataset.dropStatus;
        if(status===drag.from)return;
        await send('/api/workspace/',{action:'task_status',id:drag.id,status});
        notify('Task moved to '+status.replaceAll('_',' '));
      }else{
        const action=drag.kind==='task-date'?'task_date':'event_date';
        const result=await send('/api/drag-drop/',{action,id:drag.id,date:target.dataset.dropDate});
        if(!result.unchanged)notify('Schedule updated for '+target.dataset.dropDate);
      }
      if(typeof load==='function')await load();
      else if(typeof window.render==='function')window.render();
    }catch(error){notify(error.message||'Could not move this item');if(typeof window.render==='function')window.render()}
    finally{busy=false;target.classList.remove('tf-drag-saving')}
  });
  document.addEventListener('dragend',clear);
  // Prevent a post-drop click accidentally opening a task modal in Chromium.
  document.addEventListener('click',e=>{
    if(Date.now()<ignoreClickUntil&&e.target.closest?.('.tf-kanban-card,.tf-plan-event,.tf-home-task-row')){
      e.preventDefault();e.stopPropagation();
    }
  },true);
})();
