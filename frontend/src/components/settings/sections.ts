export type SectionId =
  | 'game'
  | 'text-box'
  | 'pipeline'
  | 'style-guide'
  | 'prompts'
  | 'characters'
  | 'glossary'
  | 'speakers'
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
      { id: 'style-guide', label: 'Style guide' },
      { id: 'prompts', label: 'Prompts' },
    ],
  },
  {
    name: 'Assistance',
    items: [
      { id: 'characters', label: 'Characters', count: 'characters' },
      { id: 'glossary', label: 'Glossary', count: 'glossary' },
      { id: 'speakers', label: 'Speaker names' },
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
