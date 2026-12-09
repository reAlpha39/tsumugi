import { describe, expect, it } from 'vitest'
import { character } from './characterFixtures'
import { entry } from './entryFixtures'
import { isGroup, namesOf, unownedPeople } from './personRows'

const ichito = character({ id: 1, name_jp: '常坂 一登', family_en: 'Tokisaka', given_en: 'Ichito' })
const nino = character({ id: 2, name_jp: '常坂 二乃', family_en: 'Tokisaka', given_en: 'Nino' })
const person = (id: number, source: string, over: Parameters<typeof entry>[0] = {}) =>
  entry({ id, source_term: source, target_term: source, category: 'person', ...over })

describe('namesOf', () => {
  it('namesOf groups a character\'s rows by kind and shows a shared surname under each holder', () => {
    const entries = [
      person(5, 'いっくん', { owner_ids: [1], character_id: 1, name_kind: 'nickname' }),
      person(4, '一登くん', { owner_ids: [1], name_kind: 'address' }),
      person(3, '常坂', { owner_ids: [1, 2], name_kind: 'name' }),
      person(2, '一登', { owner_ids: [1], name_kind: 'name' }),
      person(6, '二乃', { owner_ids: [2], name_kind: 'name' }),
      entry({ id: 7, source_term: '一登の家', owner_ids: [] }),
    ]
    const ids = (list: { id: number }[]) => list.map((e) => e.id)
    const mine = namesOf(1, entries)
    expect(ids(mine.names)).toEqual([2, 3])
    expect(ids(mine.address)).toEqual([4])
    expect(ids(mine.nicknames)).toEqual([5])
    expect(ids(namesOf(2, entries).names)).toEqual([3, 6])
  })

  it('an owned row with no kind counts as a nickname', () => {
    expect(namesOf(1, [person(9, 'あだ名', { owner_ids: [1] })]).nicknames.map((e) => e.id)).toEqual([9])
  })
})

describe('unownedPeople', () => {
  it('unownedPeople lists person rows with no owner', () => {
    const entries = [person(8, '由岐子'), person(3, '一登', { owner_ids: [1] }), entry({ id: 2, source_term: '魔法' }), person(4, 'ジジイ')]
    expect(unownedPeople(entries).map((e) => e.id)).toEqual([4, 8])
  })
})

describe('isGroup', () => {
  it('a speaker whose every dotted part is another character\'s key or name part is a group', () => {
    const anoa = character({ id: 3, name_jp: '愛乃亜' })
    const group = character({ id: 4, name_jp: '一登・二乃・愛乃亜' })
    expect(isGroup(group, [ichito, nino, anoa, group])).toBe(true)
    expect(isGroup(ichito, [ichito, nino, anoa, group])).toBe(false)
  })

  it('a dotted name alone is one person; an unknown part keeps it a person', () => {
    const nicola = character({ id: 5, name_jp: 'ニコラ・ケフェウス' })
    const half = character({ id: 6, name_jp: '一登・誰か' })
    expect(isGroup(nicola, [nicola, ichito])).toBe(false)
    expect(isGroup(half, [half, ichito])).toBe(false)
  })

  it('an alias of another character counts as a key', () => {
    const ria = character({ id: 7, name_jp: '莉亜', aliases: ['りあ'] })
    const pair = character({ id: 8, name_jp: 'りあ･一登' })
    expect(isGroup(pair, [ria, ichito, pair])).toBe(true)
  })
})
