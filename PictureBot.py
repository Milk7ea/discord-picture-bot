import discord
from discord.ext import commands
import sqlite3
import os
from discord import app_commands
from discord.ui import View, Select, Button, Modal, TextInput

# ===== ここを自分の環境に合わせて書き換える =====
TOKEN = os.getenv("DISCORD_TOKEN")          # Railwayを使う場合は環境変数にする
REGISTER_CHANNEL_ID = 1583506624063209493     # 画像登録チャンネルのIDに書き換える
OKAZU_CHANNEL_ID = 1583506665871908914        # おかずチャンネルのIDに書き換える
ADMIN_IDS = [1336399525102882878]             # あなたのユーザーIDに書き換える
# ==============================================

def init_db():
    conn = sqlite3.connect("images.db")
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS images (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        message_id INTEGER,
        channel_id INTEGER,
        image_url TEXT,
        tags TEXT,
        sns TEXT,
        account_name TEXT,
        account_id TEXT
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS tags (name TEXT PRIMARY KEY)''')
    conn.commit()
    conn.close()

init_db()

intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix="!", intents=intents)

@bot.event
async def on_ready():
    print(f"{bot.user} ログインしました")
    await bot.tree.sync()

class AccountModal(Modal, title="垢名とID"):
    name = TextInput(label="垢名", required=False)
    aid = TextInput(label="ID / ハンドル", required=False)

    async def on_submit(self, interaction: discord.Interaction):
        self.view.account_name = self.name.value
        self.view.account_id = self.aid.value
        await interaction.response.send_message("入力しました", ephemeral=True)

class RegisterView(View):
    def __init__(self, message_id, channel_id, image_urls):
        super().__init__(timeout=600)
        self.message_id = message_id
        self.channel_id = channel_id
        self.image_urls = image_urls
        self.selected_tags = []
        self.selected_sns = None
        self.account_name = ""
        self.account_id = ""

        # タグ選択
        conn = sqlite3.connect("images.db")
        c = conn.cursor()
        c.execute("SELECT name FROM tags")
        tags = [row[0] for row in c.fetchall()]
        conn.close()
        tag_options = [discord.SelectOption(label=t) for t in tags] or [discord.SelectOption(label="タグなし")]
        self.tag_select = Select(placeholder="タグを選択（最大3つ）", max_values=min(3, len(tag_options)), options=tag_options)
        self.tag_select.callback = self.tag_callback
        self.add_item(self.tag_select)

        # SNS選択
        sns_options = [
            discord.SelectOption(label="Twitter / X"),
            discord.SelectOption(label="Instagram"),
            discord.SelectOption(label="TikTok"),
            discord.SelectOption(label="Fantia"),
            discord.SelectOption(label="Fanbox"),
            discord.SelectOption(label="Pixiv"),
            discord.SelectOption(label="その他"),
        ]
        self.sns_select = Select(placeholder="SNSを選択", options=sns_options)
        self.sns_select.callback = self.sns_callback
        self.add_item(self.sns_select)

    async def tag_callback(self, interaction: discord.Interaction):
        self.selected_tags = self.tag_select.values
        await interaction.response.defer()

    async def sns_callback(self, interaction: discord.Interaction):
        self.selected_sns = self.sns_select.values[0]
        await interaction.response.defer()

    @discord.ui.button(label="垢名・IDを入力", style=discord.ButtonStyle.secondary)
    async def input_btn(self, interaction: discord.Interaction, button: Button):
        modal = AccountModal()
        modal.view = self
        await interaction.response.send_modal(modal)

    @discord.ui.button(label="登録する", style=discord.ButtonStyle.success)
    async def register_btn(self, interaction: discord.Interaction, button: Button):
        tags_str = ",".join(self.selected_tags)
        conn = sqlite3.connect("images.db")
        c = conn.cursor()
        for url in self.image_urls:
            c.execute("INSERT INTO images (message_id, channel_id, image_url, tags, sns, account_name, account_id) VALUES (?,?,?,?,?,?,?)",
                      (self.message_id, self.channel_id, url, tags_str, self.selected_sns or "", self.account_name, self.account_id))
        conn.commit()
        conn.close()
        await interaction.response.send_message(
            f"登録完了\nタグ: {tags_str or 'なし'}\nSNS: {self.selected_sns or 'なし'}\n垢名: {self.account_name or 'なし'}\nID: {self.account_id or 'なし'}",
            ephemeral=True
        )
        self.stop()

@bot.event
async def on_message(message):
    if message.author.bot or not message.attachments:
        return
    if message.channel.id == REGISTER_CHANNEL_ID:
        urls = [a.url for a in message.attachments if a.content_type and a.content_type.startswith("image")]
        if urls:
            view = RegisterView(message.id, message.channel.id, urls)
            await message.reply("登録フォームです", view=view)
    await bot.process_commands(message)

@bot.tree.command(name="tag_add")
@app_commands.describe(tag="追加するタグ")
async def tag_add(interaction: discord.Interaction, tag: str):
    await interaction.response.defer(ephemeral=True)  # まずすぐに応答する
    if interaction.user.id not in ADMIN_IDS:
        return await interaction.followup.send("権限なし", ephemeral=True)
    conn = sqlite3.connect("images.db")
    c = conn.cursor()
    try:
        c.execute("INSERT INTO tags VALUES (?)", (tag,))
        conn.commit()
        await interaction.followup.send(f"「{tag}」を追加しました", ephemeral=True)
    except:
        await interaction.followup.send("既に存在します", ephemeral=True)
    finally:
        conn.close()

@bot.tree.command(name="tag_remove")
@app_commands.describe(tag="削除するタグ")
async def tag_remove(interaction: discord.Interaction, tag: str):
    if interaction.user.id not in ADMIN_IDS:
        return await interaction.response.send_message("権限なし", ephemeral=True)
    conn = sqlite3.connect("images.db")
    c = conn.cursor()
    c.execute("DELETE FROM tags WHERE name=?", (tag,))
    conn.commit()
    conn.close()
    await interaction.response.send_message(f"「{tag}」を削除しました")

@bot.tree.command(name="tag_list")
async def tag_list(interaction: discord.Interaction):
    conn = sqlite3.connect("images.db")
    c = conn.cursor()
    c.execute("SELECT name FROM tags")
    tags = [r[0] for r in c.fetchall()]
    conn.close()
    await interaction.response.send_message("\n".join(tags) or "タグなし")

@bot.tree.command(name="search")
@app_commands.describe(tag="検索するタグ")
async def search(interaction: discord.Interaction, tag: str):
    if interaction.channel.id != OKAZU_CHANNEL_ID:
        return await interaction.response.send_message("おかずチャンネルで使ってください", ephemeral=True)
    
    conn = sqlite3.connect("images.db")
    c = conn.cursor()
    c.execute("SELECT image_url, sns, account_name, account_id FROM images WHERE tags LIKE ?", (f"%{tag}%",))
    results = c.fetchall()
    conn.close()
    
    if not results:
        return await interaction.response.send_message("見つかりませんでした")
    
    # スレッドを作成
    thread = await interaction.channel.create_thread(
        name=f"{tag} の検索結果",
        type=discord.ChannelType.public_thread,
        auto_archive_duration=60
    )
    
    await interaction.response.send_message(f"「{tag}」の検索結果をスレッドに投稿しました → {thread.mention}")
    
    for url, sns, name, aid in results[:20]:
        info = f"{sns or 'SNSなし'} | {name or '名前なし'} | {aid or 'IDなし'}"
        await thread.send(f"{info}\n{url}")
bot.run(TOKEN)
