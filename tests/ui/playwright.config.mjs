import { defineConfig } from '@playwright/test'

const ci = !!process.env.CI
const executablePath = process.env.KIRO_VOICE_CHROMIUM || undefined

export default defineConfig({
  testDir: '.',
  testMatch: '*.spec.mjs',
  fullyParallel: true,
  workers: ci ? 2 : 4,
  retries: 0,
  forbidOnly: ci,
  timeout: 60000,
  reporter: ci ? [['list'], ['html', { open: 'never' }]] : 'list',
  use: { browserName: 'chromium', headless: true, locale: 'en-US', contextOptions: { reducedMotion: 'reduce' }, launchOptions: { executablePath } },
})
