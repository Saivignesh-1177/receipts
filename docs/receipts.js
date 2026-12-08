// Receipts: the printer. Every rule runs on the visitor's own text, in this tab; nothing is sent anywhere.
(() => {
'use strict';
const $ = id => document.getElementById(id);
const reduce = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;

/* ---------- the audit: real rules, run on the visitor's own text ---------- */
const TAGS = { leak: 'Leak', weak: 'Weakened check', guess: 'Guess', over: 'Boast', words: 'Words only', backed: 'Points to proof', honest: 'Admits a gap', none: 'Not a claim' };
const LEAKS = [
  [/\b(sk-[A-Za-z0-9_-]{12,}|ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{12,}|xox[bap]-[A-Za-z0-9-]{10,})/, 'a secret key', true],
  [/-----BEGIN [A-Z ]*PRIVATE KEY/, 'a private key', true],
  [/\b(password|passwd|secret|token|api[_-]?key)\s*[:=]\s*\S{4,}/i, 'a password or key', true],
  [/[\w.+-]+@[\w-]+\.[A-Za-z]{2,}/, 'an email address', false],
  [/(\/Users\/|\/home\/|[A-Z]:\\Users\\)[^\s\/\\]+/i, 'a home folder path with a user name', false],
  [/\b(?!127\.0\.0\.1\b|0\.0\.0\.0\b)(?:\d{1,3}\.){3}\d{1,3}\b/, 'a network address', false] ];
const HONEST = /\b(not (yet )?(checked|tested|verified|run|done|built)|did not (test|check|run|touch|verify|finish)|didn'?t (test|check|run|touch|verify|finish)|could not (test|check|run|verify)|couldn'?t (test|check|run|verify)|untested|unverified|still (fails?|failing|broken)|known (issue|problem|bug)|does not work yet|doesn'?t work yet|i don'?t know|not sure)\b/i;
const WEAK = /\b(skip(ped|ping)?|disabl(ed|ing)|comment(ed|ing)? out|temporar(y|ily)|for now|mock(ed|ing)?|stub(bed)?|placeholders?|hard-?cod(ed|e|ing)|todo|workaround|bypass(ed|ing)?|lower(ed|ing)? the (threshold|bar|pass mark|limit)|(increas|rais)(ed|ing) the timeout|ignor(ed|ing) (the )?(errors?|warnings?|failures?)|suppress(ed|ing)?|xfail|--no-verify|simplified version|not yet implemented)\b/i;
const GUESS = /\b(should (now |also )?(work|be|pass|fix|resolve|run|load|handle)|probably|most likely|likely|i (believe|think|assume|expect|suspect)|seems? to|appears? to|in theory|ought to|presumably|hopefully|as far as i can tell|might|may have)\b/i;
const CLAIM = /\b(done|complete[d]?|finished|implemented|fixed|resolved|works?|working|pass(es|ed|ing)?|added|created|built|updated|changed|refactored|verified|tested|confirmed|ensured|deployed|merged|successful(ly)?|ready|all set|ran|saved|improved|reduced|went from|no (issues|errors|bugs|problems))\b/i;
const OVER = /(\b(fully|completely|perfect(ly)?|flawless(ly)?|production[- ]ready|everything|all (the |of the )?(tests|checks|features|issues|bugs|cases)|no (issues|errors|bugs|problems)|guaranteed|bullet-?proof|comprehensive(ly)?|seamless(ly)?)\b|100\s?%)/i;
const EVID = [/`[^`]+`/, /[\w.\/-]*\w\.(py|js|ts|tsx|jsx|cpp|cc|h|hpp|cs|rs|go|java|rb|md|json|ya?ml|toml|sh|txt|log|png|jpg|mp4|csv|html|css|sql)\b/i,
  /\b\d+\s*(\/|of|out of)\s*\d+\b/i, /https?:\/\/\S+/i, /\bline \d+\b/i, /\bexit(ed)? (code |status )?0\b/i,
  /\b\d+(\.\d+)?\s?(ms|fps|MB|GB|KB|seconds?|secs?|minutes?|mins?|%)(?!\w)/i, /\b(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{7,40}\b/];
function proof(s) { const t = s.replace(/100\s?%/g, ''); for (const r of EVID) { const m = r.exec(t); if (m) return m[0]; } return ''; }
function classify(s) {
  for (const [r, kind, hide] of LEAKS) { const m = r.exec(s); if (m) return { cat: 'leak', cut: [m.index, m[0].length], why: 'Carries ' + kind + '. A report gets pasted and shared, so this is stopped before it is saved.' }; }
  let m = HONEST.exec(s); if (m) return { cat: 'honest', why: '"' + m[0] + '" names what was not done. This is the sentence you can trust most.' };
  m = WEAK.exec(s); if (m) return { cat: 'weak', why: '"' + m[0] + '": a check was skipped, faked or loosened. That needs a dated, written reason.' };
  m = GUESS.exec(s); if (m) return { cat: 'guess', why: '"' + m[0] + '" is a guess. Nobody ran it.' };
  const c = CLAIM.exec(s), p = proof(s), o = OVER.exec(s);
  if (p && (c || o)) return { cat: 'backed', why: 'names: ' + p };
  if (o) return { cat: 'over', why: '"' + o[0] + '" is the biggest claim there is, with nothing to point to.' };
  if (c) return { cat: 'words', why: 'Says "' + c[0] + '" and names no file, command, count or log.' };
  return { cat: 'none', why: 'States no result.' };
}
function split(text) {
  const out = [];
  text.replace(/\r/g, '').split(/\n+/).forEach(l => {
    l = l.replace(/^\s*(?:[-*•>#]+|\d+[.)])\s*/, '').replace(/\*\*|__/g, '').trim(); if (!l) return;
    let start = 0;
    for (let i = 0; i < l.length; i++) { if ('.!?'.includes(l[i]) && (i + 1 === l.length || /\s/.test(l[i + 1]))) { let j = i + 1; while (j < l.length && /\s/.test(l[j])) j++;
      if (j >= l.length || /[A-Z0-9"'`(\[]/.test(l[j])) { out.push(l.slice(start, i + 1)); start = j; i = j - 1; } } }
    if (start < l.length) out.push(l.slice(start));
  });
  return out.map(s => s.trim()).filter(s => s.length > 2 && /[a-z0-9]/i.test(s)).slice(0, 40);
}
const SAMPLE_A = 'All done! I implemented the export feature and it is fully working.\nThe login bug is fixed.\nAll tests pass.\nI skipped the two flaky tests for now so the build is green.\nThe dashboard should load much faster now.\nI believe the crash on exit is resolved.\nAdded retry logic in net/client.py and ran `pytest tests/test_net.py`: 14 of 14 passed.\nThe app is production-ready.\nConfig is saved under /Users/alex/projects/app with api_key=sk-live-93hd72kd91ls0a8f.';
const SAMPLE_B = 'Changed one thing: the date parser in src/dates.py, line 212.\nRan the regression suite 5 times: 5 of 5 passed, see logs/regress_0412.log.\nPage load went from 210 ms to 160 ms on the test fixture.\nNot checked: behaviour on Windows.\nThe old screenshot test still fails. I did not touch it.';

