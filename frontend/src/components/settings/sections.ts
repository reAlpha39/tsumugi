export type SectionId =
  | 'game'
  | 'text-box'
  | 'pipeline'
  | 'prompts'
  | 'assistant'
  | 'base-style-guide'
  | 'access'

export type CountKey = 'characters' | 'glossary'

export interface SectionItem {
  id: SectionId
  label: string
  count?: CountKey
}

export interface SectionGroup {
  name: string
  items: SectionItem[]
}

export const SECTION_GROUPS: SectionGroup[] = [
  {
    name: 'Project',
    items: [
      { id: 'game', label: 'Game and raw scripts' },
      { id: 'text-box', label: 'Text box and parser' },
    ],
  },
  {
    name: 'Translation',
    items: [
      { id: 'pipeline', label: 'Pipeline and runners' },
      { id: 'prompts', label: 'Prompts' },
    ],
  },
  {
    name: 'App',
    items: [
      { id: 'assistant', label: 'Assistant' },
      { id: 'base-style-guide', label: 'Base style guide' },
      { id: 'access', label: 'Host and access' },
    ],
  },
]

export const DEFAULT_SECTION: SectionId = 'game'
