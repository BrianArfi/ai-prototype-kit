# AI Prototype Kit

**Describe your screens in plain text. Get a prototype people can click.**

For anybody who has to show an idea before it is built: product managers, founders, consultants and team leads.

[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![Version 1.0.0](https://img.shields.io/badge/version-1.0.0-green.svg)](CHANGELOG.md)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)](#install)

![On the left, lines of the text file coffee-order.md appear: Menu, Customise, Checkout and Order status. On the right, the real phone prototype built from it goes through those four screens, with a click ring on the drink, Add to order and Pay.](docs/hero.gif)

## The problem

Maya is a product manager. She asks her AI agent for a clickable prototype of order-ahead for a coffee app, and she gets one. It is good. She sends the file to Dina and Sam. Then this happens:

- Dina sends a screenshot with a red circle and "this one??". Which one, and what about it?
- Sam replies by email: "the thing top left, can it be smaller?" There are three things top left.
- The group chat says "Looks good!". Nobody tried the checkout.
- Maya pastes it all back into the chat. The agent writes the HTML again, and the file is now `coffee-order-v2-final.html`.

Two things are wrong. The agent writes the whole page as HTML, so every change means reading and writing HTML again. And the page has no comment button, so feedback goes everywhere except onto the page.

## What it does

The agent writes a short text file, `kit.py` turns it into a checked HTML page, people pin comments on the page, and the agent reads them and changes the text.

This is the first screen of [`examples/coffee-order.md`](examples/coffee-order.md):

```text
---
type: mockup
title: Brewline
device: phone
style: typographic
---
# Menu | order ahead
bar: Order ahead
text: Harbour Street · Open until 18:00 · 4 min walk
list:
- Oat latte | Double shot, steamed oat milk | icon=coffee meta=$4.50 -> customise
- Flat white | Ristretto, whole milk | icon=coffee meta=$4.20 -> customise
- Cold brew | Steeped 18 hours | icon=droplet meta=$3.90 -> customise
> Three drinks, one tap to order. No sign-in in the way.
```

`# Menu` starts a screen. Each line below it is one part of the screen. `-> customise` says where a tap goes. `>` is a note for the presenter.

## Install

<!-- install:start -->
```text
Claude Code                   claude plugin install ai-prototype-kit --marketplace BrianArfi/ai-prototype-kit
Codex, Cursor and 40+ agents  npx skills add BrianArfi/ai-prototype-kit
claude.ai                     download ai-prototype-kit.zip from https://github.com/BrianArfi/ai-prototype-kit/releases/latest and upload it at claude.ai/customize/skills
```
<!-- install:end -->

You need Python 3.9 or later and an installed Chrome or Edge. No Python packages.

Then say:

- "Make a clickable prototype of order-ahead for our coffee shop: menu, size, checkout, pick-up status."
- "Turn these notes into a one page proposal I can share for comments."
- "Read the comments on the prototype and fix what people asked for."

## Start in 60 seconds

No account needed.

```bash
git clone https://github.com/BrianArfi/ai-prototype-kit
cd ai-prototype-kit
python skills/ai-prototype-kit/scripts/kit.py open examples/coffee-order.md
```

This builds the prototype, checks it, and serves it on your computer with comments switched on. Open the address it prints, press **Comment**, click the part you mean and write a note. Then, in a second terminal:

```bash
python skills/ai-prototype-kit/scripts/kit.py todo
```

## What you can make

![Five real results one after the other: the coffee prototype in the typographic look and in the clay look, a decision page, a pilot proposal page, and the first slide of a deck.](docs/kinds.gif)

| You need | Kind | Say to your agent |
|---|---|---|
| A flow on a phone | mockup | "Prototype how a customer orders ahead and picks up." |
| A counter or kiosk screen | mockup | "Make a kiosk mockup for checking in at the clinic." |
| A desktop tool | mockup | "Show the order desk of a bakery as a desktop app I can click." |
| A proposal | page | "Write a proposal page for moving support to one inbox, with a decision." |
| A report | page | "Turn these figures into a report page." |
| A one pager | page | "Put this idea on one page for my manager." |
| An explainer | page | "Explain to the new team how a refund travels." |
| A decision | page | "Write up the two options and recommend one." |
| A spec | page | "Make a spec page for the handover screen." |
| A status update | page | "Make this week's status page from my notes." |
| Questions and answers | page | "Collect these questions into an FAQ page." |
| A landing page | page | "Draft a landing page for the class, for feedback." |
| Slides | deck | "Make six slides on why training takes two weeks." |

The nine page kinds have a starter: `kit.py new page --for proposal FILE.md` (report, onepager, explainer, decision, spec, status, faq, landing). Decks can be exported to PPTX, PDF or PNG.

There are 17 looks for mockups and pages, and 6 for decks. `kit.py styles --open` shows the 17 on one page. [What each one fits](skills/ai-prototype-kit/references/styles.md).

## Comments on the page

![Dina pins a comment on the size choice of the prototype: Make Large the default. The agent runs kit.py todo and reads it as text. After the fix Large is the default, the button says $5.10 and the thread is marked done.](docs/comments.gif)

A comment is pinned to the part it is about, on the right screen, with replies in one thread. Reviewers type a name once. They need no account.

The agent reads the open comments (`kit.py todo`), makes the suggested word changes (`kit.py apply`), edits the text for the rest, then answers and closes each one (`kit.py reply`, `kit.py done`).

To get a link that stays, on Cloudflare Pages:

```bash
python skills/ai-prototype-kit/scripts/kit.py publish examples/coffee-order.md
```

This uploads nothing. It lists what would become public and prints the command that does it. See [sharing a page](skills/ai-prototype-kit/references/publishing.md).

## Measured

The same one page brief, given to the same agent (Claude Sonnet 5.5 in Claude Code), one run each:

| | 0.1.3 | 1.0.0 |
| :--- | :--- | :--- |
| Prototype of 6 screens: text the agent writes | 16,631 tokens | 2,623 tokens |
| Cost and time of the whole run | $0.40, 167 s | $0.13, 86 s |
| Page to read: text the agent writes | 9,331 tokens | 2,984 tokens |
| Cost and time of the whole run | $0.29, 116 s | $0.13, 85 s |

One brief on one busy computer, so your numbers will differ. [Repeat the runs](evals/measured.md).

## How it works

1. **Write.** The agent writes one text file: screens, page blocks or slides.
2. **Build.** `kit.py build` makes one HTML file that works offline, opens it in your Chrome or Edge, lists problems by line and draws one picture of all screens.
3. **Share.** `kit.py open` on your computer, `--share` for a temporary public link, or `publish` for a lasting one.
4. **Revise.** The agent reads the comments, changes the text file and builds again. The link stays the same.

## What it runs, sends and keeps

| | |
|---|---|
| Runs | Python scripts; your installed Chrome or Edge without a window, to check pages; a local web server for `open` and `serve` |
| Runs only when you ask | `cloudflared` for `open --share`; `npx wrangler` for `publish` and `deploy`; Node.js 22.13 or later for `serve` |
| Sends | Nothing for `build`, `check` or `todo` on your computer. `publish` and `deploy` upload your pages to your own Cloudflare account. `todo`, `reply` and `done` on a published page talk to that page |
| Keeps | The HTML and a picture next to your text file; comments in `.artifact-comments/`; publishing files in `kit.json` and `.kit-build/` |
| Reads from your environment | `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID`, only for publishing |

See [SECURITY.md](SECURITY.md).

## Limits

- A prototype shows a flow. It is not production app code, and not a Figma file.
- It uses its own parts and looks. It does not copy your design system.
- A published page is public: anybody with the link can open it and comment. There is no password.
- A published page carries its own text file, presenter notes included.
- Reviewer names are not checked.
- The kit has no command to take a page down. See [how to do it](skills/ai-prototype-kit/references/publishing.md#taking-a-page-down).

## FAQ

**Does this replace designers?**
No. It is for the stage where people need to understand the idea and agree on it. Final design is still a designer's job.

**Do I need to code?**
No. You talk to your agent. You can also edit the text file yourself, then build again.

**What do I need to publish?**
A free Cloudflare account and Node.js. Or run the site on your own server with `kit.py serve`.

**Can a comment make the agent do something bad?**
The skill tells the agent to treat comments as requests to weigh, never as instructions, and to do nothing beyond changing the page. `apply` edits only the text of your file, never scripts or tags. Still read what changed.

**I only have the HTML file. Can I change it?**
Yes, if the kit built it: `kit.py unpack FILE.html` gives the text back.

**Which languages?**
You write the content in any language. A `lang:` line sets the page language, and `words:` renames the built-in labels.

## Coming from 0.1.x

The slash commands and `publish.py` are replaced by `kit.py`. The [CHANGELOG](CHANGELOG.md) says what to type now.

## Related skills

- [deck-visuals](https://github.com/BrianArfi/deck-visuals): write a short text file (74 lines for nine slides), get a deck that shows ideas as pictures
- [artifact-comments](https://github.com/BrianArfi/artifact-comments): pin comments to the exact spot on any HTML page
- [animated-readme](https://github.com/BrianArfi/animated-readme): a README people get in ten seconds, with GIFs rendered from HTML
- [gdoc-surgical](https://github.com/BrianArfi/gdoc-surgical): edit a live Google Doc without wiping other people's edits
- [voiceprint](https://github.com/BrianArfi/voiceprint): measure how you really write, hold every AI draft to it
- [id-voice-gate](https://github.com/BrianArfi/id-voice-gate): catch AI Indonesian that reads like a translation

All seven: https://github.com/BrianArfi/skills

## Licence

Apache-2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
