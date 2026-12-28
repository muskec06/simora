# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Builds firmware for a Cortex-M0 of Nuvoton with the Arm GCC of PlatformIO."""
import sys

from SCons.Script import COMMAND_LINE_TARGETS, AlwaysBuild, Default, DefaultEnvironment

env = DefaultEnvironment()
cpu = ["-mthumb", "-mcpu=" + env.BoardConfig().get("build.cpu")]
env.Replace(AR="arm-none-eabi-gcc-ar", AS="arm-none-eabi-as", CC="arm-none-eabi-gcc", CXX="arm-none-eabi-g++", GDB="arm-none-eabi-gdb", OBJCOPY="arm-none-eabi-objcopy",
            RANLIB="arm-none-eabi-gcc-ranlib", SIZETOOL="arm-none-eabi-size", ARFLAGS=["rc"], PROGSUFFIX=".elf",
            SIZEPROGREGEXP=r"^(?:\.text|\.data|\.rodata|\.ARM\.exidx)\s+(\d+).*", SIZEDATAREGEXP=r"^(?:\.data|\.bss|\.noinit)\s+(\d+).*",
            SIZECHECKCMD="$SIZETOOL -A -d $SOURCES", SIZEPRINTCMD="$SIZETOOL -B -d $SOURCES")
if env.get("PROGNAME", "program") == "program":
    env.Replace(PROGNAME="firmware")
env.Append(ASFLAGS=cpu, ASPPFLAGS=["-x", "assembler-with-cpp"], CCFLAGS=[*cpu, "-Os", "-g", "-Wall", "-ffunction-sections", "-fdata-sections"],
           CXXFLAGS=["-fno-exceptions", "-fno-rtti"], LINKFLAGS=[*cpu, "-Wl,--gc-sections", "--specs=nano.specs"], LIBS=["c", "gcc", "nosys"],
           BUILDERS={"ElfToBin": env.Builder(action=env.VerboseAction("$OBJCOPY -O binary $SOURCES $TARGET", "Building $TARGET"), suffix=".bin")})
elf = env.BuildProgram()
binary = env.ElfToBin("$BUILD_DIR/${PROGNAME}", elf)
size = env.Alias("size", elf, env.VerboseAction("$SIZEPRINTCMD", "Calculating size $SOURCE"))
AlwaysBuild(size)
env.Alias("buildprog", [binary], None)
if "upload" in COMMAND_LINE_TARGETS:
    sys.stderr.write("Error: this platform does not upload yet; write .pio/build/<environment>/firmware.bin with Nuvoton's NuLink tool\n")
    env.Exit(1)
Default([binary, size])
