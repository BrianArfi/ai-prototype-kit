# Sharing a page

`KIT` is `python SKILL_DIR/scripts/kit.py`. Three ways, lightest first. Ask the user before anything public.

| Way | Command | Who sees it |
|---|---|---|
| This computer | `KIT open FILE.md` | only you (`--lan`: same Wi-Fi) |
| Temporary public link | `KIT open FILE.md --share` | anybody with the link, until you stop it. Needs `cloudflared` |
| Lasting link | `KIT publish FILE.md` | anybody with the link, on Cloudflare Pages |

`open` builds the text file when needed and serves it with pinned comments.

## Publish to Cloudflare Pages

Needed: a free Cloudflare account, Node.js (for `npx`, which downloads `wrangler`), and two environment variables:

- `CLOUDFLARE_API_TOKEN`: with Cloudflare Pages: Edit, and Workers KV Storage: Edit for comments
- `CLOUDFLARE_ACCOUNT_ID`

1. `KIT publish FILE.md` writes and uploads nothing. It lists what would become public and prints the command to run.
2. Show that list to the user. After a yes, run the printed command (it ends in `--yes`).

What becomes public, with no password:

- the page, **and its text file inside it** (anybody can `unpack` it, notes included)
- every other page in the same `kit.json`
- an index at `/` that lists all of them (`"index": false` turns it off)
- the comments, which anybody can read and write

Publishing is refused when a page holds your home folder path. Publish again to update: the link stays.

## kit.json

`publish` writes it on the first run. You can also write it yourself:

```json
{"project": "my-prototypes", "title": "Prototypes", "comments": true, "index": true,
 "pages": [{"name": "Coffee order", "source": "coffee-order.md"}]}
```

`source` is a text file or an HTML file, relative to `kit.json`. A page may also have `slug`, `description` and `"comments": false`.

| Job | Command |
|---|---|
| Start a `kit.json` | `KIT init --project NAME` |
| Add or update a page | `KIT add "Page name" FILE.md` |
| Assemble on this computer | `KIT site` |
| Upload all pages | `KIT deploy` (no question asked; `--dry-run` uploads nothing) |
| Pages and links | `KIT list` |
| Run the site yourself | `KIT serve` (Node.js 22.13 or later, `--port`, `--token` for owner delete) |

## Comments on a published page

In the folder of `kit.json`:

- `KIT comments` lists the comments of all pages. `KIT comments SLUG` one page.
- `KIT todo SLUG` what is open. `KIT reply 2 "text" --slug SLUG`, `KIT done 2 --slug SLUG`.
- `KIT apply FILE.md` makes the suggested changes. Then publish again.
- Add `--local` for the comments on this computer instead.

## Taking a page down

The kit has no command for this.

- One page: remove it from `pages` in `kit.json`, then `KIT deploy`. Older deployments keep their own addresses until you delete them in the Cloudflare dashboard.
- Everything: delete the Pages project in the Cloudflare dashboard. The comments stay in the KV store `PROJECT-comments` until you delete it there too.
