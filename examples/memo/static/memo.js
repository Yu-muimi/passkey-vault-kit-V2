/*
 * SPDX-License-Identifier: MIT
 * Copyright (c) 2026 Yu-muimi
 * passkey-vault-kit-V2 — https://github.com/Yu-muimi （ライセンスの全文は LICENSE）
 */
'use strict';
/* 見本その2：自分だけのメモ帳の画面。PK（部品の common.js）の api・el・menu・openAccount・logout を使う
   developed by Yu-muimi (https://github.com/Yu-muimi) */
(async () => {
  const { $, api, el, icon, toast, menu, openAccount, logout, fmtDate } = PK;
  const list = $('#memo-list');

  async function load() {
    const { memos } = await api('/api/memos');  // ログインが切れていたら、PK.api がログイン画面へ回す
    list.replaceChildren();
    if (!memos.length) list.appendChild(el('li', { class: 'memo-empty', text: 'まだメモはありません' }));
    for (const m of memos) {
      const li = el('li', { class: 'memo-item' });
      li.appendChild(el('span', { class: 'memo-text', text: m.text }));   // 書いた文は必ず text で入れる（innerHTML に入れない）
      li.appendChild(el('small', { class: 'memo-date', text: fmtDate(m.created) }));
      const del = el('button', { class: 'icon-btn sm', type: 'button', 'aria-label': '削除', title: '削除' }, icon('trash'));
      del.addEventListener('click', async () => {
        try { await api('/api/memos/delete', { method: 'POST', body: { id: m.id } }); await load(); }
        catch (e) { toast(e.message, { error: true }); }
      });
      li.appendChild(del);
      list.appendChild(li);
    }
  }

  $('#memo-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const input = $('#memo-text');
    try {
      await api('/api/memos', { method: 'POST', body: { text: input.value } });
      input.value = '';
      await load();
    } catch (err) { toast(err.message, { error: true }); }
  });

  // 右上のメニュー：アカウント画面とログアウトは部品のものをそのまま使う
  const state = await api('/api/auth/state');
  $('#btn-menu').addEventListener('click', (e) => {
    const items = [{ icon: 'user', label: 'アカウント', onClick: openAccount }];
    if (state.user && state.user.admin) items.push({ icon: 'users', label: '管理画面', onClick: () => { location.href = '/admin'; } });
    items.push('sep', { icon: 'logout', label: 'ログアウト', onClick: logout });
    menu(e.currentTarget, items);
  });

  load();
})();
