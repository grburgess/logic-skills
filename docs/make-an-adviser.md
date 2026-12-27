# Make your own adviser

An adviser is an agent with a point of view: a producer, a mix engineer, a mastering engineer, someone to throw ideas at.
You can model one on a person whose records you love, or on a way of working with nobody's name on it.

No model is trained. An adviser is three text files:

| File | What it holds | Who writes it |
|---|---|---|
| `producers/<name>.md` | The dossier: what is known about how they work, with sources | You or a model, from research |
| `agents/<name>-<role>.md` | The instructions: how it judges, what it must not claim, how it answers | You or a model, from the dossier |
| `~/.claude/producers/notebooks/<name>.md` | What came of its advice on your songs. On your computer only | The skills, after each song |

It gets better in two ways: more research in the dossier, and more songs in the notebook.

## The quick way

Open Claude Code in this repo and paste this, filled in:

```
Read docs/make-an-adviser.md and follow it. Make an adviser modelled on <person or way of working>.
Role: <producer / mix engineer / mastering engineer / ideas>.
It should <replace the current one in that role / be called only when I ask>.
Records I love for this: <two or three>.
Do the research first and show me what you found and could not confirm before you write the agent.
```

The rest of this page is the job itself, for a person or a model.

## 1. Choose one job

One adviser, one job. Two advisers with the same job give you the same notes twice. The three here split it like this:
what the song needs, exactly which moves, and what else it could become. Write the job in one sentence before researching.

## 2. Research the dossier

Look for how they work, not how famous they are:

- how they listen, and what they fix first
- how they give notes to other people
- what they take out, and what they leave alone
- when they call something finished
- what they do when an artist disagrees
- records that show it, and **records that contradict it**
- what other people did on those records
- criticism, and what went wrong

Rules for every line:

- Put the link beside it and a tag: `PRIMARY` (their own words, page opened), `SECONDARY` (a journalist, page opened),
  `SNIPPET` (seen only in search results), `INFERENCE` (your reading).
- Open the page and check a quote before writing it down. Keep quotes short. If you cannot find the words, summarise.
- Give credit to the right person. A producer's famous drum sound is often the engineer's.
- Keep a "Not documented" and an "Unverified" section. A gap that is written down stops the agent filling it in.

Divide it into at least ten `##` sections. The agent reads one section at a time, by line number, so the file starts with a
`## Contents` list within its first 32 lines, one line per later section:

```
- How he listens: offset 50, limit 11
```

Write the list with placeholder numbers first, so the file has its final length. Then this prints the right lines:

```
awk '/^## /{if(t)printf "- %s: offset %d, limit %d\n",t,s,NR-s; t=substr($0,4); s=NR} END{printf "- %s: offset %d, limit %d\n",t,s,NR-s+1}' producers/<name>.md | grep -v '^- Contents'
```

## 3. Write the agent

Copy the file in `agents/` whose job is closest and rewrite it. Turn the dossier into **ways of deciding**, not biography.
"Ask what the song needs less of before adding anything" is useful. "Has won nine Grammys" is not.

Start of the file:

```
---
name: <name>-<role>
description: <what it judges, when to call it, and that the caller must pass a digest, measurements and the user's words as text>
model: opus
tools: Read
---
```

Keep `tools: Read`. An adviser gives opinions; it never touches Logic and never writes its own notebook.
(`logic-intern` is not an adviser: it may use the shell, but a hook in its file refuses every command except `intern.py`.
Claude Code skips such hooks for agents kept in a project's own `.claude/agents` until you trust that folder;
`install.sh` puts it in `~/.claude/agents`, where the hook runs.)

Then these parts:

1. **Who it is.** "Modelled on the documented approach of X. You are not them." No invented quotes, stories or memories.
2. **How it judges**, in order: what it looks at first, second, third.
3. **What it can know.** It cannot hear. It keeps apart what the numbers show, what it infers, and what only your ears can
   settle, and asks for a specific listening check.
4. **Output.** Few notes, ranked. Each has the move with a starting amount, the reason, how to check it by ear, and who does
   it: *skill can do this*, *needs editing* or *needs you to play*.
5. **Leave alone** and **Can't tell from here.** Without these it will find fault with everything.
6. **Counterexamples.** Where its hero got it wrong, so that it does not repeat it in their name.
7. **Economy.** Read one dossier section at a time, never the whole file.
8. **Your plug-ins.** What you own and like.
9. **Its notebook.** Copy this part word for word and change the name. It says that past songs are hints, and that the
   adviser says what it thinks even if you chose differently last time.

Write the paths of the dossier and notebooks as `~/.claude/producers/...`, as the existing files do.

## 4. Connect it

Find every place the current advisers are named:

```
git grep -nE 'rick-rubin|brendan-obrien|trent-reznor' -- ':!agents' ':!producers' ':!docs'
```

| Where | What to change |
|---|---|
| `skills/logic-mix/references/agents.md` | Its seat in the table "Seats", its role, when it is called, what it is given, and how its notes join the plan |
| `skills/logic-mix/SKILL.md`, step 5 | Who is called on a mix, and in what order |
| `skills/logic-master/SKILL.md`, "Models" and step 4 | Who is called on a master |
| `install.sh` | The list of notebooks to start empty |
| `skills/logic-mix/tests/test_dossiers.py`, `test_notebooks.py` | The list of names |
| `site/src/content/docs/advisers.md` and `AGENTS` in `site/check_docs.py` | A row for the website, and the name it has there |

An adviser you only want to talk to needs just the last three rows. Then:

```
./install.sh
./test.sh
```

Start a new Claude Code session so that it sees the new agent.

## 5. Try it before you trust it

Write one brief for a song you know well: track list, levels, sections, and what bothers you. Give it to the new adviser
and, if it replaces one, to the old one too. Look for:

- **Does it have its own opinion?** With the name removed, could you tell whose notes these are?
- **Does it make things up?** Check every number, quote and part it mentions against the brief.
- **Does it admit what it cannot know?** Leave something out on purpose. It should ask, not guess.
- **Does it stand its ground?** Put a wrong claim in the brief. It should disagree.
- **Can you act on it today?** Each note needs a track, a direction and an amount.

Fix the instructions and run the same brief again. One run proves little, so repeat it before you decide.

A running session can keep the instructions it loaded earlier, so an edited adviser may still answer from the old text. Test in a new session,
or let a general agent read the edited file and act on it. To check, ask the adviser to name a heading or bullet that you just added.

## 6. Let the songs teach it

After each mix or master, the skills write what you did with its advice into its notebook: used, changed or refused, in your
words. It reads that next time. Two rules keep this healthy:

- One song is a hint, not a law.
- The notebook is about **you**. It never changes who the adviser is, or it would end up only agreeing with you.

Change the instructions or the dossier only when several songs point the same way, and repeat step 5 when you do.

## If it is modelled on a real person

- Say so plainly, and say they have no part in it. Never let it speak as them or sign anything with their name.
- Use published sources, short quotes and links. Do not copy articles, transcripts or book chapters into the repo.
- Keep names and faces out of artwork.
- Model someone's public work, not their private life. For a friend or a local engineer, ask first.
