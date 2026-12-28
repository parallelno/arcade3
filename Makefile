SHELL := cmd.exe
TOOLS := tools/local
PYTHON := .venv/env/Scripts/python.exe
ASM := $(TOOLS)/v6asm/target/release/v6asm.exe
FDD := $(TOOLS)/v6asm/target/release/v6fdd.exe
GEL := $(TOOLS)/v6gel/engine
DEV := $(TOOLS)/devector
FLAGS := -D STACK_MAIN_PROGRAM_ADDR=0x7ffe -f obj
CLANG := $(TOOLS)/v6clang/bin/clang.exe
TARGET := -target i8080-unknown-v6clang
ENGINE := $(wildcard $(GEL)/*.asm $(GEL)/*/*.asm $(GEL)/*/*/*.asm)
ASSETS := build/FIELD.BIN build/ROAD.BIN build/MID.BIN build/NEAR.BIN build/MUSIC.BIN build/CARS.BIN build/SCENE.BIN build/STREET.BIN build/GATES.BIN
SHEETS := ref/Pixel\ Art\ Sports\ Car\ Turning\ Sprite\ Sheet.png ref/Retro\ Racing\ Flag\ Girl\ Sprite\ Sheet.png ref/Retro\ Racing\ Sprite\ Sheet\ Atlas.png
SHEETS += ref/Retro\ Pixel\ Explosion\ Animation\ Sheet.png
RAW := build/MUSIC.raw

.DELETE_ON_ERROR:
.PHONY: all test run profile
all: build/arcade.fdd build/arcade.map

build:
	"$(PYTHON)" -c "from pathlib import Path; Path('build').mkdir(exist_ok=True)"

$(ASSETS) $(RAW) build/sprites.asm build/sprites.h &: src/assets.py src/race.py src/skyline.png $(SHEETS) $(ASM) $(TOOLS)/zx0/salvador.exe | build
	"$(PYTHON)" src\assets.py

build/v6.o: Makefile scripts/runtime.py $(ASM) $(ENGINE) | build
	"$(PYTHON)" scripts\runtime.py
	"$(ASM)" build\v6.asm -I build -I "$(GEL)" $(FLAGS) -D V6_FDD=1 -D V6_CONTROLS=1 -D V6_MUSIC=1 -D V6_INTERRUPTIONS=1 -D V6_CHARS=1 -D V6_HERO=0 -D V6_ROOMS=0 -D V6_VFX=0 -o build\v6.o

build/main.o: src/main.asm Makefile $(ASM) $(ENGINE) $(ASSETS) build/sprites.asm | build
	"$(ASM)" src\main.asm -I "$(GEL)" $(FLAGS) -o build\main.o

build/game.o: src/game.c build/sprites.h Makefile $(CLANG) | build
	"$(CLANG)" $(TARGET) -I. -ffreestanding -Os -fno-inline-functions -Wall -Wextra -Werror -c src\game.c -o build\game.o

build/arcade.rom build/arcade.map &: build/main.o build/game.o build/v6.o
	"$(CLANG)" $(TARGET) -nostdlib build\main.o build\game.o build\v6.o -Wl,-Map,build\arcade.map -o build\arcade.rom
	"$(PYTHON)" -c "import re,pathlib,sys; m=re.search(r'(?m)^\s*([0-9a-f]+).*__bss_end =',pathlib.Path('build/arcade.map').read_text()); m or sys.exit('Missing __bss_end'); int(m[1],16)<0x7c00 or sys.exit('Stack overlap: '+m[1])"

build/arcade.fdd: build/arcade.rom $(FDD) $(ASSETS)
	"$(FDD)" --boot build\arcade.rom $(foreach file,$(ASSETS),-i $(subst /,\,$(file))) -o build\arcade.fdd

run: all
	"$(PYTHON)" -c "import json,pathlib; pathlib.Path('build/settings.json').write_text(json.dumps(dict(bootPath='boot/boots.bin')))"
	cd /d "$(subst /,\,$(DEV))" && devector.exe -settingsPath "$(subst /,\,$(CURDIR))\build\settings.json" -path "$(subst /,\,$(CURDIR))\build\arcade.fdd"

test: all $(RAW)
	"$(PYTHON)" src\test.py

profile: all
	"$(PYTHON)" src\test.py --profile
