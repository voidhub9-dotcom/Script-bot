import sys

PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\discord_app.py"

src = open(PATH, encoding="utf-8").read()
patches = []

# auto-generate
patches.append((
    """    except BusyRun:
        return False
    except VerificationFailed as exc:""",
    """    except asyncio.CancelledError:
        return False
    except BusyRun:
        return False
    except VerificationFailed as exc:""",
))

# menu generate
patches.append((
    """        except BusyRun:
            await follow.send(
                view=v2_text("🌸 Already working 🌸", "A run for this game is already in progress — watch the game channel 💖"),
                ephemeral=True,
            )
            return""",
    """        except asyncio.CancelledError:
            await _safe_edit(prog, "⏹ Stopped", "Stopped by operator — safe to start again 💖")
            return
        except BusyRun:
            await follow.send(
                view=v2_text("🌸 Already working 🌸", "A run for this game is already in progress — watch the game channel 💖"),
                ephemeral=True,
            )
            return""",
))

# detail modal (unique via following "The request failed")
patches.append((
    """        except BusyRun:
            await interaction.followup.send(
                view=v2_text("🌸 Already working 🌸", "A run for this game is already in progress 💖"),
                ephemeral=True,
            )
            return
        except VerificationFailed as exc:
            if prog is not None:
                await _safe_edit(prog, "🌸 Verification failed 🌸", "The script did not pass the live check.")
            await interaction.followup.send(embed=failure_view(self.kind, exc.log))
            return""",
    """        except asyncio.CancelledError:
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
            await interaction.followup.send(embed=failure_view(self.kind, exc.log))
            return""",
))

# reverify
patches.append((
    """        except BusyRun:
            await interaction.followup.send(
                view=v2_text("🌸 Already working 🌸", "A run for this game is already in progress 💖"),
                ephemeral=True,
            )
            return
        except VerificationFailed as exc:
            if prog is not None:
                await _safe_edit(prog, "🌸 Verification failed 🌸", "The script did not pass the live check.")
            await interaction.followup.send(embed=failure_view("re-verify", exc.log))
            return""",
    """        except asyncio.CancelledError:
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
            return""",
))

for i, (old, new) in enumerate(patches):
    count = src.count(old)
    if count != 1:
        print(f"patch {i}: found {count}x, ABORT")
        sys.exit(1)
    src = src.replace(old, new, 1)
    print(f"patch {i}: ok")

open(PATH, "w", encoding="utf-8", newline="").write(src)
print("cancel handled")
