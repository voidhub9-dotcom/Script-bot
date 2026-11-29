import sys

DPATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\discord_app.py"
PPATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\pipeline.py"

dsrc = open(DPATH, encoding="utf-8").read()
psrc = open(PPATH, encoding="utf-8").read()


def sub(src, old, new, label, count=1):
    got = src.count(old)
    if got != count:
        print(f"ABORT {label}: found {got}x (wanted {count})")
        sys.exit(1)
    print(f"ok {label}")
    return src.replace(old, new, 1)


# ---------- 1. CancelledError handling: detail modal ----------
dsrc = sub(
    dsrc,
    '''        except BusyRun:
            await interaction.followup.send(
                view=v2_text("🌸 Already working 🌸", "A run for this game is already in progress 💖"),
                ephemeral=True,
            )
            return
        except VerificationFailed as exc:
            if prog is not None:
                await _safe_edit(prog, "🌸 Verification failed 🌸", "The script did not pass the live check.")
            await interaction.followup.send(view=failure_view(self.kind, exc.log))
            return''',
    '''        except asyncio.CancelledError:
            if prog is not None:
                await _safe_edit(prog, "⏹ Stopped", "Stopped by operator — safe to start again 💖")
            return
        except BusyRun:
            await interaction.followup.send(
                view=v2_text("🌸 Already working 🌸", "A run for this game is already in progress 💖"),
                ephemeral=True,
            )
            return
        except VerificationFailed as exc:
            if prog is not None:
                await _safe_edit(prog, "🌸 Verification failed 🌸", "The script did not pass the live check.")
            await interaction.followup.send(view=failure_view(self.kind, exc.log))
            return''',
    "cancel/detail-modal",
)

# ---------- 2. CancelledError handling: reverify ----------
dsrc = sub(
    dsrc,
    '''        except BusyRun:
            await interaction.followup.send(
                view=v2_text("🌸 Already working 🌸", "A run for this game is already in progress 💖"),
                ephemeral=True,
            )
            return
        except VerificationFailed as exc:
            if prog is not None:
                await _safe_edit(prog, "🌸 Verification failed 🌸", "The script did not pass the live check.")
            await interaction.followup.send(view=failure_view("re-verify", exc.log))
            return''',
    '''        except asyncio.CancelledError:
            if prog is not None:
                await _safe_edit(prog, "⏹ Stopped", "Stopped by operator — safe to start again 💖")
            return
        except BusyRun:
            await interaction.followup.send(
                view=v2_text("🌸 Already working 🌸", "A run for this game is already in progress 💖"),
                ephemeral=True,
            )
            return
        except VerificationFailed as exc:
            if prog is not None:
                await _safe_edit(prog, "🌸 Verification failed 🌸", "The script did not pass the live check.")
            await interaction.followup.send(embed=failure_view("re-verify", exc.log))
            return''',
    "cancel/reverify",
)

# ---------- 3. Delivery: never use the expiring interaction webhook ----------
dsrc = sub(
    dsrc,
    '''        try:
            await post_script(channel, result, "generate", session["current_version"])
        except discord.HTTPException:
            LOG.exception("could not deliver generated script to channel %s", channel.id)
            await status.edit(view=v2_text("🌸 Delivery failed 🌸", "I saved the script, but could not post the file. Check my channel permissions.", RED))
            await _safe_edit(prog, "🌸 Delivery failed 🌸", "I saved the script, but could not post the file. Check my channel permissions.")
            return
        await status.edit(view=v2_text("💖 Done 💖", f"Posted in {channel.mention} ✨"))
        await _safe_edit(prog, "💖 Done 💖", f"Script v{session['current_version']} posted below ✨")''',
    '''        try:
            await post_script(channel, result, "generate", session["current_version"])
        except discord.HTTPException:
            LOG.exception("could not deliver generated script to channel %s", channel.id)
            await _safe_edit(prog, "🌸 Delivery failed 🌸", "I saved the script, but could not post the file. Check my channel permissions.")
            return
        await _safe_edit(prog, "💖 Done 💖", f"Script v{session['current_version']} posted below ✨")''',
    "deliver/via-channel",
)

# ---------- 4. Status edits after prog exists -> edit prog ----------
dsrc = sub(
    dsrc,
    '''        except VerificationFailed as exc:
            await status.edit(view=failure_view("generate", exc.log))
            await _safe_edit(prog, "🌸 Verification failed 🌸", "The script did not pass the live check. Log posted above.")
            return
        except Exception:
            LOG.exception("generation failed")
            await status.edit(
                view=v2_text("🌸 Failed 🌸", "Generation failed. Check the bot logs for details.", RED)
            )
            await _safe_edit(prog, "🌸 Failed 🌸", "Generation failed. Check the bot logs for details.")
            return''',
    '''        except asyncio.CancelledError:
            await _safe_edit(prog, "⏹ Stopped", "Stopped by operator — safe to start again 💖")
            return
        except VerificationFailed as exc:
            await _safe_edit(prog, "🌸 Verification failed 🌸", "The script did not pass the live check.")
            try:
                await channel.send(view=failure_view("generate", exc.log))
            except discord.HTTPException:
                pass
            return
        except Exception:
            LOG.exception("generation failed")
            await _safe_edit(prog, "🌸 Failed 🌸", "Generation failed. Check the bot logs for details.")
            return''',
    "errors/edit-prog",
)

