/**
 * Il look degli operatori: i bot al centro, il resto fuori dai piedi.
 *
 * Quattro cose, tutte additive — nessun file di Hermes viene toccato:
 *
 *  1. la barra laterale non stacca dalla chat (stesso fondo, nessun bordo);
 *  2. le righe Messaging, Inbox, Artifacts e Cron non si vedono;
 *  3. Capabilities si nasconde via CSS: l'app non permette di toglierla con una
 *     contribution perché è la porta ai Plugin. La pagina resta raggiungibile
 *     con ⌘K, quindi si nasconde l'ingresso, non la via;
 *  4. all'avvio si atterra sui BOT, che sono la superficie principale.
 *
 * Due trappole, entrambe verificate sul campo:
 *
 *  - `$workspaceMode` non c'entra. Scrive la *modalità* del workspace (bot mode
 *    con un bot scelto), non quale tab è davanti nella barra: il tab "Bots" è
 *    il pannello `hermes-bots:pane` dentro un gruppo di tab, e si attiva con
 *    `revealPane`. `setWorkspaceScope('bots', …)` riesce, è idempotente e non
 *    cambia niente di visibile.
 *  - l'app salva l'ultima rotta in `localStorage` e la ripristina all'avvio. Se
 *    la rotta è una pagina che qui nascondiamo (`/capabilities`), diventa un
 *    vicolo cieco: si riapre lì e non c'è più la riga per uscirne. Va cancellata.
 *
 * Hermes carica i plugin desktop all'avvio, non a caldo: dopo una modifica,
 * riavvia l'app.
 */
import * as sdk from '@hermes/plugin-sdk'

const CSS = `
:root {
  --ui-bg-sidebar: var(--ui-bg-chrome);
  --sidebar-accent: var(--ui-bg-secondary);
}
[data-slot="sidebar"] { border-right-width: 0 !important; }
li:has([data-tour="sidebar-nav-capabilities"]) { display: none !important; }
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

function styleOnce(ctx) {
  if (document.getElementById('hermes-kb-look')) return;
  const style = document.createElement('style');
  style.id = 'hermes-kb-look';
  style.textContent = CSS;
  document.head.append(style);
  ctx.onDispose(() => document.getElementById('hermes-kb-look')?.remove());
}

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

export function installLook(ctx) {
  styleOnce(ctx);

  ctx.register({
    id: 'nav',
    area: NAV_PREFS_AREA,
    data: { hide: ['messaging', 'inbox', 'artifacts', 'cron'] },
  });

  const land = () => {
    try {
      landOnBots();
    } catch {
      // host o storage non disponibili: resta il comportamento dell'app.
    }
  };

  land();
  // L'avvio ripristina rotta e tab in più passate; rivelare un pannello già
  // davanti è innocuo, quindi si insiste con un tetto invece di indovinare.
  for (const after of [600, 1500, 3000]) ctx.setTimeout(land, after);
}
