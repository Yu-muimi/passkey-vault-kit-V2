/*
 * SPDX-License-Identifier: MIT
 * Copyright (c) 2026 Yu-muimi
 * passkey-vault-kit-V2 — https://github.com/Yu-muimi （ライセンスの全文は LICENSE）
 */
'use strict';
/* =================================================================
   Passkey Vault Kit — 全画面で使う部品
   ・アイコン（<i data-i="名前"> を Font Awesome に置き換える）
   ・サーバーとのやりとり（ログインが切れたらログイン画面へ）
   ・ダイアログ（ブラウザー標準の alert / confirm は使わない）・メニュー・トースト
   ・パスキー（ログイン・追加）・復旧キー（端末で作る）と「アカウント」の画面
   developed by Yu-muimi (https://github.com/Yu-muimi)
   ================================================================= */
(() => {
  /* ---------- アイコン（Font Awesome Free・自分のサーバーに置いた写し /vendor/fontawesome） ---------- */
  // 画面の中では短い名前で呼び、ここで Font Awesome の名前に読みかえる
  const FA = {
    back: 'chevron-left', plus: 'plus', more: 'ellipsis', edit: 'pen', trash: 'trash-can', key: 'key', finger: 'fingerprint',
    qr: 'qrcode', phone: 'mobile-screen', laptop: 'laptop', tablet: 'tablet-screen-button', cloud: 'cloud',
    logout: 'right-from-bracket', check: 'check', x: 'xmark', alert: 'triangle-exclamation', reload: 'arrows-rotate',
    user: 'user', 'user-plus': 'user-plus', copy: 'copy', download: 'download', lifebuoy: 'life-ring', eye: 'eye', 'eye-off': 'eye-slash', usb: 'plug', 'user-x': 'user-xmark', users: 'users', shield: 'shield-halved', ban: 'ban', unban: 'circle-check',
  };
  function icon(name, cls) {
    return `<i class="fa-solid fa-${FA[name] || name} ico${cls ? ' ' + cls : ''}" aria-hidden="true"></i>`;
  }
  function hydrateIcons(root = document) {
    root.querySelectorAll('i[data-i]').forEach((el) => { el.outerHTML = icon(el.dataset.i, el.className); });
  }

  /* ---------- 小道具 ---------- */
  const $ = (sel, root = document) => root.querySelector(sel);
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  function el(tag, attrs = {}, html = '') {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (v === undefined || v === null || v === false) continue;
      if (k === 'class') e.className = v;
      else if (k === 'text') e.textContent = v;
      else if (k.startsWith('on') && typeof v === 'function') e.addEventListener(k.slice(2), v);
      else e.setAttribute(k, v === true ? '' : v);
    }
    if (html) e.innerHTML = html;
    return e;
  }
  function fmtDate(v) {
    if (!v) return '';
    const d = new Date(v);
    if (isNaN(d)) return '';
    const now = new Date();
    const sameDay = d.toDateString() === now.toDateString();
    const y = new Date(now); y.setDate(now.getDate() - 1);
    const hm = `${d.getHours()}:${String(d.getMinutes()).padStart(2, '0')}`;
    if (sameDay) return `今日 ${hm}`;
    if (d.toDateString() === y.toDateString()) return `昨日 ${hm}`;
    if (d.getFullYear() === now.getFullYear()) return `${d.getMonth() + 1}月${d.getDate()}日`;
    return `${d.getFullYear()}年${d.getMonth() + 1}月${d.getDate()}日`;
  }
  const store = {
    get(k, def) { try { const v = localStorage.getItem('pkv.' + k); return v === null ? def : JSON.parse(v); } catch (_) { return def; } },
    set(k, v) { try { localStorage.setItem('pkv.' + k, JSON.stringify(v)); } catch (_) { /* 保存できなくても動く */ } },
  };

  /* ---------- サーバー ---------- */
  class ApiError extends Error {
    constructor(message, status, data) { super(message); this.status = status; this.data = data || {}; }
  }
  function toLogin() {
    const next = location.pathname + location.search + location.hash;
    location.replace('/login?next=' + encodeURIComponent(next));
  }
  async function api(path, { method = 'GET', body } = {}) {
    let res;
    try {
      res = await fetch(path, {
        method, credentials: 'same-origin',
        headers: body !== undefined ? { 'Content-Type': 'application/json' } : {},
        body: body !== undefined ? JSON.stringify(body) : undefined,
      });
    } catch (e) {
      throw new ApiError('サーバーにつながりませんでした。通信をご確認ください。', 0);
    }
    let data = null;
    try { data = await res.json(); } catch (_) { /* 中身なし */ }
    if (res.status === 401 && data && data.error === 'login') { toLogin(); throw new ApiError('ログインが必要です', 401, data); }
    if (!res.ok) throw new ApiError((data && data.error) || `うまくいきませんでした（${res.status}）`, res.status, data);
    return data;
  }

  /* ---------- トースト ---------- */
  let toastWrap = null;
  function toast(msg, { error = false, ms = 2600 } = {}) {
    if (!toastWrap) { toastWrap = el('div', { class: 'toast-wrap', role: 'status', 'aria-live': 'polite' }); document.body.appendChild(toastWrap); }
    const t = el('div', { class: 'toast' + (error ? ' error' : '') }, icon(error ? 'alert' : 'check') + `<span>${esc(msg)}</span>`);
    toastWrap.appendChild(t);
    while (toastWrap.children.length > 3) toastWrap.firstChild.remove();
    setTimeout(() => { t.classList.add('out'); setTimeout(() => t.remove(), 220); }, ms);
  }

  /* ---------- ダイアログ ---------- */
  const openDialogs = [];
  /**
   * dialog({ title, message, body(Element), actions:[{label, value, kind:'primary'|'danger'|'ghost'|'quiet', left}] , dismiss })
   * 押したボタンの value を返す（閉じた・Esc は dismiss の値、既定 null）
   */
  function dialog({ title = '', message = '', body = null, actions = [{ label: 'OK', value: true, kind: 'primary' }], dismiss = null, wide = false, sticky = false, onOpen } = {}) {
    return new Promise((resolve) => {
      const prevFocus = document.activeElement;
      const back = el('div', { class: 'dlg-back' });
      const box = el('div', { class: 'dlg' + (wide ? ' wide' : ''), role: 'dialog', 'aria-modal': 'true' });
      if (title) box.appendChild(el('h2', { text: title, id: 'dlg-t' + openDialogs.length }));
      if (title) box.setAttribute('aria-labelledby', 'dlg-t' + openDialogs.length);
      if (message) box.appendChild(el('p', { class: 'dlg-msg', text: message }));
      if (body) { const b = el('div', { class: 'dlg-body' }); b.appendChild(body); box.appendChild(b); }
      const row = el('div', { class: 'dlg-actions' });
      let leftDone = false;
      actions.forEach((a) => {
        if (!a.left && !leftDone && actions.some((x) => x.left)) { row.appendChild(el('span', { class: 'spacer' })); leftDone = true; }
        const b = el('button', { class: `btn ${a.kind || 'ghost'}`, type: 'button', text: a.label });
        b.addEventListener('click', () => close(a.value));
        row.appendChild(b);
      });
      if (actions.length) box.appendChild(row);
      back.appendChild(box);
      document.body.appendChild(back);
      hydrateIcons(box);
      const entry = { close, dismissValue: dismiss };
      openDialogs.push(entry);
      function close(v) {
        if (!back.isConnected) return;
        back.remove();
        openDialogs.splice(openDialogs.indexOf(entry), 1);
        document.removeEventListener('keydown', onKey, true);
        if (prevFocus && prevFocus.focus) prevFocus.focus({ preventScroll: true });
        resolve(v);
      }
      function onKey(e) {
        if (openDialogs[openDialogs.length - 1] !== entry) return;
        if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); if (!sticky) close(dismiss); }
        else if (e.key === 'Tab') {  // 中だけでフォーカスを回す
          const f = [...box.querySelectorAll('button,input,select,textarea,a[href],[tabindex]:not([tabindex="-1"])')].filter((x) => !x.disabled && x.offsetParent !== null);
          if (!f.length) return;
          const i = f.indexOf(document.activeElement);
          if (e.shiftKey && i <= 0) { e.preventDefault(); f[f.length - 1].focus(); }
          else if (!e.shiftKey && i === f.length - 1) { e.preventDefault(); f[0].focus(); }
        }
        e.stopPropagation();
      }
      document.addEventListener('keydown', onKey, true);
      back.addEventListener('mousedown', (e) => { if (e.target === back && !sticky) close(dismiss); });
      entry.box = box;
      if (onOpen) onOpen(box, close);
      const focusTarget = box.querySelector('[autofocus]') || row.querySelector('.primary, .danger') || row.lastChild;
      if (focusTarget) focusTarget.focus({ preventScroll: true });
    });
  }
  /** 開いているダイアログを全部閉じる（画面を移るとき） */
  function closeDialogs() { for (const d of [...openDialogs].reverse()) d.close(d.dismissValue); }
  const confirmDlg = (title, message, { ok = 'OK', danger = false, cancel = 'キャンセル' } = {}) =>
    dialog({ title, message, actions: [{ label: cancel, value: false, kind: 'ghost' }, { label: ok, value: true, kind: danger ? 'danger' : 'primary' }], dismiss: false });
  const alertDlg = (title, message) => dialog({ title, message, actions: [{ label: 'OK', value: true, kind: 'primary' }], dismiss: true });
  async function promptDlg(title, { value = '', placeholder = '', ok = '決定', maxLength = 120, message = '' } = {}) {
    const input = el('input', { class: 'field', type: 'text', value, placeholder, maxlength: maxLength, autofocus: true, autocomplete: 'off' });
    const v = await dialog({
      title, message, body: input, dismiss: null,
      actions: [{ label: 'キャンセル', value: null, kind: 'ghost' }, { label: ok, value: 'ok', kind: 'primary' }],
      onOpen: (box, close) => {
        input.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.isComposing) { e.preventDefault(); close('ok'); } });
        setTimeout(() => { input.focus(); input.select(); }, 0);
      },
    });
    return v === 'ok' ? input.value.trim() : null;
  }

  /* ---------- メニュー（… ボタンの下に出す） ---------- */
  let openMenuEl = null;
  function closeMenu() {
    if (!openMenuEl) return;
    const { node, anchor, onDoc, onKey } = openMenuEl;
    node.remove();
    anchor.setAttribute('aria-expanded', 'false');
    document.removeEventListener('pointerdown', onDoc, true);
    document.removeEventListener('keydown', onKey, true);
    openMenuEl = null;
  }
  /** items: [{icon, label, onClick, danger, disabled} | 'sep' | {note}] */
  function menu(anchor, items, { align = 'end' } = {}) {
    if (openMenuEl && openMenuEl.anchor === anchor) { closeMenu(); return; }
    closeMenu();
    const node = el('div', { class: 'menu', role: 'menu' });
    for (const it of items) {
      if (it === 'sep') { node.appendChild(el('hr')); continue; }
      if (it.note) { node.appendChild(el('div', { class: 'menu-note', text: it.note })); continue; }
      const b = el('button', { type: 'button', role: 'menuitem', class: it.danger ? 'danger' : '', disabled: it.disabled }, icon(it.icon || 'check') + `<span>${esc(it.label)}</span>`);
      b.addEventListener('click', () => { closeMenu(); it.onClick && it.onClick(); });
      node.appendChild(b);
    }
    document.body.appendChild(node);
    const r = anchor.getBoundingClientRect();
    const w = node.offsetWidth, h = node.offsetHeight;
    let left = align === 'end' ? r.right - w : r.left;
    left = Math.max(8, Math.min(left, innerWidth - w - 8));
    let top = r.bottom + 6;
    if (top + h > innerHeight - 8) top = Math.max(8, r.top - h - 6);
    node.style.left = left + 'px';
    node.style.top = top + 'px';
    anchor.setAttribute('aria-expanded', 'true');
    const onDoc = (e) => { if (!node.contains(e.target) && !anchor.contains(e.target)) closeMenu(); };
    const onKey = (e) => {
      const btns = [...node.querySelectorAll('button:not(:disabled)')];
      const i = btns.indexOf(document.activeElement);
      if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); closeMenu(); anchor.focus(); }
      else if (e.key === 'ArrowDown') { e.preventDefault(); btns[(i + 1) % btns.length]?.focus(); }
      else if (e.key === 'ArrowUp') { e.preventDefault(); btns[(i - 1 + btns.length) % btns.length]?.focus(); }
      else if (e.key === 'Tab') closeMenu();
    };
    document.addEventListener('pointerdown', onDoc, true);
    document.addEventListener('keydown', onKey, true);
    openMenuEl = { node, anchor, onDoc, onKey };
    node.querySelector('button:not(:disabled)')?.focus({ preventScroll: true });
  }

  /* ---------- パスキー ---------- */
  const b2u = (buf) => btoa(String.fromCharCode(...new Uint8Array(buf))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
  const u2b = (s) => Uint8Array.from(atob(s.replace(/-/g, '+').replace(/_/g, '/') + '='.repeat((4 - s.length % 4) % 4)), (c) => c.charCodeAt(0));
  const pkSupported = () => !!(window.PublicKeyCredential && navigator.credentials && window.isSecureContext);
  const toCreate = (o) => ({ ...o, challenge: u2b(o.challenge), user: { ...o.user, id: u2b(o.user.id) },
    excludeCredentials: (o.excludeCredentials || []).map((c) => ({ ...c, id: u2b(c.id) })) });
  const toGet = (o, hint) => {
    const out = { ...o, challenge: u2b(o.challenge), allowCredentials: (o.allowCredentials || []).map((c) => ({ ...c, id: u2b(c.id) })) };
    if (hint) out.hints = [hint];
    return out;
  };
  function credJSON(c) {
    const r = c.response;
    const out = { id: c.id, rawId: b2u(c.rawId), type: c.type, authenticatorAttachment: c.authenticatorAttachment || undefined,
      clientExtensionResults: c.getClientExtensionResults ? c.getClientExtensionResults() : {},
      response: { clientDataJSON: b2u(r.clientDataJSON) } };
    if (r.attestationObject) {
      out.response.attestationObject = b2u(r.attestationObject);
      out.response.transports = r.getTransports ? r.getTransports() : [];
    } else {
      out.response.authenticatorData = b2u(r.authenticatorData);
      out.response.signature = b2u(r.signature);
      if (r.userHandle) out.response.userHandle = b2u(r.userHandle);
    }
    return out;
  }
  function pkMessage(e) {
    if (e?.name === 'NotAllowedError') return 'キャンセルされたか、時間切れになりました。';
    if (e?.name === 'InvalidStateError') return 'この端末にはもうこのアカウントのパスキーがあります。';
    if (e?.name === 'AbortError') return '';
    if (e?.name === 'SecurityError') return 'この場所ではパスキーを使えません。';
    return e?.message || 'パスキーを使えませんでした。';
  }
  const pk = {
    supported: pkSupported,
    message: pkMessage,
    async signIn(hint) {
      const opts = await api('/api/auth/passkey/options', { method: 'POST', body: {} });
      const cred = await navigator.credentials.get({ publicKey: toGet(opts, hint) });
      return api('/api/auth/passkey/verify', { method: 'POST', body: { credential: credJSON(cred) } });
    },
    async create(optionsPath, finishPath, body, finishBody) {
      const opts = await api(optionsPath, { method: 'POST', body: body || {} });
      const cred = await navigator.credentials.create({ publicKey: toCreate(opts) });
      return api(finishPath, { method: 'POST', body: { ...(finishBody || {}), credential: credJSON(cred) } });
    },
    async withReauth(fn) {
      try { return await fn(); } catch (e) {
        if (!e.data?.reauth) throw e;
        await pk.signIn();
        return fn();
      }
    },
  };

  /* ---------- 復旧キー（端末で作り、サーバーには確認用の値だけを送る） ---------- */
  const ID_ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
  const RECOVERY_LEN = 24;  // 32文字種×24文字 = 120ビット
  const recovery = {
    newCode() {
      // 32文字種から偏りなく選ぶ（256 は 32 で割り切れるので、余りで選んでも偏らない）
      const r = crypto.getRandomValues(new Uint8Array(RECOVERY_LEN));
      const s = [...r].map((x) => ID_ALPHABET[x % 32]).join('');
      r.fill(0);
      return s.match(/.{4}/g).join('-');
    },
    norm: (s) => (typeof s === 'string' ? s.toUpperCase().replace(/[^A-Z0-9]/g, '') : ''),
    valid(s) { return new RegExp(`^[${ID_ALPHABET}]{${RECOVERY_LEN}}$`).test(recovery.norm(s)); },
    // サーバーに送る確認用の値（HKDF-SHA256。ここから復旧キーは計算できない）
    async auth(code) {
      const enc = new TextEncoder();
      const base = await crypto.subtle.importKey('raw', enc.encode(recovery.norm(code)), 'HKDF', false, ['deriveBits']);
      const bits = await crypto.subtle.deriveBits({ name: 'HKDF', hash: 'SHA-256', salt: enc.encode('pkvault2'), info: enc.encode('recovery/auth') }, base, 256);
      return [...new Uint8Array(bits)].map((b) => b.toString(16).padStart(2, '0')).join('');
    },
  };
  // 復旧の作業証明（総当たりを重くする。ふつうは1〜2秒）
  async function solvePow() {
    const { token, bits } = await api('/api/auth/pow');
    const te = new TextEncoder();
    const ok = (d) => {
      let need = bits;
      for (let i = 0; need > 0; i++) {
        if (need >= 8) { if (d[i] !== 0) return false; need -= 8; } else return (d[i] >> (8 - need)) === 0;
      }
      return true;
    };
    for (let base = 0; ; base += 512) {
      const batch = await Promise.all(Array.from({ length: 512 }, (_, i) => crypto.subtle.digest('SHA-256', te.encode(`${token}:${base + i}`))));
      const hit = batch.findIndex((d) => ok(new Uint8Array(d)));
      if (hit >= 0) return { pow_token: token, pow_nonce: String(base + hit) };
    }
  }
  /** ユーザーIDと復旧キーを見せる枠（ログイン画面とダイアログの両方で使う）。
   *  控えるかどうかは本人が決める（強制しない・「控えましたか？」の確認も求めない）。伝えるのは最初に1回、短く正直に。
   *  控えた内容を確かめたい人のために、最後の4文字の照合を任意で置く。「次へ」で onDone() */
  function recoveryBox(userId, code, onDone, { doneLabel = '次へ' } = {}) {
    const wrap = el('div', { class: 'rk' });
    const fileText = `ユーザーID: ${userId}\n復旧キー: ${code}\n\nパスキーをすべてなくしたとき、この2つでアカウントを取り戻せます。\n復旧キーを入力するのは、復旧の画面だけです。運営者が復旧キーを尋ねることはありません。尋ねられたら詐欺です。\n大事なアカウントなら、ユーザーIDと復旧キーを別々の場所に控えると、より安全です。\n`;
    wrap.innerHTML = `
      <p class="rk-lead"><b>すべての鍵（パスキーと、この復旧キー）をなくすと、運営者にも戻せません。</b>パスキーをほかの端末にも登録しておけば、復旧キーの出番はまずありません。控えるかどうかは、あなたが決めてください。</p>
      <div class="rk-row"><span class="rk-label">ユーザーID</span><output class="rk-val">${esc(userId)}</output></div>
      <div class="rk-row"><span class="rk-label">復旧キー（この画面でだけ表示）</span><output class="rk-val rk-code">${esc(code)}</output></div>
      <div class="rk-tools">
        <button type="button" class="rk-btn" data-act="copy">${icon('copy')}<span>コピー</span></button>
        <button type="button" class="rk-btn" data-act="save">${icon('download')}<span>ファイルに保存</span></button>
      </div>
      <p class="rk-note">${icon('shield')}<span>運営者が復旧キーを尋ねることはありません。入力するのは復旧の画面だけです。尋ねられたら詐欺です。</span></p>
      <details class="rk-verify">
        <summary>控えた内容を確かめる（任意）</summary>
        <div class="rk-verify-body">
          <label class="rk-label" for="rk-check">控えた復旧キーの最後の4文字</label>
          <div class="rk-verify-row">
            <input class="rk-input" id="rk-check" type="text" maxlength="4" autocomplete="off" autocapitalize="characters" spellcheck="false" placeholder="XXXX">
            <button type="button" class="rk-btn" data-act="check">確かめる</button>
          </div>
        </div>
      </details>
      <p class="rk-msg" role="status" hidden></p>
      <button type="button" class="rk-done" data-act="done">${icon('check')}<span>${esc(doneLabel)}</span></button>`;
    const input = wrap.querySelector('#rk-check');
    const msg = wrap.querySelector('.rk-msg');
    const say = (t, bad) => { msg.textContent = t; msg.hidden = !t; msg.classList.toggle('bad', !!bad); };
    const check = () => {
      if (recovery.norm(input.value).length !== 4) { say('最後の4文字を入れてください。', true); return; }
      if (recovery.norm(input.value) !== recovery.norm(code).slice(-4)) { say('違います。控えた復旧キーを、もう一度見てください。', true); input.select(); return; }
      say('合っています。');
    };
    wrap.querySelector('[data-act="check"]').addEventListener('click', check);
    input.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.isComposing) { e.preventDefault(); check(); } });
    wrap.querySelector('[data-act="done"]').addEventListener('click', () => onDone());
    wrap.querySelector('[data-act="copy"]').addEventListener('click', async () => {
      try { await navigator.clipboard.writeText(fileText); say('コピーしました。'); } catch (_) { say('コピーできませんでした。手で書き写してください。', true); }
    });
    wrap.querySelector('[data-act="save"]').addEventListener('click', () => {
      const a = el('a', { href: URL.createObjectURL(new Blob([fileText], { type: 'text/plain' })), download: 'recovery-key.txt' });
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(a.href), 1000);
      say('ファイルに保存しました。');
    });
    return wrap;
  }
  /** ダイアログで見せる（作り直したとき）。表示はこの1回だけなので、Esc や外側では閉じない（「閉じる」で閉じる） */
  function showRecovery(userId, code, title = '新しい復旧キー') {
    return dialog({ title, sticky: true, actions: [], onOpen: (box, close) => {
      box.appendChild(recoveryBox(userId, code, () => close(true), { doneLabel: '閉じる' }));
      setTimeout(() => box.querySelector('[data-act="done"]')?.focus(), 0);
    } });
  }

  /* ---------- アカウント（ユーザー名・ユーザーID・ログインを保つ期間・端末とパスキー・復旧キー） ---------- */
  function deviceIcon(name) {
    const n = (name || '').toLowerCase();
    if (/iphone|android|スマホ|phone/.test(n)) return 'phone';
    if (/ipad|tablet/.test(n)) return 'tablet';
    if (/icloud|google|1password|bitwarden|samsung/.test(n)) return 'cloud';
    return 'laptop';
  }
  const DAYS_LABEL = { 0: '毎回', 1: '1日', 7: '7日', 30: '30日' };
  // 記録の日時（年が違うときだけ年も）
  const fmtWhen = (sec) => {
    const d = new Date(sec * 1000), now = new Date();
    const md = `${d.getMonth() + 1}月${d.getDate()}日 ${d.getHours()}:${String(d.getMinutes()).padStart(2, '0')}`;
    return d.getFullYear() === now.getFullYear() ? md : `${d.getFullYear()}年${md}`;
  };
  // 記録の出来事の名前（アカウント画面・管理画面で使う）
  const LOG_LABEL = {
    login: 'パスキーでログイン', register: '新規登録', setup: '初期設定（管理者の登録）', 'recovery:start': '復旧キーで本人を確認',
    'recovery:done': '復旧で新しいパスキーを登録', 'recovery:regen': '復旧キーを作り直し', 'recovery:failed': '復旧の失敗（ユーザーIDか復旧キーの間違い）',
    'passkey:add': 'パスキーを追加', 'passkey:add:pending': 'セキュリティキーを追加（保留）', 'passkey:delete': 'パスキーを削除',
    'device:logout': '端末をログアウト', 'logout-others': 'この端末以外をログアウト', withdraw: '退会の手続き', 'withdraw:cancel': '退会の取り消し',
    'account:rename': 'ユーザー名を変更', 'uid:reassign': 'ユーザーIDの付け直し', fail: 'ログイン・初期設定の失敗', 'fail:recover': '復旧の失敗',
    'fail:recover:id': '復旧の失敗（ユーザーIDごと）', 'secret:changed': 'サーバー秘密鍵の入れ替わり', 'admin:ban': '利用停止', 'admin:unban': '利用の再開',
    'admin:delete': '利用者の削除',
  };
  const daysText = (d) => (d === 0 ? 'ブラウザーを閉じるまで（使わないままでも1日で切れます）' : `最後に使ってから ${d} 日（使えば、そこから延びます）`);
  async function deleteAllKeys(reason) {
    const ok = await confirmDlg('セキュリティキーをまとめて削除しますか？', `${reason}\n登録しているセキュリティキーをすべて削除します。`, { ok: 'すべて削除', danger: true });
    if (!ok) return;
    try {
      const r = await pk.withReauth(() => api('/api/passkeys/delete-security-keys', { method: 'POST', body: {} }));
      if (r.own) { location.replace('/login'); return; }
      toast(`セキュリティキーを ${r.count} 本削除しました`);
      closeDialogs();
      openAccount();
    } catch (e) { const m = e instanceof ApiError ? e.message : pkMessage(e); if (m) toast(m, { error: true }); }
  }
  async function withdrawFlow(acct) {
    const body = el('div');
    body.innerHTML = `<label class="check-row"><input type="checkbox"><span>${acct.withdraw_days} 日後に、アカウントとパスキーがすべて消えることを理解しました</span></label>`;
    const box = body.querySelector('input');
    const v = await dialog({
      title: '退会しますか？', body, dismiss: false,
      message: `すぐにすべての端末でログアウトします。${acct.withdraw_days} 日のあいだにパスキーでログインすれば、退会を取り消せます。`,
      actions: [{ label: 'やめる', value: false, kind: 'ghost' }, { label: '退会する', value: true, kind: 'danger' }],
      onOpen: (dlg) => {
        const btn = [...dlg.querySelectorAll('.dlg-actions .btn')].pop();
        btn.disabled = true;
        box.addEventListener('change', () => { btn.disabled = !box.checked; });
      },
    });
    if (!v) return;
    try {
      await pk.withReauth(() => api('/api/account/withdraw', { method: 'POST', body: { confirm: 'withdraw' } }));
      location.replace('/login?withdrawn=1');
    } catch (e) { const m = e instanceof ApiError ? e.message : pkMessage(e); if (m) toast(m, { error: true }); }
  }
  async function openAccount() {
    const wrap = el('div', { class: 'acct' });
    let acct = null, keys = null;
    let devices = null, logs = null, showId = false, logAll = false;
    async function load() {
      [acct, keys, devices, logs] = await Promise.all([api('/api/account'), api('/api/passkeys'), api('/api/account/devices'), api('/api/account/log')]);
      render();
    }
    const masked = (id) => id.replace(/[A-Z0-9]/g, '•');
    const errText = (e) => (e instanceof ApiError ? e.message : pkMessage(e));
    function render() {
      wrap.innerHTML = '';
      // 自分
      const me = el('section', { class: 'acct-sec' });
      me.innerHTML = `
        <div class="acct-me">
          <div class="pk-ico">${icon(acct.admin ? 'shield' : 'user')}</div>
          <div class="pk-main">
            <div class="pk-name"><span>${esc(acct.name)}</span>${acct.admin ? '<span class="badge">管理者</span>' : ''}</div>
            <div class="pk-meta acct-idline">ユーザーID：<span class="mono acct-uid">${esc(showId ? acct.user_id : masked(acct.user_id))}</span></div>
          </div>
          <div class="pk-actions">
            <button class="icon-btn sm" type="button" data-act="rename" aria-label="ユーザー名を変える" title="ユーザー名を変える">${icon('edit')}</button>
            <button class="icon-btn sm" type="button" data-act="show-id" aria-pressed="${showId}" aria-label="${showId ? 'ユーザーIDを隠す' : 'ユーザーIDを表示'}" title="${showId ? 'ユーザーIDを隠す' : 'ユーザーIDを表示'}">${icon(showId ? 'eye-off' : 'eye')}</button>
            <button class="icon-btn sm" type="button" data-act="copy-id" aria-label="ユーザーIDをコピー" title="ユーザーIDをコピー">${icon('copy')}</button>
          </div>
        </div>`;
      me.querySelector('[data-act="rename"]').addEventListener('click', async () => {
        const name = await promptDlg('ユーザー名を変える', { value: acct.name, maxLength: acct.name_max || 20, ok: '変更',
          message: 'ほかの人と同じでもかまいません。ユーザーIDは変わりません。' });
        if (!name || name === acct.name) return;
        try { await api('/api/account/name', { method: 'POST', body: { name } }); toast('ユーザー名を変えました'); await load(); }
        catch (e) { toast(e.message, { error: true }); }
      });
      me.querySelector('[data-act="show-id"]').addEventListener('click', () => { showId = !showId; render(); });
      me.querySelector('[data-act="copy-id"]').addEventListener('click', async () => {
        try { await navigator.clipboard.writeText(acct.user_id); toast('ユーザーIDをコピーしました'); } catch (_) { toast('コピーできませんでした', { error: true }); }
      });
      // ログインを保つ期間
      const ses = el('section', { class: 'acct-sec' });
      ses.appendChild(el('h3', { class: 'acct-h', text: 'ログインを保つ期間' }));
      const seg = el('div', { class: 'seg', role: 'group', 'aria-label': 'ログインを保つ期間' });
      for (const d of acct.session_choices) {
        const b = el('button', { type: 'button', 'aria-pressed': String(d === acct.session_days), text: DAYS_LABEL[d] || `${d}日` });
        b.addEventListener('click', async () => {
          if (d === acct.session_days) return;
          try {
            await pk.withReauth(() => api('/api/account/session', { method: 'POST', body: { days: d } }));
            toast(`ログインを保つ期間を「${DAYS_LABEL[d] || d + '日'}」にしました`);
            await load();
          } catch (e) { const m = errText(e); if (m) toast(m, { error: true }); }
        });
        seg.appendChild(b);
      }
      ses.append(seg, el('p', { class: 'acct-note', text: daysText(acct.session_days) + '。延ばすときは、パスキーで確かめます。' }));
      // 端末とパスキー
      const pks = el('section', { class: 'acct-sec' });
      pks.appendChild(el('h3', { class: 'acct-h', text: '端末とパスキー' }));
      const list = el('ul', { class: 'pk-list' });
      const activeCount = keys.items.filter((x) => !x.pending).length;
      for (const it of keys.items) {
        const isMe = it.id === keys.current;
        const sk = it.kind === 'security-key';
        const li = el('li', { class: 'pk-item' });
        li.innerHTML = `
          <div class="pk-ico">${icon(sk ? 'usb' : deviceIcon(it.name))}</div>
          <div class="pk-main">
            <div class="pk-name"><span>${esc(it.name || 'パスキー')}</span>${isMe ? '<span class="badge">この端末</span>' : ''}${sk && it.name !== 'セキュリティキー' ? '<span class="badge gray">セキュリティキー</span>' : ''}${it.pending ? '<span class="badge warn" title="もう1本登録すると使えるようになります">保留</span>' : ''}${it.backed_up ? '<span class="badge gray" title="パスワード マネージャーで同期されるパスキー">同期</span>' : ''}</div>
            <div class="pk-meta">登録 ${esc(fmtDate(it.created))}${it.last_used ? ` ・ 最後に使用 ${esc(fmtDate(it.last_used))}` : ''}</div>
          </div>
          <div class="pk-actions">
            <button class="icon-btn sm" type="button" data-act="rename" aria-label="名前を変える" title="名前を変える">${icon('edit')}</button>
            <button class="icon-btn sm" type="button" data-act="del" aria-label="削除" title="${!it.pending && activeCount <= 1 ? '最後の1本は消せません' : '削除'}" ${!it.pending && activeCount <= 1 ? 'disabled' : ''}>${icon('trash')}</button>
          </div>`;
        li.querySelector('[data-act="rename"]').addEventListener('click', async () => {
          const name = await promptDlg('パスキーの名前', { value: it.name, maxLength: 40, ok: '変更' });
          if (!name) return;
          try { await api('/api/passkeys/rename', { method: 'POST', body: { id: it.id, name } }); await load(); }
          catch (e) { toast(e.message, { error: true }); }
        });
        li.querySelector('[data-act="del"]').addEventListener('click', async () => {
          const ok = await confirmDlg(`「${it.name}」を削除しますか？`,
            (isMe ? 'この端末でログインに使っているパスキーです。削除するとこの端末はログアウトします。\n' : 'このパスキーでログインしている端末はログアウトします。\n')
            + '削除の前に、今のパスキーでもう一度確かめることがあります。', { ok: '削除', danger: true });
          if (!ok) return;
          try {
            const r = await pk.withReauth(() => api('/api/passkeys/delete', { method: 'POST', body: { id: it.id } }));
            if (r.own) { location.replace('/login'); return; }
            toast('削除しました');
            await load();
          } catch (e) {
            if (e.data?.sk_pair) { await deleteAllKeys(e.message); return; }
            const m = errText(e); if (m) toast(m, { error: true });
          }
        });
        list.appendChild(li);
      }
      const add = el('div', { class: 'pk-add' });
      const addHere = el('button', { class: 'btn primary', type: 'button' }, icon('finger') + '<span>この端末に追加</span>');
      const addPhone = el('button', { class: 'btn ghost', type: 'button' }, icon('qr') + '<span>スマホに追加（QR）</span>');
      const run = async (btn, hint) => {
        btn.classList.add('busy');
        try {
          const r = await pk.withReauth(() => pk.create('/api/passkeys/options', '/api/passkeys/finish', { hint }));
          if (r.pending) await alertDlg('もう1本登録してください', r.message);
          else toast(r.activated ? 'セキュリティキーを2本とも使えるようにしました' : `「${r.name}」を追加しました`);
          await load();
        } catch (e) { const m = errText(e); if (m) toast(m, { error: true }); }
        finally { btn.classList.remove('busy'); }
      };
      const addKey = el('button', { class: 'btn ghost', type: 'button' }, icon('usb') + '<span>セキュリティキーを追加</span>');
      addHere.addEventListener('click', () => run(addHere, 'client-device'));
      addPhone.addEventListener('click', () => run(addPhone, 'hybrid'));
      addKey.addEventListener('click', () => run(addKey, 'security-key'));
      if (!keys.available) { addHere.disabled = addPhone.disabled = addKey.disabled = true; }
      add.append(addHere, addPhone, addKey);
      pks.append(list, add, el('p', { class: 'acct-note', text: 'パスキーの追加と削除の前には、今のパスキーでもう一度確かめることがあります。最後の1本は消せません。'
        + '物理のセキュリティキー（USB・NFC）は、なくしたときのために2本必須です。1本目は「保留」になり、2本目を登録すると2本とも使えるようになります。' }));
      // 復旧キー
      const rec = el('section', { class: 'acct-sec' });
      rec.appendChild(el('h3', { class: 'acct-h', text: '復旧キー' }));
      rec.appendChild(el('p', { class: 'acct-note', text: `パスキーをすべてなくしたとき、ユーザーIDと復旧キーで取り戻せます。${acct.recovery_created ? `今の復旧キーは ${fmtDate(acct.recovery_created)} に作りました。` : ''}なくしたときは作り直してください（前の復旧キーは使えなくなります）。` }));
      if (!acct.recovery_created) rec.appendChild(el('p', { class: 'acct-warn', text: '今は使える復旧キーがありません。下のボタンから作り直してください。' }));
      const regen = el('button', { class: 'btn ghost', type: 'button' }, icon('reload') + '<span>復旧キーを作り直す</span>');
      regen.addEventListener('click', async () => {
        const ok = await confirmDlg('復旧キーを作り直しますか？', '前の復旧キーは使えなくなります。新しい復旧キーは1回だけ表示されます。', { ok: '作り直す' });
        if (!ok) return;
        regen.classList.add('busy');
        try {
          const code = recovery.newCode();
          const auth = await recovery.auth(code);
          const r = await pk.withReauth(() => api('/api/account/recovery', { method: 'POST', body: { auth } }));
          await showRecovery(r.user_id, code);
          await load();
        } catch (e) { const m = errText(e); if (m) toast(m, { error: true }); }
        finally { regen.classList.remove('busy'); }
      });
      rec.appendChild(regen);
      // ログイン中の端末
      const dev = el('section', { class: 'acct-sec' });
      dev.appendChild(el('h3', { class: 'acct-h', text: 'ログイン中の端末' }));
      const dlist = el('ul', { class: 'pk-list' });
      for (const d of devices.items) {
        const li = el('li', { class: 'pk-item' });
        li.innerHTML = `
          <div class="pk-ico">${icon(deviceIcon(d.name))}</div>
          <div class="pk-main">
            <div class="pk-name"><span>${esc(d.name)}</span>${d.current ? '<span class="badge">この端末</span>' : ''}</div>
            <div class="pk-meta">最後に使用 ${esc(fmtDate(d.last_seen * 1000))} ・ ログイン ${esc(fmtDate(d.created * 1000))}${d.passkey ? ` ・ ${esc(d.passkey)}` : ''}</div>
          </div>
          <div class="pk-actions">
            <button class="icon-btn sm" type="button" aria-label="この端末をログアウト" title="この端末をログアウト">${icon('logout')}</button>
          </div>`;
        li.querySelector('button').addEventListener('click', async () => {
          const ok = await confirmDlg(d.current ? 'この端末をログアウトしますか？' : `「${d.name}」をログアウトしますか？`,
            d.current ? 'もう一度使うときはパスキーでログインします。' : 'その端末では、もう一度パスキーでログインするまで使えなくなります。', { ok: 'ログアウト' });
          if (!ok) return;
          try {
            const r = await pk.withReauth(() => api('/api/account/devices/logout', { method: 'POST', body: { id: d.id } }));
            if (r.own) { location.replace('/login'); return; }
            toast('ログアウトしました');
            await load();
          } catch (e) { const m = errText(e); if (m) toast(m, { error: true }); }
        });
        dlist.appendChild(li);
      }
      const others = el('button', { class: 'btn ghost', type: 'button', disabled: devices.items.length <= 1 }, icon('logout') + '<span>この端末以外をすべてログアウト</span>');
      others.addEventListener('click', async () => {
        const ok = await confirmDlg('この端末以外をすべてログアウトしますか？', 'スマホをなくしたときなどに使います。ほかの端末では、もう一度パスキーでログインするまで使えなくなります。', { ok: 'ログアウト' });
        if (!ok) return;
        try {
          const r = await pk.withReauth(() => api('/api/account/logout-others', { method: 'POST', body: {} }));
          toast(`${r.count} 台をログアウトしました`);
          await load();
        } catch (e) { const m = errText(e); if (m) toast(m, { error: true }); }
      });
      dev.append(dlist, others);
      // ログインの記録（本人だけが見る。覚えのない記録があれば、端末のログアウトや復旧キーの作り直しを）
      const lg = el('section', { class: 'acct-sec' });
      lg.appendChild(el('h3', { class: 'acct-h', text: 'ログインの記録' }));
      const shown = logAll ? logs.items : logs.items.slice(0, 8);
      const llist = el('ul', { class: 'log-list' });
      for (const it of shown) {
        const bad = it.event === 'recovery:failed';
        const li = el('li', { class: 'log-item' + (bad ? ' bad' : '') });
        li.append(el('span', { class: 'log-what', text: LOG_LABEL[it.event] || it.event }),
          el('span', { class: 'log-meta', text: [fmtWhen(it.at), it.device, it.net].filter(Boolean).join(' ・ ') }));
        llist.appendChild(li);
      }
      if (!logs.items.length) llist.appendChild(el('li', { class: 'log-item', text: 'まだ記録はありません' }));
      lg.appendChild(llist);
      if (!logAll && logs.items.length > 8) {
        const more = el('button', { class: 'btn quiet sm', type: 'button' }, icon('more') + '<span>もっと見る</span>');
        more.addEventListener('click', () => { logAll = true; render(); });
        lg.appendChild(more);
      }
      lg.appendChild(el('p', { class: 'acct-note', text: `${logs.keep_days}日分まで残ります。覚えのない記録や「復旧の失敗」があれば、ログイン中の端末を確かめ、必要なら復旧キーを作り直してください。` }));
      wrap.append(me, ses, pks, dev, lg, rec);
      // 退会（管理者は退会できない）
      if (!acct.admin) {
        const wd = el('section', { class: 'acct-sec' });
        wd.appendChild(el('h3', { class: 'acct-h', text: '退会' }));
        wd.appendChild(el('p', { class: 'acct-note', text: `すぐにすべての端末でログアウトし、${acct.withdraw_days} 日後にアカウントとパスキーを完全に消します。それまでにパスキーでログインすれば、退会を取り消せます。` }));
        const go = el('button', { class: 'btn ghost danger-text', type: 'button' }, icon('user-x') + '<span>退会する</span>');
        go.addEventListener('click', () => withdrawFlow(acct));
        wd.appendChild(go);
        wrap.appendChild(wd);
      }
    }
    try { await load(); } catch (e) { toast(e.message, { error: true }); return; }
    await dialog({ title: 'アカウント', body: wrap, wide: true, dismiss: null,
      actions: [{ label: 'ログアウト', value: 'logout', kind: 'quiet', left: true }, { label: '閉じる', value: null, kind: 'ghost' }] })
      .then(async (v) => { if (v === 'logout') await logout(); });
  }
  async function logout() {
    const ok = await confirmDlg('ログアウトしますか？', 'もう一度開くときはパスキーでログインします。', { ok: 'ログアウト' });
    if (!ok) return;
    try { await api('/api/auth/logout', { method: 'POST', body: {} }); } catch (_) { /* そのまま進む */ }
    location.replace('/login');
  }

  /* ---------- ダブルタップで拡大させない（iPad・iPhone） ----------
     CSS の touch-action: manipulation だけでは、ボタンのすき間などの何もない所をトントンと押すと拡大してしまうことがある。
     素早い2回目のタップの「拡大」を止め、押した所のクリックは自分で起こす（ボタンを素早く2回押しても2回とも効く）。
     文字を入れる欄・スライダーは、そのまま（文字の選択や操作を邪魔しない） */
  let lastTouchEnd = 0;
  document.addEventListener('touchend', (e) => {
    const now = Date.now();
    const quick = now - lastTouchEnd < 350;
    lastTouchEnd = now;
    if (!quick || e.touches.length || e.changedTouches.length !== 1) return;
    const t = e.target;
    if (!(t instanceof Element) || t.closest('input, textarea, select, [contenteditable="true"]')) return;
    e.preventDefault();
    const touch = e.changedTouches[0];
    t.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true, view: window,
      clientX: touch.clientX, clientY: touch.clientY }));
  }, { passive: false });

  document.addEventListener('DOMContentLoaded', () => hydrateIcons());

  window.PK = {
    icon, hydrateIcons, $, el, esc, fmtDate, store,
    api, ApiError, toLogin, toast,
    dialog, closeDialogs, confirm: confirmDlg, alert: alertDlg, prompt: promptDlg, menu, closeMenu,
    pk, recovery, solvePow, recoveryBox, showRecovery, openAccount, logout, LOG_LABEL, fmtWhen,
  };
})();
