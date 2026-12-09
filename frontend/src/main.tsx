import React, { FormEvent, useEffect, useMemo, useState } from 'react'
import ReactDOM from 'react-dom/client'
import { api, clearToken, getToken, setToken } from './api'
import './styles.css'

type Group = { id: number; name: string; student_count: number; discussion_count: number }
type Student = { id: number; full_name: string }
type DiscussionSummary = { id: number; title: string; topic: string }
type GroupDetails = { id: number; name: string; students: Student[]; discussions: DiscussionSummary[] }
type Utterance = { id: number; student_id: number; student_name: string; text: string; sequence_no: number }
type Discussion = { id: number; title: string; topic: string; group: { id: number; name: string }; students: Student[]; utterances: Utterance[] }
type TranscriptImportResult = { imported_count: number; discussion: Discussion }
type Score = { key: string; name: string; score: number; weight: number; explanation: string; evidence_utterance_ids?: number[] }
type StudentResult = { student_id: number; student_name: string; overall_score: number | null; scores: Score[] }
type AnalysisMethod = 'heuristic' | 'llm'
type Results = { discussion_id: number; discussion_title: string; method: AnalysisMethod; model: string | null; students: StudentResult[] }

function Login({ onSuccess }: { onSuccess: () => void }) {
  const [username, setUsername] = useState('teacher')
  const [password, setPassword] = useState('demo123')
  const [error, setError] = useState('')

  async function submit(event: FormEvent) {
    event.preventDefault()
    setError('')
    try {
      const data = await api<{ access_token: string }>('/api/auth/login', {
        method: 'POST',
        body: JSON.stringify({ username, password })
      })
      setToken(data.access_token)
      onSuccess()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Ошибка входа')
    }
  }

  return <main className="centered">
    <form className="card login" onSubmit={submit}>
      <h1>Оценка участия</h1>
      <p className="muted">Прототип информационной системы</p>
      <label>Логин<input value={username} onChange={e => setUsername(e.target.value)} /></label>
      <label>Пароль<input type="password" value={password} onChange={e => setPassword(e.target.value)} /></label>
      {error && <div className="error">{error}</div>}
      <button type="submit">Войти</button>
    </form>
  </main>
}

function ScoreBar({ score }: { score: number }) {
  return <div className="scorebar"><div style={{ width: `${score}%` }} /></div>
}

function EvidenceLinks({ utterances }: { utterances: Utterance[] }) {
  if (!utterances.length) return null

  return <ul className="evidence-links" aria-label="Реплики, связанные с оценкой">
    {utterances.map(utterance => <li key={utterance.id}>
      <a href={`#utterance-${utterance.id}`} onClick={event => {
        const target = document.getElementById(`utterance-${utterance.id}`)
        if (!target) return
        event.preventDefault()
        target.focus({ preventScroll: true })
        target.scrollIntoView({ block: 'nearest' })
      }}>Реплика № {utterance.sequence_no}</a>
    </li>)}
  </ul>
}

