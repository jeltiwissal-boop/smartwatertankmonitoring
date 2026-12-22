# Smart Water Tank Monitoring System

Live dashboard and Telegram alerts for one cylindrical water tank, using real sensor readings from an ESP32.

```
                                      ┌─► Streamlit Cloud: dashboard (app.py)
ESP32 + sensors ─► hotspot ─► ThingSpeak
                                      └─► GitHub Actions: monitor (monitor.py) ─► Telegram
```

The dashboard and the monitor work separately. Telegram alerts arrive even when the dashboard is closed or asleep, and neither needs your computer.

## Contents

1. [Set up Telegram](#1-set-up-telegram)
2. [Create the GitHub repository](#2-create-the-github-repository)
3. [Add the secrets to GitHub (alerts)](#3-add-the-secrets-to-github-alerts)
4. [Test the alerts](#4-test-the-alerts)
5. [Deploy the dashboard](#5-deploy-the-dashboard)
6. [Check everything](#6-check-everything)
7. [How it works](#7-how-it-works)
8. [Limits of the free services](#8-limits-of-the-free-services)
9. [Hardware](#9-hardware)
10. [Problems and solutions](#10-problems-and-solutions)

## The four values you need

| Name | Where to find it |
|---|---|
| `THINGSPEAK_CHANNEL_ID` | ThingSpeak > your channel: the number at the top |
| `THINGSPEAK_READ_API_KEY` | ThingSpeak > your channel > **API Keys** > *Read API Keys*. Not the Write key. |
| `TELEGRAM_BOT_TOKEN` | From BotFather (step 1) |
| `TELEGRAM_CHAT_ID` | Step 1 |

**You enter these values in two places: GitHub and Streamlit.** The monitor runs on GitHub and cannot read Streamlit secrets. If you add them only to Streamlit, no alerts are sent.

## 1. Set up Telegram

**Create the bot** (skip this if you already have one). In Telegram, open **@BotFather**, send `/newbot`, and choose a name and a username ending in `bot`.

**Get the token.** BotFather shows it after creation. For an existing bot, send `/mybots`, select the bot, then **API Token**. If the token was ever shared or shown in a screenshot, choose **Revoke current token** and use the new one.

**Get your chat ID.**

1. Open your bot in Telegram, press **Start**, and send it any message. A bot cannot write to you before this.
2. In a browser, open this address with your own token in place of `YOUR_TOKEN` (keep the word `bot` before it):
   `https://api.telegram.org/botYOUR_TOKEN/getUpdates`
3. Find `"chat":{"id":123456789`. The number is your chat ID. For a group it starts with `-`; keep the minus sign.

If the result is empty (`"result":[]`), send the bot another message and reload. Do not share this address: it contains your token.

## 2. Create the GitHub repository

1. Sign in at <https://github.com>, then **+ > New repository**.
2. Name it, for example `smart-water-tank-monitoring`, and choose **Public**. Scheduled checks are free without a minute limit only for public repositories. Your secrets stay private in a public repository.
3. Select **Create repository**, then **uploading an existing file**.
4. Open the project folder on your computer, select **everything inside it**, including the `.streamlit` and `.github` folders, and drag it onto the page. Then **Commit changes**.

On a Mac, press `Cmd + Shift + .` in Finder to show folders that start with a dot.

Check that `app.py` is at the top level and that `.github/workflows/monitor.yml` exists. If the `.github` folder is missing, use **Add file > Create new file**, type `.github/workflows/monitor.yml` as the name, and paste the content of that file.

Never upload a real `secrets.toml`, or an Arduino sketch that contains your Wi-Fi password or Write API Key.

## 3. Add the secrets to GitHub (alerts)

In the repository: **Settings > Secrets and variables > Actions > Secrets > New repository secret**.

Add the four values one at a time. The names must match exactly. Do not put quotes around the values.

- `THINGSPEAK_CHANNEL_ID`
- `THINGSPEAK_READ_API_KEY`
- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_CHAT_ID`

Optional, in the **Variables** tab next to *Secrets*:

- `TIMEZONE`: time zone for times in messages, for example `Europe/Paris`. Default: `UTC`.
- `STALE_AFTER_SECONDS`: seconds without data before the connection counts as lost. Default: `120`.

## 4. Test the alerts

1. Open the **Actions** tab. If GitHub asks, enable workflows.
2. Select **Water tank monitor > Run workflow**, tick **Send a Telegram test message only**, and run it. The message should arrive within a minute.
3. Run it again **without** the tick. This is a normal check: it reads your channel and sends an alert if a condition is met now.

From then on it runs by itself. If a run is red, open it: the error message says what to correct.

## 5. Deploy the dashboard

1. Go to <https://share.streamlit.io> and sign in with GitHub.
2. Select **Create app** and choose to deploy from GitHub.
3. Repository: yours. Branch: `main`. Main file path: `app.py`. You can choose the address here.
4. Open **Advanced settings**, choose Python 3.13, and paste this in **Secrets** with your real values. Here the quotes are required:

   ```toml
   THINGSPEAK_CHANNEL_ID = "YOUR_CHANNEL_ID"
   THINGSPEAK_READ_API_KEY = "YOUR_THINGSPEAK_READ_API_KEY"
   TELEGRAM_BOT_TOKEN = "YOUR_TELEGRAM_BOT_TOKEN"
   TELEGRAM_CHAT_ID = "YOUR_TELEGRAM_CHAT_ID"
   DASHBOARD_ADMIN_PIN = "CHOOSE_A_LONG_PASSWORD"
   ```

5. Select **Deploy**. The first start takes a few minutes.

To add or change secrets later: <https://share.streamlit.io> > **⋮** next to the app > **Settings > Secrets** > **Save**.

Your public address looks like `https://your-name.streamlit.app`. It is in the browser's address bar and under **Share**.

`DASHBOARD_ADMIN_PIN` is a password you invent. It unlocks the *Send test message* button, so that visitors cannot send messages to your phone. Without it the button is hidden.

## 6. Check everything

| Do this | Expected result |
|---|---|
| Compare the dashboard with the ThingSpeak charts | Same values and time |
| Touch the water sensor with a damp cloth until it reads above 50 | Dashboard: *Possible Leak*. Telegram: one alert at the next check |
| Dry the sensor (10 or less), then wet it again | One new alert |
| Switch the ESP32 off for more than 2 minutes | Dashboard: *ESP32 offline*. Telegram: connection warning at the next check |
| Switch it on again | Telegram: *Connection restored* |
| Turn your computer off and open the dashboard on your phone | It still works |

## 7. How it works

The ESP32 sends five values to ThingSpeak about every 20 seconds:

| Field | Measurement | Accepted values |
|---|---|---|
| 1 | Temperature (°C) | -40 to 80 |
| 2 | Humidity (%) | 0 to 100 |
| 3 | Water sensor | 0 to 4095 |
| 4 | Ultrasonic distance (cm) | above 0, up to 16.5 |
| 5 | Water level (%) | 0 to 100 |

**Water level.** `(16.5 - distance) / 16.5 × 100`, calculated by the ESP32 and read from Field 5. If the distance in Field 4 is invalid, the level shows as *Invalid / No Reading*, because the formula would otherwise turn a failed measurement into a believable 0% or 100%. A distance of 0 is invalid: the sensor reports it when no echo returns. If only Field 5 is missing, the same formula is applied to Field 4.

**Water sensor.** 10 or less: *Dry*. Above 10 up to 50: *Water Detected*. Above 50: *Possible Leak*.

**Dashboard.** Refreshes every 20 seconds. All visitors share the same stored result, so more visitors do not mean more requests. Real data only: if ThingSpeak is unavailable, no values are shown.

**Alerts.**

| Alert | Sent when | Can be sent again after |
|---|---|---|
| High level | level ≥ 80% | level below 78% |
| Low level | level ≤ 30% | level above 32% |
| Possible leak | sensor > 50 | sensor at 10 or less |
| Connection lost | no data for more than 2 minutes | data returns |
| Connection restored | data returns after a warning | |

The small distance between the two columns prevents a message each time a reading wobbles around a threshold. It is `LEVEL_REARM_MARGIN` in `water_monitor/config.py`; 0 turns it off. All thresholds are in that file, and the dashboard and the monitor share it.

**No repeated messages.** What has already been sent is saved in a separate branch, `monitor-state`, so restarts do not matter. Do not delete that branch. In a public repository anyone can read it; it contains alert states and any undelivered messages, never secrets. Each run checks every reading since the previous run, so a short leak between two runs is reported too. A message Telegram did not accept is retried for 6 hours.

**Pump.** The pump is operated by hand and is not connected to the ESP32. The system does not control it and cannot know whether it is running.

### Files

| File | Purpose |
|---|---|
| `app.py` | Dashboard |
| `monitor.py` | One check of the alert conditions |
| `.github/workflows/monitor.yml` | Runs the monitor on a schedule and saves its state |
| `water_monitor/` | Shared code: thresholds, validation, ThingSpeak, Telegram, alert rules, design |
| `tests/` | Automatic checks of the rules |
| `.streamlit/config.toml` | Dashboard colors |
| `.streamlit/secrets.toml.example` | Template with placeholders |

### Run it on your computer (optional)

Copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml` and fill in the copy. Then:

```bash
pip install -r requirements.txt
```

```bash
streamlit run app.py
```

## 8. Limits of the free services

- **Alerts are not immediate.** GitHub's shortest interval is 5 minutes, and scheduled runs often start late or are occasionally skipped when GitHub is busy. Do not rely on this system as the only protection against flooding.
- **A short connection loss can go unnoticed** if data returns before the next check.
- **GitHub pauses schedules** in public repositories after 60 days without repository activity, and emails you first. Re-enable the workflow in the **Actions** tab.
- **Private repositories** have limited free minutes (2,000 per month on the free plan). A check every 5 minutes would use about 8,600.
- **Streamlit puts apps to sleep** after some hours without visitors. The next visitor selects a button to wake it. Alerts are not affected.
- **ThingSpeak's free plan** has a yearly message limit. One message every 20 seconds is about 1.6 million per year; compare it with the usage shown in your account.
- **The hotspot must stay on.** If the phone leaves or its hotspot switches off, no data arrives.

**More regular checks (optional).** A free service such as cron-job.org can start the workflow on time. Create a GitHub fine-grained token limited to this repository with *Actions: Read and write*, then have the service send every 5 minutes:

- `POST https://api.github.com/repos/USER/REPOSITORY/actions/workflows/monitor.yml/dispatches`
- Headers: `Authorization: Bearer YOUR_GITHUB_TOKEN` and `Accept: application/vnd.github+json`
- Body: `{"ref":"main"}`

That service then holds the token, so give it no other permission.

## 9. Hardware

| Part | Connection |
|---|---|
| DHT22 | DATA to GPIO 4 |
| Water sensor | Analog output to GPIO 34 |
| HC-SR04 | TRIG to GPIO 5, ECHO to GPIO 18 **through a voltage divider**, VCC to VIN / 5V, GND to GND |
| 5V mini submersible pump | External power bank only, operated by hand |

**Protect GPIO 18.** ECHO can output 5V, but ESP32 pins are not 5V tolerant. A direct connection can damage the board. Use a logic-level shifter, or two resistors:

```
ECHO ──[ 1 kΩ ]──┬── GPIO 18
                 │
              [ 2 kΩ ]
                 │
                GND          5V × 2 / (1 + 2) = 3.3V
```

**Near the top of the tank,** the HC-SR04 cannot measure reliably below about 2 cm, which corresponds to a level above about 88%. The 80% alert is at 3.3 cm. Keep the sensor dry.

**Power bank.** Some switch off by themselves when a device uses little power. If the ESP32 goes offline regularly, check this first.

## 10. Problems and solutions

| Problem | Solution |
|---|---|
| "ThingSpeak refused the request" | Check the channel ID, and that you used the **Read** API Key |
| "Telegram rejected the bot token" | Copy the token again from BotFather, without spaces |
| "Telegram could not find the chat" | Press **Start** in the bot chat and check the chat ID |
| Dashboard works, but no alerts | Add the four secrets to **GitHub** too (step 3) |
| Test message arrives, but no alerts | Normal if no condition is met. Open the last run in **Actions** to see the active conditions |
| Water level shows *Invalid / No Reading* | Field 4 is missing, 0, negative or above 16.5 cm. Check the sensor's wiring and position |
| The same alert arrives twice | A run was interrupted before it could save its state. This is rare |
| No scheduled runs | Check that the workflow is on the default branch and enabled in **Actions** |
