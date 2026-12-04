import { Button, Input } from '@hermes/plugin-sdk'
import * as sdk from '@hermes/plugin-sdk'
import { useEffect, useState } from 'react'
import { jsx as h, jsxs } from 'react/jsx-runtime'

const stack = 'flex min-w-0 flex-col gap-3'
const subtle = 'text-sm text-[var(--ui-text-secondary)]'
const button = (text, onClick, disabled, variant = 'secondary') => h(Button, { onClick, disabled, variant, children: text })
const label = (title, value, onChange, hint) => jsxs('label', { className: 'flex flex-col gap-1 text-sm font-medium', children: [
  title, h(Input, { value, onChange: e => onChange(e.target.value) }), hint && h('span', { className: subtle, children: hint })
] })

function Settings({ ctx, startup }) {
  const [form, formSet] = useState({ roots: '', personal: '', archive: '', operators: '' })
  const [state, setState] = useState(null)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [items, setItems] = useState(null)
  const [review, setReview] = useState(null)
  const [decision, setDecision] = useState(null)
  const put = (k, v) => formSet(f => ({ ...f, [k]: v }))
  const post = (url, body = {}) => ctx.rest(url, { method: 'POST', body })
  const perform = async (label, fn) => {
    setBusy(label)
    setError('')
    try { await fn() } catch (e) { setError(e?.message || String(e)) } finally { setBusy('') }
  }
  useEffect(() => {
    perform('Lettura del collegamento', async () => {
      await startup
      const s = await ctx.rest('/state')
      setState(s)
      formSet({ roots: (s.connection.roots || []).join('\n'), personal: s.connection.personal || '',
        archive: s.connection.archive || '', operators: s.connection.operators || '' })
    })
  }, [ctx, startup])
  useEffect(() => {
    if (!state?.checking) return
    let cancelled = false
    const timer = setTimeout(async () => {
      try {
        const next = await ctx.rest('/state')
        if (!cancelled) setState(next)
      } catch (e) {
        if (!cancelled) { setError(e?.message || String(e)); setState(s => ({ ...s, checking: false })) }
      }
    }, 750)
    return () => { cancelled = true; clearTimeout(timer) }
  }, [ctx, state])
  const readProposals = async () => { setReview(null); setDecision(null); setItems(await ctx.rest('/proposals')) }
  const submit = e => {
    e.preventDefault()
    perform('Salvataggio', async () => {
      const { roots, personal, archive, operators } = form
      setState(await post('/connect', { roots: roots.split('\n').map(s => s.trim()).filter(Boolean), personal: personal.trim(),
        archive: archive.trim(), operators: operators.trim() }))
      setItems(null); setReview(null); setDecision(null)
    })
  }
  const check = () => perform('Controllo dei bot', async () => setState(await post('/check')))
  return jsxs('div', { className: `${stack} max-w-3xl`, children: [
    h('h2', { className: 'text-base font-semibold', children: 'Cartelle aziendali' }),
    h('p', { className: subtle, children: 'Collega solo le cartelle che ricevi dal cloud. I file della KB devono essere disponibili offline.' }),
    jsxs('form', { className: stack, onSubmit: submit, children: [
      jsxs('label', { className: 'flex flex-col gap-1 text-sm font-medium', children: ['Condivisioni di reparto',
        h('textarea', { className: 'min-h-16 rounded border border-[var(--ui-stroke-secondary)] bg-transparent p-2',
          rows: 2, required: true, value: form.roots, onChange: e => put('roots', e.target.value) }),
        h('span', { className: subtle, children: 'Un percorso per riga. Puoi indicare anche la cartella che contiene i reparti.' })] }),
      ctx.files?.requestFolder && button('Aggiungi cartella', () => perform('Scelta cartella', async () => {
        const picked = await ctx.files.requestFolder()
        if (picked?.ok && picked.folder?.path) formSet(f => ({ ...f, roots: [f.roots, picked.folder.path].filter(Boolean).join('\n') }))
      }), Boolean(busy)),
      label('Cartella personale', form.personal, v => put('personal', v), 'Per gli operatori: la cartella con operatore.yaml.'),
      jsxs('details', { children: [h('summary', { children: 'Impostazioni IT e archivio separato' }),
        jsxs('div', { className: stack, children: [
          label('Contenitore Operatori (solo IT)', form.operators, v => put('operators', v)),
          label('Archivio separato (facoltativo)', form.archive, v => put('archive', v))
        ] })
      ] }),
      h(Button, { type: 'submit', variant: 'primary', disabled: Boolean(busy), children: 'Salva collegamento' })
    ] }),
    jsxs('div', { className: 'flex flex-wrap gap-2', children: [
      button('Controlla ora', check, Boolean(busy || state?.checking) || !state?.connection?.roots),
      state?.connection?.operators && button('Leggi proposte IT', () => perform('Lettura delle proposte', readProposals), Boolean(busy))
    ] }),
    h('p', { role: 'status', className: subtle, children: busy ? `${busy}…` : state?.checking ? 'Controllo dei bot in corso…' : '' }),
    (error || state?.error) && h('p', { role: 'alert', className: 'break-words text-sm text-[var(--ui-text-primary)]', children: error || state.error }),
    Boolean(state?.results?.length) && h('ul', { className: stack, 'aria-label': 'Ultimo controllo', children: state.results.map(row =>
      jsxs('li', { className: 'break-words text-sm', children: [h('strong', { children: row.bot }), ` — ${row.status}${row.version ? ` (${row.version})` : ''}`,
        (row.error || row.storage_warning) && h('p', { className: subtle, children: row.error || row.storage_warning }),
        ...((row.variants || []).map(v => h('p', { className: subtle, children: `${v.skill} · variante su base ${v.base || '?'}${v.revision ? ` · revisione ${v.revision.slice(0, 8)}` : ''} · ${v.pending ? 'in attesa di revisione IT' : 'gestita'}` }, v.skill))),
        ...((row.warnings || []).map((w, i) => h('p', { className: subtle, children: w }, i)))] }, row.bot)) }),
    items && jsxs('section', { className: stack, 'aria-label': 'Proposte IT', children: [
      h('h2', { className: 'text-base font-semibold', children: 'Proposte da gestire' }),
      ...items.warnings.map((w, i) => h('p', { className: subtle, children: w }, `warning-${i}`)),
      items.proposals.length ? h('ul', { className: stack, children: items.proposals.map(p => h('li', {
        children: button(`${p.skill} · ${p.bot} · ${p.operator}${p.parallel ? ' (variante parallela)' : ''}`, () => perform('Confronto', async () => {
          const ref = { operator: p.operator, bot: p.bot, skill: p.skill, rev: p.revision }
          setDecision(null); setReview({ ref, ...(await post('/review', ref)) })
        }), Boolean(busy)) }, `${p.operator}-${p.bot}-${p.revision}`)) }) : h('p', { className: subtle, children: 'Non ci sono nuove proposte.' })
    ] }),
    review && jsxs('section', { className: stack, 'aria-label': 'Confronto della proposta', children: [
      h('h3', { className: 'font-semibold', children: `${review.ref.skill} · ${review.ref.bot} · ${review.ref.operator}` }),
      h('p', { className: subtle, children: `Base ${review.base} · versione ufficiale ${review.version} · copia ${review.ref.rev.slice(0, 8)}` }),
      ...review.files.map(f => jsxs('details', { open: review.files.length === 1, children: [
        h('summary', { children: `${f.file}${f.truncated ? ' (anteprima)' : ''}` }),
        h('pre', { className: 'max-h-64 overflow-auto whitespace-pre-wrap break-words p-2 text-xs', children: f.diff })
      ] }, f.file)),
      jsxs('div', { className: 'flex flex-wrap gap-2', children: [
        button('Archivia senza pubblicare', () => setDecision('archive'), Boolean(busy)),
        button('Pubblica e archivia', () => setDecision('publish'), Boolean(busy) || !review.files.length)
      ] }),
      decision && jsxs('div', { className: stack, children: [
        h('p', { className: subtle, children: decision === 'publish' ? 'Conferma solo dopo aver verificato formato, contenuto, script e funzionamento. I colleghi riceveranno la nuova versione.' : 'La copia resta nello storico. Non viene pubblicata una nuova versione.' }),
        jsxs('div', { className: 'flex flex-wrap gap-2', children: [
          button('Annulla', () => setDecision(null), Boolean(busy)), button('Conferma', () => perform('Salvataggio della decisione', async () => {
            const result = await post('/close', { ...review.ref, expected_version: review.version, digest: review.digest,
              official_digest: review.official_digest, publish_change: decision === 'publish' })
            await readProposals()
            if (result.warnings?.length) setError(result.warnings.join(' '))
          }), Boolean(busy), 'primary')
        ] })
      ] })
    ] })
  ] })
}