function DiscussionView({ id, onBack }: { id: number; onBack: () => void }) {
  const [discussion, setDiscussion] = useState<Discussion | null>(null)
  const [results, setResults] = useState<Results | null>(null)
  const [studentId, setStudentId] = useState<number | ''>('')
  const [text, setText] = useState('')
  const [error, setError] = useState('')
  const [transcriptFile, setTranscriptFile] = useState<File | null>(null)
  const [importedCount, setImportedCount] = useState<number | null>(null)
  const [method, setMethod] = useState<AnalysisMethod>('heuristic')
  const [action, setAction] = useState<'add' | 'import' | 'analyze' | 'load' | null>(null)

  async function load() {
    const [d, r] = await Promise.all([
      api<Discussion>(`/api/discussions/${id}`),
      api<Results>(`/api/discussions/${id}/results?method=${method}`)
    ])
    setDiscussion(d)
    if (!studentId && d.students.length) setStudentId(d.students[0].id)
    setResults(r.students.some(s => s.scores.length) ? r : null)
  }

  useEffect(() => { load().catch(e => setError(String(e))) }, [id])

  async function addUtterance(event: FormEvent) {
    event.preventDefault()
    if (action || !studentId || !text.trim()) return
    setAction('add')
    setError('')
    try {
      await api(`/api/discussions/${id}/utterances`, {
        method: 'POST', body: JSON.stringify({ student_id: studentId, text })
      })
      setText('')
      setResults(null)
      await load()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Ошибка добавления реплики')
    } finally {
      setAction(null)
    }
  }

  async function importTranscript(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (action || !transcriptFile) return
    const form = event.currentTarget
    setAction('import')
    setError('')
    setImportedCount(null)

    try {
      const contents = await transcriptFile.text()
      const payload: unknown = JSON.parse(contents)
      const result = await api<TranscriptImportResult>(`/api/discussions/${id}/transcript/import`, {
        method: 'POST', body: JSON.stringify(payload)
      })
      setDiscussion(result.discussion)
      setResults(null)
      setImportedCount(result.imported_count)
      setTranscriptFile(null)
      form.reset()
    } catch (e) {
      if (e instanceof SyntaxError) {
        setError('Не удалось прочитать JSON. Проверьте синтаксис файла.')
      } else {
        setError(e instanceof Error ? e.message : 'Ошибка импорта транскрипции')
      }
    } finally {
      setAction(null)
    }
  }

  async function changeMethod(nextMethod: AnalysisMethod) {
    if (action || nextMethod === method) return
    setMethod(nextMethod)
    setAction('load')
    setError('')
    setResults(null)
    try {
      const saved = await api<Results>(`/api/discussions/${id}/results?method=${nextMethod}`)
      if (saved.students.some(student => student.scores.length)) setResults(saved)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Ошибка загрузки результатов')
    } finally {
      setAction(null)
    }
  }

  async function analyze() {
    if (action) return
    setAction('analyze')
    setError('')
    try {
      const r = await api<Results>(`/api/discussions/${id}/analyze?method=${method}`, { method: 'POST' })
      setResults(r)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Ошибка анализа')
    } finally {
      setAction(null)
    }
  }

  if (!discussion) return <main className="page">
    <button className="secondary" onClick={onBack}>← Назад</button>
    {error ? <div className="error" role="alert">{error}</div> : <p>Загрузка...</p>}
  </main>

  const utterancesById = new Map(discussion.utterances.map(utterance => [utterance.id, utterance]))

  return <main className="page">
    <button className="secondary" onClick={onBack}>← Назад к группам</button>
    <div className="hero">
      <div><span className="eyebrow">{discussion.group.name}</span><h1>{discussion.title}</h1><p>{discussion.topic}</p></div>
      <div className="stack">
        <label>
          Метод анализа
          <select
            value={method}
            onChange={event => changeMethod(event.target.value === 'llm' ? 'llm' : 'heuristic')}
            disabled={action !== null}
          >
            <option value="heuristic">Эвристический анализатор</option>
            <option value="llm">Языковая модель</option>
          </select>
        </label>
        <button onClick={analyze} disabled={action !== null}>
          {action === 'analyze' ? 'Выполняется анализ…' : 'Выполнить анализ'}
        </button>
      </div>
    </div>
    {error && <div className="error" role="alert">{error}</div>}

    <div className="two-cols">
      <section className="card">
        <h2>Реплики</h2>
        <div className="utterances">
          {discussion.utterances.map(u => <article className="utterance" key={u.id} id={`utterance-${u.id}`} tabIndex={-1}>
            <strong>{u.sequence_no}. {u.student_name}</strong><p>{u.text}</p>
          </article>)}
          {!discussion.utterances.length && <p className="muted">Реплик пока нет.</p>}
        </div>
        <form onSubmit={addUtterance} className="stack">
          <select value={studentId} onChange={e => setStudentId(Number(e.target.value))}>
            {discussion.students.map(s => <option key={s.id} value={s.id}>{s.full_name} (ID {s.id})</option>)}
          </select>
          <textarea rows={5} placeholder="Введите расшифровку реплики участника" value={text} onChange={e => setText(e.target.value)} />
          <button type="submit" disabled={action !== null}>Добавить реплику</button>
        </form>
        <form className="stack compact" onSubmit={importTranscript}>
          <label>
            Транскрипция в формате JSON
            <input
              type="file"
              accept=".json,application/json"
              disabled={action !== null}
              onChange={event => {
                setTranscriptFile(event.target.files?.[0] ?? null)
                setImportedCount(null)
              }}
            />
          </label>
          <small className="muted">
            В массиве <code>utterances</code> укажите <code>student_id</code> из списка участников выше
            и <code>text</code> для каждой реплики. Реплики из файла будут добавлены в конец списка.
          </small>
          <button className="secondary" type="submit" disabled={!transcriptFile || action !== null}>
            {action === 'import' ? 'Импортируем…' : 'Импортировать транскрипцию'}
          </button>
          {importedCount !== null && <div role="status">Импортировано реплик: {importedCount}.</div>}
        </form>
      </section>

      <section>
        <h2>Результаты</h2>
        {!results && <div className="card muted">Выполните анализ выбранным методом.</div>}
        {results?.model && <p className="muted">Языковая модель <code>{results.model}</code></p>}
        {results?.students.map(student => <article className="card result-card" key={student.student_id}>
          <div className="result-head"><h3>{student.student_name}</h3><span className="overall">{student.overall_score ?? '—'}</span></div>
          {student.scores.map(score => <div className="metric" key={score.key}>
            <div className="metric-line"><strong>{score.name}</strong><span>{score.score}</span></div>
            <ScoreBar score={score.score} />
            <small>{score.explanation}</small>
            <EvidenceLinks utterances={(score.evidence_utterance_ids ?? []).flatMap(utteranceId => {
              const utterance = utterancesById.get(utteranceId)
              return utterance?.student_id === student.student_id ? [utterance] : []
            })} />
          </div>)}
        </article>)}
      </section>
    </div>
  </main>
}

