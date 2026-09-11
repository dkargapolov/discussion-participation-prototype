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
type Score = { key: string; name: string; score: number; weight: number; explanation: string }
type StudentResult = { student_id: number; student_name: string; overall_score: number | null; scores: Score[] }
type Results = { discussion_id: number; discussion_title: string; students: StudentResult[] }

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

function DiscussionView({ id, onBack }: { id: number; onBack: () => void }) {
  const [discussion, setDiscussion] = useState<Discussion | null>(null)
  const [results, setResults] = useState<Results | null>(null)
  const [studentId, setStudentId] = useState<number | ''>('')
  const [text, setText] = useState('')
  const [error, setError] = useState('')

  async function load() {
    const d = await api<Discussion>(`/api/discussions/${id}`)
    setDiscussion(d)
    if (!studentId && d.students.length) setStudentId(d.students[0].id)
    const r = await api<Results>(`/api/discussions/${id}/results`)
    if (r.students.some(s => s.scores.length)) setResults(r)
  }

  useEffect(() => { load().catch(e => setError(String(e))) }, [id])

  async function addUtterance(event: FormEvent) {
    event.preventDefault()
    if (!studentId || !text.trim()) return
    await api(`/api/discussions/${id}/utterances`, {
      method: 'POST', body: JSON.stringify({ student_id: studentId, text })
    })
    setText('')
    setResults(null)
    await load()
  }

  async function analyze() {
    setError('')
    try {
      const r = await api<Results>(`/api/discussions/${id}/analyze`, { method: 'POST' })
      setResults(r)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Ошибка анализа')
    }
  }

  if (!discussion) return <main className="page"><button className="secondary" onClick={onBack}>← Назад</button><p>Загрузка...</p></main>

  return <main className="page">
    <button className="secondary" onClick={onBack}>← Назад к группам</button>
    <div className="hero">
      <div><span className="eyebrow">{discussion.group.name}</span><h1>{discussion.title}</h1><p>{discussion.topic}</p></div>
      <button onClick={analyze}>Выполнить анализ</button>
    </div>
    {error && <div className="error">{error}</div>}

    <div className="two-cols">
      <section className="card">
        <h2>Реплики</h2>
        <div className="utterances">
          {discussion.utterances.map(u => <article className="utterance" key={u.id}>
            <strong>{u.sequence_no}. {u.student_name}</strong><p>{u.text}</p>
          </article>)}
          {!discussion.utterances.length && <p className="muted">Реплик пока нет.</p>}
        </div>
        <form onSubmit={addUtterance} className="stack">
          <select value={studentId} onChange={e => setStudentId(Number(e.target.value))}>
            {discussion.students.map(s => <option key={s.id} value={s.id}>{s.full_name}</option>)}
          </select>
          <textarea rows={5} placeholder="Введите расшифровку реплики участника" value={text} onChange={e => setText(e.target.value)} />
          <button type="submit">Добавить реплику</button>
        </form>
      </section>

      <section>
        <h2>Результаты</h2>
        {!results && <div className="card muted">После добавления реплик выполните анализ.</div>}
        {results?.students.map(student => <article className="card result-card" key={student.student_id}>
          <div className="result-head"><h3>{student.student_name}</h3><span className="overall">{student.overall_score ?? '—'}</span></div>
          {student.scores.map(score => <div className="metric" key={score.key}>
            <div className="metric-line"><strong>{score.name}</strong><span>{score.score}</span></div>
            <ScoreBar score={score.score} />
            <small>{score.explanation}</small>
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
