// The typed API client: the ONE place that knows how to talk to the Books API.
// Components call these functions and never write fetch() themselves.

import type {
  ApiErrorBody,
  AskResponse,
  Book,
  BookCreate,
  BookList,
  BookPatch,
  CurrentUser,
  ListBooksParams,
  Token,
} from './types'

// Where the API lives. Override with VITE_API_URL in frontend/.env.
// Default: the docker compose stack, which publishes the API on port 8001.
const BASE_URL: string = import.meta.env.VITE_API_URL ?? 'http://localhost:8001'
const API = `${BASE_URL}/api/v1`

// A real error type, so the UI can tell "401 not logged in" from "404 no such book".
export class ApiError extends Error {
  status: number
  code: string

  constructor(status: number, code: string, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
  }
}

// The login token, kept in memory for now. (Remembering it across page reloads comes
// with the login screen.)
let accessToken: string | null = null

export function setAccessToken(token: string | null): void {
  accessToken = token
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers)
  if (accessToken) headers.set('Authorization', `Bearer ${accessToken}`)

  const response = await fetch(`${API}${path}`, { ...init, headers })

  if (!response.ok) {
    let code = 'unknown_error'
    let message = `Request failed with status ${response.status}`
    try {
      const body = (await response.json()) as ApiErrorBody
      code = body.error.code
      message = body.error.message
    } catch {
      // The body was not our error format (for example a proxy error page). Keep the defaults.
    }
    throw new ApiError(response.status, code, message)
  }

  if (response.status === 204) return undefined as T // DELETE returns no body
  return (await response.json()) as T
}

function jsonBody(data: unknown): RequestInit {
  return {
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  }
}

// ---- auth ----

export async function login(username: string, password: string): Promise<Token> {
  // The login endpoint expects a FORM (not JSON): username and password fields.
  const token = await request<Token>('/auth/login', {
    method: 'POST',
    body: new URLSearchParams({ username, password }),
  })
  setAccessToken(token.access_token)
  return token
}

export function getMe(): Promise<CurrentUser> {
  return request<CurrentUser>('/auth/me')
}

// ---- AI assistant ----

// Needs a login. The API's rate limiter (and its Retry-After message) applies here.
export function askAssistant(question: string): Promise<AskResponse> {
  return request<AskResponse>('/assistant/ask', { method: 'POST', ...jsonBody({ question }) })
}

// ---- books ----

export function listBooks(params: ListBooksParams = {}): Promise<BookList> {
  const query = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== '') query.set(key, String(value))
  }
  const suffix = query.size > 0 ? `?${query}` : ''
  return request<BookList>(`/books${suffix}`)
}

export function getBook(id: number): Promise<Book> {
  return request<Book>(`/books/${id}`)
}

export function createBook(book: BookCreate): Promise<Book> {
  return request<Book>('/books', { method: 'POST', ...jsonBody(book) })
}

export function replaceBook(id: number, book: BookCreate): Promise<Book> {
  return request<Book>(`/books/${id}`, { method: 'PUT', ...jsonBody(book) })
}

export function patchBook(id: number, changes: BookPatch): Promise<Book> {
  return request<Book>(`/books/${id}`, { method: 'PATCH', ...jsonBody(changes) })
}

export function deleteBook(id: number): Promise<void> {
  return request<void>(`/books/${id}`, { method: 'DELETE' })
}
