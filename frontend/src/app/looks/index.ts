import type { ComponentType, ReactNode } from 'react'
import { ConsoleShell } from './console/Shell'
import { CrateShell } from './crate/Shell'
import type { Look } from './look'
import { RailShell } from './rail/Shell'

/** The app shell (navigation + page frame) per look; see ./look.ts. */
export const SHELLS: Record<Look, ComponentType<{ children: ReactNode }>> = {
  console: ConsoleShell,
  crate: CrateShell,
  rail: RailShell,
}
