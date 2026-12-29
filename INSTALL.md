# Install FaithCode / get the app

FaithCode is not on the Play Store or App Store (yet). You get it three ways,
all free. It is tiny (under 100 KB zipped) and needs only Python 3.9+.

## 1. Laptop / desktop (recommended for coding)

Install straight from GitHub:

```bash
pipx install git+https://github.com/meritstore12/faithcode.git
# no pipx? use:  pip install git+https://github.com/meritstore12/faithcode.git
faithcode --help
```

Or clone and run without installing:

```bash
git clone https://github.com/meritstore12/faithcode.git
cd faithcode
python3 -m faithcode --provider demo     # offline smoke test, no model needed
```

Then plug in a free brain:

```bash
# Option A: free unlimited local model
ollama pull qwen2.5-coder:7b
faithcode

# Option B: free-tier cloud key (Gemini example)
export GEMINI_API_KEY=your-key-here
faithcode --provider gemini
```

## 2. Phone app feel (Android, no Play Store)

Two routes:

**A. Web app on your home screen (easiest)**
Run FaithCode on your computer, then open it on your phone:

```bash
faithcode serve --host 0.0.0.0 --port 8765
```

On the phone browser open `http://<computer-ip>:8765`, then browser menu →
**Add to Home screen**. It then opens like an app. Only do this on your own
Wi-Fi or Tailscale — the web UI has no login yet, never expose it to the
public internet.

**B. Fully on the phone with Termux**
Install Termux (F-Droid version), then:

```bash
pkg install python git
git clone https://github.com/meritstore12/faithcode.git
cd faithcode
export GEMINI_API_KEY=your-key-here
python3 -m faithcode --provider gemini
python3 -m faithcode serve --provider gemini   # then open http://127.0.0.1:8765
```

A free-tier cloud key suits a phone better than a local model (Ollama on a
phone is slow and memory-bound).

## 3. Zip download

Download `faithcode.zip`, unzip, and run `python3 -m faithcode` inside the
folder. No install step needed.

## Updating

```bash
pipx upgrade faithcode
# or in a clone:  git pull
```
