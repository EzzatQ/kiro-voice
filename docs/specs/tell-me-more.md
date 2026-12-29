# Tell me more

**State:** in main since 2026-12-28. **Issue:** #13. **Pull request:** #15. Step 1 of the [calls design](../design/calls.md).

## Goal

A long answer is told in one or two sentences, which is right at first. Asked for more, the voice gave the same summary again, and text beyond 5,000 characters could not be
heard at all. Asking for more should bring what was not said yet, to the end of the answer.

## Decisions

- **The first telling stays short.**
- **The app remembers how far an answer was read, not the voice.** So it survives a renewed connection. Parts end between paragraphs or sentences.
- One point, or the whole text word for word, can be asked for.
- **Word for word stops after about 80 words and asks to go on,** because Nova broke off after about a minute of speech in a test.
- 40,000 characters of an answer are kept, before 8,000.
- When only a preview can be read, the voice says so and does not guess.

## Result

- **Tested:** automated tests hear an answer of 20,000 characters to its end with nothing twice. Eight real voice cases with Nova passed 3 of 3. They had found two faults first:
  "not mentioned" after reading only the first part, and "that was all" before the last point.
- **Not tested:** Gemini, Grok and OpenAI, and a text of more than 3,600 characters read word for word to its end.

Behaviours: `tell-me-more`, `only-the-start`.
