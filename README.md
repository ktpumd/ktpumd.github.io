# KTP UMD Website

Website for Kappa Theta Pi at the University of Maryland. Built with Astro and deployed to GitHub Pages.

## Setup

```bash
npm install
npm run dev      # http://localhost:4321
npm run check    # member/photo checks (needs: pip3 install pillow)
```

## Making a change

Each term has one working branch named `<Term><Year>Changes`, e.g. `Winter2027Changes` or `Spring2027Changes`.

1. Switch to the term's branch, creating it from `master` if it doesn't exist yet:
   `git switch Winter2027Changes` (or `git switch master && git pull && git switch -c Spring2027Changes`)
2. Make the change, then run `npm run build` and `npm run check`.
3. Commit as `[TermYY] Message`, e.g. `[Winter27] Add Sigma class`.
4. Push and open a pull request into `master` (one per term, updated as you push). GitHub runs the same build and checks.
5. The Webmaster approves and merges. Merging to `master` deploys the site.

## Common tasks

| Task | How |
|---|---|
| **Update headshots from the form** | In Drive, download the form's `(File responses)` upload folder as a zip, then run `/update-pictures` in Claude, or follow [`scripts/headshots/README.md`](scripts/headshots/README.md). |
| **Add a new pledge class** | Add each person to `brothers` in `src/data/members.json` with their `pledgeClass` (e.g. `"Sigma"`). Photos go in `src/assets/brothers/First_Last.jpg`; the headshot script crops them. |
| **Change exec board / chairs** | Move the person from `brothers` into `execBoard` / `chairs` in `members.json`, keeping their `pledgeClass` (each person is listed in one section only). |
| **Graduate a class** | Move each graduate from `brothers` to their pledge class under `alumni` (no `pledgeClass` field there). Keep their photo. |
| **Company logos** | `companies` in `members.json`, with logo files in `public/img/alumni-connections/`. |

`npm run check` catches the usual mistakes: a member without a photo, a typo in a pledge class, or a photo that's huge or not square.

## Project structure

```
src/
  assets/        # Images Astro optimizes at build time; headshots in assets/brothers/
  components/    # Reusable UI (Navbar, Footer, MemberCard, ...)
  data/          # members.json: exec board, chairs, brothers, alumni, companies
  layouts/       # Page layout wrapper
  pages/         # Routes (index, membership, students, companies, faq, rush)
  styles/        # global.css: design tokens, light/dark themes
public/img/      # Images served as-is (backgrounds, logos, event photos)
scripts/
  check.py       # Member/photo checks (run in CI)
  headshots/     # Headshot importer + face-crop
```

## Photo conventions

Headshots are `src/assets/brothers/First_Last.jpg`, exactly matching the names in `members.json` (spaces included, e.g. `Eliakim_St. Germain.jpg`).
They should be square, around 600×600, and under 250 KB, with the face centred. The headshot script produces exactly this.
These are the masters: at build time Astro makes small AVIF/WebP versions (140 and 280 px) for the member cards,
so never resize or convert them by hand. A member with no photo gets `src/assets/placeholder.jpg`.
