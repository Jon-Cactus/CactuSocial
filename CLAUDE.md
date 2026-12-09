# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

CactuSocial is a Twitter-style social network: Django 5.1 renders the pages, and vanilla JavaScript handles likes, comments, follows and in-place post edits through JSON endpoints. It began as the CS50W "Network" assignment (`c:\dev\CS50-Web\week7\project4`), which is archived coursework; work happens here.

There is one app, `cactusocial_app`, and one settings package, `cactusocial_config`.

## Commands

Local setup:
- `python -m venv venv`, activate it, then `pip install -r requirements.txt`. It pins only what the app uses (Django, Pillow, python-decouple, whitenoise, gunicorn, psycopg2-binary, dj-database-url, cloudinary, django-cloudinary-storage) plus their dependencies. Keep it that way: add a package with a pinned version when code starts importing it, and don't paste in a whole `pip freeze` from a shared environment.
- Create `.env` with at least `SECRET_KEY=...` and `DEBUG=True`. Settings won't load without `SECRET_KEY`.
- `python manage.py migrate`, then `python manage.py runserver`

Tests: `python manage.py test cactusocial_app`; for one test, `python manage.py test cactusocial_app.tests.UserTestCase.<method>`. `tests.py` currently has only a `setUp` and no tests.

Docker:
- `docker compose up --build` runs the dev server in the `web` container on port 8000, against the `db` Postgres service. It mounts the source tree and reads `.env`. Postgres starts empty, so run `docker compose exec web python manage.py migrate` the first time.
- The `Dockerfile` on its own builds a production image: it runs `collectstatic` at build time with a placeholder `SECRET_KEY` build arg, then serves `cactusocial_config.wsgi` with gunicorn on port 8000.

## Deployment (Heroku)

