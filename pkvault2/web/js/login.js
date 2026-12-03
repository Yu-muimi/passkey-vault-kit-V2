/*
 * SPDX-License-Identifier: MIT
 * Copyright (c) 2026 Yu-muimi
 * passkey-vault-kit-V2 — https://github.com/Yu-muimi （ライセンスの全文は LICENSE）
 */
'use strict';
/* ログイン画面：パスキーでログイン（この端末・スマホの QR）／新規登録（ユーザー名 → パスキー）／
   はじめての設定（初期設定コード＋ユーザー名 → 管理者）／復旧（ユーザーID＋復旧キー → 新しいパスキー）
   登録・復旧のあとは、ユーザーIDと復旧キーを見せてから先へ進む（控えるかどうかは本人が決める）
   developed by Yu-muimi (https://github.com/Yu-muimi) */
(async () => {
  const { $, api, pk, recovery } = PK;
  const error = $('#login-error');
  const show = (text) => { error.textContent = text || ''; error.hidden = !text; };
  const params = new URLSearchParams(location.search);
  let next = params.get('next') || '/';
  if (!next.startsWith('/') || next.startsWith('//') || next.startsWith('/\\')) next = '/';
  const sub = $('#login-sub');
  const PANELS = ['signin', 'register', 'setup', 'recover', 'recover-finish', 'keep', 'unavailable'];
  function view(name, text) {
    show('');
    for (const p of PANELS) $('#panel-' + p).hidden = p !== name;
    if (text !== undefined) sub.textContent = text;
    const first = $('#panel-' + name).querySelector('input, button.primary');
    if (first) first.focus();
  }
  const leave = () => { document.body.classList.add('leaving'); setTimeout(() => location.replace(next), 160); };
  const message = (e) => (e instanceof PK.ApiError ? e.message : pk.message(e));

  let state;
  try { state = await api('/api/auth/state'); }
  catch (e) { show(e.message); return; }
  finally { $('#login').removeAttribute('aria-busy'); }
  if (state.loggedIn) { location.replace(next); return; }
  if (!state.available) {
    $('#addr').textContent = state.address;
    view('unavailable');
    return;
  }
  if (!pk.supported()) { show('このブラウザーではパスキーを使えません。'); return; }

  async function run(button, task) {
    button.classList.add('busy');
    show('');
    try { await task(); } catch (e) { show(message(e)); }
    finally { button.classList.remove('busy'); }
  }
  const onEnter = (input, button) => input.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.isComposing) button.click(); });
  const nameOk = (v) => v.trim().length >= 1 && v.trim().length <= 20;

  // ユーザーIDと復旧キーを見せる（控えるかどうかは本人が決める。「次へ」で次の画面へ）
  function keep(userId, code, title) {
    const box = $('#panel-keep');
    box.replaceChildren(PK.recoveryBox(userId, code, leave));
    PK.hydrateIcons(box);
    view('keep', title);
  }
  // パスキーを作る（登録・初期設定）：復旧キーは端末で作り、確認用の値だけを送る
  async function createAccount(optionsPath, finishPath, payload) {
    const code = recovery.newCode();
    const recovery_auth = await recovery.auth(code);
    const r = await pk.create(optionsPath, finishPath, payload, { recovery_auth });
    keep(r.user_id, code, `${r.user.name} さんのアカウントができました`);
  }

  // ---- はじめての設定
  if (state.setup) {
    view('setup', 'ようこそ。最初のパスキーを登録しましょう。');
    const code = $('#setup-code'), name = $('#setup-name'), go = $('#setup-go');
    go.addEventListener('click', () => {
      if (!code.value.trim()) { show('初期設定コードを入れてください。'); code.focus(); return; }
      if (!nameOk(name.value)) { show('ユーザー名を入れてください（20文字まで）。'); name.focus(); return; }
      run(go, () => createAccount('/api/auth/setup/options', '/api/auth/setup/finish', { code: code.value, name: name.value, hint: 'client-device' }));
    });
    onEnter(code, go);
    onEnter(name, go);
    return;
  }

  // ---- ログイン
  const signin = $('#signin'), qr = $('#signin-qr');
  const signedIn = (r) => {  // 退会の手続き中にログインしたら、退会は取り消される（次の画面で知らせる）
    if (r && r.withdraw_cancelled) PK.store.set('notice', '退会の手続きを取り消しました。');
    leave();
  };
  signin.addEventListener('click', () => run(signin, async () => signedIn(await pk.signIn())));
  qr.addEventListener('click', () => run(qr, async () => signedIn(await pk.signIn('hybrid'))));
  document.querySelectorAll('[data-back]').forEach((b) => b.addEventListener('click', () => view('signin', 'パスキーでログインします')));

  // ---- 新規登録
  if (state.register) {
    $('#to-register').hidden = false;
    $('#to-register').addEventListener('click', () => view('register', 'あたらしいアカウントを作ります'));
    const name = $('#reg-name'), go = $('#reg-go');
    go.addEventListener('click', () => {
      if (!nameOk(name.value)) { show('ユーザー名を入れてください（20文字まで）。'); name.focus(); return; }
      run(go, () => createAccount('/api/auth/register/options', '/api/auth/register/finish', { name: name.value, hint: 'client-device' }));
    });
    onEnter(name, go);
  }

  // ---- 復旧
  $('#to-recover').addEventListener('click', () => view('recover', 'パスキーを作り直します'));
  const recId = $('#rec-id'), recCode = $('#rec-code'), recGo = $('#rec-go');
  recGo.addEventListener('click', () => {
    if (!recId.value.trim()) { show('ユーザーIDを入れてください。'); recId.focus(); return; }
    if (!recovery.valid(recCode.value)) { show('復旧キーは24文字です（区切りの - はなくてもかまいません）。'); recCode.focus(); return; }
    run(recGo, async () => {
      sub.textContent = '確かめています…';
      try {
        const proof = await PK.solvePow();
        const r = await api('/api/auth/recover', { method: 'POST', body: { user_id: recId.value, auth: await recovery.auth(recCode.value), ...proof } });
        recCode.value = '';
        $('#rec-finish-text').textContent = `${r.name} さんだと確かめました。${r.minutes}分以内に、この端末に新しいパスキーを作ってください。ほかの端末はすべてログアウトします。`
          + (r.withdrawing ? '退会の手続き中ですが、パスキーを作ると退会は取り消されます。' : '');
        view('recover-finish', 'パスキーを作り直します');
      } finally { if (!$('#panel-recover').hidden) sub.textContent = 'パスキーを作り直します'; }
    });
  });
  onEnter(recId, recGo);
  onEnter(recCode, recGo);
  const finish = $('#rec-finish');
  finish.addEventListener('click', () => run(finish, async () => {
    const code = recovery.newCode();  // 前の復旧キーは使用済みになるので、新しいものを見せる
    const r = await pk.create('/api/recovery/passkey/options', '/api/recovery/passkey/finish', { hint: 'client-device' }, { recovery_auth: await recovery.auth(code) });
    keep(r.user_id, code, '新しいパスキーと復旧キーができました');
  }));
  $('#rec-cancel').addEventListener('click', async () => {
    try { await api('/api/auth/logout', { method: 'POST', body: {} }); } catch (_) { /* そのまま */ }
    view('signin', 'パスキーでログインします');
  });

  if (params.get('withdrawn') === '1') {
    view('signin', '退会の手続きをしました');
    show('すべての端末でログアウトしました。期限までにパスキーでログインすると、退会を取り消せます。');
    error.classList.add('note');
    return;
  }
  if (state.recovery) view('recover-finish', 'パスキーを作り直します');
  else view(params.get('register') === '1' && state.register ? 'register' : 'signin', params.get('register') === '1' && state.register ? 'あたらしいアカウントを作ります' : 'パスキーでログインします');
})();
