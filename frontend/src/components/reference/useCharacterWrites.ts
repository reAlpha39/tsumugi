import type { Dispatch, SetStateAction } from 'react'
import { acceptProposal, ApiError, createCharacter, deleteCharacter, getCharacters, rejectProposal, restoreProposal, updateCharacter } from '../../services/api'
import type { CharacterBody, CharacterOut, CharacterProposal } from '../../types'
import { joinName, trimTag, type CharacterRow } from './characterRows'
import type { Compose } from './characterCompose'

type Act = <T>(done: string | null, call: () => Promise<T>, then?: (result: T) => void) => Promise<void>
type Leave = <T>(rowId: string, call: () => Promise<T>) => Promise<T>

export interface CharacterWritesContext {
  slug: string
  act: Act
  leave: Leave
  retry: () => void
  onChanged: () => void
  onDirtyChange: (dirty: boolean) => void
  setItem: (id: string | null) => void
  edit: { id: number; item: string | null } | null
  setEdit: Dispatch<SetStateAction<{ id: number; item: string | null } | null>>
  setCompose: Dispatch<SetStateAction<Compose | null>>
  shownRow: CharacterRow | null
  character: CharacterOut | null
  /** The row to open once the style row leaves Waiting. */
  nextAfter: (rowId: string) => string | null
}

/** Every write the Characters tab makes; each one re-reads the tab through `act`. */
export function useCharacterWrites(c: CharacterWritesContext) {
  const { slug, act, leave, retry, onChanged, onDirtyChange, setItem, edit, setEdit, setCompose, shownRow, character, nextAfter } = c

  const acceptStyle = (proposal: CharacterProposal, text?: string) => {
    const rowId = `p${proposal.id}`
    const next = character ? `c${character.id}` : nextAfter(rowId)
    return act('Accepted.', () => leave(rowId, () => acceptProposal(slug, proposal.id, text === undefined ? undefined : { style: text })), () => {
      onDirtyChange(false) // before setItem: the page's guard reads this at once
      setItem(next)
    })
  }
  const rejectStyle = (proposal: CharacterProposal, namesTyped?: () => boolean) => {
    const rowId = `p${proposal.id}`
    const next = nextAfter(rowId)
    return act('Rejected.', () => leave(rowId, () => rejectProposal(slug, proposal.id)), () => {
      // From a character's own row, or with a name typed by now, stay on the character (as Accept does); else go to the next waiting row.
      const stay = character && (shownRow?.kind === 'character' || namesTyped?.())
      onDirtyChange(false)
      setItem(stay ? `c${character.id}` : next)
    })
  }
  const restoreStyle = (proposal: CharacterProposal) =>
    act('Restored.', () => restoreProposal(slug, proposal.id), (back) => setItem(`p${back.id}`))
  const saveCharacter = (body: CharacterBody, updateRows?: number[]) =>
    act('Character saved.', () => updateCharacter(slug, edit!.id, updateRows ? { ...body, update_rows: updateRows } : body), () => {
      onDirtyChange(false)
      setEdit(null)
    })
  const acceptNew = (proposal: CharacterProposal) => {
    const rowId = `p${proposal.id}`
    return act('Accepted.', () => leave(rowId, () => acceptProposal(slug, proposal.id)), () => {
      onDirtyChange(false)
      setItem(`t${trimTag(proposal.key)}`)
    })
  }
  /** Accept reads only name and style, so the rest of the form goes to the character it made. A refused PATCH leaves it as the accept made it. */
  const acceptWithForm = (form: Extract<Compose, { mode: 'accept' }>, body: CharacterBody) =>
    act('Character added.', async () => {
      const settle = () => { onChanged(); retry() } // the accept went through: the tab re-reads even though the form stays
      let id = form.accepted
      if (id === null) {
        if (!form.sent) {
          await acceptProposal(slug, form.proposal.id, { name: joinName(body.family_en, body.given_en), style: body.personality_prompt })
          setCompose({ ...form, sent: true }) // a retry must not send the accept again
        }
        const key = trimTag(form.proposal.key)
        try {
          id = (await getCharacters(slug)).find((x) => trimTag(x.name_jp) === key)?.id ?? null
        } catch (err) {
          settle()
          throw err
        }
        if (id === null) {
          settle()
          // an ApiError, because `act` shows only an ApiError's detail
          throw new ApiError(500, { detail: 'Accepted, but the new character could not be found to save the rest.' })
        }
        setCompose({ ...form, sent: true, accepted: id })
      }
      try {
        return await updateCharacter(slug, id, body)
      } catch (err) {
        settle()
        // `act` hides a 404, so say it as a 409: the character is gone, and the form keeps its draft
        if (err instanceof ApiError && err.status === 404) throw new ApiError(409, { detail: 'Accepted, but the character no longer exists, so the rest could not be saved.' })
        throw err
      }
    }, () => {
      onDirtyChange(false)
      setCompose(null) // the URL may not change (opened on t<key>, name kept)
      setItem(`t${body.name_jp}`)
    })
  /** A new character with no tag behind it (Add character, or Add a character by hand). */
  const addBlank = (body: CharacterBody) =>
    act('Character added.', () => createCharacter(slug, body), (made) => {
      onDirtyChange(false)
      setCompose(null)
      setItem(`c${made.id}`)
    })
  const addFromTag = (rowId: string, body: CharacterBody) =>
    act('Character added.', () => leave(rowId, () => createCharacter(slug, body)), (made) => {
      onDirtyChange(false)
      setCompose(null)
      setItem(`c${made.id}`)
    })
  const addTag = (rowId: string, tag: string, target: CharacterOut) =>
    act('Name added.', () => leave(rowId, () => updateCharacter(slug, target.id, { aliases: target.aliases.some((a) => trimTag(a) === tag) ? target.aliases : [...target.aliases, tag] })), () => {
      onDirtyChange(false)
      setCompose(null)
      setItem(`c${target.id}`)
    })
  const removeCharacter = (target: { id: number }) => act('Character deleted.', () => deleteCharacter(slug, target.id), () => {
    onDirtyChange(false)
    setItem(null)
  })

  return { acceptStyle, rejectStyle, restoreStyle, saveCharacter, acceptNew, acceptWithForm, addBlank, addFromTag, addTag, removeCharacter }
}
