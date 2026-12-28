// Builds dist/third-party-notices.txt: the license text of every package that reaches the
// browser (the production dependencies and what they depend on, the font included). The
// minified bundle strips their license comments, and MIT/OFL-1.1 ask that the notices ship
// with each copy. Build-only tools aren't listed: their licenses don't reach their output.
import { existsSync, readdirSync, readFileSync, realpathSync } from 'node:fs'
import { basename, dirname, join } from 'node:path'
import type { Plugin } from 'vite'

export const NOTICES_FILE = 'third-party-notices.txt'

export interface NoticePackage {
  name: string
  version: string
  license: string
  licenseText: string
}

/** The file holding a package's license text, if it has one: LICENSE, LICENCE.md, COPYING, ... */
export function pickLicenseFile(filenames: string[]): string | undefined {
  return filenames.find((f) => /^(licen[cs]e|copying)(\.(md|txt))?$/i.test(f))
}

export function renderNotices(packages: NoticePackage[]): string {
  const rule = '-'.repeat(78)
  const sections = [...packages]
    .sort((a, b) => a.name.localeCompare(b.name))
    .map((p) => `${rule}\n${p.name} ${p.version} (${p.license})\n${rule}\n\n${p.licenseText.trim()}\n`)
  return [
    'Third-party notices for the Bears web app\n\n' +
      'The Bears web app includes the following packages, each under its own license.\n',
    ...sections,
  ].join('\n')
}

interface PackageJson {
  name: string
  version: string
  license?: string
  dependencies?: Record<string, string>
}

/** Node-style lookup of `name` from `fromDir`: the nearest node_modules/<name> going up. */
function resolvePackageDir(name: string, fromDir: string): string | undefined {
  for (let dir = fromDir; ; dir = dirname(dir)) {
    // Inside a node_modules folder its packages are siblings: that's where pnpm puts a
    // package's own dependencies.
    const candidate = basename(dir) === 'node_modules' ? join(dir, name) : join(dir, 'node_modules', name)
    if (existsSync(join(candidate, 'package.json'))) return realpathSync(candidate)
    if (dir === dirname(dir)) return undefined
  }
}

function readPackage(dir: string): PackageJson {
  return JSON.parse(readFileSync(join(dir, 'package.json'), 'utf8')) as PackageJson
}

/** Every package `rootDir`'s production dependencies pull in, with its license text. */
export function collectProductionPackages(rootDir: string): NoticePackage[] {
  const found = new Map<string, NoticePackage>()
  const visit = (name: string, fromDir: string) => {
    const dir = resolvePackageDir(name, fromDir)
    if (dir === undefined) throw new Error(`third-party notices: ${name} is not installed`)
    const pkg = readPackage(dir)
    const key = `${pkg.name}@${pkg.version}`
    if (found.has(key)) return
    const licenseFile = pickLicenseFile(readdirSync(dir))
    if (licenseFile === undefined || pkg.license === undefined) {
      throw new Error(`third-party notices: ${key} has no license file or license field`)
    }
    found.set(key, {
      name: pkg.name,
      version: pkg.version,
      license: pkg.license,
      licenseText: readFileSync(join(dir, licenseFile), 'utf8'),
    })
    // A package's own node_modules (npm) or its pnpm siblings: start the lookup inside it.
    for (const dep of Object.keys(pkg.dependencies ?? {})) visit(dep, dir)
  }
  for (const dep of Object.keys(readPackage(rootDir).dependencies ?? {})) visit(dep, rootDir)
  return [...found.values()]
}

/** Vite plugin: emits the notices file into the build's output folder, or fails the build. */
export function thirdPartyNotices(rootDir: string): Plugin {
  return {
    name: 'bears-third-party-notices',
    apply: 'build',
    generateBundle() {
      this.emitFile({
        type: 'asset',
        fileName: NOTICES_FILE,
        source: renderNotices(collectProductionPackages(rootDir)),
      })
    },
  }
}
