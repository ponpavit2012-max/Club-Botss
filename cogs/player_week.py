from __future__ import annotations
import time
from typing import Optional
import discord
from discord import app_commands
from discord.ext import commands, tasks
from utils.guild import is_staff, lang_option, send, staff_only
from utils.i18n import bi, resolve, tx
from utils.theme import Color, make_embed, err, ok, trunc
from utils.mentions import parse_member_mentions

class PlayerWeekVote(discord.ui.DynamicItem[discord.ui.Button],template=r"pweek:(?P<pid>\d+):(?P<uid>\d+)"):
 def __init__(self,pid:int,uid:int,lang="th"):
  super().__init__(discord.ui.Button(label=tx(lang,"โหวตให้","Vote for")+f" <@{uid}>",style=discord.ButtonStyle.primary,custom_id=f"pweek:{pid}:{uid}")); self.pid,self.uid=pid,uid
 @classmethod
 async def from_custom_id(cls,interaction,item,match,/):
  pid,uid=int(match["pid"]),int(match["uid"])
  cog=interaction.client.get_cog("PlayerWeek")
  poll=cog.db.get_player_week_poll(pid) if cog else None
  return cls(pid,uid,poll["lang"] if poll else "th")
 async def callback(self,interaction): await interaction.client.get_cog("PlayerWeek").vote(interaction,self.pid,self.uid)

class PlayerWeekClose(discord.ui.DynamicItem[discord.ui.Button],template=r"pweek:(?P<pid>\d+):close"):
 def __init__(self,pid:int,lang="th"):
  super().__init__(discord.ui.Button(label=tx(lang,"ปิดโหวต","Close vote"),emoji="🔒",style=discord.ButtonStyle.secondary,custom_id=f"pweek:{pid}:close")); self.pid=pid
 @classmethod
 async def from_custom_id(cls,interaction,item,match,/):
  pid=int(match["pid"])
  cog=interaction.client.get_cog("PlayerWeek")
  poll=cog.db.get_player_week_poll(pid) if cog else None
  return cls(pid,poll["lang"] if poll else "th")
 async def callback(self,interaction): await interaction.client.get_cog("PlayerWeek").close(interaction,self.pid)

def _view(poll,candidates):
 if poll["closed"]: return None
 v=discord.ui.View(timeout=None)
 for uid in candidates[:4]: v.add_item(PlayerWeekVote(poll["id"],uid,poll["lang"]))
 v.add_item(PlayerWeekClose(poll["id"],poll["lang"]))
 return v

def _embed(guild,poll,candidates,counts):
 lang=poll["lang"]; e=make_embed(guild,"PLAYER OF THE WEEK",color=Color.GOLD if poll["closed"] else Color.BRAND,title=f"🏅 {poll['title']}")
 e.description="\n".join(f"<@{u}> — {counts.get(u,0)}" for u in candidates) or "—"
 e.set_footer(text=tx(lang,f"ปิดโหวต {poll['end_ts']}",f"Voting ends {poll['end_ts']}"))
 return e

class PlayerWeekNomineeView(discord.ui.View):
 def __init__(self, cog, interaction, lang="th"):
  super().__init__(timeout=120)
  self.cog, self.owner_id, self.lang = cog, interaction.user.id, lang
  from utils.selects import MemberPicker
  picker=MemberPicker(); picker.set_language(lang); picker.callback=self.pick
  self.picker=picker; self.add_item(picker)
  confirm=discord.ui.Button(label=tx(lang,"ยืนยัน","Confirm"),style=discord.ButtonStyle.success)
  confirm.callback=self.confirm; self.add_item(confirm)
  self.members=[]
 async def interaction_check(self, interaction):
  if interaction.user.id != self.owner_id:
   await send(interaction, content=tx(self.lang,"เฉพาะผู้สร้างเท่านั้น","Only the creator can use this.")); return False
  return True
 async def pick(self, interaction):
  self.members=[m for m in self.picker.values if not m.bot]
  await send(interaction, content=tx(self.lang,f"เลือกแล้ว {len(self.members)} คน","Selected {len(self.members)} players."))
 async def confirm(self, interaction):
  if not 2 <= len(self.members) <= 4:
   return await send(interaction, embed=err(tx(self.lang,"ต้องเลือก 2-4 คน","Select 2-4 players.")))
  await self.cog.create_from_members(interaction, self.members, 48, None, self.lang)
  self.stop()

