# The live version

A customer writes in the chat box of a WooCommerce shop. The agent looks up the order, changes an address or asks for a refund. A person approves each refund in Chatwoot and can take over any chat. Langfuse records every step.

Everything runs on your computer except Langfuse. The orders are made up, and no payment company is connected, so no money moves. The scores in the main README belong to the benchmark. Nobody has measured this version as a whole. Its check on made-up promises was measured on the benchmark's store, see the main README.

You need a computer with 16 GB of memory, Docker with 3 GB of it, [uv](https://docs.astral.sh/uv/), [Ollama](https://ollama.com) and a free [Langfuse](https://langfuse.com) account. Run every command in the main folder of the project.

Tried on a Mac with Docker Desktop, Chatwoot 4.21.0, WordPress 7.2, WooCommerce 11.4.1 and MCP Adapter 0.7.4. On Linux, containers cannot reach the agent at 127.0.0.1 without more settings.

## Set it up once

1. Make the passwords:

```bash
p=$(openssl rand -hex 24); printf 'WORDPRESS_DB_PASSWORD=%s\nMARIADB_PASSWORD=%s\nSHOP_ADMIN_PASSWORD=%s\n' $p $p $(openssl rand -hex 16) > .env.shop
printf 'SECRET_KEY_BASE=%s\nPOSTGRES_PASSWORD=%s\nREDIS_PASSWORD=%s\n' $(openssl rand -hex 64) $(openssl rand -hex 24) $(openssl rand -hex 24) > .env.chatwoot
touch .env.live && chmod 600 .env.shop .env.chatwoot .env.live
```

2. Start the shop and the inbox. The first start downloads about 1 GB:

```bash
docker compose -f live/compose.yaml up -d
```

3. Open http://localhost:3000 and create your Chatwoot account. Then create the chat box and the bot. The command prints four settings and says where they go:

```bash
docker compose -f live/compose.yaml exec -T chatwoot bundle exec rails runner - < live/chatwoot_setup.rb
```

4. Install the shop, fill it with made-up orders and create the agent's user. The last command prints `SHOP_KEY` for `.env.live`:

```bash
alias wp='docker compose -f live/compose.yaml run --rm -T wp'
wp sh -c 'wp core install --url=http://localhost:8000 --title="Small Big Shop" --admin_user=shop-admin --admin_password="$SHOP_ADMIN_PASSWORD" --admin_email=admin@example.com --skip-email'
wp wp plugin install mcp-adapter --version=0.7.4 --activate
wp wp plugin install woocommerce --version=11.4.1 --activate
wp wp plugin list    # WooCommerce finishes its setup here, and this command prints nothing
wp wp rewrite structure '/%postname%/'
uv run python -m live.fill_shop
wp wp eval-file /live/agent_user.php
```

5. Fill in the rest of `.env.live`. `.env.example` lists every line. Then create the small model (7.6 GB download):

```bash
ollama create qwen3.5-9b-16k -f Modelfile
```

6. Start the shop again, so that it reads the chat box's setting:

```bash
docker compose -f live/compose.yaml up -d
```

## Run it

Start Ollama first, for example with `OLLAMA_KEEP_ALIVE=5s ollama serve`. The model then leaves the memory 5 seconds after each answer, and comes back when it is needed. Then:

```bash
docker compose -f live/compose.yaml up -d
uv run --env-file .env.live python -m live.bot
```

Write to the agent at http://localhost:8000 and watch the inbox at http://localhost:3000. When a refund waits, open its chat, choose **Private Note** and write `approve #123` or `deny #123`. The model then tells the customer, so it must be running when you decide. If it cannot, a note says that the customer has not been told, and you can write the same note again.

Only the model writes to customers. A message that promises something the store never said is not sent, and the model writes it again. After two such messages the chat goes to a person. When the agent or the model is off, the chat goes to a person and the customer gets no reply until that person writes.

Close other large apps first. On a 16 GB laptop, free memory fell to 13% while the model was working.

## Before you put this online

- Remove `SAFE_FETCH_ALLOW_PRIVATE_NETWORK` from `compose.yaml`. It lets Chatwoot open private addresses.
- Limit how often someone can ask about an order, or let customers log in. Order numbers are easy to guess, so anyone who knows a customer's email can find their orders and change the address of one that is not sent yet.
- Remove `WP_ENVIRONMENT_TYPE: local`. It lets the agent's key travel without https.