# ---------- 5. Drop the expiring status message entirely ----------
dsrc = sub(
    dsrc,
    '''        status = await follow.send(
            view=v2_text("💖 Working 💖", f"Building for `{ref.place_id}`…"),
            ephemeral=True,
            wait=True,
        )
''',
    "",
    "drop/status-message",
)

# fix references to status that remain in the generate flow
dsrc = sub(
    dsrc,
    '''        except discord.Forbidden:
            await status.edit(
                view=v2_text(
                    "🌸 Missing permission 🌸",
                    "I need **Manage Channels** to create the game channel.",
                    RED,
                ),
            )
            return
        except discord.HTTPException:
            LOG.exception("could not create game channel for %s", ref.place_id)
            await status.edit(view=v2_text("🌸 Channel failed 🌸", "I could not create the game channel. Try again shortly.", RED))
            return''',
    '''        except discord.Forbidden:
            await follow.send(
                view=v2_text(
                    "🌸 Missing permission 🌸",
                    "I need **Manage Channels** to create the game channel.",
                    RED,
                ),
                ephemeral=True,
            )
            return
        except discord.HTTPException:
            LOG.exception("could not create game channel for %s", ref.place_id)
            await follow.send(
                view=v2_text("🌸 Channel failed 🌸", "I could not create the game channel. Try again shortly.", RED),
                ephemeral=True,
            )
            return''',
    "pre-prog/errors",
)

dsrc = sub(
    dsrc,
    '''        except discord.HTTPException:
            LOG.exception("could not post game menu to channel %s", channel.id)
            await status.edit(view=v2_text("🌸 Channel failed 🌸", "I could not post in the game channel. Check my Send Messages permission.", RED))
            return''',
    '''        except discord.HTTPException:
            LOG.exception("could not post game menu to channel %s", channel.id)
            await follow.send(
                view=v2_text("🌸 Channel failed 🌸", "I could not post in the game channel. Check my Send Messages permission.", RED),
                ephemeral=True,
            )
            return''',
    "pre-prog/menu",
)

dsrc = sub(
    dsrc,
    '''        except discord.HTTPException:
            LOG.exception("could not post progress to channel %s", channel.id)
            await status.edit(view=v2_text("🌸 Channel failed 🌸", "I could not post progress in the game channel. Check my Send Messages permission.", RED))
            return''',
    '''        except discord.HTTPException:
            LOG.exception("could not post progress to channel %s", channel.id)
            await follow.send(
                view=v2_text("🌸 Channel failed 🌸", "I could not post progress in the game channel. Check my Send Messages permission.", RED),
                ephemeral=True,
            )
            return''',
    "pre-prog/progress",
)

# ---------- 6. Smarter load marker ----------
psrc = sub(
    psrc,
    '''def _loaded_marker(console: list[str], ref: roblox.GameRef) -> str:
    first = (ref.name or "").split()[0].lower() if ref.name else ""
    for line in console:
        low = line.lower()
        if "loaded" in low and ("snow" in low or (first and first in low)):
            return line[:160]
    return ""''',
    '''_MARKER_NOISE = ("asset", "animation", "mesh", "image", "texture", "sound")


def _loaded_marker(console: list[str], ref: roblox.GameRef) -> str:
    """A script-reported readiness line, tolerant of arbitrary game names."""
    first = (ref.name or "").split()[0].lower() if ref.name else ""
    place = str(ref.place_id)
    for line in console:
        low = line.lower()
        if "loaded" not in low:
            continue
        if any(word in low for word in _MARKER_NOISE):
            continue
        if "snow" in low or "studios" in low:
            return line[:160]
        if place in low:
            return line[:160]
        if first and len(first) > 3 and first in low:
            return line[:160]
        if low.lstrip("[messageoutput t=").startswith("[") is False:
            continue
    plain = [line for line in console if "loaded" in line.lower()
             and not any(word in line.lower() for word in _MARKER_NOISE)]
    if plain:
        return plain[-1][:160]
    return ""''',
    "marker/tolerant",
)

# ---------- 7. Surface per-attempt failure reason ----------
psrc = sub(
    psrc,
    '''                await _emit(f"🧪 Live-verifying in game… (attempt {attempt}/{max_attempts})")
                ok, detail = await self._verify(script, ref, warnings)
                log.extend([f"attempt {attempt}: {line}" for line in detail])
                if ok:
                    verified = True
                    break
                history = history + [
                    {"role": "assistant", "content": raw},
                    {"role": "user", "content": self._fix_prompt(detail)},
                ]''',
    '''                await _emit(f"🧪 Live-verifying in game… (attempt {attempt}/{max_attempts})")
                ok, detail = await self._verify(script, ref, warnings)
                log.extend([f"attempt {attempt}: {line}" for line in detail])
                if ok:
                    verified = True
                    break
                await _emit(
                    "❌ Attempt %d/%d failed: %s — retrying"
                    % (attempt, max_attempts, (detail[-1] if detail else "unknown")[:200])
                )
                history = history + [
                    {"role": "assistant", "content": raw},
                    {"role": "user", "content": self._fix_prompt(detail)},
                ]''',
    "reason/both",
    count=2,
)

open(DPATH, "w", encoding="utf-8", newline="").write(dsrc)
open(PPATH, "w", encoding="utf-8", newline="").write(psrc)
print("all patches written")
