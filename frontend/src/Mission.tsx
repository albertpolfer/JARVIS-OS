/** Misión: JARVIS en el centro y sus especialistas alrededor. Las líneas se encienden cuando uno trabaja de verdad; si no hay datos, lo dice. */
import { useState, type CSSProperties } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import { ArrowUp, BrainCircuit, CodeXml, Cpu, Globe, ShieldCheck, WandSparkles, X, type LucideIcon } from 'lucide-react'
import { Activity } from './Activity'
import { Face } from './face/Face'
import { Permit } from './Home'
import { JobRow, Jobs, jobsOf } from './Jobs'
import { LABEL, moodOf } from './mood'
import { act, api, ask, BUSY, toast, useStore, type Job, type Task } from './store'
import { ago, Btn, Panel, STATUS } from './ui'
import { Page } from './Views'
import { useVoice } from './voice'

const TEAM: [id: string, name: string, icon: LucideIcon, x: number, y: number][] = [
  ['research', 'Investigación', Globe, 24, 19], ['developer', 'Desarrollo', CodeXml, 76, 19], ['automation', 'Automatización', WandSparkles, 88, 52],
  ['security', 'Seguridad', ShieldCheck, 73, 84], ['memory', 'Memoria', BrainCircuit, 27, 84], ['system', 'Sistema', Cpu, 12, 52]]
const R = 27, ROUND = 2 * Math.PI * R

/** Del centro al especialista, con una curva suave. */
const wire = (x: number, y: number) => { const cx = 50 + (x - 50) * .55 + (y - 50) * .12, cy = 50 + (y - 50) * .55 - (x - 50) * .12; return `M50 50Q${cx} ${cy} ${x} ${y}` }

function Node({ t: [, name, Icon, x, y], live, runs, on, pick }: { t: typeof TEAM[number]; live: [Job, Task][]; runs: number; on: boolean; pick: () => void }) {
  const [j, t] = live[0] ?? [], run = !!t && BUSY.includes(t.status) && t.status !== 'queued'
  return <button type="button" className={`mi-n ${y < 40 ? 'sube' : ''} ${run ? 'run' : t ? 'wait' : ''} ${on ? 'on' : ''}`} style={{ left: `${x}%`, top: `${y}%` } as CSSProperties} aria-pressed={on} onClick={pick}>
    <span className="mi-i"><svg viewBox="0 0 60 60" aria-hidden><circle cx="30" cy="30" r={R} />{run && <circle cx="30" cy="30" r={R} className={j!.progress ? 'av' : 'av sin'} style={{ strokeDasharray: `${ROUND * Math.max(.06, (j!.progress || 22) / 100)} ${ROUND}` }} />}</svg><Icon size={22} strokeWidth={1.4} aria-hidden /></span>
    <b>{name}{live.length > 1 && <sup>{live.length}</sup>}</b><small>{t ? (run ? j!.step || t.title : STATUS[t.status]) : runs ? 'Listo' : 'Sin estrenar'}</small></button>
}

