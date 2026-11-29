/*
 * SPDX-License-Identifier: MIT
 * Copyright (c) 2026 Yu-muimi
 * passkey-vault-kit-V2 — https://github.com/Yu-muimi （ライセンスの全文は LICENSE）
 */
// 画面の確かめ用：ブラウザーのパスキーを試験用のもの（soft-authenticator.mjs）に差し替える。
// 作ったパスキーは localStorage に残す（読み込み直してもログインできるように）。本番では配らない
import { SoftAuthenticator, u2b, toB64u } from './soft-authenticator.mjs';

const KEY = 'pkv-test-passkeys';
const auth = new SoftAuthenticator({ origin: location.origin, synced: false, prf: false });

async function load() {
  let saved = [];
  try { saved = JSON.parse(localStorage.getItem(KEY) || '[]'); } catch { /* 空 */ }
  for (const s of saved) {
    const priv = await crypto.subtle.importKey('jwk', s.jwk, { name: 'ECDSA', namedCurve: 'P-256' }, true, ['sign']);
    auth.creds.set(s.id, { key: { privateKey: priv }, rp: s.rp, handle: u2b(s.handle), count: s.count, secret: u2b(s.secret), rawId: u2b(s.id) });
  }
}
async function save() {
  const out = [];
  for (const [id, c] of auth.creds) {
    out.push({ id, rp: c.rp, handle: toB64u(c.handle), count: c.count, secret: toB64u(c.secret),
      jwk: await crypto.subtle.exportKey('jwk', c.key.privateKey) });
  }
  localStorage.setItem(KEY, JSON.stringify(out));
}

const ready = load();
// 試験の切り替え：window.__pkTest.pick = 'パスキーの id' で、次のログインに使うパスキーを決める（なければ最初のもの）
window.__pkTest = { auth, pick: null, clear: () => { localStorage.removeItem(KEY); auth.creds.clear(); } };
navigator.credentials.create = async (opts) => {
  await ready;
  auth.sk = (opts.publicKey.hints || []).includes('security-key');  // 「セキュリティキーを追加」のときは物理キーのふりをする
  // 本物のセキュリティキーは別の機械なので、この端末のパスキーの「二重登録を避ける一覧」には当たらない
  const r = await auth.create(auth.sk ? { ...opts, publicKey: { ...opts.publicKey, excludeCredentials: [] } } : opts);
  const tr = r.response.getTransports();  // 作った時点の種類で固定する（あとで読まれても変わらないように）
  r.response.getTransports = () => tr;
  auth.sk = false;
  await save();
  return r;
};
navigator.credentials.get = async (opts) => {
  await ready;
  const o = opts.publicKey;
  const pick = window.__pkTest.pick;
  const r = await auth.get({ publicKey: pick && !(o.allowCredentials || []).length ? { ...o, allowCredentials: [{ id: u2b(pick) }] } : o });
  await save();
  return r;
};
