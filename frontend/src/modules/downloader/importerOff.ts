import type { EnabledModules } from '../../shared/modules'

/** What the Downloader page says when the importer module is disabled: downloads are still sent
 * to the import folder, where they wait for it. Null while it's on (or not yet known). */
export function importerOffNote(modules: EnabledModules | null): string | null {
  return modules && !modules.importer
    ? 'The importer is turned off, so finished downloads stay in the import folder until it’s turned back on.'
    : null
}
