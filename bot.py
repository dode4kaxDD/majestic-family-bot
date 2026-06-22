from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path

import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv


load_dotenv()

TOKEN = os.getenv("DISCORD_TOKEN")
ADMIN_CHANNEL_ID = int(os.getenv("ADMIN_CHANNEL_ID", "0") or "0")
ACCEPTED_ROLE_ID = int(os.getenv("ACCEPTED_ROLE_ID", "0") or "0")
WELCOME_CHANNEL_ID = int(os.getenv("WELCOME_CHANNEL_ID", "0") or "0")
WELCOME_IMAGE_URL = os.getenv("WELCOME_IMAGE_URL", "").strip()
WELCOME_IMAGE_CHANNEL_ID = int(os.getenv("WELCOME_IMAGE_CHANNEL_ID", "0") or "0")
WELCOME_IMAGE_MESSAGE_ID = int(os.getenv("WELCOME_IMAGE_MESSAGE_ID", "0") or "0")
GUILD_ID = os.getenv("GUILD_ID")
WELCOME_MESSAGE_ID_FILE = Path("data/welcome_message_id.txt")


class ApplicationModal(discord.ui.Modal, title="Заявка в семью"):
    static = discord.ui.TextInput(
        label="Статик",
        placeholder="Например: 123456",
        max_length=32,
    )
    nick = discord.ui.TextInput(
        label="Ник",
        placeholder="Например: Ivan_Family",
        max_length=64,
    )
    real_name = discord.ui.TextInput(
        label="Имя в жизни",
        placeholder="Например: Иван",
        max_length=64,
    )
    screenshot = discord.ui.TextInput(
        label="Ссылка на скриншот персонажей",
        placeholder="Ссылка на imgur / discord attachment / любой хостинг",
        max_length=300,
    )

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await send_application(
            interaction=interaction,
            static=str(self.static.value),
            nick=str(self.nick.value),
            real_name=str(self.real_name.value),
            screenshot_url=str(self.screenshot.value),
        )


class ApplicationView(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Подать заявку",
        style=discord.ButtonStyle.success,
        custom_id="family_application_button",
    )
    async def apply_button(
        self,
        interaction: discord.Interaction,
        _: discord.ui.Button,
    ) -> None:
        await interaction.response.send_modal(ApplicationModal())


class ApplicationDecisionView(discord.ui.View):
    def __init__(self, applicant_id: int) -> None:
        super().__init__(timeout=None)
        self.applicant_id = applicant_id

    async def send_result(
        self,
        interaction: discord.Interaction,
        accepted: bool,
    ) -> None:
        applicant = await bot.fetch_user(self.applicant_id)
        result_text = "Вы приняты в семью. Поздравляем!" if accepted else "Вам отказано в заявке."
        status_text = "Принята" if accepted else "Отказано"
        status_color = discord.Color.green() if accepted else discord.Color.red()
        nickname_result = ""
        role_result = ""

        try:
            await applicant.send(result_text)
        except discord.Forbidden:
            await interaction.response.send_message(
                "Решение сохранено, но не смог написать игроку в ЛС. У него закрыты личные сообщения.",
                ephemeral=True,
            )
        else:
            await interaction.response.send_message(
                f"Игроку отправлено в ЛС: {result_text}",
                ephemeral=True,
            )

        if interaction.message and interaction.message.embeds:
            embed = interaction.message.embeds[0]
            if accepted:
                nickname_result = await update_member_nickname(interaction, embed)
                role_result = await give_accepted_role(interaction, embed)

            embed.color = status_color
            embed.add_field(name="Статус", value=status_text, inline=True)
            embed.add_field(name="Решил админ", value=interaction.user.mention, inline=True)
            if nickname_result:
                embed.add_field(name="Ник на сервере", value=nickname_result, inline=False)
            if role_result:
                embed.add_field(name="Роль", value=role_result, inline=False)

            for item in self.children:
                if isinstance(item, discord.ui.Button):
                    item.disabled = True

            await interaction.message.edit(embed=embed, view=self)

    @discord.ui.button(label="Принять", style=discord.ButtonStyle.success)
    async def accept_button(
        self,
        interaction: discord.Interaction,
        _: discord.ui.Button,
    ) -> None:
        await self.send_result(interaction, accepted=True)

    @discord.ui.button(label="Отказать", style=discord.ButtonStyle.danger)
    async def deny_button(
        self,
        interaction: discord.Interaction,
        _: discord.ui.Button,
    ) -> None:
        await self.send_result(interaction, accepted=False)


