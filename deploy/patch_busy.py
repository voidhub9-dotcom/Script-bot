import sys

PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\discord_app.py"

src = open(PATH, encoding="utf-8").read()
patches = []


def add(old: str, new: str) -> None:
    patches.append((old, new))


add(
    "            str(place_id), feature, model=model_filter, verify=True,\n"
    "            on_stage=_stage,\n"
    "        )\n"
    "    except VerificationFailed as exc:",
    "            str(place_id), feature, model=model_filter, verify=True,\n"
    "            on_stage=_stage,\n"
    "        )\n"
    "    except BusyRun:\n"
    "        return False\n"
    "    except VerificationFailed as exc:",
)

add(
    "                str(ref.place_id), feature, model=model_filter, verify=True,\n"
    "                on_stage=_stage,\n"
    "            )\n"
    "        except VerificationFailed as exc:",
    "                str(ref.place_id), feature, model=model_filter, verify=True,\n"
    "                on_stage=_stage,\n"
    "            )\n"
    "        except BusyRun:\n"
    "            await follow.send(\n"
    '                view=v2_text("🌸 Already working 🌸", "A run for this game is already in progress — watch the game channel 💖"),\n'
    "                ephemeral=True,\n"
    "            )\n"
    "            return\n"
    "        except VerificationFailed as exc:",
)

add(
    "                    str(ref.place_id), fresh, model=model_filter, verify=True,\n"
    "                    on_stage=_stage,\n"
    "                )\n"
    "        except VerificationFailed as exc:",
    "                    str(ref.place_id), fresh, model=model_filter, verify=True,\n"
    "                    on_stage=_stage,\n"
    "                )\n"
    "        except BusyRun:\n"
    "            await interaction.followup.send(\n"
    '                view=v2_text("🌸 Already working 🌸", "A run for this game is already in progress 💖"),\n'
    "                ephemeral=True,\n"
    "            )\n"
    "            return\n"
    "        except VerificationFailed as exc:",
)

add(
    "            result = await bot.pipeline.reverify(ref, current, on_stage=_stage)\n"
    "        except VerificationFailed as exc:",
    "            result = await bot.pipeline.reverify(ref, current, on_stage=_stage)\n"
    "        except BusyRun:\n"
    "            await interaction.followup.send(\n"
    '                view=v2_text("🌸 Already working 🌸", "A run for this game is already in progress 💖"),\n'
    "                ephemeral=True,\n"
    "            )\n"
    "            return\n"
    "        except VerificationFailed as exc:",
)

add(
    "            result = await bot.pipeline.generate(\n"
    "                query, feature, model=model, verify=verify\n"
    "            )\n"
    "        except VerificationFailed as exc:",
    "            result = await bot.pipeline.generate(\n"
    "                query, feature, model=model, verify=verify\n"
    "            )\n"
    "        except BusyRun:\n"
    '            await status.edit(view=v2_text("🌸 Already working 🌸", "A run for this query is already in progress 💖"))\n'
    "            return\n"
    "        except VerificationFailed as exc:",
)

for i, (old, new) in enumerate(patches):
    count = src.count(old)
    if count != 1:
        print(f"patch {i}: found {count}x, ABORT")
        sys.exit(1)
    src = src.replace(old, new, 1)
    print(f"patch {i}: ok")

open(PATH, "w", encoding="utf-8", newline="").write(src)
print("busy catches ok")
