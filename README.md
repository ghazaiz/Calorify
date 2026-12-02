## Calorify

Calorify is a Flask calorie-tracking application for logging meals, profiles,
nutrition searches, and reports.

### Run locally

From the `Calorify` directory:

```sh
python -m pip install -r requirements.txt
python main.py
```

For a Flask CLI or WSGI deployment, run `python -m flask --app main init-db`
to initialize or upgrade the configured database explicitly. The application
factory also performs this initialization when it starts. Set a persistent
random `SECRET_KEY` shared by every production worker. Optional nutrition
credentials are listed in `.env.example`.

### Demo account and weekly sample data

Create a local or staging demo account with a profile and seven days of meals:

```sh
python -m flask --app main seed-demo --password "choose-a-password"
```

The password must contain at least eight characters. The command creates
`demo@example.invalid` with the username `demo`, a completed profile, and four
sample meals on each of the last seven calendar days. An existing demo account
requires `--replace` before its profile and meals are refreshed.

The sample account is intended for demonstrations and staging smoke checks.
Each real user should register a separate account so meals and reports remain
private to that user.

### Make the app reachable from other devices

The application must run on a reachable server or host. The included Docker
image starts Gunicorn on all container interfaces, and a named volume keeps
the SQLite file across container restarts:

```sh
docker build -t calorify .
docker volume create calorify-data
docker run -d --name calorify -p 5000:5000 \
  -v calorify-data:/data \
  -e APP_ENV=production \
  -e SECRET_KEY="use-a-long-random-value" \
  -e DATABASE_URL="sqlite:////data/calorify.db" \
  calorify
```

Open the host's port 5000 through its firewall or reverse proxy and share its
HTTPS URL. Every visitor can then register on their own device. Their account,
profile, and meals are written to the database configured by `DATABASE_URL` on
the server. A laptop running the development server stores data on that laptop
and is reachable only while the server is running and the network allows it.

### Nutrition lookup

Set a free `USDA_API_KEY` in `.env` for USDA FoodData Central. Open Food Facts
uses public label data and needs no API key. Look up the specific preparation
or brand when possible. Amounts use the record's grams or milliliters, with
servings or pieces available when the source supplies a conversion.

Calorie Check also accepts sentences with weighed foods. Use the nutrition
label calculator for values from a package, or the homemade recipe calculator
for weighed ingredients, the finished batch weight, and your portion.
Database results are estimates and missing nutrients are marked on the result.

### Testing and delivery

Run `python -m pytest -q` from this directory. See [Testing](docs/testing.md)
for the test matrix. The project uses [Agile, incremental development](docs/project_plan.md)
and GitHub feature branches. The [operations runbook](docs/operations.md)
covers versioned distribution, staging, rolling deployment, monitoring, backups
and recovery. The [course evidence guide](docs/submission_evidence.md) maps
the assignment materials to the repository and the evidence to collect.

### Versioning

The application uses semantic versioning: `MAJOR.MINOR.PATCH`.

- `MAJOR`: breaking changes
- `MINOR`: backward-compatible features
- `PATCH`: bug fixes and small corrections

The current version is defined centrally in `app/version.py` and displayed in
the application sidebar and profile settings. Run `python -m flask --app main app-version` to print
it from the command line. See [CHANGELOG.md](CHANGELOG.md) for release history.