The app deploys to Heroku with the Python buildpack, not the Dockerfile:
- `.python-version` pins Python 3.12. The buildpack installs `requirements.txt` and runs `collectstatic` during the build, so `SECRET_KEY` must be set as a config var before the first deploy.
- `Procfile`: the `release` phase runs `migrate --noinput` before each new release goes live, and `web` runs gunicorn.
- Add-ons: Heroku Postgres provides `DATABASE_URL`; Cloudinary provides `CLOUDINARY_URL`.
- Config vars to set by hand: `SECRET_KEY`, `ALLOWED_HOSTS` (the app's `*.herokuapp.com` host plus any custom domain). `DEBUG` defaults to off. `CSRF_TRUSTED_ORIGINS` is optional on Heroku, because the proxy header below makes the `https://` origin match.
- Logs: `LOGGING` sends Django's output, including 500 tracebacks, to stdout for `heroku logs --tail`. `DJANGO_LOG_LEVEL` changes the `django` logger's level (default `INFO`).

## Configuration

- `SECRET_KEY` and `DEBUG` are read with python-decouple, which checks the environment and then `.env`.
- `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` are comma-separated values read from `os.environ` only, so a `.env` file doesn't set them for a plain `runserver`. It does under Docker Compose, which loads `.env` into the environment. With `DEBUG=True`, an empty `ALLOWED_HOSTS` still allows localhost.
- Database, first match wins: `DATABASE_URL` (Heroku Postgres; parsed by dj-database-url with SSL required and persistent connections), then `DB_HOST` with `DB_PORT`, `DB_NAME`, `DB_USER` and `DB_PASSWORD` (set by `docker-compose.yml` for its `db` service), then SQLite (`db.sqlite3`) for a plain `runserver`.
- `ON_HEROKU` is true when the `DYNO` env var exists, which Heroku sets on running dynos but not during the build. It turns on `SECURE_PROXY_SSL_HEADER`, the HTTPS redirect and secure cookies. Keep the proxy header gated like this: trusting `X-Forwarded-Proto` is only safe behind a proxy that sets it, like Heroku's router.
- Static files are served by WhiteNoise with `CompressedManifestStaticFilesStorage`. With `DEBUG=False`, `collectstatic` must have run, and `{% static %}` raises an error for any file that isn't in the manifest. Builds (Heroku, the Dockerfile) run `collectstatic` themselves; `staticfiles/` is git-ignored.
- Uploaded media (`media/profile_pics/`): when `CLOUDINARY_URL` is in `os.environ` (not just `.env`, since the cloudinary library reads only the environment), the `default` storage is `cloudinary_storage.storage.MediaCloudinaryStorage`. Uploads then go to Cloudinary and `.url` returns a `res.cloudinary.com` address. Otherwise files are saved under `MEDIA_ROOT` and served by the `django.views.static.serve` route at the end of `cactusocial_app/urls.py`, in every mode. That route only covers local files, which Heroku's filesystem doesn't keep.
- Local data stays local: `db.sqlite3` and `media/` are git-ignored and docker-ignored, so they never reach GitHub, Heroku or a Docker image. Don't copy them to the Heroku database.

## Architecture

### Data model: the profile, not the user, is the social identity
`User` is an empty `AbstractUser` subclass (`AUTH_USER_MODEL = "cactusocial_app.User"`). Everything social hangs off a one-to-one `Profile`: the `following`/`followers` self relation, `saved_posts`, the bio and the picture. `Post`, `Comment` and `CommentReply` have foreign keys to `Profile`, and every `likes` many-to-many points at `Profile` too. Views reach these through `request.user.profile`.

A `post_save` receiver at the bottom of `models.py` creates the `Profile` whenever a `User` is created, however that happens (registration, `createsuperuser`, the admin, tests). So don't create profiles by hand: a second `Profile.objects.create(user=...)` breaks the one-to-one constraint. Migration `0002_backfill_profiles` gave a profile to any user created before the receiver existed.

Counts such as `like_count`, `follower_count` and `reply_count` are `@property` methods that run a query each time, not stored fields. `Profile.display_picture` falls back from the uploaded file to `profile_picture_url` to `static/images/default_pic.jpg`. `ProfileForm.clean_profile_picture` resizes uploads to 200×200 with Pillow.

### Server-rendered feeds
The three feeds (all posts, following, profile) all go through `post_paginator()` in `views.py` (10 per page, extra context passed as keyword arguments). Their templates all include the same fragment, `templates/cactusocial_app/partials/load_posts.html`, which renders posts, comments and replies. A change to how posts look usually belongs in that partial.

### JSON API and frontend scripts
- The endpoints under "API Routes" in `urls.py` return `JsonResponse` and are protected with `@login_required` plus `@require_POST` or `@require_http_methods(["DELETE"])`. Like/unlike and follow/unfollow are separate routes: POST adds and DELETE removes.
- The static JS files are classic scripts, not ES modules, and they share globals. `api.js` defines every `fetch` wrapper (`post`, `editPost`, `toggleLikePost`, `comment`, `commentReply`, `toggleLikeComment`, `toggleFollow`) as a top-level `const`. `post.js` and `follow.js` call those wrappers from their `DOMContentLoaded` handlers. Templates that use them load `api.js` first in `{% block script %}`; keep that order, and add new calls to `api.js` rather than calling `fetch` directly.
- CSRF: `layout.html` puts the token in `<meta name="csrf-token">`. `api.js` reads it and sends it as an `X-CSRFToken` header. No view is `@csrf_exempt`.
- Route quirks: `comment_reply` lives at `post/<int:comment_id>/reply` but takes a comment id. `update_profile` in `views.py` (POST only) has no URL route; profile edits currently go through the `profile_setup` form view.

### Styling
Bootstrap 4 is loaded from a CDN, with jQuery and Popper included only for Bootstrap's JS. Almost all styling is custom, in `static/cactusocial_app/styles.css`.

## Notes
- `README.md` is a portfolio-style overview for outside readers, not developer docs.
