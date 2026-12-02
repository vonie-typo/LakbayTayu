# LakbayTayu

A mobile-style travel app for discovering destinations in the Philippines, built with Django.

## Features

- Sign up, log in, and log out (Django authentication)
- Forgot password with an emailed reset link (sent through Gmail SMTP when set up in `.env`)
- Change password and delete account from Settings
- Home shows the Top 5 destinations in the Philippines; **Explore Now** lists all 24 with search and category filters
- **Plan a Trip** opens the trip planner:
  - **Traveler profile & preferences**: home city, usual group size, budget limit, pace (relaxed / balanced / packed), dietary restrictions, interests, and past trips
  - **Itinerary builder**: day-by-day, hour-by-hour activities with start/end times, a place, and notes
  - **Map & route**: origin, destination and stops on a map, with segment distances, driving time, and Driving / Transit directions links
  - **Bookings hub**: flights, hotels, car rentals and tours with confirmation numbers, check-in/out times, cost, and booking links
  - **Budget & expenses**: estimated vs actual, category breakdown, budget limit, and group splitting with a "settle up" summary
- Trip history and a packing checklist
- **Admin dashboard** at `/manage/` (staff accounts only, own login at `/manage/login/`): overview numbers and a signups chart, plus pages to manage **Destinations** and **Travel Tips** (add, edit, delete, **Live** or **Draft**), **Users** (deactivate or delete), **Reports** (with a users CSV download) and **Settings** (your name, email and password)
- Admin accounts (staff / superuser) are kept separate from app users: they cannot log in to the app, and regular users cannot enter `/manage/`. Make a normal account on the Sign Up page to try the app.
- Django admin panel at `/admin/`

## Requirements

- Python 3.12 or newer
- Django 6.1.1 (installed through `requirements.txt`)

## Setup

1. Open a terminal in the folder that contains `manage.py`.

2. Create and activate a virtual environment.

   Windows (PowerShell):

```
   python -m venv venv
   .\venv\Scripts\Activate.ps1
```

   Windows (Command Prompt): `venv\Scripts\activate`

   Mac / Linux:

```
   python3 -m venv venv
   source venv/bin/activate
```

   If PowerShell blocks the script, run `Set-ExecutionPolicy -Scope Process Bypass` first.

3. Install the dependencies:

```
   pip install -r requirements.txt
```

4. Set up the database (this also creates the new planner tables):

```
   python manage.py migrate
```

   (The 24 starting destinations are copied into the database by this step.)

5. Create an admin account (the database is not included in the repository, so make one on a fresh copy):

```
   python manage.py createsuperuser
```

6. Start the server:

```
   python manage.py runserver
```

7. Open http://127.0.0.1:8000/ in your browser.

To stop the server, press `Ctrl+C`. Next time, you only need to activate the venv and run `python manage.py runserver`.

Quick Steps

python -m venv venv

.\venv\Scripts\Activate.ps1

pip install -r requirements.txt

python manage.py migrate

python manage.py runserver

## To check in mobile ipconfig to check pc ipv4

python manage.py runserver 0.0.0.0:8000

ipconfig

## Run each command one at a time

## Using the app

- **Log in** with your email and password. Create an account on the Sign Up page.
- **Admin panel:** http://127.0.0.1:8000/admin/ (log in with the superuser account).
- **Forgot password:** enter your email on the Forgot password page and LakbayTayu emails you a reset link.
  - **Real email through Gmail:** copy `.env.example` to `.env` and fill in `GMAIL_ADDRESS` (the Gmail account that
    sends the emails) and `GMAIL_APP_PASSWORD`. The app password is a 16-letter code from Google, not your normal
    Gmail password: turn on 2-Step Verification on that Google account, then create one at
    https://myaccount.google.com/apppasswords. Restart the server afterwards.
  - **Without Gmail set up:** the email (with the reset link) is printed in the terminal where `runserver` is
    running. Copy the link into your browser.
  - If Gmail rejects the login or is unreachable, the page still says the email was sent and the error is printed
    in the terminal, so check there if no email arrives (and check the Spam folder).

