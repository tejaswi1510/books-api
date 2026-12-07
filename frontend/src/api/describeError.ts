import { ApiError } from './client'

// One place that turns any thrown error into a sentence a person can read.
export function describeError(err: unknown): string {
  return err instanceof ApiError ? err.message : 'Could not reach the API'
}
