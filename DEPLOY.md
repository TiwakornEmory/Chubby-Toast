# Put Chubby Toast online (free — about 10 minutes)

This hosts the **full site** — the customer menu page **and** the staff dashboard —
at a public link anyone can open. No credit card. Nothing to keep running on your Mac.

You'll make two free logins: **GitHub** (stores the files) and **Render** (runs the site).

---

## Step 1 — Put the files on GitHub

1. Go to **github.com** and sign up (free) if you don't have an account.
2. Top-right **+** → **New repository**. Name it `chubby-toast`, leave the rest as-is,
   click **Create repository**.
3. On the new page click the **"uploading an existing file"** link.
4. In Finder, open your **`restaurant-site`** folder. Select **everything inside it**
   (server.py, render.yaml, requirements.txt, the `public` folder, the `data` folder…)
   and **drag it into the browser** upload box.
   - Drag the *contents*, not the folder itself, so the files sit at the top level.
   - Your `.env` file is skipped automatically (it holds your PIN — keep it private).
5. Click **Commit changes**.

## Step 2 — Deploy on Render

1. Go to **render.com** → **Get Started** and sign up — choose **"Sign in with GitHub"**
   (one click, reuses the account you just made).
2. Click **New +** → **Blueprint**.
3. Pick your **`chubby-toast`** repository and click **Connect** / **Apply**.
   Render reads the included `render.yaml` and sets everything up for you.
4. Wait ~2–3 minutes. When the status turns **Live**, you get a link like
   `https://chubby-toast.onrender.com`.

---

## Your links

- **Menu / ordering (share this with your friend):** `https://chubby-toast.onrender.com`
- **Staff dashboard:** `https://chubby-toast.onrender.com/admin`  — PIN: **2580**

Both pages work, anyone with the link can open them, and it stays online.

## Good to know

- **First visit may be slow:** the free plan sleeps after 15 min idle and takes
  ~30–50 seconds to wake, then it's fast. Fine for a preview.
- **Orders reset** if Render restarts (free plan has no permanent storage). Great for
  testing; we'll add a proper database before real customers.
- **Change the PIN:** Render → your service → **Environment** → edit `ADMIN_PIN`.
- **Square:** not connected yet — add `SQUARE_ACCESS_TOKEN` and `SQUARE_LOCATION_ID`
  in Render → Environment when you're ready.
- **Update the site later:** change a file, upload it to the GitHub repo again
  (**Add file → Upload files**), and Render redeploys automatically in a couple of minutes.
