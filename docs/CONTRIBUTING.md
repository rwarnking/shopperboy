# Contributing

Bug reports, feature suggestions, documentation improvements, and code
contributions are welcome. For substantial changes, open an issue first to
discuss the intended behavior.

## Development

1. Install Node.js 22.22.2+ or 24.15.0+ (LTS), or 26+, and Python 3.11 or later.
2. Create a Python environment and run `pip install -r requirements.txt`.
3. Run `cd frontend && npm ci`.
4. Start the Flask API and Vite frontend separately.
5. Before opening a pull request, run the backend tests/lint and frontend
   tests/lint/build commands.

Pull requests should describe the change and its user-visible impact. Keep
changes focused, add tests for new behavior, and ensure the CI checks pass.

## Commits

Use concise imperative commit subjects, such as `Fix timer pause handling`.

## Releases

Each implementation version has a changelog at
`changelogs/v<major>.<minor>.<patch>.md`. Releases include the runnable Docker
application and must update the README and migration documentation.

## Project conduct

Please follow the [Code of Conduct](CODE_OF_CONDUCT.md).
