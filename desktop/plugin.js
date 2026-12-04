import { Button, Input } from '@hermes/plugin-sdk'
import { useEffect, useState } from 'react'
import { jsx as h, jsxs } from 'react/jsx-runtime'
import { installLook } from './look.js'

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

export default {
  id: 'hermes-kb', name: 'Hermes KB',
  register(ctx) {
    installLook(ctx)
    const startup = ctx.rest('/state').then(s => s.connection.roots && ctx.rest('/check', { method: 'POST', body: {} })).catch(() => {})
    ctx.registerSettingsPage?.({ id: 'settings', title: 'Hermes KB', icon: 'folder-library', render: () => h(Settings, { ctx, startup }) })
  }
}
