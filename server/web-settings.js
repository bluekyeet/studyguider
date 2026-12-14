// Settings: what to study, how to teach it, and AI usage. Library content lives in Library.
import { session, morph } from './web-common.js';
const el = (tag, text = '', className = '') => {
  const node = document.createElement(tag);
  if (text !== '') node.textContent = text;
  if (className) node.className = className;
  return node;
};
const json = body => ({ headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
const when = value => { const d = new Date(value); return isNaN(d) ? '' : d.toLocaleString('en-NZ', { dateStyle: 'medium', timeStyle: 'short' }); };
const number = value => Number(value || 0).toLocaleString('en-NZ');

export async function renderSettings(root, api) {
  const head = el('div', '', 'page-head'); const left = el('div');
  left.append(el('h1', 'Settings'), el('p', 'Choose what you study and how it is taught.'));
  head.append(left); root.append(head);
  // Cards are placed in order up front, then each loads on its own so one failure does not hide the others.
  await Promise.all([appearance, studyTopics, teaching, ...(session.user?.is_admin ? [usage, backgroundCalls, advanced] : [])].map(async build => {
    const card = el('section', '', 'card stack'); root.append(card);
    try { await build(card, api); } catch (error) { card.append(el('p', error.message, 'error')); }
  }));
}

// Light, dark, or the device's own setting. Kept in this browser only; the head of web.html applies it before the first paint.
function appearance(card) {
  card.append(el('h2', 'Appearance'), el('p', 'Choose light or dark, or follow this device’s setting.', 'muted'));
  const read = () => { try { return localStorage.getItem('theme') || 'dark'; } catch { return 'dark'; } };
  const group = el('div', '', 'segmented'); group.setAttribute('role', 'group'); group.setAttribute('aria-label', 'Theme');
  const draw = () => {
    group.replaceChildren();
    for (const [value, label] of [['light', 'Light'], ['dark', 'Dark'], ['system', 'System']]) {
      const b = el('button', label); b.type = 'button'; b.setAttribute('aria-pressed', String(value === read()));
      b.onclick = () => { try { localStorage.setItem('theme', value); } catch {} morph(() => { applyTheme(); draw(); }, { kind: 'theme' }); };   // the whole screen crossfades to the new colours
      group.append(b);
    }
  };
  draw();
  card.append(group);
}

export function applyTheme() {
  let choice = 'dark';
  try { choice = localStorage.getItem('theme') || 'dark'; } catch {}
  const theme = choice === 'system' ? (matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark') : choice;
  document.documentElement.dataset.theme = theme;
  document.querySelector('meta[name=theme-color]')?.setAttribute('content', theme === 'light' ? '#f5f6fa' : '#121318');
}
matchMedia('(prefers-color-scheme: light)').addEventListener?.('change', applyTheme);

async function studyTopics(card, api) {
  card.append(el('h2', 'Topics you’re learning'),
    el('p', 'Each topic you switch on gets a new lesson prepared overnight (New Zealand time). Switching one off keeps its files and history.', 'muted'));
  const note = el('p', '', 'muted'); note.setAttribute('role', 'status'); note.setAttribute('aria-live', 'polite');
  const [subjects, learningTopics] = await Promise.all([api('/subjects'), api('/learning-topics')]);
  const active = new Map(learningTopics.map(learningTopic => [String(learningTopic.topic_id), learningTopic.id]));
  const groups = await Promise.all(subjects.sort((a, b) => (a.kind === 'paper') - (b.kind === 'paper') || a.level - b.level || a.name.localeCompare(b.name))
    .map(async subject => [subject, await api(`/subjects/${subject.id}/topics`)]));
  const topicsById = new Map();
  for (const [subject, topics] of groups) for (const topic of topics) topicsById.set(String(topic.id), { topic, subject });
  if (!topicsById.size) {
    const empty = el('p', '', 'empty'); empty.append('Add a subject and topic in ');
    const link = el('a', 'Library'); link.href = '#library'; empty.append(link, ' first.'); card.append(empty);
    card.append(note); return;
  }
  // Topics being learned are listed compactly; the ones not yet switched on sit in a dropdown, so many topics take little room.
  const list = el('div', '', 'switch-list'); const picker = el('div', '', 'topic-add');
  const levelSel = el('select'), subjectSel = el('select'), select = el('select');
  levelSel.setAttribute('aria-label', 'Level'); subjectSel.setAttribute('aria-label', 'Subject'); select.setAttribute('aria-label', 'Topic to learn');
  const add = el('button', 'Add topic', 'primary'); add.type = 'button';
  picker.append(levelSel, subjectSel, select, add);
  // Only topics not yet switched on are offered, narrowed level → subject → topic so a long list stays short.
  const fill = (sel, items, empty) => {
    const keep = sel.value; sel.replaceChildren();
    for (const [value, label] of items) { const o = el('option', label); o.value = String(value); sel.append(o); }
    if (!items.length) { const o = el('option', empty); o.value = ''; sel.append(o); }
    if (items.some(([value]) => String(value) === keep)) sel.value = keep;
  };
  const free = subject => groups.find(([s]) => s.id === subject.id)[1].filter(topic => !active.has(String(topic.id)));
  const fillTopics = () => {
    const subject = groups.map(([s]) => s).find(s => String(s.id) === subjectSel.value);
    fill(select, subject ? free(subject).map(t => [t.id, t.name + (t.global ? ' (global)' : '')]) : [], 'Every topic is switched on');
    select.disabled = add.disabled = !select.value;
  };
  // University papers sit under one "Papers" choice; NCEA subjects under their level.
  const shelf = subject => subject.kind === 'paper' ? 'papers' : String(subject.level);
  const fillSubjects = () => {
    const here = groups.map(([s]) => s).filter(s => shelf(s) === levelSel.value && free(s).length);
    fill(subjectSel, here.map(s => [s.id, s.name]), '—'); fillTopics();
  };
  const fillLevels = () => {
    const levels = [...new Set(groups.filter(([s]) => free(s).length).map(([s]) => shelf(s)))].sort((a, b) => (a === 'papers') - (b === 'papers') || a - b);
    fill(levelSel, levels.map(n => [n, n === 'papers' ? 'Papers' : `NCEA Level ${n}`]), '—'); fillSubjects();
    levelSel.disabled = subjectSel.disabled = !levels.length;
  };
  levelSel.onchange = fillSubjects; subjectSel.onchange = fillTopics;
  const say = (text, bad) => { note.textContent = text; note.className = bad ? 'error' : 'muted'; };
  const draw = () => {
    list.replaceChildren();
    const shown = [...topicsById].filter(([id]) => active.has(id));
    if (!shown.length) list.append(el('p', 'No topics yet. Add one below to get a lesson each night.', 'muted'));
    for (const [id, { topic, subject }] of shown) {
      const row = el('div', '', 'topic-row'); const name = el('span', topic.name, 'topic-name');
      const meta = el('span', subject.kind === 'paper' ? subject.name : `Level ${subject.level} · ${subject.name}`, 'muted topic-meta');
      const text = el('div', '', 'topic-text'); text.append(name, meta);
      const remove = el('button', 'Switch off', 'danger'); remove.type = 'button'; remove.setAttribute('aria-label', `Stop learning ${topic.name}`);
      row.append(text, ...(topic.global ? [el('span', 'Global', 'chip')] : []), remove); list.append(row);
      remove.onclick = async () => {
        remove.disabled = true; say('Saving…');
        try { await api(`/learning-topics/${active.get(id)}`, { method: 'DELETE' }); active.delete(id); say('Saved'); draw(); }
        catch (error) { say(error.message, true); remove.disabled = false; }
      };
    }
    fillLevels();
  };
  add.onclick = async () => {
    const id = select.value; if (!id) return;
    add.disabled = select.disabled = true; say('Saving…');
    try { active.set(id, (await api('/learning-topics', { method: 'POST', ...json({ topic_id: Number(id) }) })).id); say('Saved'); }
    catch (error) { say(error.message, true); }
    draw();
  };
  draw();
  card.append(list, picker);
  card.append(note);
}

// How explanations read: tone, reading level and pace. Not a "learning style": matching lessons to a preferred modality
// (visual, auditory...) has no experimental support, so the choices here never change what is taught or how it is practised.
async function teaching(card, api) {
  card.append(el('h2', 'How explanations read'),
    el('p', 'Choose the tone, reading level and pace of lessons and explanations. Every lesson still uses what helps everyone remember: questions before and after reading, worked examples that fade, and spaced review.', 'muted'));
  const [chosen, profile] = await Promise.all([api('/teaching-preferences'), api('/style-profile')]);
  const note = el('p', '', 'muted'); note.setAttribute('role', 'status'); note.setAttribute('aria-live', 'polite');
  const labels = { tone: 'Tone', reading_level: 'Reading level', pace: 'Pace' };
  const names = { warm: 'Warm', neutral: 'Neutral', direct: 'Direct', plain: 'Plain words', standard: 'Standard', technical: 'Technical', small: 'Small steps', brisk: 'Brisk' };
  const current = { tone: chosen.tone, reading_level: chosen.reading_level, pace: chosen.pace };
  for (const key of Object.keys(labels)) {
    const group = el('div', '', 'segmented'); group.setAttribute('role', 'group'); group.setAttribute('aria-label', labels[key]);
    const draw = () => {
      group.replaceChildren();
      for (const value of Object.keys(chosen.options[key])) {
        const b = el('button', names[value] || value); b.type = 'button'; b.title = chosen.options[key][value]; b.setAttribute('aria-pressed', String(current[key] === value));
        b.onclick = async () => {
          current[key] = value; draw(); note.textContent = 'Saving…'; note.className = 'muted';
          try { await api('/teaching-preferences', { method: 'PUT', ...json(current) }); note.textContent = 'Saved'; }
          catch (error) { note.textContent = error.message; note.className = 'error'; }
        };
        group.append(b);
      }
    };
    draw();
    const row = el('div', '', 'stack'); row.append(el('h3', labels[key]), group); card.append(row);
  }
  // Notes written before these choices existed are kept and still used, for tone, language and pace only.
  const area = el('textarea'); area.rows = 3; area.maxLength = 50000; area.value = profile.content; area.setAttribute('aria-label', 'Other notes on language and tone');
  const save = el('button', 'Save notes'); const bar = el('div', '', 'toolbar'); bar.append(save);
  save.onclick = async () => {
    save.disabled = true; note.textContent = 'Saving…'; note.className = 'muted';
    try { await api('/style-profile', { method: 'PUT', ...json({ content: area.value }) }); note.textContent = 'Saved'; }
    catch (error) { note.textContent = error.message; note.className = 'error'; }
    finally { save.disabled = false; }
  };
  const details = el('details'); details.open = !!profile.content.trim();
  details.append(el('summary', 'Other notes (language, examples you relate to)'), area, bar);
  card.append(details, note);
}

async function usage(card, api) {
  card.append(el('h2', 'AI usage'),
    el('p', 'Calls, errors and the token counts the gateway reports. This is not a bill: dollar costs are not available.', 'muted'));
  const days = el('select'); for (const n of [1, 7, 30, 90, 365]) days.add(new Option(n === 1 ? 'Last 24 hours' : `Last ${n} days`, n, n === 30, n === 30));
  const label = el('label', 'Period', 'stack'); label.append(days);
  const out = el('div', '', 'stack'); const recent = el('ul', '', 'list');
  // Only the first three calls show; the rest sit behind a blur until "View more".
  const fold = el('div', '', 'fold'); const veil = el('div', '', 'fold-veil'); veil.setAttribute('aria-hidden', 'true');
  const more = el('button', 'View more', 'fold-more'); more.type = 'button'; more.hidden = true;
  fold.append(recent, veil);
  card.append(label, out, el('h3', 'Recent calls'), fold, more);
  let open = false;
  const fit = () => {
    const rows = [...recent.children];
    const folds = rows.length > 3;
    more.hidden = !folds; veil.hidden = !folds || open;
    more.textContent = open ? 'Show less' : 'View more'; more.setAttribute('aria-expanded', String(open));
    // A sliver of the fourth row stays under the blur so it is clear there is more.
    fold.style.maxHeight = !folds || open ? `${recent.scrollHeight}px` : `${rows[3].offsetTop - rows[0].offsetTop + 40}px`;
  };
  more.onclick = () => { open = !open; fit(); };
  async function load() {
    const data = await api(`/usage?days=${encodeURIComponent(days.value)}`);
    out.replaceChildren();
    if (data.failure_warning) out.append(el('p', data.failure_warning, 'chip bad'));
    const stats = el('div', '', 'stat-row');
    for (const [value, name] of [[data.calls, 'Calls'], [data.errors, 'Errors'], [data.prompt_tokens, 'Prompt tokens'], [data.completion_tokens, 'Reply tokens']]) {
      const stat = el('div', '', 'stat'); stat.append(el('b', number(value)), el('span', name)); stats.append(stat);
    }
    out.append(stats);
    if (data.warning) out.append(el('p', data.warning, 'muted'));
    if (data.by_model.length) {
      const list = el('ul', '', 'list');
      for (const row of data.by_model) { const li = el('li'); li.append(el('span', row.model, 'grow'), el('span', `${number(row.calls)} calls · ${number(row.errors)} errors`, 'muted')); list.append(li); }
      out.append(list);
    }
    recent.replaceChildren();
    const rows = await api('/usage/recent?limit=20');
    if (!rows.length) recent.append(el('li', 'No calls recorded yet.', 'empty'));
    for (const row of rows) {
      const li = el('li'); const text = el('div', '', 'grow');
      text.append(el('strong', row.task), el('div', `${row.model} · ${when(row.created_at)}${row.error ? ` · ${row.error}` : ''}`, 'muted'));
      li.append(text, el('span', row.outcome, `chip ${row.outcome === 'error' ? 'bad' : 'ok'}`)); recent.append(li);
    }
    open = false; requestAnimationFrame(fit);
  }
  days.onchange = () => load().catch(error => out.replaceChildren(el('p', error.message, 'error')));
  await load();
}

// How many background model calls may run at once (restoring maths from page images, splitting questions for rapid practice).
async function backgroundCalls(card, api) {
  card.append(el('h2', 'Background AI calls'));
  const view = await api('/admin/server-settings');
  const number = el('input'); number.type = 'number'; number.min = '1'; number.max = String(view.max); number.value = String(view.model_workers);
  number.setAttribute('aria-label', 'Background AI calls at once');
  const label = el('label', 'At most this many at once', 'stack'); label.append(number);
  const save = el('button', 'Save', 'primary'); save.type = 'button';
  const reset = el('button', 'Use the starting value'); reset.type = 'button';
  const where = el('p', '', 'muted'); const note = el('p', '', 'state'); note.setAttribute('role', 'status');
  const show = v => {
    number.value = String(v.model_workers);
    where.textContent = v.source === 'administrator' ? `Set here. The starting value is ${v.environment_value ?? v.default} (${v.environment_value ? 'from STUDYGUIDER_MODEL_WORKERS' : 'the built-in default'}).`
      : v.source === 'environment' ? 'From STUDYGUIDER_MODEL_WORKERS on the server, until you set it here.' : `The built-in default (${v.default}), until you set it here.`;
    reset.hidden = v.source !== 'administrator';
  };
  const send = async value => {
    save.disabled = reset.disabled = true;
    try { show(await api('/admin/server-settings', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ model_workers: value }) })); note.textContent = 'Saved. It applies from the next background call; no restart needed.'; }
    catch (error) { note.textContent = error.message || 'Could not save.'; }
    finally { save.disabled = reset.disabled = false; }
  };
  save.onclick = () => { const value = Number(number.value); if (Number.isInteger(value) && value >= 1 && value <= view.max) send(value); else note.textContent = `Choose a whole number from 1 to ${view.max}.`; };
  reset.onclick = () => send(null);
  const row = el('div', '', 'toolbar'); row.append(label, save, reset);
  card.append(el('p', view.note, 'muted'), row, where, note);
  show(view);
}

async function advanced(card) {
  card.append(el('h2', 'More tools'),
    el('p', 'Question checks, marking checks, diagram management, exam assembly and saved-lesson history are still in the original manager. Everyday study, files and settings are all on this site.', 'muted'));
  const link = el('a', 'Open advanced tools'); link.href = '/manage'; card.append(link);
}