class FamilyBot(commands.Bot):
    def __init__(self) -> None:
        intents = discord.Intents.default()
        super().__init__(command_prefix="!", intents=intents)
        self.welcome_panel_synced = False

    async def setup_hook(self) -> None:
        self.add_view(ApplicationView())
        if GUILD_ID:
            guild = discord.Object(id=int(GUILD_ID))
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
        else:
            await self.tree.sync()


bot = FamilyBot()


def build_application_embed(
    applicant: discord.abc.User,
    static: str,
    nick: str,
    real_name: str,
    screenshot_url: str,
) -> discord.Embed:
    embed = discord.Embed(
        title="Новая заявка в семью",
        color=discord.Color.green(),
        timestamp=datetime.now(timezone.utc),
    )
    embed.add_field(name="Статик", value=static, inline=True)
    embed.add_field(name="Ник", value=nick, inline=True)
    embed.add_field(name="Имя в жизни", value=real_name, inline=True)
    embed.add_field(name="Discord", value=applicant.mention, inline=False)
    embed.add_field(name="ID Discord", value=str(applicant.id), inline=True)
    embed.add_field(name="Скриншот", value=screenshot_url, inline=False)
    embed.set_footer(text="Majestic RP Family Bot")

    if screenshot_url.startswith(("http://", "https://")):
        embed.set_image(url=screenshot_url)

    return embed


def build_panel_embed(image_url: str | None = None) -> discord.Embed:
    embed = discord.Embed(
        title="Заявка в семью",
        description="Нажми кнопку ниже и заполни данные для администрации.",
        color=discord.Color.blurple(),
    )
    if image_url:
        embed.set_image(url=image_url)
    return embed


def read_welcome_message_id() -> int | None:
    if not WELCOME_MESSAGE_ID_FILE.exists():
        return None

    try:
        return int(WELCOME_MESSAGE_ID_FILE.read_text(encoding="utf-8").strip())
    except ValueError:
        return None


def save_welcome_message_id(message_id: int) -> None:
    WELCOME_MESSAGE_ID_FILE.parent.mkdir(parents=True, exist_ok=True)
    WELCOME_MESSAGE_ID_FILE.write_text(str(message_id), encoding="utf-8")


def is_welcome_panel_message(message: discord.Message) -> bool:
    if bot.user and message.author.id != bot.user.id:
        return False

    has_panel_embed = any(embed.title == "Заявка в семью" for embed in message.embeds)
    if not has_panel_embed:
        return False

    for row in message.components:
        for component in row.children:
            if getattr(component, "custom_id", None) == "family_application_button":
                return True

    return False


async def fetch_messageable_channel(channel_id: int) -> object | None:
    channel = bot.get_channel(channel_id)
    if channel is None:
        channel = await bot.fetch_channel(channel_id)
    return channel if hasattr(channel, "send") else None


async def resolve_welcome_image_url(channel: object) -> str | None:
    if WELCOME_IMAGE_URL.startswith(("http://", "https://")):
        return WELCOME_IMAGE_URL

    image_channel = channel
    if WELCOME_IMAGE_CHANNEL_ID:
        image_channel = await fetch_messageable_channel(WELCOME_IMAGE_CHANNEL_ID)

    if image_channel is None:
        print("Welcome image channel is not accessible.", flush=True)
        return None

    if not WELCOME_IMAGE_MESSAGE_ID or not hasattr(image_channel, "fetch_message"):
        return None

    try:
        message = await image_channel.fetch_message(WELCOME_IMAGE_MESSAGE_ID)
    except (discord.NotFound, discord.Forbidden, discord.HTTPException):
        print("Welcome image message was not found or is not accessible.", flush=True)
        return None

    for attachment in message.attachments:
        if attachment.content_type and attachment.content_type.startswith("image/"):
            return attachment.url

    print("Welcome image message has no image attachments.", flush=True)
    return None


