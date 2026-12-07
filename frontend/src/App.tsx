import { useEffect, useState } from 'react'
import { ApiError, deleteBook, listBooks } from './api/client'
import type { Book } from './api/types'
import { useAuth } from './auth/useAuth'
import LoginForm from './components/LoginForm'

function describe(err: unknown): string {
  return err instanceof ApiError ? `${err.code}: ${err.message}` : 'Could not reach the API'
}

export default function App() {
  const { user, loading, signOut } = useAuth()
  const [books, setBooks] = useState<Book[]>([])
  const [total, setTotal] = useState(0)
  const [error, setError] = useState<string | null>(null)
  const [reloadCount, setReloadCount] = useState(0) // bump it to fetch the list again

  // The list is public, so it loads whether or not anyone is logged in.
  useEffect(() => {
    listBooks({ sort_by: 'title', limit: 20 })
      .then((page) => {
        setBooks(page.items)
        setTotal(page.total)
      })
      .catch((err: unknown) => setError(describe(err)))
  }, [reloadCount])

  async function handleDelete(book: Book) {
    if (!window.confirm(`Delete "${book.title}"?`)) return
    try {
      await deleteBook(book.id)
      setReloadCount((n) => n + 1)
    } catch (err) {
      setError(describe(err))
    }
  }

  // The "role-aware" part: only admins see the Delete button. This is convenience only.
  // The real protection is the API, which answers 403 to anyone who is not an admin.
  const isAdmin = user?.role === 'admin'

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

      {error && <p role="alert">Error: {error}</p>}
      <p>{total} books</p>
      <ul>
        {books.map((book) => (
          <li key={book.id}>
            <strong>{book.title}</strong> by {book.author} (${book.price.toFixed(2)})
            {book.in_stock ? '' : ' - out of stock'}{' '}
            {isAdmin && (
              <button type="button" onClick={() => handleDelete(book)}>
                Delete
              </button>
            )}
          </li>
        ))}
      </ul>
    </main>
  )
}