// ── Il look degli operatori ────────────────────────────────────────────────
//
// Sta in questo file e non in uno suo: il loader dei plugin desktop accetta
// solo gli import `@hermes/plugin-sdk` e `react`, quindi un `./look.js` fa
// fallire il plugin intero con «unsupported import» (visto nel log del Desktop
// su Windows il 4/12). Non spezzarlo.
//
// Quattro cose, tutte additive — nessun file di Hermes viene toccato:
//
//  1. la barra laterale non stacca dalla chat (stesso fondo, nessun bordo);
//  2. le righe Messaging, Inbox, Artifacts e Cron non si vedono;
//  3. Capabilities si nasconde via CSS: l'app non permette di toglierla con una
//     contribution perché è la porta ai Plugin. La pagina resta raggiungibile
//     con ⌘K, quindi si nasconde l'ingresso, non la via;
//  4. all'avvio si atterra sui BOT, che sono la superficie principale.
//
// Due trappole, entrambe verificate sul campo:
//
//  - `$workspaceMode` non c'entra. Scrive la *modalità* del workspace (bot mode
//    con un bot scelto), non quale tab è davanti nella barra: il tab «Bots» è
//    il pannello `hermes-bots:pane` dentro un gruppo di tab, e si attiva con
//    `revealPane`. `setWorkspaceScope('bots', …)` riesce, è idempotente e non
//    cambia niente di visibile.
//  - l'app salva l'ultima rotta in `localStorage` e la ripristina all'avvio. Se
//    la rotta è una pagina che qui nascondiamo (`/capabilities`), diventa un
//    vicolo cieco: si riapre lì e non c'è più la riga per uscirne. Va cancellata.

