import {
  ClipboardCheck,
  ChevronDown,
  ChevronRight,
  Clock,
  Flag,
  FolderOpen,
  LayoutDashboard,
  List,
  MessageSquare,
  PanelLeftClose,
  PanelLeftOpen,
  Package,
  Play,
  Settings,
  SlidersHorizontal,
} from 'lucide-react'
import { Fragment, useEffect, useRef, useState } from 'react'
import { Link, NavLink, useLocation, useSearchParams } from 'react-router'
import type { ProjectOut } from '../../types'
import { revealTab } from '../common/revealTab'
import { REFERENCE_PAGES } from '../reference/referencePages'
import { referencePath, referenceView, TAB_COUNT } from '../reference/referenceUrl'
import { useAssistant } from '../assistant/assistantContext'
import { RunCard, RunMark } from './RunCard'
import { QuotaDialog } from './QuotaDialog'
import { AgyUsage } from './AgyUsage'
import { NavDrawer } from './NavDrawer'
import { currentMark, itemClass, readFlag, sumOf, writeFlag, type NavItem } from './navItems'
import { IconMenu } from './IconMenu'
import { ThemeSwitch } from './ThemeSwitch'
import { usePageTitle } from './usePageTitle'
import { useMedia } from './useMedia'
import { useRunStatus } from './useRunStatus'

interface Item extends NavItem {
  runMark?: boolean
}

export const NAV_COLLAPSED_KEY = 'tsumugi.nav.collapsed'
export const NAV_REFERENCE_KEY = 'tsumugi.nav.reference-folded'

// The compact rail item is 40px wide; a longer count would cover the icon.
const COMPACT_COUNT_MAX = 99

