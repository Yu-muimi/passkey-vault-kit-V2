/*
 * SPDX-License-Identifier: MIT
 * Copyright (c) 2026 Yu-muimi
 * passkey-vault-kit-V2 — https://github.com/Yu-muimi （ライセンスの全文は LICENSE）
 */
'use strict';
/* ログイン後の画面：「ログイン完了！！」と、右上のメニュー（アカウント・管理画面〈管理者だけ〉・ログアウト）
   developed by Yu-muimi (https://github.com/Yu-muimi) */
(async () => {
  const { $, api, menu, openAccount, logout, esc } = PK;
  let state;
  try { state = await api('/api/auth/state'); } catch (e) { PK.toast(e.message, { error: true }); return; }
  if (!state.loggedIn) { PK.toLogin(); return; }
  const u = state.user;
  const notice = PK.store.get('notice', '');
  if (notice) { PK.store.set('notice', ''); PK.toast(notice, { ms: 4200 }); }
  $('#who').innerHTML = `${esc(u.name)} さん${u.admin ? '<span class="badge">管理者</span>' : ''}`;

  $('#btn-menu').addEventListener('click', (e) => {
    const items = [{ icon: 'user', label: 'アカウント', onClick: openAccount }];
    if (u.admin) items.push({ icon: 'users', label: '管理画面', onClick: () => { location.href = '/admin'; } });
    items.push('sep', { icon: 'logout', label: 'ログアウト', onClick: logout });
    menu(e.currentTarget, items);
  });
})();