const LOOK_CSS = `
:root {
  --ui-bg-sidebar: var(--ui-bg-chrome);
  --sidebar-accent: var(--ui-bg-secondary);
}
[data-slot="sidebar"] { border-right-width: 0 !important; }

/* Righe di servizio. Si aggancia al marcatore e non alla struttura: la build
   Windows (2026.7946.591.0) non ha la registry 'sidebarNav.prefs', quindi la
   contribution qui sopra è inerte e la CSS è l'unica strada; il wrapper della
   riga cambia fra le build (li, div, button), da cui le due forme. */
[data-tour="sidebar-nav-capabilities"],
[data-tour="sidebar-nav-messaging"],
[data-tour="sidebar-nav-artifacts"],
[data-tour="sidebar-nav-cron"],
:is(li, div, a, button):has(> [data-tour="sidebar-nav-capabilities"]),
:is(li, div, a, button):has(> [data-tour="sidebar-nav-messaging"]),
:is(li, div, a, button):has(> [data-tour="sidebar-nav-artifacts"]),
:is(li, div, a, button):has(> [data-tour="sidebar-nav-cron"]) { display: none !important; }
`;

/** Area che il core legge per decidere quali righe di navigazione mostrare:
 *  la costante `SIDEBAR_NAV_PREFS_AREA` dell'SDK, scritta letterale per non
 *  dipendere da un export che le versioni vecchie non hanno. */
const NAV_PREFS_AREA = 'sidebarNav.prefs';

/** Righe nascoste. La stessa lista governa la pulizia delle rotte salvate:
 *  se le due divergono, l'app riapre su una pagina senza ingresso. */
