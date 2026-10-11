# Putting the app online (PythonAnywhere, free plan)

This gives the app a permanent link such as `https://yourname.pythonanywhere.com` that opens on any
device. PythonAnywhere is used because its free plan keeps files on disk between restarts, so the SQLite
database, uploads and reports survive. It also already has pandas, NumPy, SciPy and Matplotlib installed.

> CLAUDE.md rule 7 says "no cloud". Hosting the app online is a deliberate, documented exception chosen by
> the student so the project can be opened from any device. The app itself is unchanged: same Flask +
> SQLite monolith.

Replace `yourname` below with your PythonAnywhere username.

Live deployment: **https://ashwika.pythonanywhere.com** (set up on 2026-10-12, Python 3.12).

## 1. Create the account (you do this)
1. Sign up at <https://www.pythonanywhere.com> → **Pricing & signup** → **Create a Beginner account** (free).
2. Your username becomes the address: `https://yourname.pythonanywhere.com`.

## 2. Get the code onto PythonAnywhere
The GitHub repository is private, so PythonAnywhere needs read access.

1. On GitHub: **Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**.
   - Repository access: **Only select repositories** → `SE_Workplace_Analytic`.
   - Permissions: **Contents: Read-only**.
   - Set a short expiry and copy the token. Keep it private; never paste it into the code.
2. On PythonAnywhere: **Consoles → Bash**, then run:

```bash
git clone https://github.com/Ashwika05-star/SE_Workplace_Analytic.git
```

   Username: `Ashwika05-star`. Password: paste the token.

## 3. Install the Python packages
In the same Bash console:

```bash
mkvirtualenv --python=python3.12 --system-site-packages wa-venv
```

```bash
cd ~/SE_Workplace_Analytic && pip install -r requirements.txt
```

`--system-site-packages` reuses the scientific libraries PythonAnywhere already has, which keeps the free
disk quota free.

## 4. Create the database and demo accounts

```bash
cd ~/SE_Workplace_Analytic && python seed.py
```

Optional: run `python seed.py --demo-data` to add the 15 demonstration employees for the live-survey source.
This is demonstration data, not research data.

Create a random secret key in a private file (only your account can read it; it is never copied anywhere):

```bash
python -c "import secrets; print(secrets.token_hex(32))" > ~/.wa_secret && chmod 600 ~/.wa_secret
```

## 5. Create the web app
1. Go to the **Web** tab → **Add a new web app** → **Manual configuration** (not "Flask") → **Python 3.12**.
2. **Code** section:
   - Source code: `/home/yourname/SE_Workplace_Analytic`
   - Working directory: `/home/yourname/SE_Workplace_Analytic`
3. **Virtualenv** section: `/home/yourname/.virtualenvs/wa-venv`.
4. Click the **WSGI configuration file** link. Delete everything in it and paste this (no edits needed):

```python
import os
import sys

PROJECT = os.path.expanduser("~/SE_Workplace_Analytic")
if PROJECT not in sys.path:
    sys.path.insert(0, PROJECT)

with open(os.path.expanduser("~/.wa_secret")) as f:
    os.environ["SECRET_KEY"] = f.read().strip()
os.environ["SESSION_COOKIE_SECURE"] = "1"  # login cookies only over HTTPS

from wsgi import application  # noqa: E402
```

5. **Static files** section: URL `/static/`, Directory `/home/yourname/SE_Workplace_Analytic/static`.
6. **Security** section: turn **Force HTTPS** on.
7. Press the green **Reload** button at the top, then open `https://yourname.pythonanywhere.com`.

## 6. First login: secure it straight away
1. Log in as `admin` / `Admin@123`. Go to **Users** and use **Reset password** to give `admin`, `hr` and
   `employee` new passwords. The demo passwords are public in the README.
2. Log in as `hr` → **Datasets** → **Upload CSV**, and upload the IBM HR CSV
   (`WA_Fn-UseC_-HR-Employee-Attrition.csv`) from your computer. Validate, clean, store and set it active.

## 7. Keeping it running and up to date
- **Every month:** on the free plan, log in, open the **Web** tab and click **Run until 1 month from today**.
  PythonAnywhere emails a reminder a week before; if you miss it the site is switched off, but your data is kept.
- **After you push new code to GitHub:**

```bash
cd ~/SE_Workplace_Analytic && git pull
```

  then press **Reload** on the Web tab.
- **Backups:** the admin **Backup & restore** page works online too. Download important backups from the
  **Files** tab.

## Troubleshooting
- **Error page after Reload:** open the **error log** link on the Web tab; the last lines show the cause.
- **"No module named …":** check the virtualenv path in the Web tab, then run
  `pip install -r requirements.txt` again inside `workon wa-venv`.
- **Login does not stick:** make sure you are using the `https://` address (secure cookies need HTTPS).