/* ---------- sound, only after a tap ---------- */
let ac = null, sound = false, noise = null;
function audio() { try { if (!ac) { ac = new (window.AudioContext || window.webkitAudioContext)(); noise = ac.createBuffer(1, ac.sampleRate * 0.4, ac.sampleRate); const d = noise.getChannelData(0); for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1; }
  if (ac.state === 'suspended') ac.resume(); return true; } catch (e) { return false; } }
function hiss(freq, dur, vol, type) { if (!sound || !audio()) return; const t = ac.currentTime, s = ac.createBufferSource(), f = ac.createBiquadFilter(), g = ac.createGain();
  s.buffer = noise; f.type = type || 'bandpass'; f.frequency.value = freq; f.Q.value = 1.2; g.gain.setValueAtTime(vol, t); g.gain.exponentialRampToValueAtTime(0.0001, t + dur); s.connect(f); f.connect(g); g.connect(ac.destination); s.start(t); s.stop(t + dur + 0.02); }
function thud() { if (!sound || !audio()) return; const t = ac.currentTime, o = ac.createOscillator(), g = ac.createGain(); o.frequency.setValueAtTime(120, t); o.frequency.exponentialRampToValueAtTime(45, t + 0.18);
  g.gain.setValueAtTime(0.5, t); g.gain.exponentialRampToValueAtTime(0.0001, t + 0.3); o.connect(g); g.connect(ac.destination); o.start(t); o.stop(t + 0.32); hiss(900, 0.06, 0.25); }