const HIDDEN_ROUTES = ['/capabilities', '/messaging', '/inbox', '/artifacts', '/cron'];

/** Il pannello dei bot è contribuito dal plugin `hermes-bots`. */
const BOTS_PANE = 'hermes-bots:pane';

/**
 * Pulisce le rotte salvate che puntano a una pagina nascosta, esce dalla pagina
 * se ci siamo già e mette davanti il pannello dei bot.
 */
function landOnBots() {
  for (const key of Object.keys(localStorage)) {
    if (!key.startsWith('hermes.desktop.lastRoute')) continue;
    const value = localStorage.getItem(key) || '';
    if (HIDDEN_ROUTES.some(route => value.startsWith(route))) localStorage.removeItem(key);
  }
  const here = window.location.hash.slice(1) || '/';
  if (HIDDEN_ROUTES.some(route => here.startsWith(route))) sdk.host?.navigate?.('/');
  sdk.host?.revealPane?.(BOTS_PANE);
}

function installLook(ctx) {
  if (!document.getElementById('hermes-kb-look')) {
    const style = document.createElement('style');
    style.id = 'hermes-kb-look';
    style.textContent = LOOK_CSS;
    document.head.append(style);
    ctx.onDispose(() => document.getElementById('hermes-kb-look')?.remove());
  }

  // Terza via, per le build che non hanno né la registry né i marcatori (il
  // Desktop Windows 2026.7946.591.0 non li ha: verificato nel suo bundle).
  // Il criterio non dipende dalla struttura: testo esatto della riga + riga
  // nella fascia sinistra dello schermo, così una pagina che si chiama
  // "Messaging" nel pannello principale non sparisce.
  const HIDDEN_LABELS = new Set(['capabilities', 'messaging', 'artifacts', 'cron']);
  const hideRows = () => {
    for (const el of document.querySelectorAll('button, a')) {
      const text = (el.textContent || '').trim().toLowerCase();
      if (!HIDDEN_LABELS.has(text)) continue;
      if (el.getBoundingClientRect().left > 300) continue;
      const row = el.closest('li') || el.parentElement;
      if (row && row.style.display !== 'none') row.style.display = 'none';
    }
  };

  const land = () => {
    try {
      landOnBots();
    } catch {
      // host o storage non disponibili: resta il comportamento dell'app.
    }
    try {
      hideRows();
    } catch {
      // DOM non ancora pronto: ci pensa il giro successivo.
    }
  };

  // Ordine deliberato: prima gli effetti (niente di cui fidarsi della
  // registry), poi la contribution. Una build senza l'area `sidebarNav.prefs`
  // fa lanciare `ctx.register` e, se stesse prima, si porterebbe dietro
  // tutto il resto — è esattamente quello che succedeva su Windows.
  land();

  try {
    ctx.register({
      id: 'nav',
      area: NAV_PREFS_AREA,
      data: { hide: ['messaging', 'inbox', 'artifacts', 'cron'] },
    });
  } catch {
    // registry assente su questa build: la CSS e hideRows bastano.
  }

  // L'avvio ripristina rotta e tab in più passate; rivelare un pannello già
  // davanti è innocuo, quindi si insiste con un tetto invece di indovinare.
  for (const after of [600, 1500, 3000]) ctx.setTimeout(land, after);

  // Le righe possono montare dopo il primo render: si osservano per qualche
  // secondo, poi si smette (nessun observer che vive oltre il plugin).
  const observer = new MutationObserver(land);
  observer.observe(document.body, { childList: true, subtree: true });
  ctx.setTimeout(() => observer.disconnect(), 8000);
  ctx.onDispose(() => observer.disconnect());
}

export default {
  id: 'hermes-kb', name: 'Hermes KB',
  register(ctx) {
    installLook(ctx)
    const startup = ctx.rest('/state').then(s => s.connection.roots && ctx.rest('/check', { method: 'POST', body: {} })).catch(() => {})
    ctx.registerSettingsPage?.({ id: 'settings', title: 'Hermes KB', icon: 'folder-library', render: () => h(Settings, { ctx, startup }) })
  }
}