async def sync_welcome_panel() -> None:
    if not WELCOME_CHANNEL_ID:
        print("WELCOME_CHANNEL_ID is empty, welcome panel was not sent.", flush=True)
        return

    channel = await fetch_messageable_channel(WELCOME_CHANNEL_ID)
    if channel is None:
        print("WELCOME_CHANNEL_ID is not a messageable channel.", flush=True)
        return

    image_url = await resolve_welcome_image_url(channel)
    embed = build_panel_embed(image_url)
    message_id = read_welcome_message_id()

    if message_id and hasattr(channel, "fetch_message"):
        try:
            message = await channel.fetch_message(message_id)
        except (discord.NotFound, discord.Forbidden, discord.HTTPException):
            message = None
        else:
            await message.edit(embed=embed, view=ApplicationView())
            print(f"Welcome panel updated: {message.jump_url}", flush=True)
            return

    if hasattr(channel, "history"):
        async for message in channel.history(limit=50):
            if is_welcome_panel_message(message):
                await message.edit(embed=embed, view=ApplicationView())
                save_welcome_message_id(message.id)
                print(f"Existing welcome panel found and updated: {message.jump_url}", flush=True)
                return

    message = await channel.send(embed=embed, view=ApplicationView())
    save_welcome_message_id(message.id)
    print(f"Welcome panel sent: {message.jump_url}", flush=True)


def build_channel_link(guild_id: int | None, channel_id: int) -> str:
    if not guild_id:
        return f"`{channel_id}`"
    return f"https://discord.com/channels/{guild_id}/{channel_id}"


def get_embed_field(embed: discord.Embed, field_name: str) -> str | None:
    for field in embed.fields:
        if field.name == field_name:
            return str(field.value)
    return None


async def update_member_nickname(
    interaction: discord.Interaction,
    embed: discord.Embed,
) -> str:
    if interaction.guild is None:
        return "Не изменен: заявка рассмотрена не на сервере."

    applicant_id = get_embed_field(embed, "ID Discord")
    static = get_embed_field(embed, "Статик")
    nick = get_embed_field(embed, "Ник")
    real_name = get_embed_field(embed, "Имя в жизни")

    if not applicant_id or not static or not nick or not real_name:
        return "Не изменен: в заявке не хватает данных."

    new_nickname = f"{nick} | {static} | {real_name}"
    if len(new_nickname) > 32:
        return f"Не изменен: `{new_nickname}` длиннее 32 символов."

    try:
        member = await interaction.guild.fetch_member(int(applicant_id))
        await member.edit(nick=new_nickname, reason="Заявка в семью принята")
    except discord.Forbidden:
        return "Не изменен: у бота нет прав или его роль ниже роли игрока."
    except discord.NotFound:
        return "Не изменен: игрок не найден на сервере."
    except discord.HTTPException:
        return "Не изменен: Discord отклонил изменение ника."

    return f"Изменен на `{new_nickname}`"


async def give_accepted_role(
    interaction: discord.Interaction,
    embed: discord.Embed,
) -> str:
    if interaction.guild is None:
        return "Не выдана: заявка рассмотрена не на сервере."

    applicant_id = get_embed_field(embed, "ID Discord")
    if not applicant_id:
        return "Не выдана: в заявке нет ID Discord."

    role = interaction.guild.get_role(ACCEPTED_ROLE_ID)
    if role is None:
        return "Не выдана: роль `завет` не найдена."

    try:
        member = await interaction.guild.fetch_member(int(applicant_id))
        await member.add_roles(role, reason="Заявка в семью принята")
    except discord.Forbidden:
        return "Не выдана: у бота нет прав или его роль ниже роли `завет`."
    except discord.NotFound:
        return "Не выдана: игрок не найден на сервере."
    except discord.HTTPException:
        return "Не выдана: Discord отклонил выдачу роли."

    return f"Выдана роль {role.mention}"


async def send_application(
    interaction: discord.Interaction,
    static: str,
    nick: str,
    real_name: str,
    screenshot_url: str,
) -> None:
    if not ADMIN_CHANNEL_ID:
        await interaction.response.send_message(
            "Канал админов не настроен. Укажи ADMIN_CHANNEL_ID в .env.",
            ephemeral=True,
        )
        return

    channel = await fetch_messageable_channel(ADMIN_CHANNEL_ID)
    if channel is None:
        await interaction.response.send_message(
            "Не смог отправить заявку: ADMIN_CHANNEL_ID не является текстовым каналом.",
            ephemeral=True,
        )
        return

    embed = build_application_embed(
        applicant=interaction.user,
        static=static,
        nick=nick,
        real_name=real_name,
        screenshot_url=screenshot_url,
    )
    try:
        await channel.send(
            content="@here Новая заявка в семью",
            embed=embed,
            view=ApplicationDecisionView(interaction.user.id),
            allowed_mentions=discord.AllowedMentions(everyone=True),
        )
    except discord.Forbidden:
        await interaction.response.send_message(
            "Не смог отправить заявку в админ-канал. Проверь, что у бота есть права "
            "`Просматривать канал` и `Отправлять сообщения` в канале заявок.",
            ephemeral=True,
        )
        return
    except discord.HTTPException:
        await interaction.response.send_message(
            "Discord не принял заявку из-за временной ошибки. Попробуй еще раз чуть позже.",
            ephemeral=True,
        )
        return

    await interaction.response.send_message(
        "Заявка отправлена администрации. Спасибо!",
        ephemeral=True,
    )


