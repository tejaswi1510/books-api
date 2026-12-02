# Database indexes: what exists, why, and what we deliberately skipped

An index is a catalog the database keeps next to a table so it can find rows without
reading all of them. It speeds up reads and slows down writes (Postgres updates every
index automatically on each insert, update and delete), so each one must earn its place.

**How to choose:** look at the `WHERE` and `ORDER BY` of the queries the app really runs.

| Query shape | Index type |
|---|---|
| equals, range, sorting | B-tree (the default) |
| text contains (`ILIKE '%x%'`) | GIN with `pg_trgm` (trigram) |
| closest in meaning (AI embeddings) | HNSW or IVFFlat (`pgvector`, planned) |

## Indexes that exist

| Table | Index | Type | Query it serves |
|---|---|---|---|
| `books` | `id` (primary key) | B-tree | get/replace/delete by id; default sort |
| `books` | `ix_books_title_trgm` | GIN trigram | `search` on title |
| `books` | `ix_books_author_trgm` | GIN trigram | `author` filter and `search` on author |
| `books` | `ix_books_price` | B-tree | `sort_by=price` with `LIMIT` |
| `books` | `ix_books_published_year` | B-tree | `sort_by=published_year` with `LIMIT` |
| `users` | `id` (primary key) | B-tree | lookups by id |
| `users` | `ix_users_username` (unique) | B-tree | every login; also stops duplicate usernames |

Measured: a title search over 200,000 rows took 90 ms without the trigram index and
about 3 ms with it.

## Deliberately NOT indexed

| Column | Why not |
|---|---|
| `books.genre` | A genre matches a big slice of the table (about 25% in the lab), so Postgres reads the whole table anyway. An index would only slow writes. |
| `books.in_stock` | Only two values. Same reason. |
| `books.rating` | Nothing filters or sorts by it yet. Add an index when a query needs one. |
| `lower(title)`, `lower(author)` (for sorting) | Possible later as functional indexes. Sorting by text is rare, so not worth the write cost today. |
| `users.role`, `users.is_active` | Never searched on; users are only ever found by username. |

## Rules of thumb

- Index columns that **narrow a query to few rows** or that you **sort by with a LIMIT**.
- Do not index columns with few distinct values (booleans, small categories).
- **Foreign keys are not indexed automatically in Postgres.** When a table gets a column
  such as `orders.user_id`, add an index on it by hand.
- Prove an index is used with `EXPLAIN ANALYZE`: look for `Index Scan` instead of `Seq Scan`.
- Small tables ignore indexes on purpose, because reading everything is cheaper.

## Coming later

- `pgvector` embeddings for RAG: an HNSW index for "closest in meaning" search.
- A refresh-token table (if we add refresh tokens): index on the token hash and on `expires_at`.
