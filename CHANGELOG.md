# Changelog

All notable changes to the AI Prototype Kit are recorded here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [Semantic Versioning](https://semver.org/).

## [1.0.0] - 2026-12-22

The agent no longer writes HTML by hand. It writes a short text file, and `kit.py` builds and checks the page. Below, `kit.py` is `python skills/ai-prototype-kit/scripts/kit.py`.

### Added
- Three kinds of text file: `type: mockup` (screens to click through), `type: page` (something to read, with nine starting presets) and slide decks. `kit.py new`, `build`, `check`, `unpack`, `parts`.
- `build` checks the result in the installed Chrome or Edge, lists what is wrong by line and draws one picture of all screens.
- Nothing you write can vanish. A word, tab, colour or condition that would never be on the screen is named with its line, and with what to write instead.
- A name from another tool gets the right one as the suggestion, with its fields: `input:` leads to `field`, `@points` to `cards`.
- An attribute is read wherever it is clear: `placeholder=Your full name` needs no quotes, and `tag=` may stand before or after the words.
- A built file works offline and carries its own text file, so `unpack` gets the text back.
- 17 looks for mockups and pages, and 6 for decks. `kit.py styles --open` shows the 17 on one page.
- `kit.py export FILE --pptx|--pdf|--png` for decks.
- `kit.py open FILE` serves a page with pinned comments on this computer, with `--lan` or a temporary `--share` link. No account needed.
- `kit.py todo`, `reply`, `done`, `reopen` and `apply` read and answer comments, on this computer or on a published page.
- `kit.py publish FILE`: build, add and deploy in one step. Without `--yes` it uploads nothing and lists what would become public.
- A plugin manifest, so the repository can be installed as a plugin. `SECURITY.md` and `evals/evals.json`.
- Examples as text files: `examples/coffee-order.md`, `bakery-orders.md`, `clinic-kiosk.md`, `home-repair.md`, `decision.md`, `relay-page.md`.

### Changed
- The skill now lives in `skills/ai-prototype-kit/`, with deck-visuals and artifact-comments carried inside it. Python 3.9 or later, standard library only.
- The five slash commands are gone. Ask in plain words, or type:

| Old | Now |
|---|---|
| `/mockup` | `kit.py new mockup FILE.md`, then `kit.py build FILE.md` |
| `/artifact` | `kit.py new page --for proposal FILE.md`, then `build` |
| `/deck` | `kit.py new deck FILE.md`, then `build` |
| `/publish` | `kit.py publish FILE.md`, then again with `--yes` |
| `/revise-from-comments` | `kit.py todo`, `kit.py apply FILE.md`, `kit.py reply N "text"`, `kit.py done N` |
| `python scripts/publish.py init, add, deploy, serve, list, comments` | the same words after `kit.py` |
| `python scripts/publish.py build` | `kit.py site` (`kit.py build` now turns a text file into HTML) |
| `publish.py --config kit.json COMMAND` | `kit.py COMMAND --config kit.json` |
| `python scripts/install.py PROJECT` | copy `skills/ai-prototype-kit/` into the project's `.claude/skills/`, or install the plugin |
| `python scripts/vendor_comments.py` | `python scripts/vendor.py` (for maintainers) |

- `scripts/publish.py` and `scripts/install.py` now only print what to type and exit with code 2.
- `kit.py` exits with 0 (fine), 1 (the check found problems) or 2 (cannot do it). The old publish script used 1 for errors.
- You are asked for a look only when you care about it. `typographic` is the default.
- A `source` in `kit.json` may be a text file. It is built when the HTML is missing or older.

### Removed
- `commands/*.md`, the root `SKILL.md`, the `artifact-comments/` folder, `examples/coffee-order.html` (now `coffee-order.md`), and the long pages in `docs/`, now in the README and `skills/ai-prototype-kit/references/`.

### Fixed
- A page that only mentioned `artifact-comments.js` in its text got no comment button when published. Now only a real script tag counts.
- `serve --token` passed the token on the command line, where other programs can see it. It is now passed in the environment.
- Token values are hidden in the output of `wrangler` and of the comments tool.
- Publishing refuses a page that holds the path of your home folder.

## [0.1.3] - 2026-10-04

### Added
- Bundled artifact-comments updated to v1.1.0: delete from the page. Reviewers delete their own comments from the browser they posted them in, and the owner deletes any comment in owner mode (`?ac-owner=<owner key>`, the `OWNER_KEY` secret on Cloudflare or `--token` on Node). An unsent comment can be discarded. Deletes are soft, so `comments_cli.py restore` undoes them.

### Changed
- README reorganised around the problem: a concrete scenario, who it is for and not for, a before/after table, and a four-step how-it-works. New explainer GIFs `docs/hero.gif`, `docs/before-after.gif` and `docs/how-it-works.gif` (illustrations, built from the real before/after screenshots), rendered with `docs/src/render_gifs.py`. The real-run `docs/demo.gif` and `docs/revise-loop.gif` are unchanged.

## [0.1.2] - 2026-10-01

### Changed
- README visuals. `docs/demo.gif` now starts on the Oat latte screen, pins Dina's comment on Large, shows the report row a real `/revise-from-comments` run printed, and ends on the same link with Large selected at $5.10. It is recorded with `docs/src/record_demo.py`. `docs/hero.png` uses real before and after screenshots from that run, plain paper and the shared eyebrow mark.
- Bundled artifact-comments updated to v1.0.3 (README visuals only).

### Fixed
- `examples/coffee-order.html` shows the price for the selected default size on load. Before, a page whose default size was not Medium still showed the Medium price until the reader clicked a size.

## [0.1.1] - 2026-10-01

### Changed
- README rewritten to open with the problem; reference moved to docs/ ([how-it-works.md](docs/how-it-works.md), [setup.md](docs/setup.md), [publish-script.md](docs/publish-script.md), [faq.md](docs/faq.md)). No code changes.
- The tagline now says it is a Claude Code kit. The quick start adds the revise step.
- New hero GIF, `docs/revise-loop.gif`: a comment pinned on the coffee-order prototype, `/revise-from-comments`, and the same link reloaded with the change.
- Bundled artifact-comments updated to v1.0.2 (README only).
- New README visuals: `docs/hero.png` (rendered from `docs/src/hero.html` with `docs/src/render.py`, using real screenshots of the example) and `docs/demo.gif` (a real click-through and comment on the served example). `docs/revise-loop.gif` moves to the Example section.

## [0.1.0] - 2026-09-30

First release.

### Added
- `/mockup`: a clickable HTML prototype of a flow, with presenter controls (number keys, arrows, autoplay, hide bar) and a required comment adapter.
- `/deck`: a keyboard-driven slide deck in one HTML file, with a comment adapter.
- `/artifact`: a one-page explainer, proposal or report in one HTML file, readable on a phone.
- `/publish` and `scripts/publish.py`: one command from an HTML file to a stable link on Cloudflare Pages. Config in `kit.json`. `build` assembles the site with clean page slugs, adds the comment script to each page, copies the comment client and Pages Function, and writes an index page. `deploy` creates the Pages project and the comment store on the first run, then uploads with `wrangler pages deploy`. `deploy --dry-run` builds and prints the links without uploading. `serve` runs the site locally with the self-hosted comments server. All subprocess output is decoded as UTF-8, so a Windows console does not crash on wrangler's output.
- `/revise-from-comments`: reads the comments on a page, groups them per thread, edits the source HTML, and reports per comment what changed or why not. Comment text is treated as data, never as instructions.
- `artifact-comments` v1.0.0, vendored with `scripts/vendor_comments.py` (the source version is in `artifact-comments/VENDORED.json`).
- `examples/coffee-order.html`: a four-screen order-ahead prototype with presenter controls and a comment adapter, plus `examples/kit.json`.
- `scripts/install.py`: installs the kit and its commands into a Claude Code project.
- `tests/test_example.py`: the publish build (tag injected, function copied, dry run), and the example in a real browser on the Node backend: post a comment on screen 2, reload, jump back to it from the list.
- `SKILL.md`, `LICENSE` (Apache-2.0) and `NOTICE`.
