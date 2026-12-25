#pragma once

// Внутри Unreal сборщик задаёт WHITEOUTCORE_API=DLLEXPORT или DLLIMPORT, а сами эти слова
// объявлены в HAL/Platform.h. Без него ядро не соберётся в редакторе.
// В автотестах (Tests/Core, CMake) движка нет, и экспорт не нужен.
#ifdef WHITEOUTCORE_API
#include "HAL/Platform.h"
#else
#define WHITEOUTCORE_API
#endif