class PlayerWeek(commands.Cog):
 async def create_from_members(self, interaction, members, hours, title, lang):
  ids=[member.id for member in members if not member.bot]
  if not 2<=len(ids)<=4: return await send(interaction, embed=err(tx(lang,"ต้องเลือก 2-4 คน","Select 2-4 players.")))
  end=int(time.time())+hours*3600; heading=trunc(title or tx(lang,"ผู้เล่นประจำสัปดาห์","Player of the Week"),100)
  pid=self.db.create_player_week_poll(interaction.guild_id,interaction.channel_id,heading,end,interaction.user.id,ids,lang)
  poll=self.db.get_player_week_poll(pid); msg=await interaction.channel.send(embed=_embed(interaction.guild,poll,ids,{}),view=_view(poll,ids))
  self.db.set_player_week_message(pid,msg.channel.id,msg.id)
  await send(interaction,embed=ok(tx(lang,f"เปิดโหวต #{pid} แล้ว",f"Poll #{pid} is open.")))
 def __init__(self,bot): self.bot,self.db=bot,bot.db
 async def cog_load(self): self.bot.add_dynamic_items(PlayerWeekVote,PlayerWeekClose); self.expirer.start()
 async def cog_unload(self): self.bot.remove_dynamic_items(PlayerWeekVote,PlayerWeekClose); self.expirer.cancel()
 @tasks.loop(seconds=30)
 async def expirer(self):
  now=int(time.time())
  for poll in self.db.player_week_polls_to_close(now): await self.finish(poll["id"])
  await self.retry_unannounced_results()
 @expirer.before_loop
 async def before_expirer(self): await self.bot.wait_until_ready()
 async def retry_unannounced_results(self):
  for result in self.db.unannounced_player_week_results():
   poll=self.db.get_player_week_poll(result["poll_id"])
   if poll: await self.finish(poll["id"])
 @app_commands.command(name="player-week",description=bi("Open Player of the Week poll","เปิดโหวตผู้เล่นประจำสัปดาห์"))
 @app_commands.describe(nominees=bi("Tag 2-4 nominees","แท็กผู้เข้าชิง 2-4 คน"),hours=bi("Voting duration in hours","ระยะเวลาโหวตเป็นชั่วโมง"),title=bi("Poll title","หัวข้อโหวต"))
 @lang_option
 @staff_only()
 async def create(self,interaction:discord.Interaction,nominees:str|None=None,hours:app_commands.Range[int,1,168]=48,title:str|None=None,language:Optional[app_commands.Choice[str]]=None):
  lang=resolve(self.db,interaction,language)
  if not interaction.response.is_done():
   await interaction.response.defer(ephemeral=True)
  members = parse_member_mentions(nominees, interaction.guild)
  ids = [member.id for member in members]
  if not nominees.strip():
   view=PlayerWeekNomineeView(self, interaction, lang)
   return await send(interaction, content=tx(lang,"เลือกผู้เข้าชิง 2-4 คนจากรายการด้านล่าง","Choose 2-4 nominees below."), view=view)
  if not 2<=len(ids)<=4: return await send(interaction,embed=err(tx(lang,"ต้องระบุผู้เข้าชิง 2-4 คน","Provide 2-4 nominees.")))
  end=int(time.time())+hours*3600; heading=trunc(title or tx(lang,"ผู้เล่นประจำสัปดาห์","Player of the Week"),100)
  pid=self.db.create_player_week_poll(interaction.guild_id,interaction.channel_id,heading,end,interaction.user.id,ids,lang)
  poll=self.db.get_player_week_poll(pid); msg=await interaction.channel.send(embed=_embed(interaction.guild,poll,ids,{}),view=_view(poll,ids))
  self.db.set_player_week_message(pid,msg.channel.id,msg.id)
  await send(interaction,embed=ok(tx(lang,f"เปิดโหวต #{pid} แล้ว",f"Poll #{pid} is open.")))
 async def vote(self,interaction,pid,candidate):
  poll=self.db.get_player_week_poll(pid); lang=poll["lang"] if poll else resolve(self.db,interaction)
  reason=self.db.validate_player_week_vote(pid,interaction.user.id,candidate,interaction.guild_id,int(time.time()))
  if reason=="closed": return await send(interaction,embed=err(tx(lang,"โหวตนี้ปิดแล้ว","This poll is closed.")))
  if reason=="self_vote": return await send(interaction,embed=err(tx(lang,"ห้ามโหวตตัวเอง","You cannot vote for yourself.")))
  if reason: return await send(interaction,embed=err(tx(lang,"ไม่พบผู้เข้าชิง","Nominee not found.")))
  self.db.cast_player_week_vote(pid,interaction.user.id,candidate); await send(interaction,embed=ok(tx(lang,"บันทึกโหวตแล้ว","Vote recorded."))); await self.refresh(interaction.guild,pid)
 async def close(self,interaction,pid):
  p=self.db.get_player_week_poll(pid); lang=p["lang"] if p else resolve(self.db,interaction)
  if not p or p["guild_id"]!=interaction.guild_id: return await send(interaction,embed=err(tx(lang,"ไม่พบโหวตนี้","Poll not found.")))
  if not is_staff(interaction.user) and p["created_by"]!=interaction.user.id: return await send(interaction,embed=err(tx(lang,"เฉพาะสตาฟฟ์หรือผู้สร้างปิดได้","Only staff or creator may close it.")))
  await self.finish(pid); await send(interaction,embed=ok(tx(lang,"ปิดโหวตแล้ว","Poll closed.")))
 async def refresh(self,guild,pid):
  p=self.db.get_player_week_poll(pid); ch=guild.get_channel(p["channel_id"]); ids=self.db.player_week_candidates(pid)
  if ch and p["message_id"]: await ch.get_partial_message(p["message_id"]).edit(embed=_embed(guild,p,ids,self.db.player_week_counts(pid)),view=_view(p,ids))
 async def finish(self,pid):
  p=self.db.get_player_week_poll(pid)
  if not p: return
  if not p["closed"]:
   counts=self.db.player_week_counts(pid); top=max(counts.values(),default=0); winners=[u for u,n in counts.items() if n==top] if top else []
   self.db.close_player_week_poll(pid)
   self.db.finalize_player_week_poll(pid,p["guild_id"],p["channel_id"],winners,top)
   await self.refresh(self.bot.get_guild(p["guild_id"]),pid)
  for result in self.db.unannounced_player_week_results():
   if result["poll_id"] != pid: continue
   guild=self.bot.get_guild(result["guild_id"]); ch=guild.get_channel(result["channel_id"]) if guild and result["channel_id"] else None
   if ch and self.db.claim_player_week_result(pid):
    winners=[int(x) for x in result["winners"].split(",") if x]
    label=", ".join(f"<@{u}>" for u in winners) or tx(p["lang"],"ไม่มีผู้โหวต","No votes")
    await ch.send(embed=make_embed(guild,"PLAYER OF THE WEEK",color=Color.GOLD,title=p["title"],description=tx(p["lang"],f"ผู้ชนะ: {label} ({result['top_votes']} คะแนน)",f"Winner: {label} ({result['top_votes']} votes)")))
    self.db.mark_player_week_announced(pid)

async def setup(bot): await bot.add_cog(PlayerWeek(bot))
