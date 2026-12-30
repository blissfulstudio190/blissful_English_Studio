// Read-only discovery shared by sign-out, account switching and notification settings.
async function browserPushSubscription(timeoutMs = 0) {
  let timer;
  try {
    const lookup = (async () => {
      const registration = await navigator.serviceWorker?.getRegistration('/');
      return await registration?.pushManager.getSubscription() || null;
    })();
    if (!timeoutMs) return await lookup;
    return await Promise.race([
      lookup,
      new Promise(resolve => { timer = setTimeout(() => resolve(null), timeoutMs); })
    ]);
  } catch {
    return null;
  } finally {
    clearTimeout(timer);
  }
}

/* Core hosted authentication is intentionally independent of the studio UI. */
(() => {
  'use strict';
  if (!/^https?:$/.test(location.protocol) || location.pathname.startsWith('/review') || location.pathname === '/studio') return;
  const get = id => document.getElementById(id);
  let boot = null, publicData = null;
  try { boot = JSON.parse(get('studioBootstrap')?.textContent || 'null'); } catch {}
  try { publicData = JSON.parse(get('publicPageData')?.textContent || 'null'); } catch {}
  if (boot?.config?.review || publicData?.review) return;
  const known = boot?.me && Object.prototype.hasOwnProperty.call(boot.me, 'student');
  const role = known ? (boot.me.student ? 'student' : boot.me.teacher ? 'teacher' : 'guest') : null;
  let pending = false;
  const isSignIn = () => get('authHeading')?.textContent.trim() === '로그인';
  const setPending = value => { pending = value; window.studioAuthActionPending = value; };
  const status = (id, message) => { const el = get(id); if (el) { el.textContent = message; if (message) el.hidden = false; } };
  const safeRoutes = new Set(['booking','my-lessons','profile','passes','cart','order','order-received','materials','neighbors']);
  const query = () => new URLSearchParams(location.search);
  function visible(id, show) { const el = get(id); if (el) { el.hidden = !show; el.classList.toggle('hidden', !show); } }
  function storageSet(store, key, value) { try { if (value === null) store.removeItem(key); else store.setItem(key, value); } catch {} }
  function sessionFlag(value) { try { storageSet(sessionStorage,'blissful.signed.v1.studio',value ? '1' : null); } catch {} }
  function recoverLoginForm() {
    if (!isSignIn() || pending) return;
    const form = get('studentForm'), submit = get('studentSubmit');
    if (!form || !submit) return;
    for (const name of ['nickname','name','phone','birth_date','code','password_confirmation','consent']) {
      const field = form.elements.namedItem(name);
      if (field) { field.required = false; field.disabled = true; field.setCustomValidity?.(''); }
    }
    form.elements.email.readOnly = false;
    form.elements.password.autocomplete = 'current-password';
    form.elements.password.minLength = 0;
    submit.disabled = false;
    const startup = get('authStartupStatus');
    if (startup) startup.hidden = true;
  }
  async function post(path, payload) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 15000);
    try {
      const response = await fetch('/api/' + path, {
        method:'POST', credentials:'same-origin', cache:'no-store',
        headers:{'Content-Type':'application/json','X-Booking-Request':'1'},
        body:JSON.stringify(payload), signal:controller.signal
      });
      const result = await response.json().catch(() => null);
      if (!response.ok || !result) throw Error(result?.error || '서버 응답을 확인하지 못했습니다. 다시 시도해 주세요.');
      return result;
    } catch (error) {
      if (error.name === 'AbortError' || error instanceof TypeError) throw Error('서버 연결을 확인하지 못했습니다. 잠시 후 다시 시도해 주세요.');
      throw error;
    } finally { clearTimeout(timer); }
  }
  async function signIn(form) {
    if (pending) return;
    const submit = get('studentSubmit');
    const email = form.elements.email.value.trim().toLowerCase();
    const password = form.elements.password.value;
    if (!email || !password) { status('studentError','이메일과 비밀번호를 입력해 주세요.'); return; }
    const rememberEmail = !!get('rememberStudentEmail')?.checked;
    const rememberLogin = !!get('rememberStudentLogin')?.checked;
    setPending(true); submit.disabled = true; submit.textContent = '로그인 중…';
    status('studentError','');
    try {
      const result = await post('student/login',{email,password,remember_login:rememberLogin});
      if (!result.student?.id) throw Error('로그인 응답을 확인하지 못했습니다.');
      try {
        storageSet(localStorage,'blissful.student.remembered-email.v1',rememberEmail ? email : null);
        storageSet(localStorage,'blissful.stay-signed-in.v1',rememberLogin ? 'on' : 'off');
      } catch {}
      sessionFlag(true);
      try { storageSet(sessionStorage,'blissful-trial-intent',null); } catch {}
      let target = query().get('returnPage');
      try { if (!safeRoutes.has(target) && typeof pendingStudentView !== 'undefined' && pendingStudentView && typeof studioRoutes !== 'undefined') target = studioRoutes[pendingStudentView]; } catch {}
      form.elements.password.value = '';
      location.replace('/?page=' + (safeRoutes.has(target) ? target : 'my-lessons'));
    } catch (error) {
      status('studentError',error.message);
      setPending(false); submit.textContent = '로그인'; submit.disabled = false;
    }
  }
  async function signOut(kind, button) {
    if (pending) return;
    setPending(true); button.disabled = true;
    const label = button.querySelector('.header-menu-label');
    if (label) label.textContent = '로그아웃 중…';
    try {
      const sub = await browserPushSubscription(700);
      const result = await post(kind + '/logout',{push_endpoint:sub?.endpoint || null});
      if (result.ok !== true) throw Error('로그아웃을 확인하지 못했습니다.');
      window.StudioNativeBridge?.signedOut?.();
      if (sub) Promise.resolve().then(() => sub.unsubscribe()).catch(() => {});
      sessionFlag(false);
      try { for (const key of ['blissful.cart.v1.studio','blissful-policy-return','blissful-trial-intent']) storageSet(sessionStorage,key,null); } catch {}
      location.replace('/');
    } catch (error) {
      studioProblem('로그아웃을 확인하지 못했습니다. ' + error.message);
      setPending(false); button.disabled = false;
      if (label) label.textContent = '로그아웃';
    }
  }
  window.studioIndependentAuth = true;
  // Capture before legacy bubble listeners, so only one request is ever sent.
  document.addEventListener('submit', event => {
    if (event.target.id !== 'studentForm' || !isSignIn()) return;
    event.preventDefault(); event.stopImmediatePropagation();
    void signIn(event.target);
  }, true);
  document.addEventListener('click', event => {
    const login = event.target.closest?.('#headerStudentSignIn, #heroSignIn');
    if (login) {
      let ready = false;
      try { ready = typeof sessionReady !== 'undefined' && sessionReady; } catch {}
      if (!ready && !login.hidden && !login.classList.contains('hidden')) {
        event.preventDefault(); event.stopImmediatePropagation();
        if (query().get('page') !== 'login') location.assign('/?page=login');
        else recoverLoginForm();
        return;
      }
    }
    const button = event.target.closest?.('#studentLogout,#teacherLogout');
    if (!button || button.hidden || button.classList.contains('hidden')) return;
    event.preventDefault(); event.stopImmediatePropagation();
    void signOut(button.id === 'teacherLogout' ? 'admin' : 'student',button);
  }, true);
  // Early server-verified navigation; never infer an authenticated role from localStorage.
  if (role) {
    document.body.dataset.studioSessionRole = role;
    visible('headerStudentSignIn',role === 'guest');
    visible('studentLogout',role === 'student');
    visible('teacherLogout',role === 'teacher');
    if(role === 'guest')visible('studentNav',!boot.config?.review);
    if(role !== 'guest'){
      visible('guestAccessCard',false);
      visible('guestIntro',false);
      get('guestLoginNotice')?.classList.add('hidden');
      const regular = role === 'student' && !boot.me.student?.guest_trial;
      visible('studentNav',role === 'student');
      visible('bookNav',regular);
      visible('profileNav',regular);
    }
  }
  if (query().get('page') === 'login' && isSignIn()) recoverLoginForm();
  document.addEventListener('DOMContentLoaded', () => {
    if (query().get('page') === 'login' && isSignIn()) recoverLoginForm();
  }, {once:true});
})();
