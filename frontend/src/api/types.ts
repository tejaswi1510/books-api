// The "menu": the exact shapes the Books API sends and accepts.
// They mirror app/schemas/book.py and app/schemas/auth.py in the backend.

export type SortField = 'id' | 'title' | 'author' | 'published_year' | 'price'
export type SortOrder = 'asc' | 'desc'

export interface Book {
  id: number
  title: string
  author: string
  genre: string
  published_year: number
  price: number
  in_stock: boolean
}

// What you send to create a book (no id: the database assigns it).
export type BookCreate = Omit<Book, 'id'>

// PATCH: send only the fields you want to change.
export type BookPatch = Partial<BookCreate>

export interface BookList {
  items: Book[]
  total: number // total matches before paging
  limit: number
  offset: number
}

// Query parameters of GET /books. Every one is optional.
export interface ListBooksParams {
  genre?: string
  author?: string
  search?: string
  in_stock?: boolean
  sort_by?: SortField
  order?: SortOrder
  limit?: number
  offset?: number
}

export interface Token {
  access_token: string
  token_type: string
  expires_in: number // seconds
}

export interface CurrentUser {
  username: string
  role: string
  authenticated_via: string // "jwt" or "api_key"
}

// POST /assistant/ask: your question goes in, an answer with its sources comes out.
export type RefusalReason = 'out_of_scope' | 'ungrounded' | 'unsafe_output' | 'step_limit'

export interface AskResponse {
  answer: string
  sources: number[] // ids of the books the answer is based on
  refused: boolean // true when a guardrail or the model declined to answer
  refusal_reason: RefusalReason | null
  model: string
  prompt_version: string
  books_considered: number
  catalogue_truncated: boolean
}

// Every error from the API looks like { error: { code, message } }.
export interface ApiErrorBody {
  error: { code: string; message: string }
}
