/* Makes the lasting key that JARVIS's app is signed with, in the browser of the person who owns it.
 * Android puts a new version over an old one only when both carry the same signature. The key is
 * shown on that page alone and goes from there into the repo's secret JARVIS_APP_KEY.
 * In: nothing. Out: text with the private key and a certificate (PEM), good for 50 years. */
(function (root) {
'use strict';
const join = (...l) => { const o = new Uint8Array(l.reduce((n, x) => n + x.length, 0)); let i = 0; for (const x of l) { o.set(x, i); i += x.length; } return o; };
const der = (tag, ...l) => { const b = join(...l), n = b.length, size = n < 128 ? [n] : n < 256 ? [0x81, n] : [0x82, n >> 8, n & 255]; return join(Uint8Array.of(tag, ...size), b); };
const text = s => new TextEncoder().encode(s), SEQ = 0x30, bytes = (...x) => Uint8Array.of(...x);
const SHA256_RSA = der(SEQ, der(6, bytes(0x2a, 0x86, 0x48, 0x86, 0xf7, 0x0d, 1, 1, 11)), bytes(5, 0));
const called = s => der(SEQ, der(0x31, der(SEQ, der(6, bytes(0x55, 4, 3)), der(12, text(s)))));
const day = d => { const s = d.toISOString().replace(/[-:T]|\.\d+/g, ''); return d.getUTCFullYear() < 2050 ? der(0x17, text(s.slice(2))) : der(0x18, text(s)); };  // 261230101500Z, from 2050 on 20501230101500Z
const pem = (name, b) => { let s = ''; for (const x of b) s += String.fromCharCode(x); return `-----BEGIN ${name}-----\n${btoa(s).match(/.{1,64}/g).join('\n')}\n-----END ${name}-----\n`; };

async function make(crypto, now) {
  const how = { name: 'RSASSA-PKCS1-v1_5', hash: 'SHA-256', modulusLength: 3072, publicExponent: bytes(1, 0, 1) };
  const pair = await crypto.subtle.generateKey(how, true, ['sign', 'verify']);
  const out = async (kind, k) => new Uint8Array(await crypto.subtle.exportKey(kind, k));
  const number = crypto.getRandomValues(new Uint8Array(16)); number[0] = number[0] & 0x7f | 0x40;
  const from = new Date(now - 864e5), to = new Date(now); to.setUTCFullYear(to.getUTCFullYear() + 50);
  const about = der(SEQ, der(2, number), SHA256_RSA, called('JARVIS'), der(SEQ, day(from), day(to)), called('JARVIS'), await out('spki', pair.publicKey));
  const signed = new Uint8Array(await crypto.subtle.sign(how.name, pair.privateKey, about));
  const cert = der(SEQ, about, SHA256_RSA, der(3, bytes(0), signed));
  const mark = [...new Uint8Array(await crypto.subtle.digest('SHA-256', cert))].map(x => x.toString(16).padStart(2, '0')).join('');
  return { key: pem('PRIVATE KEY', await out('pkcs8', pair.privateKey)) + pem('CERTIFICATE', cert), mark };
}
root.JarvisKey = { make };
if (typeof module !== 'undefined') module.exports = root.JarvisKey;
if (typeof require !== 'undefined' && typeof module !== 'undefined' && require.main === module) make(require('crypto').webcrypto, Date.now()).then(k => process.stdout.write(k.key));  // node make.js > a throw-away key for the tests
})(typeof window === 'undefined' ? globalThis : window);