## Project structure

```
Venv/
├── manage.py
├── requirements.txt
├── db.sqlite3
├── config/                 Django settings and main URLs
└── core/
    ├── views.py            login, signup, change password, delete account
    ├── urls.py
    ├── static/core/        styles.css, script.js, Images/
    └── templates/core/     base.html, auth pages, app.html
```

## Notes

- Travel tips are stored in the database (migration `0004_traveltip` copies the original six); manage them at /manage/tips/.
- Trips and saved destinations are stored in the database per user. The packing checklist and
  display preferences (dark mode, etc.) are remembered in the browser (localStorage).
- Run the tests with `python manage.py test`.
- **Demo data for the admin charts:** `python manage.py seed_demo_users` adds 8 demo travelers (with a few trips and
  saved places) so the dashboard and Reports charts have something to show. They use `@example.com` emails and have no
  usable password, so nobody can log in as them. Run it again before a demo to move their sign-up dates back to "recent",
  and `python manage.py seed_demo_users --remove` deletes them.
- **Live place info:** each destination page shows a Wikipedia summary (no key needed) plus top rated
  restaurants and hotels from Foursquare. For the Foursquare part, copy `.env.example` to `.env` and paste
  your service key after `FOURSQUARE_API_KEY=`, then restart the server. Without a key, only the
  Wikipedia part shows. Results are fetched by the server and cached for a day.
- Passwords must follow Django's validators: at least 8 characters, not too common,
  and not all numbers.
- Images are already optimized (about 1000px wide). Keep new photos around that size.
- Destinations live in the database and are managed at **/manage/** (log in at /manage/login/ with a staff account, such as the
  superuser). Only **Live** destinations show in the app; **Draft** ones are hidden from Home, Places, the trip planner and Saved.
  Set **Top 5 rank** (1 to 5) to put a Live destination on Home. `core/destinations.py` is now only the starting data that
  migration `0003_destination` copies into the database once (keep the file). Photos: a new destination gets Wikipedia photos
  automatically; to add your own, put them in `core/static/core/Images/places/` named `<key>-1.jpg`, `<key>-2.jpg`, ... Places with no photo show a coloured placeholder.
- **Planner map and place search need internet.** The map uses Leaflet with OpenStreetMap tiles, routes come from the
  public OSRM demo server, and place search uses OpenStreetMap Nominatim. None need an API key. If a road route is not
  available (for example between islands), the app draws a dashed straight line and labels it as a likely flight or ferry.
  These free public services are fine for a school project or demo; for a real launch you would host your own or use a paid provider.
- **Photos / gallery:** the detail page shows a sideways-scrolling photo strip with a scroll bar along the bottom of the cover
  (swipe, drag the bar, or use the arrow keys; it also moves on by itself every 5 seconds until you scroll it yourself).
  Every place gets 2 extra photos loaded live from its Wikipedia article (Wikimedia Commons, free-licensed; cached for a day),
  so even places without a local photo get a real cover. Home cards still crossfade quietly, but the tiles on the **Places tab
  stay still** (one photo, no transition). You can still add your own photos in `core/static/core/Images/places/` named
  `<key>-1.jpg`, `<key>-2.jpg`, ... (`.jpg .jpeg .png .webp`), for example `elnido-1.jpg`; they show first.
  Run `python manage.py photo_status` to list each place's key and how many local photos it has.
- Amounts are in Philippine pesos. Trip data (itinerary, bookings, expenses, group members) is stored per user in the database.

## Troubleshooting

- **Django rocket page ("The install worked successfully!")**: you started the server
  from the wrong folder. Run `runserver` from the folder that contains `manage.py`.
- **`No module named django`**: the virtual environment is not activated. Activate it and try again.
- **Images or styles look old**: hard refresh the browser with `Ctrl+F5`.
- **`Port already in use`**: run `python manage.py runserver 8001` and open port 8001 instead.