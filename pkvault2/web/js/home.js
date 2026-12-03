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

  // パスキーが1本だけなら、2台目の端末への登録を勧める（いちばん手軽で効果の大きい備え。押しつけない）
  try {
    const keys = await api('/api/passkeys');
    const active = keys.items.filter((k) => !k.pending).length;
    if (active === 1 && !PK.store.get('tip-2nd-closed', false)) {
      const tip = PK.el('div', { class: 'tip' });
      tip.innerHTML = '<p>パスキーは今1本だけです。ほかの端末（スマホやパソコン）にも登録しておくと、1台なくしても困りません。</p>';
      const row = PK.el('div', { class: 'row' });
      const add = PK.el('button', { class: 'btn primary sm', type: 'button' }, PK.icon('qr') + '<span>スマホに追加（QR）</span>');
      const later = PK.el('button', { class: 'btn quiet sm', type: 'button', text: 'あとで' });
      add.addEventListener('click', async () => {
        add.classList.add('busy');
        try {
          await PK.pk.withReauth(() => PK.pk.create('/api/passkeys/options', '/api/passkeys/finish', { hint: 'hybrid' }));
          PK.toast('パスキーを追加しました');
          tip.remove();
        } catch (e) { const m = e instanceof PK.ApiError ? e.message : PK.pk.message(e); if (m) PK.toast(m, { error: true }); }
        finally { add.classList.remove('busy'); }
      });
      later.addEventListener('click', () => { PK.store.set('tip-2nd-closed', true); tip.remove(); });
      row.append(add, later);
      tip.appendChild(row);
      document.querySelector('main.done').appendChild(tip);
    }
  } catch (_) { /* 勧めが出なくても困らない */ }

  $('#btn-menu').addEventListener('click', (e) => {
    const items = [{ icon: 'user', label: 'アカウント', onClick: openAccount }];
    if (u.admin) items.push({ icon: 'users', label: '管理画面', onClick: () => { location.href = '/admin'; } });
    items.push('sep', { icon: 'logout', label: 'ログアウト', onClick: logout });
    menu(e.currentTarget, items);
  });
})();
