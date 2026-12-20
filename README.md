<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/brand/letztools-wordmark-on-dark.svg">
    <img src="assets/brand/letztools-wordmark-on-light.svg" width="640" alt="LëtzTools">
  </picture>
</p>

<p align="center"><strong>The official Luxembourgish references, inside your AI assistant.</strong></p>

LëtzTools lets ChatGPT, Claude, Gemini, Copilot and Antigravity write and proofread Luxembourgish
with the official rule book, dictionary and spellchecker open beside them. It installs
once. The references travel with it: no account, no API key, and your text is not sent to
any other language service.

## What you can ask for

- **Write** an e-mail or a letter, with the right greeting, closing and «du» or «Dir».
- **Proofread** a text and get it back ready to send, with a note on what changed.
- **Translate** from or into French, German and English.
- **Ask** about a spelling, the n-rule, a word form or a meaning, and get the rule with its section.

Try: “Improve this Luxembourgish email without changing its meaning.”

## Install

| App | Install it | For your team |
| --- | --- | --- |
| **ChatGPT**<br>desktop app | 1. Open **Plugins › Add › Add a marketplace**.<br>2. Paste `https://github.com/pierre-roth/letz-tools` into **Source** and leave the other fields blank.<br>3. Open the marketplace and select **Install** next to **LëtzTools**.<br>4. Use it in **Work** or **Codex** on that computer. | A workspace admin can [import the same marketplace from GitHub](https://help.openai.com/en/articles/20001504-importing-and-syncing-plugin-marketplaces-from-github), so colleagues can install **LëtzTools** from **Plugins**. |
| **Claude**<br>chat and Cowork | 1. Open **Customize › Plugins** and choose **Add marketplace**.<br>2. Enter `pierre-roth/letz-tools`.<br>3. Install **LëtzTools**. | On Team and Enterprise plans, an owner can add it for everyone under **Organization settings › Plugins & skills**. |
| **Gemini**<br>web and Mac app | 1. Download [letz-tools.zip](https://github.com/pierre-roth/letz-tools/releases/latest/download/letz-tools.zip) and keep its file name as it is.<br>2. On [gemini.google.com](https://gemini.google.com) open **Customize › Skills** and choose **Create › Upload**.<br>3. Select the ZIP, then **Upload** and **Create**. | Colleagues can receive it through **Share skill**. Google currently offers skills to personal accounts (18+). |
| **Microsoft 365 Copilot**<br>with a Copilot Premium licence | 1. Download [letz-tools.zip](https://github.com/pierre-roth/letz-tools/releases/latest/download/letz-tools.zip).<br>2. In Copilot open **Plugins** and choose **Add › Upload**.<br>3. Select the ZIP. | In Cowork, open the skill and choose **Share**. |
| **GitHub Copilot**<br>in VS Code | 1. Press **F1** and run **Chat: Install Plugin from Source**.<br>2. Enter `https://github.com/pierre-roth/letz-tools`. | Colleagues install it the same way. |
| **Antigravity**<br>app, IDE and CLI | 1. In a terminal, run `agy plugin install https://github.com/pierre-roth/letz-tools`.<br>2. In the app, find **LëtzTools** under **Customizations › Installed**. | Colleagues install it with the same command. |

## What is inside

Luxembourgish spelling is decided by three official references, in this order:

1. **[D'Lëtzebuerger Orthografie](https://zls.gouvernement.lu/lb/orthographe.html)**, all ten chapters of the official rules. The assistant reads it and can name the section behind a correction.
2. **[LOD](https://lod.lu)**, the Lëtzebuerger Online Dictionnaire: meanings, translations, pronunciation, 59,000 example sentences and all inflection tables.
3. **[spellchecker.lu](https://spellchecker.lu)**, as a backup: the official list of 367,000 word forms and its n-rule check.

All three come from the Zenter fir d'Lëtzebuerger Sprooch (ZLS). Beside them:

- **A grammar.** For verbs, articles, pronouns and word order, see chapters of Caroline Döhmer's *[Aspekte der luxemburgischen Syntax](https://www.melusinapress.lu/projects/aspekte-der-luxemburgischen-syntax)* and a summary of the chapter on verbs in the ZLS's *D'Lëtzebuerger Verben*, which is also Döhmer's.
- **Translated texts.** 10,800 passages that the ZLS had translated into French, German and English by professionals.
- **Official names.** The state's own list of ministries, administrations and titles.
- **A page on letters**: greetings, closings, «du» and «Dir».

The assistant checks spelling and the n-rule offline. It looks at context before
changing a word, keeps valid alternatives such as *hu sech* and *hunn sech*,
and checks dates such as *den 20. Dezember*. The spelling check can flag valid
words and miss errors. Grammar, word choice and punctuation depend on the
assistant’s reading of the text.

## Privacy and what it runs

The assistant runs small Python scripts from the skill's own folder to search the
bundled references. They use the assistant's own Python, open no network connection and keep no
history. The `tools` folder holds the maintainer's scripts for rebuilding the data; only
those download the sources, and they are not part of what the assistant runs.

## Licence

The code is under the [MIT licence](LICENSE). The dictionary, the word list, the
translated texts and the state names are open data (CC0); the grammar chapters are by Caroline Döhmer, Melusina Press, under
[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/), shortened for this use. *D'Lëtzebuerger Orthografie* is © its publishers. Every
source is listed under [Data sources](https://github.com/pierre-roth/letz-tools/blob/main/docs/DATA.md).
LëtzTools is an independent project, not a ZLS product.

[Privacy](https://github.com/pierre-roth/letz-tools/blob/main/docs/PRIVACY.md) · [Terms](https://github.com/pierre-roth/letz-tools/blob/main/docs/TERMS.md) · [Data sources](https://github.com/pierre-roth/letz-tools/blob/main/docs/DATA.md)
