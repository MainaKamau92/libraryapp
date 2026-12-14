# Library

A small library catalogue and lending app built with Django. It is a single, self-contained Django project: server-rendered pages, SQLite database, no JavaScript framework, no Node.js, no Docker. Everything runs from the terminal with Django's development server on the default port (8000). Pages are styled with [Tailwind CSS](https://tailwindcss.com). The compiled stylesheet is committed, so you only need Tailwind if you change the styles (see [Styling](#styling-with-tailwind-css)).

## What it does

There are two kinds of user:

- **Visitors** are regular users. Anyone can browse the books without an account. Visitors who sign up can borrow books, return them, and see their loans.
- **Librarians** are staff users. They can do everything a visitor can, plus add, edit and delete books, see every book that is on loan, and check books back in. They can also use the Django admin.

Main pages:

| Page | URL | Who |
| --- | --- | --- |
| Home | `/` | Everyone |
| Books (paginated list) | `/books/` | Everyone |
| Search books by title or ISBN | `/books/?q=...` | Everyone |
| Book details, Borrow / Return | `/books/<id>/` | Everyone (borrowing needs an account) |
| Sign up | `/accounts/signup/` | Everyone |
| Log in | `/accounts/login/` | Everyone |
| My loans | `/loans/mine/` | Signed-in users |
| Add / edit / delete a book | `/books/add/`, `/books/<id>/edit/`, `/books/<id>/delete/` | Librarians |
| All loans (check in, overdue) | `/loans/` | Librarians |
| Django admin | `/admin/` | Librarians and superusers |

Each book has an ISBN, title, author, description, publication year and number of copies. ISBNs can be typed as ISBN-10 or ISBN-13, with or without hyphens. The check digit is verified and the ISBN is stored as ISBN-13, so the same book can't be added twice.

Lending rules:

- A loan lasts 14 days.
- A user can have at most 5 books on loan at once, and only one copy of the same book.
- A book can't be borrowed when all its copies are out.
- Books with copies on loan can't be deleted, and their number of copies can't go below the number on loan.

The loan length and limit are set in `config/settings.py` (`LIBRARY_LOAN_PERIOD_DAYS`, `LIBRARY_MAX_ACTIVE_LOANS`).

## Requirements

