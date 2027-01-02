function openPrivateStudentDialog(owner=null){
    const epoch=studentDirectoryEpoch;
    const active=()=>inStudentDirectory()&&epoch===studentDirectoryEpoch&&
     (owner?isManagedStudent(owner.id,epoch):!extraOwner);
    if(local||!active())return;
    const d=make('dialog','studio-compact-dialog'), f=make('form');
    const title=owner?'Link account':'Add student',heading=make('div','studio-heading-caption');
    d.setAttribute('aria-label',title);
    heading.append(make('h2','',title),make('p','tiny',owner?'가입 전에는 이메일을 연결하고, 이미 가입한 회원의 이메일이면 저장할 때 기존 기록을 바로 병합합니다.':'학생은 로그인할 수 없으며 관리자만 기록을 관리합니다. 초대 이메일은 보내지 않습니다.'));
    f.append(heading);
    function field(label,name,type,value,required=false){const l=make('label','',label),i=document.createElement('input');i.name=name;i.type=type;i.value=value||'';i.required=required;i.maxLength=name==='name'?100:name==='phone'?40:200;l.append(i);f.append(l);return i;}
    const name=owner?null:field('Name','name','text','',true);
    const email=field(owner?'Student email (optional)':'Signup email (optional)','email','email',owner?.email);
    const phone=owner?null:field('Phone (optional)','phone','tel','');
    // Linking saves without a confirmation step; only a new profile's email is confirmed.
    const label=make('label','check'),check=document.createElement('input');check.type='checkbox';label.append(check,document.createTextNode('학생 본인의 이메일임을 확인했습니다.'));if(!owner)f.append(label);
    const sync=()=>{if(owner)return;label.hidden=!email.value.trim();check.required=!!email.value.trim();};email.oninput=()=>{check.checked=false;sync()};sync();
    const status=make('p','message'),buttons=make('div','board-actions'),save=submitButton('Save');
    const close=button('Cancel','secondary',()=>d.close());buttons.append(save,close);f.append(buttons,status);d.append(f);
    f.onsubmit=async e=>{
     e.preventDefault();
     if(save.disabled||!d.open)return;
     if(!active()){status.textContent=reselectStudentMessage;return}
     save.disabled=close.disabled=true;
     status.textContent='저장 중…';
     try{
      const payload={action:owner?'link':'create',student_id:owner?.id,name:name?.value,phone:phone?.value,email:email.value.trim(),...(owner?{}:{confirmed:check.checked})};
      const result=await api('admin/private-student',payload);
      if(!d.open||!active())return;
      d.close();
      if(openManagedStudent(result.student_id)&&result.merged)setStudioNotice($('#extraStatus'),'기존 회원 계정에 기록을 병합했습니다: '+result.name+' ('+result.email+')','success');
     }catch(err){if(d.open&&active())status.textContent=err.message}
     finally{save.disabled=close.disabled=false}
    };
    showTemporaryDialog(d);
}
$('#addPrivateStudent').onclick=()=>openPrivateStudentDialog();