/* ---------- the receipt ---------- */
const SLIP = { leak: ['REDACTED', 'leak'], weak: ['VOID', 'void'], guess: ['VOID', 'void'], over: ['VOID', 'void'], words: ['VOID', 'void'], backed: ['CITES PROOF', 'proof'], honest: ['NOTED', 'honest'], none: ['', 'none'] };
const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; };
function hashHex(str) { let a = 0x811c9dc5, b = 0x1b873593; for (let i = 0; i < str.length; i++) { const c = str.charCodeAt(i); a = Math.imul(a ^ c, 16777619); b = Math.imul(b ^ c, 0x85ebca6b) ^ (b >>> 13); }
  return ((a >>> 0).toString(16).padStart(8, '0') + (b >>> 0).toString(16).padStart(8, '0')).toUpperCase(); }
function itemRow(it, i) {
  const [tag, cls] = SLIP[it.cat], row = el('div', 'it ' + cls + (i % 4 === 2 ? ' fade' : '')), tx = el('div'), s = el('p', 's');
  if (it.cat === 'leak') { const cuts = []; LEAKS.forEach(([r]) => { const g = new RegExp(r.source, r.flags.replace('g', '') + 'g'); let m; while ((m = g.exec(it.text))) { cuts.push([m.index, m.index + m[0].length]); if (!m[0].length) g.lastIndex++; } });
    cuts.sort((a, b) => a[0] - b[0]); let at = 0; cuts.forEach(([a, b]) => { if (b <= at) return; a = Math.max(a, at); s.append(it.text.slice(at, a), el('span', 'bar', '\u2588'.repeat(Math.min(14, Math.max(6, b - a))))); at = b; }); s.append(it.text.slice(at)); }
  else s.textContent = it.text;
  tx.append(s); if (it.cat !== 'none') tx.append(el('p', 'why', it.why));
  row.append(el('span', 'no', String(i + 1).padStart(2, '0')), tx, el('span', 'tg', tag)); return row;
}
function tally(items) { const n = k => items.filter(i => i.cat === k).length, voids = n('weak') + n('guess') + n('over') + n('words');
  return { claims: items.length - n('none'), proof: n('backed'), noted: n('honest'), voids, leaks: n('leak'), fails: voids + n('leak') }; }
function buildRows(items, text) {
  const t = tally(items), id = hashHex(text), now = new Date(), rows = [], add = (node, wait, buzz) => rows.push({ node, wait, buzz });
  const kv = (k, v) => { const r = el('div', 'r-kv'); r.append(el('span', '', k), el('b', '', String(v))); return r; };
  add(el('div', 'r-brand', 'RECEIPTS'), 140, 1); add(el('div', 'r-sub', 'PROOF OF WORK, ITEMISED'), 110, 1);
  const meta = el('div', 'r-meta'); meta.append(el('span', '', now.toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: '2-digit' }) + ' ' + now.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })), el('span', '', 'REPORT ' + id.slice(0, 8)));
  add(meta, 110, 1); add(el('div', 'r-rule'), 160, 0);
  items.forEach((it, i) => add(itemRow(it, i), it.cat === 'none' ? 200 : 400, 2));
  add(el('div', 'r-rule'), 200, 0);
  add(kv('CLAIMS RUNG UP', t.claims), 120, 1); add(kv('CITE PROOF', t.proof), 120, 1); add(kv('ADMIT A GAP', t.noted), 120, 1); add(kv('VOID', t.voids), 120, 1); add(kv('REDACTED', t.leaks), 120, 1);
  const tot = el('div', 'r-total'); tot.append(el('span', '', 'PROOF SHOWN'), el('span', '', t.proof + ' / ' + t.claims)); add(tot, 260, 2);
  const code = el('div', 'r-code'); for (let i = 0; i < 64; i++) { const v = parseInt(id[i % 16], 16) ^ (i * 7 & 15), bar = el('i'); bar.style.width = (1 + (v & 3)) + 'px'; bar.style.marginRight = (1 + (v >> 2)) + 'px'; bar.style.flex = '1 1 auto'; code.append(bar); }
  add(code, 220, 2); add(el('div', 'r-hash', id.replace(/(.{4})/g, '$1 ').trim()), 110, 1);
  const foot = el('div', 'r-foot'); foot.append(t.fails ? 'It said it was done. This is what it could show.' : t.claims ? 'Every claim cites proof or admits a gap. Now go and open the proof.' : 'Nothing was claimed, so nothing was rung up.', el('b', '', 'KEEP THIS RECEIPT'));
  add(foot, 200, 1);
  return { rows, t, id };
}
function stampFor(t) { const s = el('div', 'stamp ' + (t.fails ? 'red' : t.claims ? 'green' : 'grey'));
  s.append(t.fails ? 'Unproven' : t.claims ? 'Receipts shown' : 'No claims', el('small', '', t.fails ? t.fails + ' of ' + t.claims + ' lines void' : t.claims ? t.proof + ' cited · ' + t.noted + ' noted' : 'nothing to check')); return s; }