- Git
- Python **3.14.0**, managed with [pyenv](https://github.com/pyenv/pyenv) and the [pyenv-virtualenv](https://github.com/pyenv/pyenv-virtualenv) plugin
- Django 6.1, installed from `requirements.txt`. There are no other Python dependencies.

You don't need Docker, Node.js or a separate database server. SQLite comes with Python.

Changing the styles also needs the Tailwind CSS standalone CLI. A management command downloads it for you (see [Styling](#styling-with-tailwind-css)).

## Setting up on a new machine

These steps go from a fresh machine to the app running at http://127.0.0.1:8000/. The project expects a pyenv virtualenv named **`libraryapp`**. The `.python-version` file in the repository selects it automatically whenever you `cd` into the project.

### 1. Install pyenv and pyenv-virtualenv

**macOS** (with [Homebrew](https://brew.sh)):

```sh
xcode-select --install          # command line tools, if not already installed
brew update
brew install pyenv pyenv-virtualenv
brew install openssl readline sqlite3 xz zlib tcl-tk   # libraries Python is built against
```

**Ubuntu / Debian:**

```sh
sudo apt update
sudo apt install -y build-essential libssl-dev zlib1g-dev libbz2-dev \
  libreadline-dev libsqlite3-dev curl git libncursesw5-dev xz-utils \
  tk-dev libxml2-dev libxmlsec1-dev libffi-dev liblzma-dev
curl -fsSL https://pyenv.run | bash   # installs pyenv and pyenv-virtualenv
```

For other Linux distributions, see the pyenv wiki's [suggested build environment](https://github.com/pyenv/pyenv/wiki#suggested-build-environment).

**Windows:** pyenv-virtualenv doesn't support Windows. Follow [Without pyenv](#without-pyenv) below instead.

### 2. Hook pyenv into your shell

Add these lines to the end of your shell's startup file: `~/.zshrc` for zsh (the macOS default), or `~/.bashrc` for bash.

```sh
export PYENV_ROOT="$HOME/.pyenv"
[[ -d $PYENV_ROOT/bin ]] && export PATH="$PYENV_ROOT/bin:$PATH"
eval "$(pyenv init - zsh)"        # use "bash" instead of "zsh" for bash
eval "$(pyenv virtualenv-init -)"
```

Keep these lines **after** anything else in the file that changes `PATH`. Otherwise another Python can end up ahead of pyenv. Then open a new terminal and check:

```sh
pyenv --version
pyenv virtualenvs     # should run without an error
```

### 3. Install Python 3.14.0 and create the virtualenv

```sh
pyenv install 3.14.0
pyenv virtualenv 3.14.0 libraryapp
```

### 4. Get the code

The repository is private. Your GitHub account needs access, and Git needs to be signed in to GitHub, either with the [GitHub CLI](https://cli.github.com/) (`gh auth login`) or an SSH key.

```sh
git clone https://github.com/MainaKamau92/libraryapp.git
cd libraryapp
```

Because of `.python-version`, the `libraryapp` virtualenv is now active in this directory. Confirm it:

```sh
pyenv version          # libraryapp (set by .../libraryapp/.python-version)
python --version       # Python 3.14.0
pyenv which python     # ~/.pyenv/versions/libraryapp/bin/python
```

If `python` points somewhere else, see [Troubleshooting](#troubleshooting).

### 5. Install the dependencies

```sh
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

### 6. Set up the database

The repository includes a ready-made SQLite database, `db.sqlite3`. It holds **500 sample books** and the **Librarians** group with its permissions, but no user accounts. Bring it up to date with any newer migrations:

```sh
python manage.py migrate
```

The sample books are real editions: titles, publishers, years and ISBNs come from [Open Library](https://openlibrary.org), and the short descriptions were written for this project. Many works appear in several editions with the same or similar titles, for example *The Odyssey* in six editions and *1984* alongside *Nineteen Eighty-Four*. Each book's publication year is the year of that edition.

The same books are also in a fixture. Load it to restore the sample data, for example into a fresh database:

```sh
python manage.py loaddata sample_books
```

This is safe to run more than once. It matches the sample books by ISBN and doesn't touch other books.

Because `db.sqlite3` is tracked by Git, anything you do in the app (sign-ups, loans, edits) shows up as a change to it. Commit those changes only if you mean to share them, and don't commit a database that contains real accounts.

### 7. Create a superuser and a librarian

A superuser can do everything, including managing users in the admin:

```sh
python manage.py createsuperuser
```

To make someone a librarian, first create their account. They can sign up on the site, or you can add them in the admin. Then run:

```sh
python manage.py make_librarian <username>
```

This marks the user as staff and adds them to the Librarians group. To take the role away again:

```sh
python manage.py make_librarian <username> --remove
```

### 8. Run the server

```sh
python manage.py runserver
```

Open http://127.0.0.1:8000/. Stop the server with `Ctrl+C`.

### Without pyenv

On Windows, or if you'd rather not use pyenv, install Python 3.14 from [python.org](https://www.python.org/downloads/) and use a standard virtual environment inside the project. `.venv/` is already in `.gitignore`.

```sh
git clone https://github.com/MainaKamau92/libraryapp.git
cd libraryapp
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Then continue from step 6 for sample data, the superuser and librarians. You can ignore the `.python-version` file.

## Running the tests

```sh
python manage.py test
```

To run just one app's or one module's tests:

```sh
python manage.py test accounts
python manage.py test catalog.tests.test_loans
```

## Searching

The search box on the Books page finds books by **ISBN** or **title**, and tolerates misspelled titles. Results are ranked in three tiers:

1. **Exact ISBN.** An ISBN-13 or ISBN-10, with or without hyphens or spaces, returns that edition first.
2. **Exact title.** A query equal to a book's full stored title (ignoring letter case and extra spaces) puts every edition with that title next.
3. **Similar title.** Other titles follow, best match first. The score combines whole-title similarity with word-by-word similarity, so "Hmlet" still finds every *Hamlet* edition. Titles scoring below a cutoff are left out.

The search uses only the Python standard library (`difflib`, `unicodedata`) and Django, and lives in `catalog/search.py`.

### Tuning the ranking

The settings at the top of `catalog/search.py` control the similar-title tier:

| Setting | What it does |
| --- | --- |
| `WHOLE_TITLE_WEIGHT` | Share of the score from comparing whole titles. The rest comes from matching each word of the query to the closest word in the title. Lower values favour editions with longer titles, such as "Hamlet: Third Series". |
| `MIN_SIMILARITY` | Cutoff below which similar titles are left out. Lower values find more misspellings but let in unrelated titles. |
| `IGNORED_WORDS` | Common words, such as "the" and "of", that are ignored when matching words. |
| `MAX_QUERY_LENGTH` | Longest query that is scored (100 characters). Longer queries are cut, so one request can't tie up the server. |

To see how a search ranks, with each result's tier and score:

```sh
python manage.py search_books "Hmlet"
python manage.py search_books "grate expectashuns" --limit 20
```

Change one setting, re-run the same handful of sample searches, and keep the change if they improve without letting in unrelated titles.

The acceptance tests in `catalog/tests/test_search_acceptance.py` are kept separate from tuning. Don't change settings just to make one of them pass.

## Styling with Tailwind CSS

Templates use [Tailwind CSS](https://tailwindcss.com) utility classes, plus a few shared component classes (`btn`, `btn-primary`, `btn-secondary`, `card`, `input`, `badge`, `table`, `alert`, `form`) defined in `core/tailwind/input.css`.

The compiled stylesheet, `static/css/site.css`, is committed to the repository, so the site is fully styled without any extra setup. Tailwind only includes the classes it finds in the templates and Python files, so you need to rebuild the stylesheet after adding classes that aren't used anywhere yet:

```sh
python manage.py tailwind build    # rebuild once
python manage.py tailwind watch    # rebuild on every change; run it in a second terminal next to runserver
```

The first run downloads the [Tailwind standalone CLI](https://tailwindcss.com/blog/standalone-cli), a single executable that doesn't need Node.js. The command picks the version pinned in `core/management/commands/tailwind.py` for your platform (macOS or Linux on x64 or arm64, or Windows on x64). It checks the download against the release's published SHA-256 checksum and saves it in `.tailwind/`, which Git ignores. Later runs reuse that file.

Commit the rebuilt `static/css/site.css` together with the template changes that needed it.

Django forms rendered with `{{ form.as_div }}` inside an element with the `form` class are styled automatically. `core/forms.py` and `templates/forms/field.html` control the order of label, input, help text and errors.

## Configuration

The settings work locally without any configuration. Outside local development, set these environment variables before starting the server:

| Variable | Default | Purpose |
| --- | --- | --- |
| `DJANGO_SECRET_KEY` | an insecure development key | Signing key for sessions and CSRF tokens. Use a long random value. |
| `DJANGO_DEBUG` | `1` | Set to `0` to turn off debug pages. |
| `DJANGO_ALLOWED_HOSTS` | `127.0.0.1,localhost` | Comma-separated host names the site may be served on. |

For example:

```sh
DJANGO_DEBUG=0 DJANGO_SECRET_KEY='replace-me' python manage.py runserver --insecure
```

With `DJANGO_DEBUG=0`, the development server stops serving CSS. `--insecure` turns that back on for local testing only.

## Project layout

```
config/          Project settings and root URLs
accounts/        Custom user model, sign-up, login/logout, librarian role
  roles.py         Librarians group and its permissions
  management/      make_librarian command
catalog/         Books and loans
  models.py        Book and Loan
  validators.py    ISBN checking and normalisation
  services.py      Borrowing and return rules
  search.py        Ranked search by ISBN or title, and its tuning settings
  management/      search_books command (shows ranked results for tuning)
  mixins.py        Librarian-only access for views
  fixtures/        sample_books.json (the 500 sample books)
  tests/           Tests for books, loans, ISBNs, roles and search
core/            Home page, form rendering and the tailwind command
  tailwind/        input.css: Tailwind source for the stylesheet
db.sqlite3       SQLite database with the sample books (committed)
templates/       All HTML templates
static/css/      Compiled stylesheet (built by `manage.py tailwind`)
```

## Troubleshooting

**`python` isn't the libraryapp virtualenv.** Run `pyenv which python`. If it doesn't point to `~/.pyenv/versions/libraryapp/bin/python`, check that the pyenv lines from step 2 are at the end of your shell startup file, then open a new terminal. You can always call the virtualenv's Python directly: `~/.pyenv/versions/libraryapp/bin/python manage.py runserver`.

**`pyenv: version 'libraryapp' is not installed`.** The virtualenv hasn't been created on this machine yet. Run step 3.

**Pages show no styling (plain serif text, blue links).** The browser isn't getting `static/css/site.css`. Make sure you started `runserver` from the project folder and `DJANGO_DEBUG` isn't `0`, then hard-refresh the page.

**Port 8000 is already in use.** Stop the other server, or run on another port: `python manage.py runserver 8001`.

**Go back to the committed sample database.** Stop the server and run `git checkout -- db.sqlite3`. This discards local users, loans and edits.

**Start again with an empty database.** Stop the server, delete `db.sqlite3`, and run `python manage.py migrate` again. Add `python manage.py loaddata sample_books` for the sample books. You will need to recreate your users.

**VS Code.** `.vscode/settings.json` tells the Python extension to use pyenv environments. If VS Code picks the wrong interpreter, use *Python: Select Interpreter* and choose `libraryapp`.
