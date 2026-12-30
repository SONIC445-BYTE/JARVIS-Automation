/* The chat with an online AI, without the screen: what is sent, how the stream of an answer is read,
 * what an error means. Both services speak the same language ("chat/completions"). The key never comes
 * here: the Android part adds it (Ask.java). */
(function (root) {
'use strict';
const SERVICES = {
  google: { name: 'Google Gemini', model: 'gemini-flash-latest', key: 'https://aistudio.google.com/apikey', pictures: true },
  groq: { name: 'Groq', model: 'openai/gpt-oss-120b', key: 'https://console.groq.com/keys', pictures: false }
};
const LANG = { en: 'English', hi: 'Hindi', bn: 'Bengali' };
const LONGEST = 24000;  // letters of the talk so far that go along

function system(o) {
  return [`You are JARVIS, an assistant in a phone app. Today is ${o.date}. Answer in the language of the question; if that is unclear, in ${LANG[o.lang] || 'English'}.`,
    'Answer first, then explain. Keep it short unless asked for more. Simple words. You may use lists, bold, code blocks and small tables.',
    'You can only write here. You cannot open apps, search the web, send or set anything; say so if asked. Say it when you are not sure, and never invent a source, a link or a number.',
    'Never give medical facts such as doses, treatments, normal values or interactions: say that these must be looked up in a reference. If a message seems to be about a real patient, do not work on it and say why.',
    o.name ? `The person is called ${o.name}.` : '', o.rules ? `The person's own rules for you:\n${o.rules}` : ''].filter(Boolean).join('\n');
}
/* what is sent; msgs: [{who:'me'|'ai', text, pics:[data urls]}] */
function body(msgs, o) {
  const out = []; let size = 0;
  for (let i = msgs.length - 1; i >= 0; i--) {
    const m = msgs[i];
    if (m.local || !m.text && !(m.pics || []).length) continue;
    size += m.text.length; if (size > LONGEST && out.length) break;
    const pics = SERVICES[o.service].pictures ? (m.pics || []).filter(Boolean) : [];
    out.unshift({ role: m.who === 'me' ? 'user' : 'assistant', content: pics.length ? [{ type: 'text', text: m.text || 'What is this?' }, ...pics.map(url => ({ type: 'image_url', image_url: { url } }))] : m.text });
  }
  while (out.length && out[0].role !== 'user') out.shift();
  const b = { model: o.model, stream: true, stream_options: { include_usage: true }, messages: [{ role: 'system', content: system(o) }, ...out] };
  if (o.effort && !o.plain) b.reasoning_effort = o.effort;
  return b;
}
/* reads the stream line by line: feed(line) gives the new words */
function reader() {
  const r = { text: '', use: null, end: '', bad: '',
    feed(line) {
      if (!line.startsWith('data:')) return '';
      const s = line.slice(5).trim(); if (!s || s === '[DONE]') return '';
      let x; try { x = JSON.parse(s); } catch (e) { return ''; }
      if (Array.isArray(x)) x = x[0] || {};
      if (x.error) { r.bad = problem(x.error.code || 500, JSON.stringify(x)); return ''; }
      const u = x.usage || (x.x_groq && x.x_groq.usage); if (u) r.use = { in: u.prompt_tokens || 0, out: (u.total_tokens || 0) - (u.prompt_tokens || 0) || u.completion_tokens || 0 };
      const c = x.choices && x.choices[0]; if (!c) return '';
      if (c.finish_reason) r.end = c.finish_reason;
      const d = typeof (c.delta && c.delta.content) === 'string' ? c.delta.content : '';
      r.text += d; return d;
    } };
  return r;
}
/* a short code the page has words for */
function problem(status, text) {
  const t = String(text || '').toLowerCase();
  if (/location is not supported|unsupported_country|country.{0,30}not supported/.test(t)) return 'place';
  if (status === 401 || status === 403 || /api key not valid|api_key_invalid|invalid api key/.test(t)) return 'key';
  if (status === 429) return 'limit';
  if (status === 404 || /model.{0,40}(not found|not exist|decommission|no longer)/.test(t)) return 'model';
  if (status === 413 || /too large|context.{0,12}length|token limit|maximum context/.test(t)) return 'big';
  if (status === 400 && /reasoning|thinking/.test(t)) return 'effort';
  if (status === 0) return 'offline';
  return status >= 500 ? 'busy' : 'failed';
}
function models(service, text) {
  let l; try { l = JSON.parse(text).data.map(m => String(m.id).replace(/^models\//, '')); } catch (e) { return []; }
  const no = service === 'google' ? /image|tts|audio|live|embed|veo|imagen|robotic|computer|lyria|learnlm|aqa|music|transcri|speech/ : /whisper|tts|guard|orpheus|safeguard|embed|speech/;
  return l.filter(m => !no.test(m) && (service !== 'google' || /^(gemini|gemma)/.test(m))).sort((a, b) => /latest/.test(b) - /latest/.test(a) || a.localeCompare(b));
}
const title = s => { const t = s.trim().replace(/\s+/g, ' '); return [...t].length > 42 ? [...t].slice(0, 40).join('').replace(/\s\S*$/, '') + '…' : t; };
/* finished sentences of a growing text: [done, rest] */
function sentences(s) { const m = s.match(/^[\s\S]*(?:[.!?।](?=\s)|\n)/); return m ? [m[0].split(/(?<=[.!?।])\s+|\n+/).filter(x => x.trim()), s.slice(m[0].length)] : [[], s]; }
/* Was it an open question that only sounds like an order? "what is the time complexity of merge sort" */
function open(x, said) {
  const s = said.trim().toLowerCase().replace(/[?.!।]+$/, ''), n = s.split(/\s+/).length, about = /\b(?:of|history|meaning|formula|complexity|works?|why|difference|explain|definition)\b/;
  switch (x.do) {
    case 'time': return n > 7 || about.test(s);
    case 'date': return !x.at && (n > 7 || about.test(s));
    case 'volume': return x.to === undefined && !x.by && n > 2;
    case 'battery': return n > 8 || about.test(s);
    case 'timer': return !x.seconds && !/^(?:please )?(?:set|start|put|make|ek|a)\b|(?:lagao|laga do|dao|लगाओ|लगा दो|দাও|timer)$/.test(s);
    case 'alarm': return !x.at && !/^(?:please )?(?:set|start|put|make|wake|ek|an?)\b|(?:lagao|laga do|dao|लगाओ|लगा दो|দাও|alarm)$/.test(s);
    case 'remind': return !x.at && /^(?:what|why|how|who|when|where|which)\b/.test(x.text || '');
    case 'call': return (x.who || '').split(/\s+/).length > 4;
    default: return false;
  }
}
root.JarvisAsk = { open, SERVICES, body, reader, problem, models, title, sentences, system };
if (typeof module !== 'undefined') module.exports = root.JarvisAsk;
})(typeof window === 'undefined' ? globalThis : window);
