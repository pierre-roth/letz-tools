<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/brand/letztools-wordmark-on-dark.svg">
  <img src="assets/brand/letztools-wordmark-on-light.svg" width="340" alt="LëtzTools">
</picture>

Write and proofread Luxembourgish in ChatGPT, Claude and Gemini. LëtzTools gives the
assistant the official references: it reads the official orthography guide, marks what
spellchecker.lu would mark, and looks up words, forms and example sentences in LOD.

Everything is bundled: it works offline, your text is not sent to any language
service, and there is no account, API key or server to set up.

## Install

- **ChatGPT desktop:** open **Plugins › Add › Add a marketplace**. Paste
  `https://github.com/pierre-roth/letz-tools` into **Source** and leave the other
  fields blank. Open the marketplace, select **Install** next to **LëtzTools**,
  and use it in **Work** or **Codex** on that computer.
- **Claude (chat and Cowork):** open **Customize › Plugins**, choose **Add marketplace**,
  enter `pierre-roth/letz-tools`, then install **LëtzTools**. On Team and Enterprise
  plans, an owner can add it for everyone under **Organization settings › Plugins & skills**.
- **Gemini (web and Mac app):** download
  [letz-tools-gemini.zip](https://github.com/pierre-roth/letz-tools/releases/latest/download/letz-tools-gemini.zip).
  On [gemini.google.com](https://gemini.google.com) open **Customize › Skills**, choose
  **Create › Upload**, select the ZIP, then **Upload** and **Create**. Google currently
  offers skills to personal accounts (18+); colleagues can receive it through **Share skill**.
- **ChatGPT workspaces:** an admin can [import the same marketplace from GitHub](https://help.openai.com/en/articles/20001504-importing-and-syncing-plugin-marketplaces-from-github)
  so colleagues can install **LëtzTools** from **Plugins**.
- **Command line:** Claude Code `/plugin install letz-tools --marketplace pierre-roth/letz-tools` ·
  Gemini CLI `gemini extensions install https://github.com/pierre-roth/letz-tools`

Try: “Improve this Luxembourgish email without changing its meaning.”

The references are snapshots of the official word list, the LOD dictionary and the
official orthography guide; each result names its source and date. LëtzTools is an
independent project, not a product of the Zenter fir d'Lëtzebuerger Sprooch.

[Privacy](https://github.com/pierre-roth/letz-tools/blob/main/docs/PRIVACY.md) · [Terms](https://github.com/pierre-roth/letz-tools/blob/main/docs/TERMS.md) · [Data sources](https://github.com/pierre-roth/letz-tools/blob/main/docs/DATA.md)
