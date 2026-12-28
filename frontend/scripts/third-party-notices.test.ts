import { describe, expect, it } from 'vitest'
import { pickLicenseFile, renderNotices } from './third-party-notices.ts'

describe('renderNotices', () => {
  it('lists each package with its version, license and full text, sorted by name', () => {
    const text = renderNotices([
      { name: 'react', version: '19.3.1', license: 'MIT', licenseText: 'MIT License\n\nCopyright (c) Meta' },
      {
        name: '@fontsource-variable/atkinson-hyperlegible-next',
        version: '5.3.1',
        license: 'OFL-1.1',
        licenseText: 'SIL OPEN FONT LICENSE Version 1.1',
      },
    ])

    expect(text.startsWith('Third-party notices for the Bears web app')).toBe(true)
    const font = text.indexOf('@fontsource-variable/atkinson-hyperlegible-next 5.3.1 (OFL-1.1)')
    const react = text.indexOf('react 19.3.1 (MIT)')
    expect(font).toBeGreaterThan(0)
    expect(react).toBeGreaterThan(font)
    expect(text).toContain('SIL OPEN FONT LICENSE Version 1.1')
    expect(text).toContain('MIT License\n\nCopyright (c) Meta')
    expect(text.endsWith('\n')).toBe(true)
  })
})

describe('pickLicenseFile', () => {
  it('finds the license file whatever its spelling', () => {
    expect(pickLicenseFile(['package.json', 'LICENSE.md', 'README.md'])).toBe('LICENSE.md')
    expect(pickLicenseFile(['index.js', 'licence'])).toBe('licence')
    expect(pickLicenseFile(['COPYING.txt', 'dist'])).toBe('COPYING.txt')
  })

  it('finds none in a package without one', () => {
    expect(pickLicenseFile(['package.json', 'README.md', 'license-checker.js'])).toBeUndefined()
  })
})
