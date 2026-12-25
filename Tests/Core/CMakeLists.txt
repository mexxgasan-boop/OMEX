cmake_minimum_required(VERSION 3.20)
project(WhiteoutCoreTests CXX)

# Собирает игровую логику без Unreal Engine и прогоняет автотесты.
#   cmake -S Tests/Core -B Tests/Core/build && cmake --build Tests/Core/build && ctest --test-dir Tests/Core/build

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
	set(CMAKE_BUILD_TYPE RelWithDebInfo)
endif()

option(WHITEOUT_SANITIZE "AddressSanitizer и UndefinedBehaviorSanitizer" OFF)

set(CORE_DIR ${CMAKE_CURRENT_SOURCE_DIR}/../../Source/WhiteoutCore)
file(GLOB CORE_SOURCES CONFIGURE_DEPENDS ${CORE_DIR}/Private/*.cpp)
# Единственный файл ядра, которому нужен движок.
list(FILTER CORE_SOURCES EXCLUDE REGEX "WhiteoutCoreModule\\.cpp$")

add_library(WhiteoutCore STATIC ${CORE_SOURCES})
target_include_directories(WhiteoutCore PUBLIC ${CORE_DIR}/Public)

if(MSVC)
	target_compile_options(WhiteoutCore PUBLIC /W4 /WX /utf-8)
else()
	# Строже, чем в UE: затенение имён и неявные преобразования там — ошибки или предупреждения.
	target_compile_options(WhiteoutCore PUBLIC -Wall -Wextra -Wpedantic -Wshadow -Wconversion -Wundef -Werror -fno-exceptions -fno-rtti)
endif()
if(WHITEOUT_SANITIZE)
	target_compile_options(WhiteoutCore PUBLIC -fsanitize=address,undefined -fno-sanitize-recover=all)
	target_link_options(WhiteoutCore PUBLIC -fsanitize=address,undefined)
endif()

# Те же исходники с тем же макросом экспорта, который передаёт сборщик Unreal для редактора.
# Собирается вместе с тестами: если ядро потеряет заголовок движка, сборка упадёт здесь, а не в Unreal.
add_library(core_as_in_editor OBJECT ${CORE_SOURCES})
target_include_directories(core_as_in_editor PRIVATE ${CORE_DIR}/Public ${CMAKE_CURRENT_SOURCE_DIR}/EngineStub)
target_compile_definitions(core_as_in_editor PRIVATE WHITEOUTCORE_API=DLLEXPORT)

add_executable(core_tests main.cpp WeatherTests.cpp ThermalTests.cpp LedgerTests.cpp TracksTests.cpp)
target_link_libraries(core_tests PRIVATE WhiteoutCore)

add_executable(balance_tables BalanceTables.cpp)
target_link_libraries(balance_tables PRIVATE WhiteoutCore)

enable_testing()
add_test(NAME core_tests COMMAND core_tests)
