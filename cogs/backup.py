from __future__ import annotations
from pathlib import Path
from typing import Optional
import discord
from discord import app_commands
from discord.ext import commands
import config
from utils.backup import BackupService
from utils.guild import is_staff, lang_option, send
from utils.i18n import bi, resolve, tx
from utils.theme import err, ok

class BackupRestoreView(discord.ui.View):
    def __init__(self, service, path: Path, lang: str, guild_id: int):
        super().__init__(timeout=60)
        self.service, self.path, self.lang, self.guild_id = service, path, lang, guild_id
        self.confirm.label = tx(lang, "ยืนยันกู้คืน", "Confirm restore")
        self.cancel.label = tx(lang, "ยกเลิก", "Cancel")

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if not is_staff(interaction.user) or interaction.guild_id != self.guild_id:
            await send(interaction, content=tx(self.lang, "ไม่มีสิทธิ์ยืนยันคำขอนี้", "You cannot confirm this restore."))
            return False
        return True

    @discord.ui.button(label="Confirm restore", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
        try:
            pre = self.service.restore_backup(self.path, confirm=True)
        except Exception as exc:
            return await send(interaction, embed=err(tx(self.lang, f"กู้คืนไม่สำเร็จ: {exc}", f"Restore failed: {exc}")))
        self.stop()
        await send(interaction, embed=ok(tx(self.lang, f"กู้คืนแล้ว สำรองฐานเดิมไว้ที่ {pre.name}", f"Restore complete. Previous database backed up as {pre.name}.")))

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.stop()
        await send(interaction, content=tx(self.lang, "ยกเลิกการกู้คืนแล้ว", "Restore cancelled."))

class Backup(commands.Cog):
    def __init__(self, bot):
        self.bot, self.db = bot, bot.db
        self.service = BackupService(bot.db, Path(config.BACKUP_DIR), config.BACKUP_KEEP)

    @app_commands.command(name="backup-create", description=bi("Create a local SQLite backup", "สร้างไฟล์สำรอง SQLite ในเครื่อง"))
    @lang_option
    async def create(self, interaction: discord.Interaction, language: Optional[app_commands.Choice[str]] = None):
        lang = resolve(self.db, interaction, language)
        if not is_staff(interaction.user): return await send(interaction, embed=err(tx(lang, "เฉพาะสตาฟฟ์ใช้ได้", "Staff only.")))
        try: path = self.service.create_backup()
        except Exception as exc: return await send(interaction, embed=err(tx(lang, f"สำรองไม่สำเร็จ: {exc}", f"Backup failed: {exc}")))
        await send(interaction, embed=ok(tx(lang, f"สร้างไฟล์สำรองแล้ว: `{path.name}`", f"Backup created: `{path.name}`")))

    @app_commands.command(name="backup-list", description=bi("List local backups", "ดูไฟล์สำรองในเครื่อง"))
    @lang_option
    async def listing(self, interaction: discord.Interaction, language: Optional[app_commands.Choice[str]] = None):
        lang = resolve(self.db, interaction, language)
        if not is_staff(interaction.user): return await send(interaction, embed=err(tx(lang, "เฉพาะสตาฟฟ์ใช้ได้", "Staff only.")))
        items = self.service.list_backups()
        text = "\n".join(f"`{item.path.name}` · {item.size} bytes" for item in items) or tx(lang, "ยังไม่มีไฟล์สำรอง", "No backups found.")
        await send(interaction, content=text)

    @app_commands.command(name="backup-restore", description=bi("Restore a local SQLite backup", "กู้คืนฐานข้อมูลจากไฟล์สำรอง"))
    @app_commands.describe(filename=bi("Backup filename from backup-list", "ชื่อไฟล์จาก backup-list"))
    @lang_option
    async def restore(self, interaction: discord.Interaction, filename: str, language: Optional[app_commands.Choice[str]] = None):
        lang = resolve(self.db, interaction, language)
        if not is_staff(interaction.user): return await send(interaction, embed=err(tx(lang, "เฉพาะสตาฟฟ์ใช้ได้", "Staff only.")))
        if Path(filename).name != filename:
            return await send(interaction, embed=err(tx(lang, "ระบุเฉพาะชื่อไฟล์สำรอง", "Enter a backup filename only.")))
        path = self.service.backup_dir / filename
        if not self.service.validate_backup(path):
            return await send(interaction, embed=err(tx(lang, "ไฟล์สำรองไม่ถูกต้อง", "Invalid backup file.")))
        view = BackupRestoreView(self.service, path, lang, interaction.guild_id)
        await send(interaction, content=tx(lang, f"ยืนยันกู้คืน `{path.name}` หรือไม่? จะสำรองฐานข้อมูลปัจจุบันก่อน", f"Restore `{path.name}`? The current database will be backed up first."), view=view)

async def setup(bot):
    await bot.add_cog(Backup(bot))
