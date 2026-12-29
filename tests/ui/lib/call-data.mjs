// A busy day: every kind of thing the call page can show without a call, with names long enough to hurt.
const now = Math.floor(Date.now() / 1000)
const ago = (minutes) => now - minutes * 60
const LONG = 'Rename the configuration loader and everything that imports it in the payments workspace'
const PATH = 'packages/server/src/authentication/providers/very_long_file_name_without_any_break_in_it.integration.test.ts'

// A request that waits for the owner, as Kiro Crew gives it.
export const ASKS = { mark: 'mark-1', tool: 'Run the migration', kind: 'execute', purpose: 'The new column must be there before the tests can run.', here: true,
  input: JSON.stringify({ command: `cd ${PATH}\nmake migrate ENV=staging\nmake test`, timeout: 600 }, null, 2) }
export const CALL = {
  tasks: [
    { id: 't1', kind: 'session', target: 'chat-11', title: 'Fix the login test', status: 'question', detail: 'Two ways to fix it. Which one do you want?', choices: ['Wait longer', 'Mock the clock'], updated: ago(3), told: false },
    { id: 't2', kind: 'session', target: 'chat-12', title: LONG, status: 'approval', detail: '', choices: [], updated: ago(8), told: false, approval: ASKS },
    { id: 't3', kind: 'bot', target: 'research', title: 'Compare the three queue libraries', status: 'done', detail: `All three keep the order. The second one is the smallest.\n\nDetails are in ${PATH}\n\nIt was tried with one million messages, and none was lost. The first one needs a server of its own, the third one has had no release for two years.`, choices: [], updated: ago(20), told: false },
    { id: 't4', kind: 'session', target: 'chat-13', title: 'Update the packages', status: 'failed', detail: 'The registry did not answer.', choices: [], updated: ago(31), told: false },
    { id: 't5', kind: 'bot', target: 'research', title: 'Read the release notes', status: 'working', detail: 'Reading page 3', choices: [], updated: ago(1), told: false },
    { id: 't6', kind: 'session', target: 'chat-14', title: 'Write the changelog', status: 'question', detail: 'Which version number should it have?', choices: [], updated: ago(44), told: false },
  ],
  bots: [{ id: 'research', name: 'Research', thread: 'bot-1', agent: 'research', busy: true }, { id: 'writer', name: 'Writer', thread: '', agent: 'writer', busy: false }],
  board: {
    sessions: [
      { key: 'chat-21', title: 'Speed up the build', state: 'working', steps: 4, step: `Editing ${PATH}`, said: '', choices: [], at: ago(1), mine: false },
      { key: 'chat-22', title: 'Clean up the old branches', state: 'choice', said: 'Delete the 12 branches that are merged?', choices: ['Yes, delete them', 'Only those older than a month, and tell me which ones they were'], at: ago(12), mine: false },
      { key: 'chat-23', title: 'Plan the move to the new database', state: 'question', said: 'The form has three questions.', choices: [], at: ago(15), mine: false },
      { key: 'chat-24', title: LONG + ', second part', state: 'idle', said: 'Thanks, that is all for today.', choices: [], at: ago(90), mine: true },
      { key: 'chat-25', title: 'Notes', state: 'interrupted', said: '', choices: [], at: ago(2000), mine: false },
    ],
    sessionCount: 5, sessionTotal: 48,
    events: [{ id: 1, at: ago(5), key: 'chat-21', name: 'Speed up the build', what: 'Finished a step', text: 'The cache works.' }, { id: 2, at: ago(300), key: 'chat-24', name: LONG, what: 'Done', text: PATH }],
    cards: [{ id: 'c1', title: 'The failing test', kind: 'code', text: `npm test -- ${PATH}\n`.repeat(14) }, { id: 'c2', title: 'Release page', kind: 'link', text: `https://example.com/${PATH}` }],
    past: { at: ago(120), seconds: 340, lines: [['owner', 'What is still running?'], ['voice', `Two things. Speed up the build is at step four, and Research reads the release notes. ${PATH}`], ['break', ''], ['owner', 'Thank you.'], ['voice', 'You are welcome.'],
      ...Array.from({ length: 12 }, (_, i) => [i % 2 ? 'voice' : 'owner', `Line ${i + 1} of a longer conversation about the build.`])] },
  },
  briefing: { text: 'You worked on the login test and on the build.\n'.repeat(30), at: ago(600) },
}
