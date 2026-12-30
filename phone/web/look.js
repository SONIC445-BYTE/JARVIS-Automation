/* What stands on a website, for JARVIS: run inside the page of its browser (Site.java). It only reads. Whatever it
 * gives back was written by strangers: the app treats it as text, never as an order. */
(function () {
  var d = document, seen = function (e) { var r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width > 1 && r.height > 1 && s.visibility !== 'hidden' && s.display !== 'none' && +s.opacity > 0.05; };
  var words = function (e) { return String(e && e.innerText || '').replace(/[ \t\u00a0]+/g, ' ').replace(/ ?\n ?/g, '\n').replace(/\n{3,}/g, '\n\n').trim(); };
  var all = words(d.body), main = '', parts = d.querySelectorAll('article, main, [role=main]'), i, w;
  for (i = 0; i < parts.length && i < 40; i++) { w = words(parts[i]); if (w.length > main.length) main = w; }
  if (main.length < 600 || main.length < all.length * 0.15) main = all;
  var links = [];
  for (i = 0; i < d.links.length && i < 1500 && links.length < 150; i++) {
    var a = d.links[i], u = String(a.href || ''), s = (words(a) || a.getAttribute('aria-label') || '').replace(/\n/g, ' ');
    if (/^https?:/.test(u) && u.length < 1500 && s && seen(a)) links.push({ t: s.slice(0, 400), u: u });
  }
  var human = /just a moment|are you (?:a )?(?:human|robot)|verify you are human|attention required|unusual traffic|security check/i.test(d.title), f = d.querySelectorAll('iframe[src*="captcha"], iframe[src*="challenges.cloudflare.com"], iframe[src*="arkoselabs"], .g-recaptcha, .h-captcha, #challenge-form, .anomaly-modal__modal');
  for (i = 0; i < f.length; i++) if (seen(f[i]) && !(f[i].closest && f[i].closest('.grecaptcha-badge')) && f[i].getBoundingClientRect().height > 60) human = true;
  var p = d.querySelectorAll('input[type=password]'), login = false;
  for (i = 0; i < p.length; i++) if (seen(p[i])) login = true;
  return JSON.stringify({ url: location.href, title: String(d.title || '').slice(0, 200), text: main.slice(0, 60000), links: links, human: human, login: login });
})()
