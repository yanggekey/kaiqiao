// Canonical payment QR lives outside the Pages publish directory.
// Unset closes payment. Only the exact string true opens it.
// Release copies it into site/www.yanghat.cn only when TOPUP_OPEN=true.
import { copyFile, mkdir, rm } from 'node:fs/promises';
import path from 'node:path';

export const PAY_QR_HASH = '8649d800da4a2d74cc235c6690b4ed332ef707fb08b91016cf6a6428d8b7e817';
export const PAY_QR_SOURCE = 'site/topup-pay-qr/wechat-pay-qr.png';

export async function syncPayQr(open, publishRoot = 'site/www.yanghat.cn') {
  const dest = path.join(publishRoot, 'assets', 'wechat-pay-qr.png');
  if (!open) {
    await rm(dest, { force: true });
    return dest;
  }
  await mkdir(path.dirname(dest), { recursive: true });
  try {
    await copyFile(PAY_QR_SOURCE, dest);
  } catch (error) {
    if (error && error.code === 'ENOENT') {
      throw new Error('site/topup-pay-qr/wechat-pay-qr.png is not in the repository; restore it from the Drive backup before setting TOPUP_OPEN=true');
    }
    throw error;
  }
  return dest;
}

export function resolveTopupOpen(value) {
  if (value !== undefined && value !== '' && value !== 'true' && value !== 'false') throw Error('TOPUP_OPEN must be true or false');
  return value === 'true';
}

// Bake the open/closed state into /topup/ HTML so first paint already matches; topup.js no longer moves the footer (CLS).
export function bakeTopupHtml(html, open) {
  let out = html.replace(/<(p|div) data-topup-flow( hidden)?([ >])/g, (_, tag, _h, end) => `<${tag} data-topup-flow${open ? '' : ' hidden'}${end}`)
    .replace(/<p class="parent-notice" data-topup-flow( hidden)?>/, `<p class="parent-notice" data-topup-flow${open ? '' : ' hidden'}>`)
    .replace(/<p id="topup-closed"( hidden)?>/, `<p id="topup-closed"${open ? ' hidden' : ''}>`);
  if (!out.includes('id="topup-closed"') || !out.includes('data-topup-flow')) throw Error('topup/index.html markers missing');
  return out;
}
