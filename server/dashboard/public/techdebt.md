# Technical debt

- **Test the Mac launcher on Apple Silicon.** Follow the setup in `client/README.md` on a clean machine, launch two profiles and confirm both can rejoin with their saved heroes.
- **Run realm integration tests on pull requests.** The GitHub workflow checks route names. Add a disposable PostgreSQL database, run the migrations and exercise movement, gate crossings and saved positions before merge.
- **Keep dashboard color labels and swatches together.** The atlas reads hex values from `map.jsx`, while the database browser looks up names in a separate list in `database.jsx`. Define the name and hex value together for each slot so edits keep both views in sync.
