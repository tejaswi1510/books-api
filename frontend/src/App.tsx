import { useEffect, useState } from 'react'
import { deleteBook, listBooks } from './api/client'
import { describeError } from './api/describeError'
import type { Book, SortField, SortOrder } from './api/types'
import { useAuth } from './auth/useAuth'
import AskPanel from './components/AskPanel'
import BookForm from './components/BookForm'
import LoginForm from './components/LoginForm'

const PAGE_SIZE = 5

export default function App() {
  const { user, loading, signOut } = useAuth()

  // What the list shows: the same knobs as the Params tab in Postman.
  const [search, setSearch] = useState('')
  const [inStockOnly, setInStockOnly] = useState(false)
  const [sortBy, setSortBy] = useState<SortField>('title')
  const [order, setOrder] = useState<SortOrder>('asc')
  const [offset, setOffset] = useState(0)

  const [books, setBooks] = useState<Book[]>([])
  const [total, setTotal] = useState(0)
  const [error, setError] = useState<string | null>(null)
  const [reloadCount, setReloadCount] = useState(0) // bump it to fetch the list again

  // The form: closed, adding a new book, or editing an existing one.
  const [formOpen, setFormOpen] = useState(false)
  const [editing, setEditing] = useState<Book | null>(null)

  // Fetch the list whenever a knob changes. The list is public, so no login is needed.
  useEffect(() => {
    let cancelled = false
    // Wait 300 ms after the last keystroke, so typing "dune" sends one request, not four.
    const timer = setTimeout(() => {
      listBooks({
        search: search.trim(),
        in_stock: inStockOnly ? true : undefined,
        sort_by: sortBy,
        order,
        limit: PAGE_SIZE,
        offset,
      })
        .then((page) => {
          if (cancelled) return // an older answer must never overwrite a newer one
          setBooks(page.items)
          setTotal(page.total)
          setError(null)
        })
        .catch((err: unknown) => {
          if (!cancelled) setError(describeError(err))
        })
    }, 300)
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [search, inStockOnly, sortBy, order, offset, reloadCount])

  function openAdd() {
    setEditing(null)
    setFormOpen(true)
  }

  function openEdit(book: Book) {
    setEditing(book)
    setFormOpen(true)
  }

  function closeForm() {
    setFormOpen(false)
    setEditing(null)
  }

  function handleSaved() {
    closeForm()
    setReloadCount((n) => n + 1)
  }

  async function handleDelete(book: Book) {
    if (!window.confirm(`Delete "${book.title}"?`)) return
    try {
      await deleteBook(book.id)
      setReloadCount((n) => n + 1)
    } catch (err) {
      setError(describeError(err))
    }
  }

  // Add and Edit need any logged-in user. Delete needs an admin. This only decides what
  // to SHOW: the real checks are the API's 401 and 403.
  const isLoggedIn = user !== null
  const isAdmin = user?.role === 'admin'

  const page = Math.floor(offset / PAGE_SIZE) + 1
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE))

  return (
    <main style={{ maxWidth: 720, margin: '2rem auto', padding: '0 1rem', textAlign: 'left' }}>
      <h1>Books</h1>

      {loading ? (
        <p>Checking your session...</p>
      ) : user ? (
        <p>
          Signed in as <strong>{user.username}</strong> ({user.role}){' '}
          <button type="button" onClick={signOut}>
            Sign out
          </button>
        </p>
      ) : (
        <LoginForm />
      )}

      {isLoggedIn && <AskPanel />}

      {formOpen && isLoggedIn && (
        <BookForm
          key={editing?.id ?? 'new'}
          initial={editing}
          onSaved={handleSaved}
          onCancel={closeForm}
        />
      )}

      <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', margin: '1rem 0' }}>
        <input
          aria-label="Search"
          placeholder="Search title or author"
          value={search}
          onChange={(e) => {
            setSearch(e.target.value)
            setOffset(0) // a new search starts on page 1
          }}
        />
        <label>
          <input
            type="checkbox"
            checked={inStockOnly}
            onChange={(e) => {
              setInStockOnly(e.target.checked)
              setOffset(0)
            }}
          />{' '}
          In stock only
        </label>
        <select aria-label="Sort by" value={sortBy} onChange={(e) => setSortBy(e.target.value as SortField)}>
          <option value="title">Title</option>
          <option value="author">Author</option>
          <option value="published_year">Year</option>
          <option value="price">Price</option>
          <option value="id">Newest added</option>
        </select>
        <select aria-label="Order" value={order} onChange={(e) => setOrder(e.target.value as SortOrder)}>
          <option value="asc">Ascending</option>
          <option value="desc">Descending</option>
        </select>
        {isLoggedIn && (
          <button type="button" onClick={openAdd}>
            Add book
          </button>
        )}
      </div>

      {error && <p role="alert">Error: {error}</p>}
      <p>
        {total} books, page {page} of {pages}
      </p>
      <ul>
        {books.map((book) => (
          <li key={book.id}>
            <strong>{book.title}</strong> by {book.author} (${book.price.toFixed(2)})
            {book.in_stock ? '' : ' - out of stock'}{' '}
            {isLoggedIn && (
              <button type="button" onClick={() => openEdit(book)}>
                Edit
              </button>
            )}{' '}
            {isAdmin && (
              <button type="button" onClick={() => handleDelete(book)}>
                Delete
              </button>
            )}
          </li>
        ))}
      </ul>

      <div style={{ display: 'flex', gap: '0.5rem' }}>
        <button type="button" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}>
          Previous
        </button>
        <button type="button" disabled={offset + PAGE_SIZE >= total} onClick={() => setOffset(offset + PAGE_SIZE)}>
          Next
        </button>
      </div>
    </main>
  )
}
