import { BookOpen, GitBranch, PenLine, SearchCheck, Users, type LucideIcon } from 'lucide-react'
import type { TabKey } from './referenceUrl'

/** The pages under Reference, in the order the sidebar lists them. */
export const REFERENCE_PAGES: { key: TabKey; label: string; icon: LucideIcon }[] = [
  { key: 'glossary', label: 'Glossary', icon: BookOpen },
  { key: 'characters', label: 'Characters', icon: Users },
  { key: 'style-guide', label: 'Style guide', icon: PenLine },
  { key: 'audit', label: 'Audit', icon: SearchCheck },
  { key: 'routes', label: 'Routes', icon: GitBranch },
]