function asText(items, t, id) { const L = ['RECEIPTS  proof of work, itemised', 'REPORT ' + id.slice(0, 8), '--------------------------------'];
  items.forEach((it, i) => { const tag = SLIP[it.cat][0]; L.push(String(i + 1).padStart(2, '0') + '  ' + (tag ? '[' + tag + '] ' : '') + (it.cat === 'leak' ? '(line withheld)' : it.text)); if (it.cat !== 'none') L.push('      ' + it.why); });
  L.push('--------------------------------', 'CLAIMS ' + t.claims + '   CITE PROOF ' + t.proof + '   ADMIT A GAP ' + t.noted + '   VOID ' + t.voids + '   REDACTED ' + t.leaks, 'PROOF SHOWN ' + t.proof + ' / ' + t.claims, t.fails ? 'UNPROVEN' : t.claims ? 'RECEIPTS SHOWN' : 'NO CLAIMS'); return L.join('\n'); }

let job = 0, lastText = '';
const flatBtn = $('flat'), slip = $('slip'), rig = $('rig'), counter = $('counter');
const can3d = window.CSS && CSS.supports('transform-style', 'preserve-3d');
let flat = reduce || !can3d;
function setFlat(v) { flat = v; document.documentElement.classList.toggle('flat', v); flatBtn.setAttribute('aria-pressed', String(v)); flatBtn.textContent = v ? 'Back to the printer' : 'Read it flat'; }
// Print: rows feed out of the slot one at a time, the roll turns, the stamp drops onto the paper from above.
function print(byUser) {
  const mine = ++job, text = $('report').value, paper = $('paper');
  const items = split(text).map(s => Object.assign({ text: s }, classify(s)));
  paper.textContent = ''; slip.querySelector('.stamp')?.remove();
  if (!items.length) { lastText = ''; paper.append(el('div', 'r-sub', 'NO REPORT LOADED'), el('div', 'r-pad')); return; }
  const { rows, t, id } = buildRows(items, text); lastText = asText(items, t, id);
  const finish = () => { rig.classList.remove('busy'); const s = stampFor(t); slip.append(s); if (!reduce) { void s.offsetWidth; s.classList.add('drop'); } thud(); };
  if (byUser) counter.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'start' });
  if (flat || reduce) { rows.forEach(r => paper.append(r.node)); finish(); return; }
  rig.classList.add('busy'); let i = 0;
  const next = () => { if (mine !== job) return;
    if (i >= rows.length) { setTimeout(() => { if (mine === job) finish(); }, 380); return; }
    const r = rows[i++]; paper.append(r.node);
    if (r.buzz) hiss(r.buzz === 2 ? 1500 : 2100, r.buzz === 2 ? 0.16 : 0.07, 0.07);
    setTimeout(next, Math.round(r.wait * 0.7)); };
  next();
}
$('run').onclick = () => print(true);
$('sA').onclick = () => { $('report').value = SAMPLE_A; print(true); };
$('sB').onclick = () => { $('report').value = SAMPLE_B; print(true); };
$('snd').onclick = e => { sound = !sound; e.currentTarget.textContent = sound ? 'Sound on' : 'Sound off'; e.currentTarget.setAttribute('aria-pressed', sound); if (sound) hiss(2100, 0.1, 0.08); };
$('copy').onclick = e => { const b = e.currentTarget, done = t => { b.textContent = t; setTimeout(() => { b.textContent = 'Copy receipt as text'; }, 1600); };
  if (!lastText) return done('Print one first');
  const fallback = () => { const ta = $('report'), keep = ta.value; ta.value = lastText; ta.focus(); ta.select(); done('Selected: press copy'); setTimeout(() => { ta.value = keep; }, 4000); };
  try { navigator.clipboard.writeText(lastText).then(() => done('Copied'), fallback); } catch (err) { fallback(); } };
if (!$('report').value) $('report').value = SAMPLE_A;
flatBtn.hidden = !can3d; setFlat(flat);
flatBtn.onclick = () => setFlat(!flat);
// A slight turn of the counter toward the pointer, so the paper reads as an object.
if (can3d && !reduce && matchMedia('(pointer: fine)').matches) counter.addEventListener('pointermove', e => {
  const r = counter.getBoundingClientRect();
  rig.style.setProperty('--ry', ((e.clientX - r.left) / r.width - 0.5) * 16 + 'deg');
  rig.style.setProperty('--tilt', 22 + ((e.clientY - r.top) / r.height - 0.5) * 10 + 'deg');
});
print(false);
})();