export function NavRail({ slug, project }: { slug: string; project: ProjectOut }) {
  const { pathname } = useLocation()
  const [params] = useSearchParams()
  // The shell reads the project on every navigation and refresh; a new last run (or a change of its status) asks the
  // rail to read the run again, since an idle rail does not poll
  const status = useRunStatus(slug, `${pathname} ${project.last_run?.id ?? ''} ${project.last_run?.status ?? ''}`)
  const { needs_you } = project.progress
  const { chat, open, setOpen } = useAssistant()
  const [collapsed, setCollapsed] = useState(() => readFlag(NAV_COLLAPSED_KEY))
  const toggleCollapsed = () => {
    setCollapsed(!collapsed)
    writeFlag(NAV_COLLAPSED_KEY, !collapsed)
  }
  const [isFolded, setIsFolded] = useState(() => readFlag(NAV_REFERENCE_KEY))
  const toggleFolded = () => {
    setIsFolded(!isFolded)
    writeFlag(NAV_REFERENCE_KEY, !isFolded)
  }
  // The rule of the `wide` variant in tokens.css: change both together.
  const isWide = useMedia('(width >= 80rem)', true) && !collapsed
  const arePagesShown = isWide && !isFolded
  const toggleLabel = collapsed ? 'Expand sidebar' : 'Collapse sidebar'
  const ToggleIcon = collapsed ? PanelLeftOpen : PanelLeftClose
  const FoldIcon = isFolded ? ChevronRight : ChevronDown

  // Reference and its pages share one path, so the address as a whole says which one is current.
  const view = pathname.startsWith(`/p/${slug}/reference`) ? referenceView(params) : null
  const referencePages = REFERENCE_PAGES.map(({ key, label, icon }) => {
    const counted = TAB_COUNT[key]
    return { to: referencePath(slug, key), label, icon, count: counted && project.reference_waiting?.[counted], isActive: view === key }
  })

  const items: Item[] = [
    { to: `/p/${slug}/overview`, label: 'Overview', icon: LayoutDashboard },
    { to: `/p/${slug}/pipeline`, label: 'Pipeline', icon: Play, runMark: true },
    { to: `/p/${slug}/triage`, label: 'Triage', icon: Flag, count: needs_you },
    { to: `/p/${slug}/spot-check`, label: 'Spot-check', icon: ClipboardCheck },
    { to: `/p/${slug}/reference`, label: 'Reference', icon: SlidersHorizontal, isActive: view === 'home', pages: referencePages,
      count: isFolded ? sumOf(referencePages) : undefined },
    { to: `/p/${slug}/lines`, label: 'Scripts', icon: List },
    { to: `/p/${slug}/patch`, label: 'Patch', icon: Package },
    { to: `/p/${slug}/logs`, label: 'Logs', icon: Clock },
  ]

  const isCurrent = ({ to, isActive }: NavItem) => isActive ?? pathname.startsWith(to)
  const currentLabel = items.flatMap((item) => [item, ...(item.pages ?? [])]).find(isCurrent)?.label ?? 'Settings'
  usePageTitle(currentLabel, project.title)
  const isPageHidden = !arePagesShown && referencePages.some((page) => page.isActive)

  // Not a ref on the link: React Router makes a new ref function on every render, which would undo any scrolling.
  const list = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const box = list.current
    if (!box) return
    const reveal = () => revealTab(box.querySelector<HTMLElement>('[aria-current]'))
    reveal()
    if (typeof ResizeObserver === 'undefined') return // jsdom has none
    // The run card arrives later and makes the box shorter.
    const observer = new ResizeObserver(reveal)
    observer.observe(box)
    return () => observer.disconnect()
  }, [currentLabel, isPageHidden])

  const showRunCard = !pathname.startsWith(`/p/${slug}/pipeline`)

  const content = ({ label, icon: Icon, count, runMark }: Item, iconSize = 16) => (
    <>
      <Icon size={iconSize} aria-hidden="true" />
      <span className="sr-only wide:not-sr-only wide:flex-1">{label}</span>
      {runMark ? <RunMark status={status} /> : null}
      {count && count > 0 ? (
        <span className="absolute -right-1 -top-1.5 wide:static min-w-4 wide:min-w-5 rounded-full bg-ochre-tint px-1 wide:px-1.5 text-center text-[10px] leading-[14px] wide:text-meta wide:leading-4 font-semibold text-ochre-ink">
          {count > COMPACT_COUNT_MAX ? (
            <>
              <span aria-hidden="true" className="wide:hidden">{COMPACT_COUNT_MAX}+</span>
              <span className="sr-only wide:not-sr-only">{count}</span>
            </>
          ) : count}
        </span>
      ) : null}
    </>
  )

  const row = (item: Item, size?: string, iconSize?: number) => {
    const { to, label, isActive } = item
    const mark = currentMark(item, arePagesShown)
    return isActive === undefined ? (
      <NavLink key={to} to={to} title={label} className={(state) => itemClass(state, size)}>{content(item, iconSize)}</NavLink>
    ) : (
      <Link key={to} to={to} title={label} aria-current={mark} className={itemClass({ isActive: mark !== undefined }, size)}>{content(item, iconSize)}</Link>
    )
  }

  return (
    <>
      <QuotaDialog slug={slug} status={status} />
      <NavDrawer
        slug={slug}
        title={project.title}
        items={items}
        isFolded={isFolded}
        onFold={toggleFolded}
        assistant={chat?.runner.ok ? { open, toggle: () => setOpen(!open) } : null}
      />
    <nav aria-label="Project" data-rail-collapsed={collapsed ? '' : undefined} className="flex w-14 wide:w-52 shrink-0 flex-col border-r border-rule bg-surface max-[720px]:hidden">
      <div className="px-4 py-4">
        <p className="hidden wide:block text-pane font-semibold">{project.title}</p>
      </div>
      {/* The padding keeps focus rings and count badges from being cut by the scroll box. A scrollbar would not fit beside the icons. */}
      <div ref={list} className="-mt-1 flex min-h-0 flex-1 scroll-py-2 flex-col gap-0.5 overflow-y-auto px-2 py-1 [scrollbar-width:none] wide:[scrollbar-width:thin]">
        {items.map((item) => !item.pages ? row(item) : !isWide ? (
          <IconMenu key={item.to} item={item} pages={item.pages} icon={content({ ...item, count: sumOf(item.pages) })} />
        ) : (
          <Fragment key={item.to}>
            <div className="relative flex shrink-0 flex-col">
              {row(item, 'h-8 px-2.5 wide:pr-9')}
              <button type="button" title={isFolded ? 'Show Reference pages' : 'Hide Reference pages'} aria-label="Reference pages" aria-expanded={!isFolded} onClick={toggleFolded} className="absolute right-1 top-1 hidden size-6 items-center justify-center rounded-control text-muted hover:text-ink wide:flex">
                <FoldIcon size={14} aria-hidden="true" />
              </button>
            </div>
            {!isFolded && (
              <div role="group" aria-label="Reference pages" className="flex shrink-0 flex-col gap-0.5">
                {item.pages.map((page) => row(page, 'h-7 wide:ml-6 wide:px-2.5', 15))}
              </div>
            )}
          </Fragment>
        ))}
        {chat?.runner.ok && (
          <button type="button" title="Assistant" aria-label="Assistant" aria-pressed={open} onClick={() => setOpen(!open)} className={`${itemClass({ isActive: open })} w-full text-left`}>
            <MessageSquare size={16} aria-hidden="true" />
            <span className="sr-only wide:not-sr-only wide:flex-1">Assistant</span>
            {chat.turn.running ? (
              <span role="img" aria-label="Turn running" className="absolute right-1 top-0 wide:static size-2 rounded-full bg-indigo-solid" />
            ) : chat.card ? (
              <span role="img" aria-label="Waiting for you" className="absolute right-1 top-0 wide:static size-2 rounded-full bg-ochre" />
            ) : null}
          </button>
        )}
      </div>
      <div className="flex flex-col gap-2 border-t border-rule px-2 py-2">
        {showRunCard ? <div className="hidden wide:block"><RunCard slug={slug} status={status} /></div> : null}
        <AgyUsage />
        <NavLink to={`/p/${slug}/settings`} title="Settings" className={(state) => itemClass(state)}>
          <Settings size={16} aria-hidden="true" />
          <span className="sr-only wide:not-sr-only">Settings</span>
        </NavLink>
        <NavLink to="/" end title="All projects" aria-label="All projects" className={(state) => itemClass(state)}>
          <FolderOpen size={16} aria-hidden="true" />
          <span className="sr-only wide:not-sr-only">All projects</span>
        </NavLink>
        <div className="hidden xl:block">
          <button type="button" title={toggleLabel} aria-label={toggleLabel} onClick={toggleCollapsed} className={`${itemClass({ isActive: false })} w-full text-left`}>
            <ToggleIcon size={16} aria-hidden="true" />
            <span className="sr-only wide:not-sr-only">{toggleLabel}</span>
          </button>
        </div>
        <ThemeSwitch />
      </div>
    </nav>
    </>
  )
}