function Dashboard({ onLogout }: { onLogout: () => void }) {
  const [groups, setGroups] = useState<Group[]>([])
  const [selectedGroupId, setSelectedGroupId] = useState<number | null>(null)
  const [group, setGroup] = useState<GroupDetails | null>(null)
  const [discussionId, setDiscussionId] = useState<number | null>(null)
  const [groupName, setGroupName] = useState('')
  const [studentName, setStudentName] = useState('')
  const [discussionTitle, setDiscussionTitle] = useState('')
  const [topic, setTopic] = useState('')
  const [error, setError] = useState('')

  async function loadGroups() {
    setGroups(await api<Group[]>('/api/groups'))
  }

  async function loadGroup(id: number) {
    setSelectedGroupId(id)
    setGroup(await api<GroupDetails>(`/api/groups/${id}`))
  }

  useEffect(() => { loadGroups().catch(e => setError(String(e))) }, [])

  async function createGroup(event: FormEvent) {
    event.preventDefault()
    if (!groupName.trim()) return
    const created = await api<{ id: number }>('/api/groups', { method: 'POST', body: JSON.stringify({ name: groupName }) })
    setGroupName('')
    await loadGroups()
    await loadGroup(created.id)
  }

  async function addStudent(event: FormEvent) {
    event.preventDefault()
    if (!selectedGroupId || !studentName.trim()) return
    await api(`/api/groups/${selectedGroupId}/students`, { method: 'POST', body: JSON.stringify({ full_name: studentName }) })
    setStudentName('')
    await loadGroup(selectedGroupId)
    await loadGroups()
  }

  async function createDiscussion(event: FormEvent) {
    event.preventDefault()
    if (!selectedGroupId || !discussionTitle.trim()) return
    const created = await api<{ id: number }>('/api/discussions', {
      method: 'POST', body: JSON.stringify({ group_id: selectedGroupId, title: discussionTitle, topic })
    })
    setDiscussionTitle(''); setTopic('')
    await loadGroup(selectedGroupId)
    setDiscussionId(created.id)
  }

  async function seedDemo() {
    const data = await api<{ group_id: number; discussion_id: number }>('/api/demo/seed', { method: 'POST' })
    await loadGroups()
    await loadGroup(data.group_id)
    if (data.discussion_id) setDiscussionId(data.discussion_id)
  }

  if (discussionId) return <DiscussionView id={discussionId} onBack={() => { setDiscussionId(null); if (selectedGroupId) loadGroup(selectedGroupId) }} />

  return <main className="page">
    <header className="topbar">
      <div><span className="eyebrow">НИР · прототип</span><h1>Групповые дискуссии</h1></div>
      <div className="actions"><button className="secondary" onClick={seedDemo}>Создать демонстрационные данные</button><button className="ghost" onClick={onLogout}>Выйти</button></div>
    </header>
    {error && <div className="error">{error}</div>}

    <div className="layout">
      <aside className="card sidebar">
        <h2>Группы</h2>
        {groups.map(g => <button key={g.id} className={`group-button ${selectedGroupId === g.id ? 'active' : ''}`} onClick={() => loadGroup(g.id)}>
          <strong>{g.name}</strong><small>{g.student_count} студентов · {g.discussion_count} дискуссий</small>
        </button>)}
        <form onSubmit={createGroup} className="stack compact">
          <input placeholder="Название новой группы" value={groupName} onChange={e => setGroupName(e.target.value)} />
          <button type="submit">Создать группу</button>
        </form>
      </aside>

      <section>
        {!group && <div className="card empty"><h2>Выберите учебную группу</h2><p>Или создайте демонстрационные данные для быстрого просмотра сценария.</p></div>}
        {group && <>
          <div className="card">
            <h2>{group.name}</h2>
            <h3>Участники</h3>
            <div className="chips">{group.students.map(s => <span key={s.id}>{s.full_name}</span>)}</div>
            <form onSubmit={addStudent} className="inline-form">
              <input placeholder="ФИО обучающегося" value={studentName} onChange={e => setStudentName(e.target.value)} />
              <button type="submit">Добавить</button>
            </form>
          </div>

          <div className="card">
            <h3>Дискуссии</h3>
            <div className="discussion-list">
              {group.discussions.map(d => <button className="discussion-item" key={d.id} onClick={() => setDiscussionId(d.id)}>
                <strong>{d.title}</strong><small>{d.topic || 'Без описания'}</small>
              </button>)}
            </div>
            <form onSubmit={createDiscussion} className="stack compact">
              <input placeholder="Название дискуссии" value={discussionTitle} onChange={e => setDiscussionTitle(e.target.value)} />
              <input placeholder="Тема / описание" value={topic} onChange={e => setTopic(e.target.value)} />
              <button type="submit">Создать дискуссию</button>
            </form>
          </div>
        </>}
      </section>
    </div>
  </main>
}

function App() {
  const [authorized, setAuthorized] = useState(Boolean(getToken()))
  return authorized
    ? <Dashboard onLogout={() => { clearToken(); setAuthorized(false) }} />
    : <Login onSuccess={() => setAuthorized(true)} />
}

ReactDOM.createRoot(document.getElementById('root')!).render(<React.StrictMode><App /></React.StrictMode>)