export function Mission() {
  const s = useStore(x => x), v = useVoice(), [on, setOn] = useState<string | null>(null), [text, setText] = useState('')
  const jobs = jobsOf(s), mood = moodOf(s, v), unread = s.notifications.filter(n => !n.read), who = TEAM.find(t => t[0] === on), agent = s.agents.find(a => a.id === on)
  const loose = s.tasks.filter(t => BUSY.includes(t.status) && t.status !== 'awaiting_approval' && !jobs.some(([j]) => j.task_id === t.id))
  const past = on ? s.jobs.filter(j => j.role === on).map(j => s.tasks.find(t => t.id === j.task_id)).filter((t): t is Task => !!t && !jobs.some(([j]) => j.task_id === t.id)).slice(0, 4) : []
  const order = async () => { const t = text.trim(); if (!t || !on) return; setText(''); try { await ask(`@${on} ${t}`) } catch (e) { setText(t); toast(e instanceof Error ? e.message : 'No se ha enviado.') } }
  const links: [string, boolean, string][] = [[s.claude?.ready ? 'Claude' : s.claude?.text ?? 'Comprobando Claude', !!s.claude?.ready, 'ajustes'], ['Voz', !!s.voice?.tts, 'ajustes'], [s.voice?.state === 'off' ? 'Micrófono apagado' : 'Oído', !!s.voice?.stt && s.voice.state !== 'off', 'ajustes'], ['MegaMind', !!s.vault?.at && s.vault.ok, 'memoria'], [s.node?.name ?? 'Tu PC', s.link === 'online', 'sistemas']]
  return <Page title="Misión" side={<ul className="mi-l" aria-label="Conectado">{links.map(([t, ok, to]) => <li key={to + t} className={ok ? 'ok' : t === 'Micrófono apagado' ? 'no' : ''}><a href={'#' + to}>{t}</a></li>)}</ul>}>
    <div className="mi">
      <div className="mi-e">
        <svg className="mi-h" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden>{TEAM.map(([id, , , x, y]) => { const l = jobs.filter(([j]) => j.role === id), run = l.some(([, t]) => BUSY.includes(t.status) && t.status !== 'queued'); return <g key={id} className={run ? 'run' : id === on ? 'on' : ''}><path d={wire(x, y)} />{run && <path d={wire(x, y)} className="pulso-l" pathLength={100} />}</g> })}</svg>
        <button type="button" className="mi-c" aria-label="JARVIS" onClick={() => setOn(null)}><Face mood={mood} /></button>
        <p className="mi-s" aria-live="polite">{v.doing || LABEL[mood]}</p>
        {TEAM.map(t => <Node key={t[0]} t={t} live={jobs.filter(([j]) => j.role === t[0])} runs={s.agents.find(a => a.id === t[0])?.runs ?? 0} on={t[0] === on} pick={() => setOn(on === t[0] ? null : t[0])} />)}
      </div>
      <div className="mi-d"><AnimatePresence mode="wait" initial={false}>
        <motion.div key={on ?? 'todo'} className="mi-p" initial={{ opacity: 0, x: 14 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -8 }} transition={{ duration: .18 }}>
          {who && agent ? <Panel title={who[1]} side={<Btn kind="bare" aria-label="Volver a todo" onClick={() => setOn(null)}><X size={16} /></Btn>}>
            <p className="mi-r">{agent.role[0].toUpperCase() + agent.role.slice(1)}.</p>
            <form className="ini-orden" onSubmit={e => { e.preventDefault(); void order() }}><input value={text} onChange={e => setText(e.target.value)} aria-label={`Encargo para ${who[1]}`} placeholder={`Encárgale algo a ${who[1]}`} /><Btn kind="main" type="submit" aria-label="Enviar" disabled={!text.trim()}><ArrowUp size={18} /></Btn></form>
            {jobs.filter(([j]) => j.role === on).map(([j, t]) => <JobRow key={t.id} j={j} t={t} onOpen={() => { location.hash = 'centro' }} />)}
            {past.map(t => <a className="jb jb-t old" key={t.id} href="#centro"><b>{t.title}</b><small>{STATUS[t.status]}, {ago(t.finished).toLowerCase()}</small></a>)}
            {!past.length && !jobs.some(([j]) => j.role === on) && <p className="empty">Todavía no ha hecho ningún encargo.</p>}
          </Panel> : <>
            {s.approvals.length > 0 && <Panel title="Necesito tu permiso">{s.approvals.map(a => <Permit key={a.id} a={a} />)}</Panel>}
            <Panel title="En marcha" side={<a className="tag go" href="#centro">Ver todo</a>}><Jobs past={3} onOpen={() => { location.hash = 'centro' }} />
              {loose.map(t => <div className="job" key={t.id}><span><b>{t.title}</b><small>{s.drafts[t.id]?.doing ?? s.logs[t.id]?.at(-1)?.text ?? STATUS[t.status]}</small></span><i className="bar" aria-hidden /><Btn kind="bare" onClick={() => act(api(`/tasks/${t.id}/cancel`, 'POST'))}>Parar</Btn></div>)}
              {!jobs.length && !loose.length && <p className="empty">Nada ahora mismo. Pídeme varias cosas a la vez y las reparto.</p>}</Panel>
            {s.feed.length > 0 && <Panel title="Paso a paso"><Activity bare max={7} /></Panel>}
            {unread.length > 0 && <Panel title="Avisos" side={<a className="tag go" href="#centro">{unread.length > 3 ? `Ver los ${unread.length}` : 'Ver'}</a>}>{unread.slice(0, 3).map(n => <div className="job dim" key={n.id}><span><b>{n.title}</b><small>{n.body}</small></span><small>{ago(n.created)}</small></div>)}</Panel>}</>}
        </motion.div></AnimatePresence></div>
    </div>
  </Page>
}
