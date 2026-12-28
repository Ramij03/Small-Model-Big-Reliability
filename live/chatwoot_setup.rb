# Runs inside Chatwoot. Creates the shop's chat box and the agent's bot, and prints the settings they need. Safe to run again.
# No greeting: only the model writes to customers. The notice stands above the chat, where they read it before they write.
account = Account.first
inbox = account.inboxes.find_by(channel_type: 'Channel::WebWidget')
unless inbox
  channel = Channel::WebWidget.create!(account: account, website_url: 'http://localhost:8000')
  inbox = account.inboxes.create!(name: 'Shop website', channel: channel)
end
inbox.update!(enable_email_collect: false, greeting_enabled: false)
inbox.channel.update!(welcome_title: 'AI support agent of a demo shop',
  welcome_tagline: 'The orders are made up and messages are recorded. Please do not send real personal details.')
bot = account.agent_bots.find_or_create_by!(name: 'Shop agent') { |b| b.outgoing_url = 'http://host.docker.internal:8100'; b.description = 'Answers customers first' }
AgentBotInbox.find_or_create_by!(inbox: inbox, agent_bot: bot, account: account)
puts "\nPut these in .env.live:\nCHATWOOT_ACCOUNT=#{account.id}\nCHATWOOT_BOT_TOKEN=#{bot.access_token.token}\nCHATWOOT_BOT_SECRET=#{bot.secret}"
puts "\nPut this in .env.shop:\nCHATWOOT_WEBSITE_TOKEN=#{inbox.channel.website_token}"
