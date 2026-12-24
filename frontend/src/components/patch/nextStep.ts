import type { PatchBuild, PatchInstall } from '../../types'

export type Step = 'build' | 'install' | 'launch'

/** The one button to fill. */
export function nextStep(build: PatchBuild, install: PatchInstall): Step {
  if (build.state !== 'current') return 'build'
  return install.state === 'installed' ? 'launch' : 'install'
}
