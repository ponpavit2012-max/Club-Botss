from __future__ import annotations
from typing import Optional
import time
import discord
from discord import app_commands
from discord.ext import commands
from utils.guild import is_staff, lang_option, send
from utils.i18n import bi, resolve, tx
from utils.theme import Color, make_embed, ok, err, trunc

class MatchNotes(commands.Cog):
 @staticmethod
 def build_note_embeds(guild,lang,match_ref,rows):
  embeds=[]
  description=""
  for row in rows:
   entry=f"**#{row['id']}** · <@{row['author_id']}> · {tx(lang,'สตาฟฟ์เท่านั้น','Staff only') if row['visibility']=='staff' else tx(lang,'ทุกคน','Everyone')}\n{row['body']}"
   if description and len(description)+2+len(entry)>4000:
    embed=make_embed(guild,"MATCH NOTES",color=Color.BRAND,title=tx(lang,f"โน้ตหลังเกม: {match_ref}",f"Match notes: {match_ref}"))
    embed.description=description
    embeds.append(embed)
    description=""
   description=(description+"\n\n" if description else "")+entry
  if description or not embeds:
   embed=make_embed(guild,"MATCH NOTES",color=Color.BRAND,title=tx(lang,f"โน้ตหลังเกม: {match_ref}",f"Match notes: {match_ref}"))
   embed.description=description or tx(lang,"ยังไม่มีโน้ตที่ดูได้","No visible notes.")
   embeds.append(embed)
  return embeds

 def __init__(self,bot): self.bot,self.db=bot,bot.db
 @app_commands.command(name="match-note",description=bi("Create a post-match note","เขียนโน้ตหลังเกม"))
 @app_commands.describe(match_ref=bi("Match reference or opponent","เลขอ้างอิงหรือชื่อคู่แข่ง"),body=bi("Note text","ข้อความโน้ต"),visibility=bi("Who can read this note?","ใครอ่านโน้ตนี้ได้?"))
 @app_commands.choices(visibility=[app_commands.Choice(name=bi("Staff only","สตาฟฟ์เท่านั้น"),value="staff"),app_commands.Choice(name=bi("Everyone","ทุกคน"),value="public")])
 @lang_option
 async def create(self,interaction:discord.Interaction,match_ref:str,body:str,visibility:app_commands.Choice[str]|None=None,language:Optional[app_commands.Choice[str]]=None):
  lang=resolve(self.db,interaction,language); vis=visibility.value if visibility else "staff"
  if vis=="staff" and not is_staff(interaction.user): return await send(interaction,embed=err(tx(lang,"โน้ตสำหรับสตาฟฟ์สร้างได้เฉพาะสตาฟฟ์","Only staff can create staff-only notes.")))
  nid=self.db.create_match_note(interaction.guild_id,trunc(match_ref,80),interaction.user.id,vis,trunc(body,1500),int(time.time()))
  await send(interaction,embed=ok(tx(lang,f"บันทึกโน้ต #{nid} แล้ว",f"Saved note #{nid}.")))
 @app_commands.command(name="match-notes",description=bi("List notes for a match","ดูโน้ตของแมตช์"))
 @app_commands.describe(match_ref=bi("Match reference or opponent","เลขอ้างอิงหรือชื่อคู่แข่ง"))
 @lang_option
 async def listing(self,interaction:discord.Interaction,match_ref:str,language:Optional[app_commands.Choice[str]]=None):
  lang=resolve(self.db,interaction,language); rows=self.db.list_match_notes(interaction.guild_id,trunc(match_ref,80),include_staff_only=is_staff(interaction.user))
  embeds=self.build_note_embeds(interaction.guild,lang,match_ref,rows)
  await send(interaction,embed=embeds[0])
  for embed in embeds[1:]: await interaction.followup.send(embed=embed,ephemeral=True)
 @app_commands.command(name="match-note-select",description=bi("Choose a note to view","เลือกโน้ตเพื่อดู"))
 @lang_option
 async def select_note(self,interaction:discord.Interaction,language:Optional[app_commands.Choice[str]]=None):
  lang=resolve(self.db,interaction,language); rows=self.db.list_match_notes(interaction.guild_id,include_staff_only=is_staff(interaction.user))
  options=[discord.SelectOption(label=f"Note #{r['id']}",value=str(r['id'])) for r in rows[:25]]
  if not options: return await send(interaction,content=tx(lang,"ยังไม่มีโน้ต","No notes found."))
  view=discord.ui.View(timeout=120); select=discord.ui.Select(placeholder=tx(lang,"เลือกโน้ต","Choose a note"),options=options)
  async def choose(select_interaction):
   note=self.db.get_match_note(int(select.values[0]))
   if not note or note["guild_id"]!=select_interaction.guild_id or (note["visibility"]=="staff" and not is_staff(select_interaction.user)):
    return await send(select_interaction,embed=err(tx(lang,"โน้ตนี้ดูไม่ได้แล้ว","This note is no longer available.")))
   await send(select_interaction,content=note["body"])
  select.callback=choose; view.add_item(select)
  await send(interaction,content=tx(lang,"เลือกโน้ตจากรายการ","Choose a note from the list."),view=view)
 @app_commands.command(name="match-note-edit",description=bi("Edit your note or a staff note","แก้ไขโน้ตของคุณหรือโน้ตสตาฟฟ์"))
 @app_commands.describe(note_id=bi("Note ID","หมายเลขโน้ต"),body=bi("New note text","ข้อความใหม่"))
 @lang_option
 async def edit(self,interaction:discord.Interaction,note_id:app_commands.Range[int,1],body:str,language:Optional[app_commands.Choice[str]]=None):
  lang=resolve(self.db,interaction,language); row=self.db.get_match_note(note_id)
  if not row or row["guild_id"]!=interaction.guild_id: return await send(interaction,embed=err(tx(lang,"ไม่พบโน้ต","Note not found.")))
  if row["author_id"]!=interaction.user.id and not is_staff(interaction.user): return await send(interaction,embed=err(tx(lang,"แก้ไขได้เฉพาะผู้เขียนหรือสตาฟฟ์","Only the author or staff can edit this note.")))
  if row["visibility"]=="staff" and not is_staff(interaction.user): return await send(interaction,embed=err(tx(lang,"โน้ตนี้สำหรับสตาฟฟ์เท่านั้น","This note is staff-only.")))
  self.db.update_match_note(note_id,trunc(body,1500),int(time.time()),interaction.user.id); await send(interaction,embed=ok(tx(lang,"แก้ไขโน้ตแล้ว","Note updated.")))
 @app_commands.command(name="match-note-delete",description=bi("Delete your note or a staff note","ลบโน้ตของคุณหรือโน้ตสตาฟฟ์"))
 @app_commands.describe(note_id=bi("Note ID","หมายเลขโน้ต"))
 @lang_option
 async def delete(self,interaction:discord.Interaction,note_id:app_commands.Range[int,1],language:Optional[app_commands.Choice[str]]=None):
  lang=resolve(self.db,interaction,language); row=self.db.get_match_note(note_id)
  if not row or row["guild_id"]!=interaction.guild_id: return await send(interaction,embed=err(tx(lang,"ไม่พบโน้ต","Note not found.")))
  if row["author_id"]!=interaction.user.id and not is_staff(interaction.user): return await send(interaction,embed=err(tx(lang,"ลบได้เฉพาะผู้เขียนหรือสตาฟฟ์","Only the author or staff can delete this note.")))
  if row["visibility"]=="staff" and not is_staff(interaction.user): return await send(interaction,embed=err(tx(lang,"โน้ตนี้สำหรับสตาฟฟ์เท่านั้น","This note is staff-only.")))
  self.db.delete_match_note(note_id); await send(interaction,embed=ok(tx(lang,"ลบโน้ตแล้ว","Note deleted.")))
async def setup(bot): await bot.add_cog(MatchNotes(bot))
