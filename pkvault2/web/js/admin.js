/*
 * SPDX-License-Identifier: MIT
 * Copyright (c) 2026 Yu-muimi
 * passkey-vault-kit-V2 — https://github.com/Yu-muimi （ライセンスの全文は LICENSE）
 */
'use strict';
/* 管理画面（管理者だけ）：利用者の一覧（利用停止中だけに絞れる）。行を押すと、その人の情報・ログインの記録・
   利用停止と再開・削除が出る。操作の前に、10分以内のパスキーの確認が要る。下に、どの利用者にも結びつかない全体の記録
   developed by Yu-muimi (https://github.com/Yu-muimi) */
(() => {
  const { $, api, el, esc, icon, fmtDate, pk, toast, confirm } = PK;
  const list = $('#users');
  const filter = $('#filter-banned');
  let users = [], me = null, bannedOnly = false;

  const errorText = (e) => (e instanceof PK.ApiError ? e.message : pk.message(e));
  const badgesOf = (u) => (u.is_admin ? '<span class="badge">管理者</span>' : '')
    + (u.id === me ? '<span class="badge gray">自分</span>' : '')
    + (u.banned ? '<span class="badge danger">利用停止</span>' : '')
    + (u.delete_after ? `<span class="badge warn" title="${esc(fmtDate(u.delete_after))} に完全に削除">退会の手続き中</span>` : '');
  const logItem = (it, label) => {
    const bad = it.event.startsWith('fail') || it.event === 'recovery:failed' || it.event === 'secret:changed';
    const li = el('li', { class: 'log-item' + (bad ? ' bad' : '') });
    li.append(el('span', { class: 'log-what', text: label }),
      el('span', { class: 'log-meta', text: [PK.fmtWhen(it.at), it.device, it.net].filter(Boolean).join(' ・ ') }));
    return li;
  };

  async function load() {
    let data;
    try { data = await api('/api/admin/users'); } catch (e) { toast(e.message, { error: true }); return; }
    users = data.users;
    me = data.me;
    render();
  }
  function render() {
    const nBanned = users.filter((u) => u.banned).length;
    if (!nBanned) bannedOnly = false;
    filter.disabled = !nBanned;
    filter.classList.toggle('on', bannedOnly);
    filter.setAttribute('aria-pressed', String(bannedOnly));
    $('#filter-n').textContent = String(nBanned);
    const shown = bannedOnly ? users.filter((u) => u.banned) : users;
    $('#count').textContent = bannedOnly ? `${shown.length} 人（全体 ${users.length} 人）` : `${users.length} 人`;
    list.innerHTML = '';
    for (const u of shown) {
      const li = el('li', { class: 'pk-item user-row', role: 'button', tabindex: '0', 'aria-label': `${u.name} さんの記録と操作` });
      li.innerHTML = `
        <div class="pk-ico user-ico${u.banned ? ' banned' : ''}">${icon(u.is_admin ? 'shield' : 'user')}</div>
        <div class="pk-main">
          <div class="pk-name"><span>${esc(u.name)}</span>${badgesOf(u)}</div>
          <div class="pk-meta"><span class="mono">${esc(u.user_id)}</span> ・ 登録 ${esc(fmtDate(u.created))}${u.last_login ? ` ・ 最後のログイン ${esc(fmtDate(u.last_login))}` : ''}</div>
        </div>
        <div class="row-go">${icon('next')}</div>`;
      li.addEventListener('click', () => openUser(u));
      li.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); openUser(u); } });
      list.appendChild(li);
    }
    if (!shown.length) list.appendChild(el('li', { class: 'empty-row', text: '該当する利用者はいません' }));
  }
  filter.addEventListener('click', () => { bannedOnly = !bannedOnly; render(); });

  // 1人分：情報・操作・ログインの記録
  async function openUser(u) {
    let log;
    try { log = await api(`/api/admin/users/${u.id}/log`); } catch (e) { toast(e.message, { error: true }); return; }
    const body = el('div', { class: 'acct' });
    const info = el('section', { class: 'acct-sec' });
    info.innerHTML = `
      <div class="pk-name">${badgesOf(u) || '<span class="badge gray">利用中</span>'}</div>
      <dl class="user-facts">
        <dt>ユーザーID</dt><dd class="mono">${esc(u.user_id)}</dd>
        <dt>登録</dt><dd>${esc(fmtDate(u.created))}</dd>
        <dt>最後のログイン</dt><dd>${u.last_login ? esc(fmtDate(u.last_login)) : 'まだありません'}</dd>
        <dt>パスキー</dt><dd>${u.passkeys} 本</dd>
        ${u.delete_after ? `<dt>完全に削除</dt><dd>${esc(fmtDate(u.delete_after))}</dd>` : ''}
      </dl>`;
    body.appendChild(info);
    let closeDlg = () => {};
    if (!u.is_admin) {
      const ops = el('section', { class: 'acct-sec' });
      const row = el('div', { class: 'row-btns' });
      const ban = el('button', { class: `btn ${u.banned ? 'ghost' : 'danger-text'} sm`, type: 'button' },
        icon(u.banned ? 'unban' : 'ban') + `<span>${u.banned ? '利用を再開' : '利用停止'}</span>`);
      const del = el('button', { class: 'btn danger-text sm', type: 'button' }, icon('trash') + '<span>削除</span>');
      ban.addEventListener('click', async () => {
        const ok = await confirm(u.banned ? `${u.name} さんの利用を再開しますか？` : `${u.name} さんを利用停止にしますか？`,
          u.banned ? 'もう一度パスキーでログインできるようになります。' : 'すべての端末のログインが切れ、ログインできなくなります。',
          { ok: u.banned ? '再開' : '利用停止', danger: !u.banned });
        if (!ok) return;
        try {
          await pk.withReauth(() => api('/api/admin/users/status', { method: 'POST', body: { id: u.id, banned: !u.banned } }));
          toast(u.banned ? '利用を再開しました' : '利用停止にしました');
          closeDlg();
          await load();
          loadLog();
        } catch (e) { const m = errorText(e); if (m) toast(m, { error: true }); }
      });
      del.addEventListener('click', async () => {
        const ok = await confirm(`${u.name} さんを削除しますか？`, 'アカウントとパスキーがすべて消えます。元に戻せません。', { ok: '削除', danger: true });
        if (!ok) return;
        try {
          await pk.withReauth(() => api('/api/admin/users/delete', { method: 'POST', body: { id: u.id } }));
          toast('削除しました');
          closeDlg();
          await load();
          loadLog();
        } catch (e) { const m = errorText(e); if (m) toast(m, { error: true }); }
      });
      row.append(ban, del);
      ops.appendChild(row);
      body.appendChild(ops);
    }
    const lg = el('section', { class: 'acct-sec' });
    lg.appendChild(el('h3', { class: 'acct-h', text: `ログインの記録（${log.items.length} 件）` }));
    const ul = el('ul', { class: 'log-list' });
    for (const it of log.items) ul.appendChild(logItem(it, PK.LOG_LABEL[it.event] || it.event));
    if (!log.items.length) ul.appendChild(el('li', { class: 'log-item', text: 'まだ記録はありません' }));
    lg.appendChild(ul);
    lg.appendChild(el('p', { class: 'acct-note', text: '「復旧の失敗」は、だれかがこの人のユーザーIDで復旧を試して失敗したものです（試した側の接続元は出しません）。' }));
    body.appendChild(lg);
    PK.dialog({ title: `${u.name} さん`, body, wide: true, dismiss: null, actions: [{ label: '閉じる', value: null, kind: 'ghost' }],
      onOpen: (_box, close) => { closeDlg = () => close(null); } });
  }

  // どの利用者にも結びつかない記録
  async function loadLog() {
    let data;
    try { data = await api('/api/admin/log'); } catch (e) { return; }
    const c = data.last24h;
    // 数ごとに改行しない（行の頭に「・」が来ないよう、区切りは前の数に付ける）
    const parts = [`ログイン・初期設定の失敗 ${c.fail} 件`, `復旧の失敗 ${c['fail:recover']} 件`, `復旧 ${c['recovery:done']} 件`];
    const sum = $('#log-sum');
    sum.replaceChildren(el('span', { class: 'nw', text: 'この24時間：' }));
    parts.forEach((t, i) => { sum.append(el('span', { class: 'nw', text: t + (i < parts.length - 1 ? ' ・' : '') }), ' '); });
    const ul = $('#log');
    ul.innerHTML = '';
    for (const it of data.items) {
      // 退会した人の完全な削除は「purge:人数」で残る
      const purged = /^purge:(\d+)$/.exec(it.event);
      ul.appendChild(logItem(it, purged ? `退会した人を完全に削除（${purged[1]} 人）` : (PK.LOG_LABEL[it.event] || it.event)));
    }
    if (!data.items.length) ul.appendChild(el('li', { class: 'log-item', text: 'まだ記録はありません' }));
  }
  load();
  loadLog();
})();
