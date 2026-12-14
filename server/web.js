import {startTestSystem} from './web-report.js';
import {renderHome} from './web-home.js';
import {renderLessons} from './web-lessons.js';
import {renderReviews} from './web-reviews.js';
import {renderExams} from './web-exams.js';
import {renderLibrary} from './web-library.js';
import {renderSettings} from './web-settings.js';
import {renderAccount} from './web-account.js';
import {renderGame} from './web-game.js';
import {renderPlan} from './web-plan.js';
import {session, avatar, library, LIBRARY_PATHS, morph, canMorph} from './web-common.js';

const $ = id => document.getElementById(id);
async function api(path, options={}) {
  if (library.global() && LIBRARY_PATHS.test(path.split('?')[0])) options = {...options, headers: {...options.headers, 'X-Library': 'global'}};
  const response = await fetch(path,{credentials:'same-origin',...options});
  if (!response.ok) {
    const data = await response.json().catch(()=>({}));
    const failure = new Error(typeof data.detail === 'string' ? data.detail : `Request failed (${response.status})`);
    failure.status = response.status;
    throw failure;
  }
  return response.status === 204 ? null : response.json();
}
let ready = false;
let activePage = '';
let cleanup = null;
// Where each page sits, so a page entered from further down the menu arrives from below and one from above arrives from above.
// On a phone the menu runs sideways, so the same order becomes left and right. Going deeper in a page (a topic, a lesson) or to a
// later tab arrives from the right; going back arrives from the left.
const PAGES = ['home', 'plan', 'lessons', 'reviews', 'exams', 'rewards', 'library', 'settings', 'account'];
const SUBS = ['', 'rapid', 'revision', 'gacha', 'shop', 'boards'];
const place = (page, sub, params) => ({ page: PAGES.indexOf(page), sub: Math.max(0, SUBS.indexOf(sub)), depth: ['subject', 'topic', 'lesson'].filter(key => params.get(key)).length });
let lastPlace = null;
let routeId = 0;
function arrival(now) {
  const was = lastPlace; lastPlace = now;
  if (!was) return [0, 14];
  const sign = n => n > 0 ? 1 : n < 0 ? -1 : 0;
  if (now.page !== was.page) {
    const step = sign(now.page - was.page) * 22;
    return matchMedia('(max-width:800px)').matches ? [step, 0] : [0, step];
  }
  const step = sign(now.depth - was.depth) || sign(now.sub - was.sub);
  return step ? [step * 28, 0] : [0, 14];
}
// One indicator glides between nav links instead of each link lighting up on its own.
function placePill() {
  const nav = document.querySelector('.sidebar nav');
  const current = nav?.querySelector('a[aria-current=page]');
  if (!nav || !current || !current.offsetWidth) return;
  let pill = nav.querySelector('.nav-pill');
  const first = !pill;
  if (first) {
    pill = document.createElement('span'); pill.className = 'nav-pill'; pill.setAttribute('aria-hidden', 'true');
    pill.style.transition = 'none'; nav.prepend(pill); nav.classList.add('has-pill');
  }
  pill.style.width = current.offsetWidth + 'px'; pill.style.height = current.offsetHeight + 'px';
  pill.style.transform = `translate(${current.offsetLeft}px,${current.offsetTop}px)`;
  if (first) requestAnimationFrame(() => requestAnimationFrame(() => { pill.style.transition = ''; }));
}
window.addEventListener('resize', placePill);
// Without View Transitions: the old page is kept, pinned where it was on screen, and the two slide side by side as one strip
// (step 1 pushes left, -1 pops right), each travelling the whole content column so it leaves the column entirely.
function slide(old, fresh, step, y) {
  const view = $('view'), column = view.closest('main');
  view.style.setProperty('--vt-w', column.clientWidth + 'px'); column.classList.add('sliding');
  old.classList.add('leaving', step > 0 ? 'out-left' : 'out-right'); old.style.top = -y + 'px'; old.style.height = y + innerHeight + 'px';
  fresh.classList.add('morphed', step > 0 ? 'in-right' : 'in-left');
  // The pane keeps a screen's height while the new page is still filling in, so the old one is not clipped short.
  view.classList.add('swapping'); view.style.minHeight = innerHeight + 'px'; view.prepend(old);
  setTimeout(() => {
    old.remove(); fresh.classList.remove('in-right', 'in-left');
    if (!view.querySelector('.leaving')) { view.classList.remove('swapping'); column.classList.remove('sliding'); view.style.minHeight = ''; }
  }, 440);
}
// Otherwise the page being left stays as a layer over the new one while it fades out, pinned where it was scrolled.
function leave(old, ex, ey, y) {
  const view = $('view');
  old.classList.add('leaving'); old.style.top = -y + 'px'; old.style.height = y + innerHeight + 'px';
  old.style.setProperty('--ex', ex + 'px'); old.style.setProperty('--ey', ey + 'px');
  view.classList.add('swapping'); view.prepend(old);
  setTimeout(() => { old.remove(); if (!view.querySelector('.leaving')) { view.classList.remove('swapping'); view.closest('main').classList.remove('sliding'); view.style.minHeight = ''; } }, 260);
}
async function route() {
  if (!ready) return;
  const [path, query = ''] = (location.hash.slice(1) || 'home').split('?');
  const [page, sub = ''] = path.split('/');   // #exams/rapid is the Rapid questions section of Exams
  const params = new URLSearchParams(query);
  params.set('sub', sub);
  if (cleanup?.canLeave && !cleanup.canLeave()) { history.replaceState(null,'','#'+activePage); return; }
  if (($('view').querySelector('[data-dirty="true"]') || $('view').querySelector('[data-busy="true"]')) && !confirm('Leave with an unsaved answer or request in progress?')) {
    history.replaceState(null,'','#'+activePage); return;
  }
  // The same address again is a refresh in place (for example after saving): no entrance animation, scroll position kept.
  const same = (location.hash.slice(1) || page) === activePage;
  activePage = location.hash.slice(1) || page;
  if (cleanup) { cleanup(); cleanup=null; }
  $('me').classList.toggle('active', page === 'account');
  document.querySelectorAll('nav a').forEach(link => {
    if (link.hash.slice(1) === page) link.setAttribute('aria-current','page'); else link.removeAttribute('aria-current');
  });
  placePill();
  $('notice').textContent = '';
  // The page being left stays on screen, untouched, until the next one has its content; then the two change over together, the
  // old one moving out as the new one moves in. Nothing blanks while data loads, and a loading bar only appears if the wait is long.
  const mine = ++routeId;
  library.scope = page === 'library';
  const view = $('view'), old = [...view.children].find(node => !node.hidden && !node.classList.contains('leaving')) || null;
  const container = document.createElement('section'); if (!same) container.className = 'entering'; container.hidden = true;
  for (const node of view.children) if (!node.hidden) node.inert = true;
  view.append(container); view.dataset.loading = '1';
  const was = lastPlace, now = place(page, sub, params);
  const [ex, ey] = same ? [0, 0] : arrival(now);
  container.style.setProperty('--ex', ex + 'px'); container.style.setProperty('--ey', ey + 'px');
  try { const result = await ({home:renderHome,plan:renderPlan,lessons:renderLessons,reviews:renderReviews,exams:renderExams,rewards:renderGame,library:renderLibrary,settings:renderSettings,account:renderAccount}[page] || renderHome)(container,api,params); if (container.isConnected && typeof result === 'function') cleanup=result; else if (typeof result === 'function') result(); }
  catch(error) { if (container.isConnected) $('notice').textContent = error.message; }
  if (mine !== routeId) { container.remove(); return; }
  const swap = () => {
    if (mine !== routeId) { container.remove(); return; }
    view.replaceChildren(container); container.hidden = false; delete view.dataset.loading;
    if (!same) window.scrollTo(0, 0);
  };
  // Like a phone app: going deeper, or to a page further down the sidebar, slides the new page in from the right as the old one
  // leaves to the left; coming back, or going up the sidebar, runs the other way. Anything else crossfades.
  const step = !was ? 0 : now.page !== was.page ? Math.sign(now.page - was.page) : Math.sign(now.depth - was.depth) || Math.sign(now.sub - was.sub);
  if (canMorph) {
    // Headings and tab bars that both pages share, in the same spot, stay put while the content beneath them moves. The new
    // page is laid out unseen for a moment to check the spot; one that would move is left to slide with its page.
    const pins = [];
    if (old && !same) {
      const at = (node, page) => { const a = node.getBoundingClientRect(), b = page.getBoundingClientRect(); return [a.top - b.top, a.left - b.left, a.width]; };
      container.style.cssText += `;position:absolute;width:${view.clientWidth}px;visibility:hidden`; container.hidden = false;
      for (const node of old.querySelectorAll('h1, nav[aria-label]')) {
        const twin = [...container.querySelectorAll(node.localName)].find(other => node.localName === 'nav'
          ? other.getAttribute('aria-label') === node.getAttribute('aria-label') : other.textContent === node.textContent);
        const here = at(node, old), there = twin && at(twin, container);
        if (there && here.every((value, i) => Math.abs(value - there[i]) < 2)) pins.push(['pin-' + pins.length, node, () => twin]);
      }
      container.hidden = true; for (const property of ['position', 'width', 'visibility']) container.style.removeProperty(property);
      // A page's own top bar (its title block, or the tab bar it opens with) never slides either: one that is not shared fades
      // out where it stands as the next page's fades in, so only the content beneath moves.
      const head = page => page.querySelector(':scope > .page-head, :scope > nav.tabs:first-child');
      const from = head(old), to = head(container);
      if (from && !pins.some(([, node]) => node === from)) pins.push(['head-out', from, null]);
      if (to && !pins.some(([, , twin]) => twin?.() === to)) pins.push(['head-in', null, () => to]);
    }
    const shown = morph(swap, { kind: same ? 'refresh' : step > 0 ? 'push' : step < 0 ? 'pop' : 'tab', pairs: pins });
    if (shown && !same) container.classList.add('morphed');
  } else {
    const y = window.scrollY; swap();
    if (old && !same && !matchMedia('(prefers-reduced-motion: reduce)').matches) { if (step) slide(old, container, step, y); else leave(old, ex, ey, y); }
  }
  // The entrance animation belongs to arriving on a page; later refreshes of its lists must not replay it.
  setTimeout(() => container.classList.remove('entering'), 1000);
}
$('login').onsubmit = async event => {
  event.preventDefault(); $('login-error').textContent='';
  const button = $('login').querySelector('button'); button.disabled=true;
  try {
    await api('/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username:$('username').value.trim(),password:$('password').value})}).then(result => session.set(result.user));
    $('password').value=''; ready=true; $('login').hidden=true; $('study').hidden=false; $('logout').hidden=false; document.body.classList.remove('signed-out'); await route();
  } catch(error) { $('login-error').textContent=error.message; }
  finally { button.disabled=false; }
};
$('logout').onclick = async () => {
  try { await api('/logout',{method:'POST'}); location.reload(); } catch(error) { $('notice').textContent=error.message; }
};
// The sidebar shows who is signed in; administrators also get the advanced tools.
session.listeners.push(user => {
  const me = $('me'); me.hidden = !user; me.replaceChildren();
  if (user) { me.append(avatar(user, 28), Object.assign(document.createElement('span'), { textContent: user.username })); me.title = 'Your account'; }
  $('advanced').hidden = !user?.is_admin;
  me.classList.toggle('active', activePage === 'account');
});
window.addEventListener('hashchange',route);
window.addEventListener('beforeunload', event => {
  if ($('view').querySelector('[data-dirty="true"], [data-busy="true"]')) { event.preventDefault(); event.returnValue=''; }
});
startTestSystem(() => session.user);
try { session.set((await api('/session')).user); ready=true; $('study').hidden=false; $('logout').hidden=false; document.body.classList.remove('signed-out'); await route(); }
catch { $('login').hidden=false; }
