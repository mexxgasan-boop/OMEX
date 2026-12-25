#pragma once

// Замена заголовка движка для проверки core_as_in_editor: только то, что нужно WhiteoutCore/Api.h.
#ifdef _MSC_VER
#define DLLEXPORT __declspec(dllexport)
#define DLLIMPORT __declspec(dllimport)
#else
#define DLLEXPORT __attribute__((visibility("default")))
#define DLLIMPORT __attribute__((visibility("default")))
#endif
