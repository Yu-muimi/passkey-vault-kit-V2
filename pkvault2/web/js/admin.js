/*
 * SPDX-License-Identifier: MIT
 * Copyright (c) 2026 Yu-muimi
 * passkey-vault-kit-V2 — https://github.com/Yu-muimi （ライセンスの全文は LICENSE）
 */
'use strict';
/* 管理画面（管理者だけ）：利用者の一覧・利用停止と再開・削除。操作の前に、10分以内のパスキーの確認が要る
   developed by Yu-muimi (https://github.com/Yu-muimi) */
(() => {
  const { $, api, el, esc, icon, fmtDate, pk, toast, confirm } = PK;
  const list = $('#users');

  const errorText = (e) => (e instanceof PK.ApiError ? e.message : pk.message(e));

  async function load() {
    let data;
    try { data = await api('/api/admin/users'); } catch (e) { toast(e.message, { error: true }); return; }
    const users = data.users;
    $('#count').textContent = `${users.length} 人`;
    list.innerHTML = '';
    for (const u of users) {
      const li = el('li', { class: 'pk-item' });
      const badges = (u.is_admin ? '<span class="badge">管理者</span>' : '')
        + (u.id === data.me ? '<span class="badge gray">自分</span>' : '')
        + (u.banned ? '<span class="badge danger">利用停止</span>' : '')
        + (u.delete_after ? `<span class="badge warn" title="${esc(fmtDate(u.delete_after))} に完全に削除">退会の手続き中</span>` : '');
      li.innerHTML = `
        <div class="pk-ico user-ico${u.banned ? ' banned' : ''}">${icon(u.is_admin ? 'shield' : 'user')}</div>
        <div class="pk-main">
          <div class="pk-name"><span>${esc(u.name)}</span>${badges}</div>
          <div class="pk-meta"><span class="mono">${esc(u.user_id)}</span> ・ 登録 ${esc(fmtDate(u.created))} ・ パスキー ${u.passkeys} 本${u.last_login ? ` ・ 最後のログイン ${esc(fmtDate(u.last_login))}` : ''}</div>
        </div>
        <div class="pk-actions"></div>`;
      if (!u.is_admin) {
        const acts = li.querySelector('.pk-actions');
        const ban = el('button', { class: 'icon-btn sm', type: 'button', 'aria-label': u.banned ? '利用を再開' : '利用停止',
          title: u.banned ? '利用を再開' : '利用停止' }, icon(u.banned ? 'unban' : 'ban'));
        const del = el('button', { class: 'icon-btn sm', type: 'button', 'aria-label': '削除', title: '削除' }, icon('trash'));
        ban.addEventListener('click', async () => {
          const ok = await confirm(u.banned ? `${u.name} さんの利用を再開しますか？` : `${u.name} さんを利用停止にしますか？`,
            u.banned ? 'もう一度パスキーでログインできるようになります。' : 'すべての端末のログインが切れ、ログインできなくなります。',
            { ok: u.banned ? '再開' : '利用停止', danger: !u.banned });
          if (!ok) return;
          try {
            await pk.withReauth(() => api('/api/admin/users/status', { method: 'POST', body: { id: u.id, banned: !u.banned } }));
            toast(u.banned ? '利用を再開しました' : '利用停止にしました');
            await load();
          } catch (e) { const m = errorText(e); if (m) toast(m, { error: true }); }
        });
        del.addEventListener('click', async () => {
          const ok = await confirm(`${u.name} さんを削除しますか？`, 'アカウントとパスキーがすべて消えます。元に戻せません。', { ok: '削除', danger: true });
          if (!ok) return;
          try {
            await pk.withReauth(() => api('/api/admin/users/delete', { method: 'POST', body: { id: u.id } }));
            toast('削除しました');
            await load();
          } catch (e) { const m = errorText(e); if (m) toast(m, { error: true }); }
        });
        acts.append(ban, del);
      }
      list.appendChild(li);
    }
  }
  load();
})();
