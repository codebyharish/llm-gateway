# LLM Gateway

**Chat with AI without interruption.** When one AI's free limit is over or it is down, the next one answers, and
the app tells you.

## [Download for Windows](https://github.com/codebyharish/llm-gateway/releases/latest)

Free, about 19 MB, for Windows 10 and 11. Open the file that starts with `LLM-Gateway-Setup`. You don't need an
account, an admin password or any other program.

![A chat where Gemini is paused and the AI on this computer answers the next message](docs/switching.gif)

## Start in three steps

1. Install it and open **LLM Gateway** from the Start menu.
2. Choose your first AI:
   - **Google Gemini**, online. The app opens the page where you get a free key.
   - **An AI on this computer**, with [Ollama](https://ollama.com). It is private and works without internet, but
     you download about 2 GB.
3. Ask something. Add the second AI too, so that you always have a backup.

## "Windows protected your PC"

You may see this message, because the app is new and not signed yet. Signing certificates cost money, and I am a
student. To go on, press **More info**, then **Run anyway**. Do this only if you got the file from this page.

You can check that your file is the real one. Open PowerShell in your Downloads folder and run the line below.
The result must be the same as in `SHA256.txt` on the download page.

```powershell
Get-FileHash .\LLM-Gateway-Setup-*.exe
```

Leave your antivirus on. If it complains, please [tell me](https://github.com/codebyharish/llm-gateway/issues).

## What it does

![The chat screen](docs/screenshot.png)

- **Switches by itself**, and gives the next AI the whole chat, so you don't have to repeat yourself.
- **Shows what you use:** requests, tokens, cost, and how often a backup saved you.
- **Works with your other tools.** Anything that accepts an OpenAI-format address can use it, for text chat. Each
  tool gets its own key and limit.
- **Hides private details,** if you want: emails, Indian phone numbers and API keys are replaced before a message
  goes to an online AI.
- **Reuses saved answers,** if you want, when you ask the same question again.

## Your privacy

- We have no server. Your chats and usage stay in one folder on your computer.
- Your keys are in Windows Credential Manager. After you save a key, the app shows only its last 4 characters.
- There is no tracking. The app contacts only the AIs you added, Ollama, and GitHub when you press "Check for
  updates".
- Online AIs do see your messages. On Gemini's free plan, Google can use them to improve its products, so don't
  send secrets.
- **Settings > Delete all my data** removes everything, with the keys. The uninstaller also asks.

## Measured, not promised

| What | Result | How |
| --- | --- | --- |
| Delay the gateway adds | 6 ms | `tools/measure.py`, 300 requests, middle value |
| App ready after opening | 1.8 s | `tools/measure.py`, 5 starts. The first start after installing is slower |
| Private details found | 80 of 81, with 4 hidden by mistake | `tools/check_privacy.py`, 123 lines |
| Wrong saved answers reused | 0 of 67 | `tools/check_saved_answers.py`, 121 question pairs |

All on one laptop (Windows 11, 15 GB memory). We wrote the test lines and pairs ourselves, so real use can differ.

## Not there yet

- Only Gemini and Ollama. Groq and OpenRouter are next, once they are tested with real keys.
- Text only, no pictures or files. Connected coding tools can chat, but the AI can't edit files through this app.
- No Mac or phone version.

## For a team

There is also a [server version](server/README.md) that starts with `docker compose up`.

## For developers

You need Python 3.11+ and Node.js 24. Double-click `run.bat` to run the app from its source. [CLAUDE.md](CLAUDE.md)
has the plan, the code map and all commands. [LEARN.md](LEARN.md) explains each part in simple words.

## Licence

[MIT](LICENSE)
