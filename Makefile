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
CAR_SHEET := ref/Pixel\ Art\ Sports\ Car\ Turning\ Sprite\ Sheet.png
SHEETS := $(CAR_SHEET) ref/Retro\ Racing\ Flag\ Girl\ Sprite\ Sheet.png ref/Retro\ Racing\ Sprite\ Sheet\ Atlas.png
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

.PHONY: road road-test road-run road-profile
AUDIT := 0
ROAD_DIR := $(if $(filter 1,$(AUDIT)),build/audit,build)
ROAD_PATH := $(subst /,\,$(ROAD_DIR))
road: $(ROAD_DIR)/road.fdd

PATCHES := $(foreach n,0 1 2 3 4 5 6 7,$(ROAD_DIR)/PATCH$(n).BIN) $(ROAD_DIR)/DRIVERS.BIN $(ROAD_DIR)/PANEL.BIN \
           $(foreach n,0 1 2 3 4 5 6 7 8 9 10 11,$(ROAD_DIR)/HILL$(n).BIN) \
           $(foreach n,2 4 6,$(ROAD_DIR)/SHIFT$(n).BIN)
GRAPHICS := $(foreach n,B C D E F G H I J K L M N O P Q R S T U V,$(ROAD_DIR)/EXT$(n).BIN) \
            $(foreach n,A B C D E F G H I J K L M N O P,$(ROAD_DIR)/EDGE$(n).BIN)
MEDIA := $(foreach n,SPLASH MENU0 MENU1 RACING0 RACING1,$(ROAD_DIR)/$(n).BIN)
TABLES := $(foreach n,scanlines game_data colors skies music_data edges projection,$(ROAD_DIR)/$(n).asm)
$(TABLES) $(ROAD_DIR)/STORES.BIN $(PATCHES) $(GRAPHICS) $(MEDIA) &: src2/bake.py src2/art.py src2/music.py src/race.py src/skyline.png $(SHEETS) ref/Retro\ Vehicle\ Sprite\ Sheet.png ref/Retro\ Racing\ Vehicles\ Pixel\ Sprite\ Sheet.png ref/Pixel\ Roadwork\ Sprite\ Sheet.png ref/Loading\ Screen\ 256_16_2.png ref/menu.ym ref/racing.ym $(ASM) | build
	"$(PYTHON)" src2\bake.py $(if $(filter 1,$(AUDIT)),--audit)

$(ROAD_DIR)/road.rom $(ROAD_DIR)/EXTA.BIN &: src2/main.asm src2/game.asm src2/race.asm src2/overlay.asm src2/loading.asm src2/music.asm $(TABLES) $(ROAD_DIR)/STORES.BIN $(GEL)/os/v6_fdd.asm $(GEL)/os/v6_fdc.asm $(ASM)
	"$(ASM)" src2\main.asm -D AUDIT=$(AUDIT) -I "$(ROAD_PATH)" -I "$(GEL)" -l -o $(ROAD_PATH)\road.rom
	"$(PYTHON)" src2\bake.py --split $(if $(filter 1,$(AUDIT)),--audit)

$(ROAD_DIR)/road.fdd: $(ROAD_DIR)/road.rom $(MEDIA) $(PATCHES) $(ROAD_DIR)/EXTA.BIN $(GRAPHICS) $(FDD)
	"$(FDD)" --boot $(ROAD_PATH)\road.rom $(foreach file,$(MEDIA) $(PATCHES) $(ROAD_DIR)/EXTA.BIN $(GRAPHICS),-i $(subst /,\,$(file))) -o $(ROAD_PATH)\road.fdd

road-test: road
	"$(PYTHON)" src2\test.py
	$(MAKE) AUDIT=1 road
	"$(PYTHON)" src2\test.py --audit

road-profile: road
	"$(PYTHON)" src2\test.py --profile

road-run: road
	"$(PYTHON)" -c "import json,pathlib; pathlib.Path('build/road-settings.json').write_text(json.dumps(dict(bootPath='boot/boots.bin')))"
	cd /d "$(subst /,\,$(DEV))" && devector.exe -settingsPath "$(subst /,\,$(CURDIR))\build\road-settings.json" -path "$(subst /,\,$(CURDIR))\build\road.fdd"
