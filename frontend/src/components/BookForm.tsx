import { useState } from 'react'
import type { FormEvent } from 'react'
import { createBook, replaceBook } from '../api/client'
import { describeError } from '../api/describeError'
import type { Book, BookCreate } from '../api/types'

interface Props {
  initial: Book | null // a book to edit, or null to add a new one
  onSaved: () => void
  onCancel: () => void
}

// One form for both "Add book" (POST) and "Edit book" (PUT).
export default function BookForm({ initial, onSaved, onCancel }: Props) {
  // Number inputs hold text while you type, so we keep everything as strings here
  // and convert to numbers only when sending.
  const [title, setTitle] = useState(initial?.title ?? '')
  const [author, setAuthor] = useState(initial?.author ?? '')
  const [genre, setGenre] = useState(initial?.genre ?? '')
  const [year, setYear] = useState(String(initial?.published_year ?? ''))
  const [price, setPrice] = useState(String(initial?.price ?? ''))
  const [inStock, setInStock] = useState(initial?.in_stock ?? true)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    // The type checks that we send exactly what the API expects, with the right types.
    const payload: BookCreate = {
      title: title.trim(),
      author: author.trim(),
      genre: genre.trim(),
      published_year: Number(year),
      price: Number(price),
      in_stock: inStock,
    }
    try {
      if (initial) await replaceBook(initial.id, payload) // Postman: PUT /books/{id}
      else await createBook(payload) // Postman: POST /books
      onSaved()
    } catch (err) {
      setError(describeError(err)) // for example the API's 422 "price must be >= 0"
    } finally {
      setBusy(false)
    }
  }

  return (
    <form onSubmit={handleSubmit} style={{ display: 'grid', gap: '0.5rem', maxWidth: 360 }}>
      <h2>{initial ? `Edit "${initial.title}"` : 'Add a book'}</h2>
      <input aria-label="Title" placeholder="Title" value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200} required />
      <input aria-label="Author" placeholder="Author" value={author} onChange={(e) => setAuthor(e.target.value)} maxLength={100} required />
      <input aria-label="Genre" placeholder="Genre" value={genre} onChange={(e) => setGenre(e.target.value)} maxLength={50} required />
      <input aria-label="Published year" placeholder="Published year" type="number" min={1000} max={2100} value={year} onChange={(e) => setYear(e.target.value)} required />
      <input aria-label="Price" placeholder="Price (USD)" type="number" step="0.01" value={price} onChange={(e) => setPrice(e.target.value)} required />
      <label>
        <input type="checkbox" checked={inStock} onChange={(e) => setInStock(e.target.checked)} /> In stock
      </label>
      <div style={{ display: 'flex', gap: '0.5rem' }}>
        <button type="submit" disabled={busy}>{busy ? 'Saving...' : 'Save'}</button>
        <button type="button" onClick={onCancel}>Cancel</button>
      </div>
      {error && <p role="alert">{error}</p>}
    </form>
  )
}
