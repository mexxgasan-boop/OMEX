#pragma once

// WHITEOUTCORE_API задаёт UnrealBuildTool при сборке модуля.
// В автономной сборке автотестов (Tests/Core, CMake) экспорт не нужен.
#ifndef WHITEOUTCORE_API
#define WHITEOUTCORE_API
#endif
