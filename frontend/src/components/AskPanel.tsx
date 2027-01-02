import { useState } from 'react'
import type { FormEvent } from 'react'
import { askAssistant, getBook } from '../api/client'
import { describeError } from '../api/describeError'
import type { AskResponse, Book, RefusalReason } from '../api/types'

const MIN_LENGTH = 3 // same limits as the API's AskRequest
const MAX_LENGTH = 500

const REFUSAL_TEXT: Record<RefusalReason, string> = {
  out_of_scope: 'This question is not about the book catalogue.',
  ungrounded: 'The answer could not be backed by the catalogue data.',
  unsafe_output: 'The answer was blocked by a safety check.',
  step_limit: 'The assistant ran out of steps before it could answer.',
}

// A chat box for POST /assistant/ask (Postman: body {"question": "..."}).
export default function AskPanel() {
  const [question, setQuestion] = useState('')
  const [result, setResult] = useState<AskResponse | null>(null)
  const [sources, setSources] = useState<Book[]>([]) // the books the answer is based on
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const trimmed = question.trim()

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    setResult(null)
    setSources([])
    try {
      const answer = await askAssistant(trimmed)
      setResult(answer)
      // The API returns book ids. Look them up so we can show titles people can read.
      const found = await Promise.allSettled(answer.sources.slice(0, 10).map((id) => getBook(id)))
      setSources(found.flatMap((r) => (r.status === 'fulfilled' ? [r.value] : [])))
    } catch (err) {
      // 400 blocked by guardrails, 429 rate limit ("Retry in N seconds"), 503 not configured...
      setError(describeError(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <section style={{ margin: '1rem 0', padding: '1rem', border: '1px solid #8884', borderRadius: 8 }}>
      <h2>Ask the assistant</h2>
      <form onSubmit={handleSubmit} style={{ display: 'grid', gap: '0.5rem' }}>
        <textarea
          aria-label="Your question"
          placeholder="Which in-stock science fiction books cost less than $12?"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          maxLength={MAX_LENGTH}
          rows={3}
        />
        <div style={{ display: 'flex', gap: '0.75rem', alignItems: 'center' }}>
          <button type="submit" disabled={busy || trimmed.length < MIN_LENGTH}>
            {busy ? 'Thinking...' : 'Ask'}
          </button>
          <small>
            {question.length}/{MAX_LENGTH}
          </small>
        </div>
      </form>

      {error && <p role="alert">{error}</p>}

      {result && (
        <div style={{ marginTop: '0.75rem' }}>
          {result.refused && (
            <p role="status">
              <strong>Declined.</strong>{' '}
              {result.refusal_reason ? REFUSAL_TEXT[result.refusal_reason] : ''}
            </p>
          )}
          <p>{result.answer}</p>
          {sources.length > 0 && (
            <p>
              <small>
                Based on:{' '}
                {sources.map((b) => `${b.title} (#${b.id})`).join(', ')}
              </small>
            </p>
          )}
          <p>
            <small>
              Model {result.model}, prompt {result.prompt_version}, {result.books_considered} books
              considered
              {result.catalogue_truncated ? ' (catalogue was cut to fit)' : ''}
            </small>
          </p>
        </div>
      )}
    </section>
  )
}
