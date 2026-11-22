<p align="center">
  <img src="assets/Untitled beta.png" alt="Da Goose Companion Banner" width="100%">
</p>


<p align="center">
  <em>A lightweight, taskbar-anchored desktop companion that acts as your sarcastic AI sidekick, anti-doomscroll bouncer, and personal digital roaster. Built purely in Python with zero bloat.</em>
</p>




<p align="center">
  <img src="https://img.shields.io/badge/Python-3.x-blue.svg" alt="Python Version">
  <img src="https://img.shields.io/badge/PyQt6-UI-green.svg" alt="PyQt6">
  <img src="https://img.shields.io/badge/Status-Beta-orange.svg" alt="Status Beta">
  <img src="https://img.shields.io/badge/License-MIT-yellow.svg" alt="License">
</p>


# $\color{red}{\textsf{Beta}}$

---

## 🚀 Features

### 1. 🤖 AI Screen Peeker
<p align="center">
  <img src="assets/Screen peeker full.png" alt="AI Screen Peeker" width="85%">
</p>

* **Multimodal AI Roasts:** Peeks at your screen and lets Gemini judge your coding loops, reading habits, or questionable tab choices.
* **Zero Bloat:** Built purely with Python & PyQt6 vector rendering, no heavy image assets or slow resource hogs.
* **Your Key, Your Model:** Plug in your own Gemini API key and pick a personality (witty, sarcastic, wholesome, nerd) from the settings menu.

---

### 2. 🚫 Anti-Doomscroll Guard
<p align="center">
  <img src="assets/ANTI DOOM SCROLL.PNG" alt="Anti-Doomscroll Guard" width="85%">
</p>

* **Brainrot Detection:** Tracks active browser windows to catch you spending hours on short-form feeds.
* **Aggressive Interventions:** Red-eyed judging mode, warning sounds, and speech bubbles ready to scold you back to work.

---

### 3. 🪿 Skins, Chaos Modes & Mini-Games

* **11+ customizable skins** and 22+ procedural idle animations.
* **5 Chaos Modes:** Untitled Goose Theft, Super Saiyan Rage, Gosling Parade, Honk Bomb, and Goose DJ.
* **Boss Chase mini-game:** ignore the doomscroll warnings long enough and the goose gets off its chair.
* Lives quietly in your system tray and perches on your taskbar the rest of the time.

---

## 📥 Download (Windows)

The easiest way to run Da Goose Companion is the prebuilt `.exe`, no Python install needed:

<!-- TODO: replace the line below with the real download link, e.g. a GitHub Release asset URL -->
> ⚠️ **Download link placeholder:** the `Da-Goose-Companion.exe` link goes here. (Upload the exe to GitHub Releases and paste the asset link.)

1. Download and run `Da-Goose-Companion.exe`.
2. Windows only for now: the goose sits on your taskbar and hides in the system tray (the ^ hidden icons area).
3. Right-click the goose or the tray icon for settings, skins, and chaos modes.

---

## 🔑 Setting Up Your Gemini API Key

The AI Screen Peeker needs your own Google Gemini API key (free from [Google AI Studio](https://aistudio.google.com/)):

1. Right-click the goose (or its tray icon) and open **Settings**.
2. Paste your key into the **Gemini API Key** field.
3. Pick a personality and save.
4. Optional: set an **auto-peek interval** (in minutes). It is **off by default**, so the goose only peeks when you ask it to.

Until you add a key, the goose will just politely remind you that it cannot roast what it cannot see.

Your settings live locally in `%APPDATA%\DaGooseCompanion\config.json`.

---

## 🔒 Privacy (worth a read)

* When the goose peeks, it captures a **downscaled screenshot of your screen** and sends it to the Google Gemini API to generate its remark. Screen contents leave your PC at that moment.
* **Auto-peek is off by default.** Peeks only happen when you trigger them or when you set an interval yourself.
* Your API key is stored **locally on your machine** in the config file. Don't share that file.
* Avoid peeking while sensitive things are on screen (passwords, banking, private chats).

---

## 🛠️ Tech Stack
* **Language:** Python 3.x
* **GUI Framework:** PyQt6 (Frameless, transparent, taskbar-anchored overlays)
* **AI Integration:** Google Gemini API (Multimodal screen analysis)
* **Window Tracking:** Windows API / active title polling

---

## 💻 Run From Source

The packaged `.exe` above is the intended way to run the app. If you want to hack on the source:

```bash
git clone https://github.com/Belal-ElKhayat/Da-Goose-Companion.git
cd Da-Goose-Companion
pip install -r requirements.txt
```

The repo contains the app's modules (the main window lives in `goose_window.py`). There is no bundled launcher script, so create a small entry point that starts a `QApplication` and shows the window, or build your own exe with PyInstaller.

---

## 🐣 Beta

This is a beta build: expect rough edges, dramatic honks, and the occasional bug. Found one? Open an issue:
https://github.com/Belal-ElKhayat/Da-Goose-Companion/issues

---

## 📄 License

MIT. Honk responsibly. 🪿
