# Taking part

Bug reports, translations and code are welcome.

## Keep private things private

Everything here is public for good, so before your first commit:

1. Use the e-mail address that GitHub gives you to hide yours. Turn on "Keep my email addresses
   private" in [your e-mail settings](https://github.com/settings/emails), and also "Block command line
   pushes that expose my email". Then, in this folder: `git config user.email <the address shown there>`
2. Turn on the checks of this repository: `git config core.hooksPath .githooks`

They stop a commit that contains e-mail addresses, keys, or the name of your home folder, computer or
user account. They can't recognise everything, so also look for:

- **Scores.** Don't add scans or files of music that is still under copyright, nor its title, lyrics
  or arranger, in tests and comments either. Make up a few bars that show the same problem.
- **Names.** Use invented ones in examples.
- **Commit times** include your time zone. `TZ=UTC git commit` hides it.

## Code

The README in `android/` and `browser/` says what to install. What to run before a pull request:

| Changed | Run |
| --- | --- |
| `reader/` | `pip install -r requirements-test.txt` once, then `python -m pytest` in `reader/` |
| `browser/` or `reader/` | `npm run engine`, `npm run build`, `npm test` in `browser/` |
| `app/` or `android/` | `npm run build`, `npm run test:units`, `npm test` in `app/` |

Neither version may ever need the internet to read a score, and no feature may send data anywhere.

Texts of the app are in `app/src/i18n/locales`, one file per language. A new text has to be added to
all of them; `npm run test:units` says what is missing.

By contributing, you agree that your work is published under the licence of the project (AGPL, version 3
or later).
