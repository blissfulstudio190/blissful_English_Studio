// Shared native controls. Keep labels as text, including user-supplied titles.
function make(tag,cls,text){
 const element=document.createElement(tag);
 if(cls)element.className=cls;
 if(text!==undefined)element.textContent=text;
 return element;
}

// A normal action must never submit its containing form.
function button(text,cls,fn){
 const action=make('button',cls,text);
 action.type='button';
 if(fn)action.onclick=fn;
 return action;
}
function submitButton(text,cls='primary'){
 const submit=make('button',cls,text);
 submit.type='submit';
 return submit;
}

// Only for single-use dialogs. Reusable dialogs own their state and cleanup.
function showTemporaryDialog(dialog){
 if(!dialog.isConnected)document.body.append(dialog);
 dialog.addEventListener('close',()=>dialog.remove(),{once:true});
 try{dialog.showModal()}
 catch(error){dialog.remove();throw error}
}

// Reusable forms keep their own submit, close and account checks. In particular,
// obtaining an already open dialog must not discard an in-progress form.
function studioFormDialog(id,headingId){
 const existing=document.getElementById(id);
 if(existing)return existing;
 const dialog=make('dialog','studio-compact-dialog');
 dialog.id=id;
 dialog.setAttribute('aria-labelledby',headingId);
 document.body.append(dialog);
 return dialog;
}
