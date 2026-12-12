# Aravind Krishna · Android apps

The site at https://akrishna87.github.io/ that lists my Android apps with a download button for each one's newest build.

- `apps.json`: the apps, their sections, descriptions and the repos that build them.
- `template.html` and `style.css`: the page design.
- `build.py`: reads each repo's GitHub releases, picks the newest build of every app and writes `index.html` and the small screenshots in `shots/`.
- `.github/workflows/build.yml`: runs `build.py` every day at 7:00 AM India time, and whenever `apps.json`, `build.py` or `template.html` changes. You can also run it by hand from the Actions tab (Check for new app builds, Run workflow).

To add an app, add an entry to `apps.json` and its launcher icon as `icons/<id>.svg`.
