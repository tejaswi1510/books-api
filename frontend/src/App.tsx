import { useEffect, useState } from 'react'
import { ApiError, listBooks } from './api/client'
import type { Book } from './api/types'

// A first, plain page: proves the browser can call the API through the typed client.
export default function App() {
  const [books, setBooks] = useState<Book[]>([])
  const [total, setTotal] = useState(0)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    listBooks({ sort_by: 'title', limit: 20 })
      .then((page) => {
        setBooks(page.items)
        setTotal(page.total)
      })
      .catch((err: unknown) => {
        setError(err instanceof ApiError ? `${err.code}: ${err.message}` : 'Could not reach the API')
      })
  }, [])

  return (
    <main style={{ maxWidth: 720, margin: '2rem auto', padding: '0 1rem', textAlign: 'left' }}>
      <h1>Books</h1>
      {error && <p role="alert">Error: {error}</p>}
      {!error && <p>{total} books</p>}
      <ul>
        {books.map((book) => (
          <li key={book.id}>
            <strong>{book.title}</strong> by {book.author} (${book.price.toFixed(2)})
            {book.in_stock ? '' : ' - out of stock'}
          </li>
        ))}
      </ul>
    </main>
  )
}
