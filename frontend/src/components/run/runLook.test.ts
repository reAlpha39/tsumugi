import { TriangleAlert } from 'lucide-react'
import { describe, expect, test } from 'vitest'
import { runLook } from './runLook'

const DONE = '2026-10-22T00:00:26Z'

describe('runLook', () => {
  test.each([
    ['queued', 'Running', 'indigo'],
    ['running', 'Running', 'indigo'],
    ['failed', 'Failed', 'crimson'],
    ['done', 'Finished', 'moss'],
  ])('%s reads %s', (status, word, tone) => {
    expect(runLook({ status, finished_at: null })).toEqual({ word, tone })
  })

  test('marks a run with errors with an icon', () => {
    expect(runLook({ status: 'done_with_errors', finished_at: DONE })).toEqual({ word: 'Finished with errors', tone: 'ochre', Icon: TriangleAlert })
  })

  test('says Pausing while a paused run still has calls out', () => {
    expect(runLook({ status: 'paused', finished_at: null }).word).toBe('Paused')
    expect(runLook({ status: 'paused', pausing: true, finished_at: null }).word).toBe('Pausing')
  })

  test('says Stopping until a cancelled run has ended', () => {
    expect(runLook({ status: 'cancelled', finished_at: null }).word).toBe('Stopping')
    expect(runLook({ status: 'cancelled', finished_at: DONE }).word).toBe('Stopped')
  })

  test('shows a hollow dot before any run', () => {
    expect(runLook(null)).toEqual({ word: 'Not run yet', tone: 'neutral', hollow: true })
  })
})
