/* Shared lesson note form fields; independent of session and transport. */
const StudioLessonNoteFields=(()=>{
 const fields=Object.freeze(['title','text','hw_previous','hw_today','teaching_materials','hw_goal','hw_deadline','library_material_id']);
 function snapshot(form,rich){const values={...Object.fromEntries(fields.map(key=>[key,form.elements[key]?.value||''])),rich};for(const key of ['lesson_date','lesson_start'])if(form.elements[key])values[key]=form.elements[key].value||'';return values}
 function hasContent(data){return ['text','hw_previous','hw_today','teaching_materials'].some(key=>typeof data[key]==='string'&&data[key].trim())||!!data.attachment}
 function applyDraft(form,draft){for(const key of ['title','hw_previous','hw_today'])form.elements[key].value=draft[key]||'';if(Object.hasOwn(draft,'teaching_materials'))form.elements.teaching_materials.value=draft.teaching_materials||'';for(const k of ['hw_goal','hw_deadline','library_material_id','lesson_date','lesson_start'])if(form.elements[k]&&Object.hasOwn(draft,k))form.elements[k].value=draft[k]||'';const status=form.querySelector('[data-note-library-status]');if(status)status.textContent=form.elements.library_material_id?.value?'Library material selected':'';const clear=form.querySelector('[data-note-library-clear]');if(clear)clear.hidden=!form.elements.library_material_id?.value}
 function materialsOptions(data,owner){return [...new Set((data?.items||[]).filter(row=>row.kind==='note'&&row.owner===owner&&typeof row.teaching_materials==='string').map(row=>row.teaching_materials.trim()).filter(Boolean))].slice(0,50)}
 function fillMaterials(form,n,data,owner){
  const input=form.elements.teaching_materials;if(!input)return;input.value=n?.teaching_materials||'';
  let list=form.querySelector('datalist[data-note-material-options]');
  if(!list){list=document.createElement('datalist');list.id=form.id+'TeachingMaterialsOptions';list.dataset.noteMaterialOptions='';form.append(list);input.setAttribute('list',list.id)}
  list.replaceChildren(...materialsOptions(data,owner).map(value=>new Option(value,value)));
 }
 return Object.freeze({snapshot,hasContent,applyDraft,materialsOptions,fillMaterials});
})();
