<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/brand/letztools-wordmark-on-dark.svg">
  <img src="assets/brand/letztools-wordmark-on-light.svg" width="340" alt="LëtzTools">
</picture>
<br><br>

Write and proofread Luxembourgish in ChatGPT, Claude, Gemini and Antigravity. LëtzTools gives the
assistant the official references: it reads the official orthography guide, marks what
spellchecker.lu would mark, and looks up words, forms and example sentences in LOD.

Everything is bundled: it works offline, your text is not sent to any language
service, and there is no account, API key or server to set up.

## Install

| App | Install it | For your team |
| --- | --- | --- |
| **ChatGPT**<br>desktop app | 1. Open **Plugins › Add › Add a marketplace**.<br>2. Paste `https://github.com/pierre-roth/letz-tools` into **Source** and leave the other fields blank.<br>3. Open the marketplace and select **Install** next to **LëtzTools**.<br>4. Use it in **Work** or **Codex** on that computer. | A workspace admin can [import the same marketplace from GitHub](https://help.openai.com/en/articles/20001504-importing-and-syncing-plugin-marketplaces-from-github), so colleagues can install **LëtzTools** from **Plugins**. |
| **Claude**<br>chat and Cowork | 1. Open **Customize › Plugins** and choose **Add marketplace**.<br>2. Enter `pierre-roth/letz-tools`.<br>3. Install **LëtzTools**. | On Team and Enterprise plans, an owner can add it for everyone under **Organization settings › Plugins & skills**. |
| **Gemini**<br>web and Mac app | 1. Download [luxembourgish-writing.zip](https://github.com/pierre-roth/letz-tools/releases/latest/download/luxembourgish-writing.zip) and keep its file name as it is.<br>2. On [gemini.google.com](https://gemini.google.com) open **Customize › Skills** and choose **Create › Upload**.<br>3. Select the ZIP, then **Upload** and **Create**. | Colleagues can receive it through **Share skill**. Google currently offers skills to personal accounts (18+). |
| **Antigravity**<br>app, IDE and CLI | 1. In a terminal, run `agy plugin install https://github.com/pierre-roth/letz-tools`.<br>2. In the app, find **LëtzTools** under **Customizations › Installed**. | Colleagues install it with the same command. |

Try: “Improve this Luxembourgish email without changing its meaning.”

The references are snapshots of the official word list, the LOD dictionary and the
official orthography guide; each result names its source and date. LëtzTools is an
independent project, not a product of the Zenter fir d'Lëtzebuerger Sprooch.

## What it runs

The assistant runs small Python scripts from the skill's own folder to search the
bundled word list, dictionary and guide. They need nothing installed, open no network
connection and keep no history. The `tools` folder holds the maintainer's scripts for
rebuilding the data: only those download the official datasets and query the public LOD
service, and they are not part of what the assistant runs.

## Licence

The code is under the [MIT licence](LICENSE). The bundled reference data comes from the
Zenter fir d'Lëtzebuerger Sprooch and is described under
[Data sources](https://github.com/pierre-roth/letz-tools/blob/main/docs/DATA.md).

[Privacy](https://github.com/pierre-roth/letz-tools/blob/main/docs/PRIVACY.md) · [Terms](https://github.com/pierre-roth/letz-tools/blob/main/docs/TERMS.md) · [Data sources](https://github.com/pierre-roth/letz-tools/blob/main/docs/DATA.md)
