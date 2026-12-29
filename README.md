# Il Mematore bot

A Telegram bot to find and make memes, just by writing to it: no commands to learn.

- "the one with the guy sweating in front of two buttons" shows you the memes that match.
- "on Drake, no to the gym, yes to the couch" makes the meme.
- Send one or more photos and say what to do with them: "put his face on Drake", "put her next to it".

The bot is a client of [Il Mematore](https://github.com/Wornairz/il-mematore-server), the MCP server that searches the memes and draws them. What lives here is the Telegram side and the part that understands the requests, with a language model of any provider (through [Pydantic AI](https://ai.pydantic.dev)).

```
Telegram  <->  bot (+ model)  <->  Il Mematore server  <->  meme-dataset
```

It asks Telegram for new messages (long polling), so it runs on any computer with no public address. It answers as long as it is running.

## Commands

The bot registers its private chat menu at startup in English and Italian. You can also type the commands directly.

| Command | What it does |
|---|---|
| `/start` | Shows the welcome message and keeps your current conversation |
| `/help` | Explains how to find, create and edit memes and use photos |
| `/examples` | Gives you sample requests to try |
| `/random` | Picks a random topic, then a template from up to 20 search matches. Browse for free or ask the bot to write a joke for one request |
| `/photos` | Shows numbered previews of the last 8 uploads. Forgetting them removes their previews from model history and expires memes that used them, while keeping text history |
| `/reset` | Forgets the conversation and photos in this chat. Telegram messages and the daily counter stay unchanged |
| `/limits` | Shows how many requests you have left and when the allowance resets |
| `/privacy` | Explains what the bot keeps, what goes to other services and how to clear the conversation |
| `/feedback` | Opens a link where you can report a problem or suggest an idea. The bot never forwards your conversation |

Commands never call the language model and work even when you have used all your requests. Only `/random` needs the template server.

## Using the buttons

- Tap **Examples** or **Help** under the welcome message to get started.
- Browse up to three numbered templates per album. Pick a number and send the text for your meme, or just write “use the second one”. **Show more** loads the next matches from the same search without using a request.
- On a finished meme, **Edit text** and **Change template** ask what to change. The next message with instructions uses the meme you tapped. **Make a variation** immediately spends one request to try a new joke with the same template and photos.

- **Download original** sends the JPEG from the renderer as a document, without Telegram photo compression or a new model request.

The last six interactive results in each private chat keep their buttons active. The bot keeps template IDs, rendering instructions and original rendered files for these results in memory. A restart or `/reset` clears the selections, discards the files and expires those buttons.

## Setup

1. Install [Il Mematore](https://github.com/Wornairz/il-mematore-server#installation) and start it over HTTP, from its folder:

   ```bash
   python -m mematore.server --http     # http://127.0.0.1:8000/mcp
   ```

2. Install the bot, anywhere you like:

   ```bash
   git clone https://github.com/Wornairz/il-mematore-bot.git
   cd il-mematore-bot
   python3 -m venv .venv
   source .venv/bin/activate            # on Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   cp .env.example .env
   ```

3. Fill in `.env`: the token from [@BotFather](https://t.me/BotFather), the model and its API key, and the address of the server if it is not the one above.
4. With the server running, start the bot:

   ```bash
   python -m bot
   ```

The bot and the server only share that address: they can live in different folders or on different computers. The server has no authentication, so do not open it to the internet without putting limits in front of it.

## Settings

| Variable | Default | |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | | required |
| `LLM_MODEL` | | required: `provider:model` |
| `LLM_API_KEY` | | the key of that provider |
| `LLM_BASE_URL` | the provider's | a server of your own, or a compatible one |
| `MCP_SERVER_URL` | `http://127.0.0.1:8000/mcp` | the address of the server |
| `ALLOWED_USERS` | everybody | Telegram ids or usernames, separated by commas |
| `DAILY_LIMIT` | 50 | requests each person can make in a day |
| `FEEDBACK_URL` | GitHub issues for this repository | public HTTPS link for feedback |

## The model

Any provider that Pydantic AI supports, chosen with `LLM_MODEL`: the libraries of OpenAI (and the APIs compatible with it), Anthropic, Google, Mistral and Groq are installed; for another one add its extra in `requirements.txt`. The model has to handle tool calls and images. A small, cheap one is a good start.

For Cloudflare Workers AI use `cloudflare:@cf/meta/llama-4-scout-17b-16e-instruct` (the Cloudflare model for which Pydantic AI allows both tools and images), with the API token in `LLM_API_KEY` and `https://api.cloudflare.com/client/v4/accounts/<account id>` in `LLM_BASE_URL`. Free plans have their own terms: check that they allow what you do with the bot.

## Cost and access

With a paid provider every request is charged to your account, and anybody who finds the bot's name can write to it. Set `ALLOWED_USERS` to keep it among friends, and a spending limit with the provider.

The bot counts one request per text message or captioned photo or album sent to the model. Photos without instructions are free to send. If the agent fails without producing any images, the bot restores the request to your allowance. Provider charges may still apply.

The bot warns you at 5 and 1 requests left. The counter resets at midnight on the server and when the bot restarts.

## What it keeps

In memory, the bot keeps the last 6 exchanges, 8 uploaded photos and 6 interactive results per chat, including the rendered JPEGs. Telegram delivers messages and photos. The model receives text, recent history and photo previews. The meme server receives searches and the render inputs, including any photos used. Clearing local memory does not remove Telegram messages or data already sent to these services.

The bot works in private chats only. Its interface follows the Telegram language
(Italian or English, with English as the fallback). The model replies in the language you write in.

## Code

| File | What it does |
|---|---|
| `bot/telegram.py` | messages, photos, albums, who can use it |
| `bot/messages.py` | translations of the Telegram interface |
| `bot/keyboards.py` | inline buttons for help, template selection and edits |
| `bot/agent.py` | the instructions of the model and the server's tools |
| `bot/model.py` | the model of the provider you chose |
| `bot/chats.py` | what is remembered of each chat |
| `bot/photos.py` | the photos sent in chat |
| `bot/progress.py` | a silent status message after three seconds, updated as work progresses and removed on completion |
| `bot/config.py` | the settings |

The model never handles files or addresses: it names the photos of the chat (`photo:1`), and the bot puts their content into the call to the server. Anything else it tries to pass as a picture is refused, so that nobody can make the server read a file of the computer it runs on.

## Tests

```bash
pytest
```

They need no token, no key and no server: Telegram, the model and Il Mematore are replaced by stand-ins.
