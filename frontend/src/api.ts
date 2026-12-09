const API_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

export function getToken() {
  return localStorage.getItem('token')
}

export function setToken(token: string) {
  localStorage.setItem('token', token)
}

export function clearToken() {
  localStorage.removeItem('token')
}

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getToken()
  const headers = new Headers(options.headers)
  headers.set('Content-Type', 'application/json')
  if (token) headers.set('Authorization', `Bearer ${token}`)

  const response = await fetch(`${API_URL}${path}`, { ...options, headers })
  if (!response.ok) {
    const data = await response.json().catch(() => ({}))
    if (typeof data.detail === 'string') throw new Error(data.detail)

    const issue = Array.isArray(data.detail) ? data.detail[0] : undefined
    if (issue && typeof issue.msg === 'string' && Array.isArray(issue.loc)) {
      const [, field, index, property] = issue.loc
      if (field === 'utterances') {
        if (typeof index !== 'number') throw new Error('В файле должен быть непустой массив utterances.')
        if (property === 'student_id') throw new Error(`Укажите целочисленный ID участника в реплике № ${index + 1}.`)
        if (property === 'text') throw new Error(`Укажите непустой текст в реплике № ${index + 1}.`)
        throw new Error(`Реплика № ${index + 1} должна быть объектом с полями student_id и text.`)
      }
      throw new Error(issue.msg)
    }
    throw new Error(`HTTP ${response.status}`)
  }
  return response.json()
}
