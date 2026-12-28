import type { FileOut } from '../../types'
import { countText, linesText, scriptNames } from './routeText'

const file = (id: number, relative_path: string, lines = 10): FileOut => ({ id, relative_path, lines, by_status: {}, triage: 0 })
const names = (...paths: string[]) => [...scriptNames(paths.map((path, id) => file(id, path))).values()]

describe('scriptNames', () => {
  test('a script is shown without its extension', () => {
    expect(names('scenario/nana_a_01.ks', 'Rio1/01_00.ws2')).toEqual(['scenario/nana_a_01', 'Rio1/01_00'])
  })

  test('.ks.scn is one extension', () => {
    expect(names('nana_a_01.ks.scn', 'nana_a_02.scn')).toEqual(['nana_a_01', 'nana_a_02'])
  })

  test('two scripts that would look the same keep their extensions, the others do not', () => {
    expect(names('ran_01.ks', 'ran_01.scn', 'ran_02.ks')).toEqual(['ran_01.ks', 'ran_01.scn', 'ran_02'])
  })

  test('a number after a dot is part of the name, and a name is never left empty', () => {
    expect(names('ep1.5', 'ep2.5.ks', 'a/.ks')).toEqual(['ep1.5', 'ep2.5', 'a/.ks'])
  })
})

describe('counts', () => {
  test('scripts and their lines, with thousands apart', () => {
    expect(countText([file(1, 'a', 3000), file(2, 'b', 861)])).toBe('2 scripts, 3,861 lines')
  })

  test('one script and one line', () => {
    expect(countText([file(1, 'a', 1)])).toBe('1 script, 1 line')
  })

  test('a zero count is left out', () => {
    expect(countText([])).toBe('')
    expect(countText([file(1, 'a', 0)])).toBe('1 script')
    expect(linesText(0)).toBe('')
  })
})
