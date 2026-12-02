---
name: playbook-writing
description: How to write prose a person wants to read, and how to remove AI slop from text. Load before writing or editing anything a human will read - docs, READMEs, reports, proposals, emails, posts, release notes, commit and PR messages, UI copy, slides - and whenever asked to humanize, de-slop, tighten or rewrite text.
---
<!-- slop-lint: off (this file names the patterns it bans) -->

# Writing playbook

Slop is what gets written when nobody decided what to say. The fix is upstream of the sentences: know the reader, know the point, then say it in plain words with the specific detail. The pattern list at the end catches what slips through. It does not replace the thinking.

## 1. Before writing

- **Reader.** Who is this for, what do they already know, and what will they do after reading? Write for that one person.
- **Point.** State the main thing in two sentences. If that is hard, the problem is the thinking, and no editing will fix it.
- **Voice.** The text goes out under the user's name. If there is earlier writing of theirs (an old README, a past email, a post), read it and match its register, sentence length and vocabulary. Ask for a sample when the piece matters and none is at hand.

## 2. While writing

- **Lead with the conclusion.** The answer, the finding or the ask comes first. Background comes after, and only as much as the reader needs.
- **Prefer the specific.** A number, a name, a command, an example. If a sentence could sit unchanged in a document about a different subject, replace it with the fact it was gesturing at, or delete it.
- **Plain words.** "Use", "help", "show", "about". Pick one term for each thing and keep it; rotating synonyms makes the reader wonder whether something new was introduced.
- **Claims match evidence.** Say what is known, how it is known and what is not known. Hedge once, in the place the uncertainty applies.
- **One idea per paragraph.** Sentence length varies because the content varies, never to create rhythm.
- **Structure follows content.** Headings when the reader will navigate. A list for items that are parallel. A table for a comparison. Reasoning stays in paragraphs, because bullets drop the "because".
- **Stop at the end.** No summary of what was just said, no offer of further help, no closing line about the future.

## 3. By form

- **README.** What it is in one sentence, how to run it in under a minute, then usage, configuration and the rest. Commands are copyable and were actually run.
- **Report or analysis.** The finding and the recommendation first. Evidence next, with numbers and their context. Method and caveats last.
- **Email or message.** The ask in the first two lines. One ask per message. What the reader needs to answer without opening anything else.
- **Commit message.** A subject of 72 characters or fewer in the imperative saying what changed. A body, when needed, saying why. No list of files, no praise for the change.
- **PR description.** What it does, why, how it was tested, what a reviewer should look at first.
- **Release notes.** What the user can now do or no longer has to do. No internal ticket language.
- **Slides.** One claim per slide and the title is the claim. The body is the evidence for it.
- **UI copy.** Buttons say what happens. Errors say what went wrong and what to do next. Empty states say what will appear and how to make it appear.

## 4. Autopilot patterns

These mark text as produced without attention. Remove them by saying the specific thing, never by swapping in the nearest substitute.

- **Inflated importance:** calling things crucial, pivotal or a testament; scene-setting about today's fast-moving world.
- **Sales language:** powerful, seamless, cutting-edge, game-changing, unlock, leverage, elevate.
- **Setups that deny something nobody claimed:** "it's not just X, it's Y", "more than just".
- **Groups of three by reflex,** and paired adjectives that mean the same thing.
- **Drum rolls:** "Here's the thing", "The result?", a colon or question before an ordinary point.
- **Signposting:** "It's worth noting", "Let's dive in", "Moreover", "In conclusion".
- **Tacked-on "-ing" clauses** that claim significance: "..., highlighting the importance of".
- **Vague authority:** "experts say", "studies show" with no study.
- **Stacked hedges and intensifiers:** "may potentially", "truly", "incredibly".
- **Typography tics:** an em dash in every paragraph, bold on every other phrase, emoji as bullets, title case headings, bold-label bullets where a sentence would do.
- **Chat residue:** openers that praise the question, closers that offer more help, "I hope this helps".
- **Fragments for effect** and one-line paragraphs built to sound quotable.

## 5. The pass

Run this on any text before it is delivered, committed or sent.

1. `node ~/.claude/hooks/slop-lint.js <file>` (or pipe text with `--stdin`). Fix every hit that is not a quotation.
2. For anything that will be published or sent to people, load the `humanizer` skill and apply its full catalogue, including its false-positive section.
3. Read it as the named author speaking to a colleague. Any sentence they would not say aloud gets rewritten.
4. Cut. Try deleting the first paragraph and the last one; most drafts improve. Then remove every sentence the reader would not miss.
5. Check that the facts, numbers, names and commands survived the editing.

## 6. What not to do

- Do not trade one tic for its sibling (every em dash becoming a semicolon).
- Do not add slang, typos or forced informality to seem human.
- Do not invent anecdotes, numbers, quotes, sources or personal experience for colour. Specific means true and specific.
- Do not flatten the user's own voice. Their habits, even odd ones, stay.
- The goal is clear writing in the user's voice. This pass makes no promise about what any AI detector will say.