@bot.event
async def on_ready() -> None:
    print(f"Logged in as {bot.user} ({bot.user.id})", flush=True)
    if not bot.welcome_panel_synced:
        bot.welcome_panel_synced = True
        await sync_welcome_panel()


@bot.tree.command(name="zayavka", description="Подать заявку в семью Majestic RP")
@app_commands.describe(
    static="Твой статик",
    nick="Твой ник на сервере",
    real_name="Твое имя в жизни",
    screenshot="Скриншот персонажей",
)
async def zayavka(
    interaction: discord.Interaction,
    static: str,
    nick: str,
    real_name: str,
    screenshot: discord.Attachment,
) -> None:
    if screenshot.content_type and not screenshot.content_type.startswith("image/"):
        await interaction.response.send_message(
            "Прикрепи именно изображение со скриншотом персонажей.",
            ephemeral=True,
        )
        return

    await send_application(
        interaction=interaction,
        static=static,
        nick=nick,
        real_name=real_name,
        screenshot_url=screenshot.url,
    )


@bot.tree.command(name="panel", description="Отправить панель заявки")
@app_commands.default_permissions(manage_guild=True)
async def panel(interaction: discord.Interaction) -> None:
    await interaction.response.send_message(embed=build_panel_embed(), view=ApplicationView())


@bot.tree.command(
    name="welcome_panel",
    description="Отправить сообщение с кнопкой заявки в приветственный канал",
)
@app_commands.default_permissions(manage_guild=True)
async def welcome_panel(interaction: discord.Interaction) -> None:
    if not WELCOME_CHANNEL_ID:
        await interaction.response.send_message(
            "Приветственный канал не настроен. Укажи WELCOME_CHANNEL_ID в .env.",
            ephemeral=True,
        )
        return

    channel = await fetch_messageable_channel(WELCOME_CHANNEL_ID)
    if channel is None:
        await interaction.response.send_message(
            "Не смог отправить панель: WELCOME_CHANNEL_ID не является текстовым каналом.",
            ephemeral=True,
        )
        return

    image_url = await resolve_welcome_image_url(channel)
    embed = build_panel_embed(image_url)

    if hasattr(channel, "history"):
        async for message in channel.history(limit=50):
            if is_welcome_panel_message(message):
                await message.edit(embed=embed, view=ApplicationView())
                save_welcome_message_id(message.id)
                await interaction.response.send_message(
                    "Панель заявки уже была в приветственном канале, я ее обновил.",
                    ephemeral=True,
                )
                return

    message = await channel.send(embed=embed, view=ApplicationView())
    save_welcome_message_id(message.id)
    await interaction.response.send_message(
        "Панель заявки отправлена в приветственный канал.",
        ephemeral=True,
    )


@bot.tree.command(
    name="setup_links",
    description="Получить в ЛС ссылки на приветственный канал и админ-чат",
)
@app_commands.default_permissions(manage_guild=True)
async def setup_links(interaction: discord.Interaction) -> None:
    if not ADMIN_CHANNEL_ID or not WELCOME_CHANNEL_ID:
        await interaction.response.send_message(
            "Сначала укажи ADMIN_CHANNEL_ID и WELCOME_CHANNEL_ID в .env.",
            ephemeral=True,
        )
        return

    guild_id = interaction.guild_id or int(GUILD_ID or 0) or None
    message = (
        "Ссылки на каналы бота:\n\n"
        f"Приветственный канал: {build_channel_link(guild_id, WELCOME_CHANNEL_ID)}\n"
        f"Админ-чат заявок: {build_channel_link(guild_id, ADMIN_CHANNEL_ID)}\n\n"
        "В админ-чате под каждой заявкой будут кнопки `Принять` и `Отказать`."
    )

    try:
        await interaction.user.send(message)
    except discord.Forbidden:
        await interaction.response.send_message(
            "Не смог отправить ЛС. Открой личные сообщения от участников сервера и попробуй снова.",
            ephemeral=True,
        )
        return

    await interaction.response.send_message(
        "Отправил ссылки тебе в ЛС.",
        ephemeral=True,
    )


if not TOKEN:
    raise RuntimeError("DISCORD_TOKEN is empty. Fill it in .env")

bot.run(TOKEN)
