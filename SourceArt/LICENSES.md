# Откуда взялись файлы

Все файлы в папке `SourceArt` сделаны для этого проекта программно. Чужих моделей, фотографий, текстур, записей и сэмплов в них нет. Манекена Epic и содержимого движка здесь тоже нет.

Скрипты написал Claude, искусственный интеллект компании Anthropic, по заданию владельца проекта. Steam просит разработчиков указывать в анкете игры материалы, созданные с помощью ИИ, поэтому при публикации эти файлы нужно там учесть.

## Звуки

Скрипт [Audio/make_audio.py](Audio/make_audio.py) складывает их из шума, ударов и резонансов.

| Файлы | Функция в скрипте |
| --- | --- |
| `Audio/Wind/SW_Wind_Low.wav` | `wind_low` |
| `Audio/Wind/SW_Wind_Body.wav` | `wind_body` |
| `Audio/Wind/SW_Wind_Howl.wav` | `wind_howl` |
| `Audio/Wind/SW_Snow_Hiss.wav` | `snow_hiss` |
| `Audio/Station/SW_Room_Tone.wav` | `room_tone` |
| `Audio/Station/SW_Generator_Loop.wav` | `generator_loop` |
| `Audio/Station/SW_Door_Open.wav` | `door_open` |
| `Audio/Station/SW_Door_Close.wav` | `door_close` |
| `Audio/Steps/SW_Step_Snow_01.wav` … `SW_Step_Snow_06.wav` | `step_snow` |
| `Audio/Steps/SW_Step_Metal_01.wav` … `SW_Step_Metal_04.wav` | `step_metal` |

## Текстуры

Скрипт [Textures/make_textures.py](Textures/make_textures.py) рисует их из шума, трещин и простых фигур.

| Файлы | Функция в скрипте |
| --- | --- |
| `Textures/T_Snow_Fine_N.png` | `snow_fine` |
| `Textures/T_Snow_Wind_N.png`, `T_Snow_Wind_M.png` | `snow_wind` |
| `Textures/T_Footprint.png` | `footprint` |
| `Textures/T_Painted_Metal_BC.png`, `_N.png`, `_ORM.png` | `painted_metal` |
| `Textures/T_Wood_BC.png`, `_N.png`, `_ORM.png` | `wood` |
| `Textures/T_Rock_BC.png`, `_N.png`, `_ORM.png` | `rock` |
| `Textures/T_Frost_M.png` | `frost` |

## Модели

Скрипт [Meshes/make_meshes.py](Meshes/make_meshes.py) строит их по размерам с помощью набора [Meshes/kit.py](Meshes/kit.py). Он же пишет `Meshes/layout.json`: расстановку и размеры.

| Файлы | Функция в скрипте |
| --- | --- |
| `Meshes/SM_Terrain.fbx` | `terrain` |
| `Meshes/SM_Ridge.fbx` | `ridge` |
| `Meshes/SM_Hut.fbx` | `hut` |
| `Meshes/SM_Door.fbx` | `door` |
| `Meshes/SM_Generator.fbx` | `generator` |
| `Meshes/SM_Lamp.fbx` | `lamp` |
| `Meshes/SM_Fuel_Can.fbx` | `fuel_can` |
| `Meshes/SM_Barrel.fbx` | `barrel` |
| `Meshes/SM_Crate.fbx` | `crate` |
| `Meshes/SM_Table.fbx` | `table` |
| `Meshes/SM_Shelf.fbx` | `shelf` |
| `Meshes/SM_Heater.fbx` | `heater` |
| `Meshes/SM_Flag_Pole.fbx` | `flag_pole` |
| `Meshes/SM_Mast.fbx` | `mast` |
| `Meshes/SM_Rock_01.fbx`, `SM_Rock_02.fbx`, `SM_Rock_03.fbx` | `rock` |
| `Meshes/SM_Snowfield.fbx` | `snowfield` |

`preview.jpg` — эскиз этих же моделей и текстур, отрисованный в Blender.

## Программы

Python, NumPy, SciPy, Pillow и Blender 5.2 нужны только для запуска скриптов. Самих программ в репозитории нет, на готовые файлы их лицензии не распространяются.

## Кто может пользоваться

Открытой лицензии в репозитории нет: файл `LICENSE` не добавлен. То, что репозиторий публичный, само по себе не даёт другим права брать эти файлы в свои проекты.
